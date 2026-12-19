"""Tests des fonctions sans effet du tableau de bord. Aucun accès à Docker, ni à GitHub : données simulées."""
import json
import os
import re
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tableau"))
import docker  # noqa: E402


def conteneur(nom, etat="running", image="img", reseaux=(), volumes=()):
    return {"nom": nom, "etat": etat, "statut": etat, "image_id": image, "reseaux": list(reseaux),
            "volumes": [{"nom": v, "type": "volume"} for v in volumes]}


class Docker(unittest.TestCase):
    def test_demultiplexer_un_journal_sans_terminal(self):
        bloc = lambda flux, t: bytes([flux, 0, 0, 0]) + struct.pack(">I", len(t)) + t  # noqa: E731
        self.assertEqual(docker.demultiplexer(bloc(1, b"bonjour\n") + bloc(2, "erreur é\n".encode())), "bonjour\nerreur é\n")
        self.assertEqual(docker.demultiplexer(b"texte brut\n"), "texte brut\n")
        self.assertEqual(docker.demultiplexer(b""), "")

    def test_journal_seulement_la_suite(self):
        demandes, avant = [], docker.appel
        docker.appel = lambda m, c, **k: demandes.append(c) or b"2026-01-02T03:04:05.000000001Z deja lu\n2026-01-02T03:04:05.000000002Z nouveau\n"
        self.addCleanup(setattr, docker, "appel", avant)
        self.assertEqual(docker.Moteur.journal(None, "abc", depuis="2026-01-02T03:04:05.000000001Z"), "2026-01-02T03:04:05.000000002Z nouveau\n")
        self.assertIn("&since=1767323045.000000001", demandes[0])
        for faux in ("hier", "2026-01-02T03:04:05Z&follow=1"):
            with self.assertRaises(ValueError):
                docker.Moteur.journal(None, "abc", depuis=faux)

    def test_ports_ouverts_au_reseau_local(self):
        ports = [{"IP": "127.0.0.1", "PublicPort": 9000}, {"IP": "0.0.0.0", "PublicPort": 8080}, {"IP": "::", "PublicPort": 8080},
                 {"PrivatePort": 5432}]
        self.assertEqual(docker.expose(ports), [8080])

    def test_identifiants_refuses(self):
        for mauvais in ("../containers", "a/b", "", "-x", "a" * 200):
            self.assertIsNone(docker.ID.match(mauvais), mauvais)
        self.assertEqual(set(docker.ACTIONS), {"demarrer", "arreter", "redemarrer"})

    def faux_docker(self, reponses):
        """Remplace le socket : renvoie les demandes faites ; une demande imprévue échoue."""
        demandes, avant = [], docker.appel
        docker.appel = lambda m, c, *a, **k: demandes.append(f"{m} {c}") or reponses[c.split("?")[0]]
        self.addCleanup(setattr, docker, "appel", avant)
        m = docker.Moteur.__new__(docker.Moteur)
        m.remesurer = False
        return m, demandes

    def test_rapport_sans_secret_ni_nom_de_compte(self):
        maison = os.path.expanduser("~")
        c = {"id": "c1", "nom": "web|1", "image": "web:1", "image_id": "i1", "etat": "exited", "statut": "Exited (0)", "projet": "appli", "service": "web", "dossier": maison + "/appli", "cree": 1, "fini": "2026-01-02T03:04:05Z",
             "politique": "no", "ports": [{"ip": "127.0.0.1", "public": 80, "interne": 8080}], "reseaux": ["appli"], "mesure": None, "volumes": [{"nom": maison + "/appli/conf", "type": "bind", "vers": "/conf"}]}
        df = {"LayersSize": 5_000_000_000, "Images": [{"Id": "i1", "Size": 900, "SharedSize": 400}], "Containers": [{"Id": "c1", "SizeRw": 1500}],
              "BuildCache": [{"Type": "regular", "Size": 2_000_000, "LastUsedAt": "2020-01-01T00:00:00Z", "Description": "RUN JETON=tres-secret"}, {"Type": "regular", "Size": 1_000_000, "LastUsedAt": "2999-01-01T00:00:00Z"}]}
        v = {"quand": 0, "version": "29", "racine": "/data", "processeurs": 1, "memoire": 1, "conteneurs": [c], "images": [{"id": "i1", "plein": "i1", "tags": ["web:1"], "taille": 900, "cree": 1, "conteneurs": ["web|1"]}],
             "volumes": [{"nom": "seul", "taille": 10, "projet": None, "conteneurs": [], "cree": None, "chemin": "/data/volumes/seul"}], "reseaux": [{"nom": "appli", "pilote": "bridge", "sous_reseaux": [], "projet": None, "systeme": False, "conteneurs": []}],
             "disque": {"volumes": {"seul": 10}, **docker.tailles(df)}}
        t = docker.rapport.texte(v, docker.nettoyage(v))
        for attendu in ("web\\|1", "bind ~/appli/conf → /conf", "1,5 Ko", "| regular | 2 | 3,0 Mo | 2,0 Mo |", "| seul | 10 o | – | personne |", "| appli | bridge | – | – | web\\|1 |", "5,0 Go"):
            self.assertIn(attendu, t)
        self.assertNotIn(maison, t)
        self.assertNotIn("tres-secret", t)

    def test_suppression_refusee_si_l_element_sert(self):
        conteneurs = [{"Names": ["/web"], "ImageID": "sha256:" + "a" * 64, "Mounts": [{"Name": "donnees"}]}]
        m, demandes = self.faux_docker({"/containers/web/json": {"Id": "c1", "Name": "/web", "State": {"Status": "running"}}, "/containers/json": conteneurs,
                                        f"/images/{'a' * 12}/json": {"Id": "sha256:" + "a" * 64, "RepoTags": ["web:1"]}})
        for genre, ident, confirme, dit in (("conteneur", "web", "", "en marche"), ("image", "a" * 12, "", "sert à web"), ("volume", "donnees", "donnees", "même à l'arrêt"), ("volume", "autre", "", "Recopie")):
            with self.assertRaisesRegex(RuntimeError, dit):
                m.supprimer(genre, ident, confirme)
        for genre, ident in (("conteneur", "../x"), ("image", "web:1"), ("volume", "a/b"), ("tout", "x"), ("conteneur", None)):
            with self.assertRaises(ValueError):
                m.supprimer(genre, ident)
        self.assertFalse([d for d in demandes if not d.startswith("GET")])

    def test_suppression_sans_force_et_volumes_gardes(self):
        m, demandes = self.faux_docker({"/containers/vieux/json": {"Id": "c2", "Name": "/vieux", "State": {"Status": "exited"}}, "/containers/c2": {}, "/containers/json": [],
                                        f"/images/{'b' * 12}/json": {"Id": "sha256:" + "b" * 64, "RepoTags": ["moi/app:1", "app:2"]}, "/images/moi%2Fapp%3A1": [], "/images/app%3A2": [],
                                        "/volumes/base": {}, "/build/prune": {"SpaceReclaimed": 7}})
        self.assertEqual([m.supprimer("conteneur", "vieux")["nom"], m.supprimer("image", "b" * 12)["nom"], m.supprimer("volume", "base", "base")["nom"], m.supprimer("cache", None)["libere"]],
                         ["vieux", "moi/app:1, app:2", "base", 7])
        self.assertIn("DELETE /containers/c2?force=0&v=0", demandes)
        self.assertNotIn("force=1", " ".join(demandes))
        self.assertTrue(m.remesurer)

    def test_detail_sans_variables_ni_commande(self):
        m, _ = self.faux_docker({"/containers/web/json": {"Name": "/web", "State": {"Status": "running"}, "LogPath": "/l", "SizeRw": 3, "Path": "app", "Args": ["--mot=secret"],
                                                          "Config": {"Image": "i", "Env": ["MOT=secret"], "Labels": {"com.docker.compose.project.config_files": "/p/compose.yaml"}},
                                                          "Mounts": [{"Type": "bind", "Source": "/home/moi", "Destination": "/app", "RW": False}], "NetworkSettings": {"Networks": {"n": {"IPAddress": "1.2.3.4"}}}}})
        d = m.detail("web")
        self.assertNotIn("secret", json.dumps(d))
        self.assertEqual((d["compose"], d["montages"][0]["source"]), (["/p/compose.yaml"], "/home/moi"))

    def test_place_sans_compter_deux_fois_les_couches_partagees(self):
        t = docker.tailles({"LayersSize": 120, "Images": [{"Id": "a", "Size": 100, "SharedSize": 80}, {"Id": "b", "Size": 100, "SharedSize": 80}, {"Id": "c", "Size": 9, "SharedSize": -1}],
                            "BuildCache": [{"Size": 5}, {"Size": 7, "Shared": True}, {"Size": 11, "InUse": True}]})
        self.assertEqual((t["images"], t["propres"], t["cache"], t["cache_libre"]), (120, {"a": 20, "b": 20}, 23, 5))

    def test_nettoyage_ne_propose_jamais_les_volumes_en_bloc(self):
        v = {"conteneurs": [conteneur("web", image="a", reseaux=["p_def"], volumes=["donnees"]), conteneur("vieux", "exited", image="b", reseaux=["q_def"])],
             "images": [{"plein": "a", "id": "a", "tags": ["web:1"], "taille": 10}, {"plein": "b", "id": "b", "tags": [], "taille": 20},
                        {"plein": "c", "id": "c", "tags": [], "taille": 30}, {"plein": "d", "id": "d", "tags": ["old:1"], "taille": 40}],
             "volumes": [{"nom": "donnees", "projet": "p", "conteneurs": ["web"], "taille": 5}, {"nom": "base", "projet": "q", "conteneurs": [], "taille": 7}],
             "reseaux": [{"nom": "bridge", "systeme": True, "conteneurs": []}, {"nom": "p_def", "systeme": False, "conteneurs": ["web"]},
                         {"nom": "q_def", "systeme": False, "conteneurs": []}], "disque": {"cache_libre": 99, "propres": {"c": 12, "d": 4}}}
        n = {x["cle"]: x for x in docker.nettoyage(v)}
        self.assertEqual(n["conteneurs"]["liste"], ["vieux (exited)"])
        self.assertIsNone({x["cle"]: x for x in docker.nettoyage({**v, "disque": None})}["sans_nom"]["octets"])  # pas encore mesuré : aucun chiffre
        self.assertEqual((n["sans_nom"]["nombre"], n["sans_nom"]["octets"]), (1, 12))  # « b » sert encore au conteneur arrêté
        self.assertEqual(n["images"]["liste"], ["old:1"])
        self.assertEqual(n["reseaux"]["liste"], ["q_def"])
        self.assertIn("vieux", n["reseaux"]["risque"])  # le conteneur arrêté qui en dépend est signalé
        self.assertIsNone(n["reseaux"]["commande"])  # jamais « docker network prune »
        self.assertEqual(n["volumes"]["liste"], ["base (q)"])
        self.assertIsNone(n["volumes"]["commande"])
        self.assertEqual(n["cache"]["octets"], 99)


