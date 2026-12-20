"""Pipeline du dépôt, pages en direct, notifications et parcours de livraison. De vraies commandes sh, dans un dossier temporaire ; aucune notification envoyée."""
import json
import os
import subprocess
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_saqrflow as commun  # noqa: E402
from saqrflow import direct, fichier, notifications  # noqa: E402

ETAPE = {"type": "tester", "nom": "Tests", "commande": "true", "dossier": "", "actif": True, "environnements": []}


class Fichier(unittest.TestCase):
    def test_aller_retour_exact(self):
        pl = {"image": "node:22", "artefacts": "dist/**", "outils": {"node": "22", "c++": ""}, "etapes": [
            {**ETAPE, "id": "e1", "nom": 'Guillemets " et \\ antislash', "commande": "echo 'é' \"$X\"\nprintf 'a\\tb'\n\n\nfin \\"},
            {**ETAPE, "commande": "echo '''trois'''\nsuite", "actif": False, "environnements": ["recette", "production"], "parallele": True, "essais": 3, "delai_min": 10},
            {**ETAPE, "commande": "a\r\nb\x7f\x01", "facultative": True, "toujours": True}, {**ETAPE, "commande": "\nligne vide d'abord", "approbation": True},
            {**ETAPE, "niveau": "e2e", "rapports": "out/*.xml", "preuves": "test-results/** traces/*.zip", "tests_exiges": True}]}
        lu = fichier.lire(fichier.ecrire(pl))
        for voulu, trouve in zip(pl["etapes"], lu["etapes"], strict=True):
            for k in fichier.CLES_ETAPE:
                self.assertEqual(trouve.get(k, True if k == "actif" else None) or None, voulu.get(k) or None, k)
        self.assertEqual((lu["outils"], lu["image"], lu["artefacts"]), (pl["outils"], pl["image"], pl["artefacts"]))
        self.assertEqual(fichier.empreinte({**pl, **lu}), fichier.empreinte(pl))

    def test_une_faute_de_frappe_est_refusee(self):
        base = '[[etapes]]\ntype = "tester"\nnom = "T"\ncommande = "true"\n'
        for texte, dit in ((base + "parallelle = true", "parallelle"), (base + 'actif = "non"', "true ou false"), (base + "essais = true", "nombre entier"), ("secret = 1\n" + base, "secret"), ("etapes = 3", "au moins une étape"), ("[[etapes", "toml")):
            with self.assertRaisesRegex(ValueError, dit):
                fichier.lire(texte)


class Depot(commun.Base):
    def setUp(self):
        super().setUp()
        self.d = os.path.join(self.t, "depot")
        commun.depot_git(self.d, {"a.txt": "1"})
        self.cle = self.admin.ok("POST", "projets", {"nom": "Essai", "dossier": self.d})["cle"]
        self.avertis = []
        self.app.pipelines.prevenir = lambda titre, texte, lien, urgent=False: self.avertis.append((titre, urgent))

    def api(self, methode, chemin, corps=None, qui=None):
        return (qui or self.admin).ok(methode, f"projets/{self.cle}/{chemin}", corps)

    def commiter(self, texte, nom=fichier.NOM):
        with open(os.path.join(self.d, nom), "w") as f:
            f.write(texte)
        g = ["git", "-C", self.d, "-c", "user.email=t@t", "-c", "user.name=t"]
        subprocess.run([*g, "add", "-A"], check=True)
        subprocess.run([*g, "commit", "-qm", "maj"], check=True)

    def valider(self, *commandes):
        self.api("POST", "pipeline", {"etapes": [{**ETAPE, "nom": f"E{i}", "commande": c} for i, c in enumerate(commandes)], "valide": True})

    def jouer(self, env="development", corps=None):
        return self.attendre(self.admin, self.cle, self.api("POST", f"lancer/{env}", corps or {})["id"])

    def alertes(self):
        return [a["titre"] for a in self.admin.ok("GET", "alertes") if a["type"] == "fichier"]

    def test_un_changement_du_fichier_ne_s_execute_pas_sans_relecture(self):
        self.valider("echo version-une")
        x = self.api("GET", "pipeline/fichier")
        self.assertEqual((x["etat"], x["suivi"]), ("absent", False))
        self.commiter("# un commentaire ne change rien\n" + x["texte"])
        x = self.api("GET", "pipeline/fichier")
        self.assertEqual(x["etat"], "identique")
        self.api("POST", "pipeline/fichier", {"empreinte": x["empreinte"]})
        self.jouer()
        self.assertEqual(self.alertes(), [])

        self.commiter(x["texte"].replace("version-une", "version-deux"))
        n = self.jouer()
        journal = self.api("GET", f"executions/{n['id']}/journal")
        self.assertEqual(n["statut"], "reussi")
        self.assertIn("version-une", journal)
        self.assertNotIn("version-deux", journal)
        self.assertIn("a changé depuis sa validation", journal)
        self.assertEqual(self.alertes(), ["Le pipeline du dépôt a changé"])

        y = self.api("GET", "pipeline/fichier")
        self.assertEqual(y["etat"], "different")
        self.assertIn('+commande = "echo version-deux"', y["ecarts"])
        self.assertEqual(self.admin("POST", f"projets/{self.cle}/pipeline/fichier", {"empreinte": x["empreinte"]})[0], 400)  # pas la version relue
        self.api("POST", "pipeline/fichier", {"empreinte": y["empreinte"]})
        self.assertEqual(self.alertes(), [])
        self.assertIn("version-deux", self.api("GET", f"executions/{self.jouer()['id']}/journal"))

    def test_fichier_illisible_ou_disparu_garde_le_pipeline_valide(self):
        self.valider("true")
        self.commiter(self.api("GET", "pipeline/fichier")["texte"])
        self.api("POST", "pipeline/fichier", {"empreinte": self.api("GET", "pipeline/fichier")["empreinte"]})
        self.commiter("[[etapes")
        self.assertEqual(self.jouer()["statut"], "reussi")
        self.assertEqual((self.api("GET", "pipeline/fichier")["etat"], len(self.alertes())), ("invalide", 1))
        os.remove(os.path.join(self.d, fichier.NOM))
        self.commiter("2", "a.txt")
        self.assertEqual(self.jouer()["statut"], "reussi")
        self.assertEqual(self.api("GET", "pipeline/fichier")["etat"], "absent")

    def test_un_enregistrement_sans_changement_garde_le_lien(self):
        self.valider("true")
        self.commiter(self.api("GET", "pipeline/fichier")["texte"])
        self.api("POST", "pipeline/fichier", {"empreinte": self.api("GET", "pipeline/fichier")["empreinte"]})
        self.valider("true")
        self.assertTrue(self.api("GET", "pipeline/fichier")["suivi"])
        self.valider("echo autre")
        self.assertFalse(self.api("GET", "pipeline/fichier")["suivi"])

    def test_droits_et_lien_symbolique(self):
        self.valider("true")
        self.commiter(self.api("GET", "pipeline/fichier")["texte"])
        marie = self.compte("marie")
        self.assertEqual(marie("GET", f"projets/{self.cle}/pipeline/fichier")[0], 403)
        self.api("POST", "membres", {"identifiant": "marie", "role": "contributeur"})
        x = self.api("GET", "pipeline/fichier", qui=marie)
        self.assertEqual(marie("POST", f"projets/{self.cle}/pipeline/fichier", {"empreinte": x["empreinte"]})[0], 403)
        self.assertEqual(marie("GET", "notifications")[0], 403)
        lien = os.path.join(self.t, "lien")
        os.mkdir(lien)
        os.symlink("/etc/hostname", os.path.join(lien, fichier.NOM))
        with self.assertRaisesRegex(ValueError, "vrai fichier"):
            fichier.charger(lien)

    def test_projet_neuf_qui_decrit_deja_son_pipeline(self):
        d = os.path.join(self.t, "neuf")
        commun.depot_git(d, {fichier.NOM: fichier.ecrire({"etapes": [{**ETAPE, "commande": "echo du-depot"}]}), "package.json": "{}"})
        cle = self.admin.ok("POST", "projets", {"nom": "Neuf", "dossier": d})["cle"]
        pl = self.admin.ok("GET", f"projets/{cle}")["pipeline"]
        self.assertEqual(([e["commande"] for e in pl["etapes"]], pl["valide"]), (["echo du-depot"], 0))

    def test_parcours_et_livraison_du_commit_verifie(self):
        self.valider("true")
        self.api("POST", "environnements", {"nom": "recette", "variables": {}})
        self.jouer()
        x = self.api("GET", "parcours")
        self.assertEqual([(y["nom"], bool(y["bonne"])) for y in x], [("development", True), ("recette", False)])
        self.assertEqual((x[1]["a_livrer"]["de"], x[1]["a_livrer"]["commits"]), ("development", None))
        self.jouer("recette", {"rejouer": x[1]["a_livrer"]["execution"]})
        self.commiter("2", "a.txt")
        self.commiter("3", "a.txt")
        self.assertEqual([y["retard"] for y in self.api("GET", "parcours")], [2, 2])
        self.jouer()
        x = self.api("GET", "parcours")
        self.assertEqual((x[0]["retard"], x[1]["retard"], x[1]["a_livrer"]["commits"], x[0]["titre"]), (0, 2, 2, "maj"))
        self.jouer("recette", {"rejouer": x[1]["a_livrer"]["execution"]})
        self.assertIsNone(self.api("GET", "parcours")[1]["a_livrer"])
        self.commiter("4", "a.txt")
        self.jouer("recette")  # la recette devance le développement : rien à livrer
        self.assertIsNone(self.api("GET", "parcours")[1]["a_livrer"])

    def test_previent_pour_un_echec_et_un_retour_au_vert_seulement(self):
        for commande in ("true", "true", "exit 3", "true", "true"):
            self.valider(commande)
            self.jouer()
        self.assertEqual(self.avertis, [("Échec : Essai", True), ("De nouveau au vert : Essai", False)])