class Aide(unittest.TestCase):
    """L'aide est un texte fixe : liens internes valides, rien de l'extérieur, fichier servi."""
    ICI = os.path.join(os.path.dirname(__file__), "..", "tableau")

    def lire(self, nom):
        with open(os.path.join(self.ICI, nom), encoding="utf-8") as f:
            return f.read()

    def test_liens_vers_des_pages_qui_existent(self):
        import re
        app, aide = self.lire("app.js") + self.lire("gestion.js"), self.lire("aide.js")
        vues = set(re.findall(r"^V(?:\.(\w+)|\['(\w*)'\])\s*=", app, re.M))
        vues = {a or b for a, b in vues}
        for cible in re.findall(r'href="#([\w-]*)', aide):
            self.assertIn(cible, vues, cible)

    def test_rien_ne_vient_de_l_exterieur(self):
        aide = self.lire("aide.js")
        self.assertNotRegex(aide, r"https?://|<script|<img|<iframe|on\w+=")

    def test_chaque_fiche_a_son_bouton(self):
        """Une fiche sans « aller » arrêtait la page au milieu : mots, questions et commandes disparaissaient."""
        fiches = [x for x in self.lire("aide.js").splitlines() if x.startswith("  {titre:") and "etapes:[" in x]
        self.assertGreater(len(fiches), 20)
        for x in fiches:
            self.assertRegex(x, r"aller:\['#[^']*','[^']+'\]\}", x[:60])

    def test_fichier_servi_et_bulles_completes(self):
        import re
        self.assertIn('"aide"', self.lire("serveur.py"))
        cles = re.findall(r"^  '([^']+)': '", self.lire("app.js"), re.M)
        self.assertGreater(len(cles), 5)
        self.assertEqual(len(cles), len(set(cles)))