class Direct(commun.Base):
    def test_signal_apres_une_ecriture_visible_pas_apres_une_lecture(self):
        d = self.app.direct
        avant = dict(d.nombres)
        for chemin in ("projets", "alertes", "agents", "session"):
            self.admin.ok("GET", chemin)
        self.assertEqual(d.nombres, avant)
        self.admin.ok("POST", "projets", {"nom": "Nouveau"})
        self.assertGreater(d.nombres["etat"], avant["etat"])

    def test_flux_groupe_et_se_ferme_avec_la_session(self):
        d, session = direct.Direct(), [True]
        flux = d.flux(lambda: session[0])
        self.assertIn("data: etat", next(flux))
        for _ in range(5):
            d.signaler("journal")
        self.assertEqual(next(flux), "data: journal\n\n")
        threading.Timer(0.1, d.signaler).start()
        with mock.patch.object(direct, "PAUSE", 0):
            self.assertEqual(next(flux), "data: etat\n\n")
        session[0] = False
        d.signaler()
        with self.assertRaises(StopIteration):
            next(flux)

    def test_nombre_de_connexions_borne(self):
        d = direct.Direct()
        self.assertTrue(all(d.ouvrir() for _ in range(direct.MAX)))
        self.assertFalse(d.ouvrir())
        d.fermer()
        self.assertTrue(d.ouvrir())


class Bureau(commun.Base):
    def test_texte_echappe_reglage_et_bouton(self):
        n = self.app.notifications
        self.assertEqual(self.admin.ok("GET", "notifications"), {"possible": False, "active": False})
        n.possible = True
        self.assertTrue(self.admin.ok("GET", "notifications")["active"])
        appels = []

        def faux(cmd, **_):
            appels.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "ouvrir\n", "")
        with mock.patch.object(notifications.subprocess, "run", faux):
            n._montrer("--titre", "<b>gras</b> & co", "#projet/x/executions/1", True)
        self.assertEqual(appels[0][-3:], ["--", "--titre", "&lt;b&gt;gras&lt;/b&gt; &amp; co"])
        self.assertIn("--action=ouvrir=Ouvrir", appels[0])
        self.assertEqual(appels[1], ["xdg-open", n.adresse + "#projet/x/executions/1"])
        self.admin.ok("POST", "notifications", {"active": False})
        with mock.patch.object(n, "_montrer") as montrer:
            n.prevenir("t", "x", "#")
        montrer.assert_not_called()
        self.assertEqual(self.admin("POST", "notifications", {"active": "oui"})[0], 400)
        self.assertTrue(json.dumps(self.admin.ok("GET", "journal")).count("notifications coup"))


if __name__ == "__main__":
    unittest.main()