class Fenetres(unittest.TestCase):
    def test_jamais_de_fenetre_du_navigateur(self):
        d = os.path.join(os.path.dirname(__file__), "..", "tableau")
        for n in (x for x in os.listdir(d) if x.endswith(".js")):
            with open(os.path.join(d, n), encoding="utf-8") as f:
                self.assertNotRegex(f.read(), r"(?<![\w.'-])(?:window\.)?(?:alert|confirm|prompt)\(", n)


class Messages(unittest.TestCase):
    """Messages, champs et explications viennent de l'application, et leurs fichiers sont bien servis."""

    def lire(self, n):
        with open(os.path.join(os.path.dirname(__file__), "..", "tableau", n), encoding="utf-8") as f:
            return f.read()

    def test_scripts_de_la_page_servis_et_verifies(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "scripts", "check.sh"), encoding="utf-8") as f:
            controle = f.read()
        serveur = self.lire("serveur.py")
        scripts = re.findall(r'<script src="([^"]+)"', self.lire("index.html"))
        self.assertIn("messages.js", scripts)
        self.assertIn("clair.js", scripts)
        for n in scripts:
            self.assertIn(f'"{n[:-3]}"', serveur.split("PAGES = ")[1].splitlines()[0], n)
            self.assertIn("tableau/*.js", controle)

    def test_onglet_docker_garde_a_la_relecture(self):
        """La page se relit toutes les 15 s d'après l'adresse (R.a) : sans elle, on revenait à « Carte »."""
        self.assertIn("page.onglet = R.a = b.dataset.v", self.lire("app.js"))

    def test_champ_a_motif_explique(self):
        """Sans « data-regle », la personne saurait que c'est faux, pas comment corriger."""
        for n in ("app.js", "gestion.js", "docker.js"):
            for balise in re.findall(r"""pattern="[^"]*"(.{0,14})""", self.lire(n)):
                self.assertTrue(balise.startswith(' data-regle="'), f"{n} : {balise}")

    def test_mots_expliques_existent(self):
        """Chaque mot entre crochets d'une explication doit avoir sa carte dans le dictionnaire."""
        t = self.lire("clair.js")
        dico, pages = t.split("const DICO = {")[1].split("const PAGES = {")
        mots = set(re.findall(r"^    ([a-zé]+): \['", dico, re.M))
        cites = set(re.findall(r"\[([a-zé]+)\]", pages.split("\n  };")[0]))
        self.assertGreater(len(mots), 12)
        self.assertGreater(len(cites), 6)
        self.assertEqual(cites - mots, set())



if __name__ == "__main__":
    unittest.main()
