"""Cœur de SaqrFlow : migrations, comptes et rôles, projets et alertes, détection, exécutions réelles sur l'agent local.

Tout se passe dans un dossier temporaire ; les exécutions lancent de vraies commandes (sh) sur cette machine.
"""
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from contextlib import closing
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from saqrflow import agents as ag  # noqa: E402
from saqrflow import api, automatique, base, config, decouverte, demarrage, diagnostic, journaux, modeles, moteur, resultats, suivi_github  # noqa: E402

os.environ["SAQRFLOW_INTEGRATIONS_NOTIFICATIONS"] = "non"  # les essais ne dérangent pas le bureau
os.environ["SAQRFLOW_SERVEUR_LANGUE"] = "fr"  # phrases de référence, quelle que soit la langue de la machine
MOT = "un-mot-de-passe-solide"


def appli(dossier, **plus):
    os.environ["SAQRFLOW_DONNEES"] = dossier
    r = config.lire()
    for section, valeurs in plus.items():
        r[section].update(valeurs)
    return api.App(r)


class Client:
    """Appels comme le ferait la page : cookie de session, JSON."""

    def __init__(self, app, local=True):
        self.app, self.jeton, self.local = app, None, local

    def __call__(self, methode, chemin, corps=None):
        r = self.app.traiter(methode, "/api/sf/" + chemin, self.jeton, json.dumps(corps).encode() if corps is not None else None, "127.0.0.1", self.local)
        c = r.entetes.get("Set-Cookie", "")
        if c.startswith("saqrflow="):
            self.jeton = c.split(";")[0].split("=", 1)[1] or None
        return r.code, r.corps

    def ok(self, methode, chemin, corps=None):
        code, c = self(methode, chemin, corps)
        if code != 200:
            raise AssertionError(f"{methode} {chemin} → {code} {c}")
        return c


def depot_git(d, fichiers):
    os.makedirs(d, exist_ok=True)
    for n, t in fichiers.items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        with open(os.path.join(d, n), "w") as f:
            f.write(t)
    g = ["git", "-C", d, "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q", "-b", "main", d], check=True)
    subprocess.run(g + ["add", "-A"], check=True)
    subprocess.run(g + ["commit", "-qm", "init"], check=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.app = appli(os.path.join(self.t, "donnees"))
        self.admin = Client(self.app)
        self.admin.ok("POST", "premier-compte", {"identifiant": "admin", "nom": "Admin", "mot": MOT})

    def tearDown(self):
        self.app.base.fermer()
        shutil.rmtree(self.t, ignore_errors=True)
        os.environ.pop("SAQRFLOW_DONNEES", None)

    def compte(self, identifiant, role="membre"):
        self.admin.ok("POST", "comptes", {"identifiant": identifiant, "nom": identifiant.capitalize(), "mot": MOT, "role": role})
        c = Client(self.app)
        c.ok("POST", "connexion", {"identifiant": identifiant, "mot": MOT})
        return c

    def attendre(self, client, cle, i, maxi=60):
        fin = time.time() + maxi
        while time.time() < fin:
            x = client.ok("GET", f"projets/{cle}/executions/{i}")
            if x["statut"] not in ("en_attente", "en_cours"):
                return x
            time.sleep(0.2)
        raise AssertionError("exécution trop longue")


def ticket(n, titre, etat="OPEN", colonne=None, **plus):
    """Ticket tel que GitHub le renvoie."""
    champs = [{"__typename": "x", "name": v, "field": {"name": k}} for k, v in {"Status": colonne, "Priorité": plus.pop("priorite", None)}.items() if v]
    if "echeance" in plus:
        champs.append({"date": plus.pop("echeance"), "field": {"name": plus.pop("champ_echeance", "Échéance")}})
    dates = [{"name": n, "dataType": "DATE"} for n in plus.pop("champs_date", [])]
    tableau = [{"updatedAt": "2026-12-01T00:00:00Z", "project": {"closed": False, "fields": {"nodes": [{"name": "Status", "dataType": "SINGLE_SELECT"}, {}, *dates]}}, "fieldValues": {"nodes": [*champs, {"__typename": "ProjectV2ItemFieldTextValue"}]}}] if champs else []
    return {"id": f"I_{n}", "number": n, "title": titre, "body": "", "state": etat, "stateReason": None, "url": f"https://github.com/moi/app/issues/{n}",
            "createdAt": "2026-11-01T10:00:00Z", "updatedAt": "2026-12-01T10:00:00Z", "closedAt": "2026-12-02T10:00:00Z" if etat == "CLOSED" else None, "milestone": None,
            "labels": {"nodes": [{"name": e} for e in plus.pop("etiquettes", [])]}, "assignees": {"nodes": [{"login": a} for a in plus.pop("assignes", [])]},
            "blockedBy": {"nodes": [{"id": f"I_{b}", "state": "OPEN"} for b in plus.pop("bloque_par", [])]}, "projectItems": {"nodes": tableau}, **plus}


class SuiviGitHub(Base):
    """GitHub est simulé : aucune requête ne sort."""

    def setUp(self):
        super().setUp()
        self.tickets, self.droit = [], "ADMIN"
        p = mock.patch.object(suivi_github, "graphql", self.graphql)
        p.start()
        self.addCleanup(p.stop)
        self.cle = self.admin.ok("POST", "projets", {"nom": "App", "depot": "git@github.com:moi/app.git"})["cle"]

    def graphql(self, requete, o, n, c):
        self.assertEqual((o, n), ("moi", "app"))
        self.assertNotIn("mutation", requete)  # lecture seule
        i = int(c or 0)
        return {"repository": {"viewerPermission": self.droit, "hasIssuesEnabled": True,
                               "issues": {"nodes": self.tickets[i:i + 2], "pageInfo": {"hasNextPage": i + 2 < len(self.tickets), "endCursor": str(i + 2)}}}}

    def synchro(self):
        return self.admin.ok("POST", f"projets/{self.cle}/taches/github")

    def taches(self):
        return {t["github_numero"] or t["titre"]: t for t in self.admin.ok("GET", f"projets/{self.cle}")["taches"]}

    def test_tickets_repris_puis_mis_a_jour(self):
        self.tickets = [ticket(1, "Connexion", colonne="En revue", priorite="P1", echeance="2026-12-24", assignes=["Admin"]),
                        ticket(2, "Paiement", colonne="Backlog", bloque_par=[1], milestone={"title": "v1", "dueOn": "2027-01-10T00:00:00Z"}),
                        ticket(3, "Vieux", "CLOSED", colonne="Todo"), ticket(4, "Panne", colonne="Blocked"), ticket(5, "Sans tableau", etiquettes=["P3", "bug"], assignes=["inconnu"])]
        self.admin.ok("POST", f"projets/{self.cle}/taches", {"titre": "Locale"})
        self.assertEqual(self.synchro(), {"nombre": 5, "crees": 5, "modifies": 0})
        t = self.taches()
        self.assertEqual([t[n]["statut"] for n in range(1, 6)], ["en_cours", "a_faire", "terminee", "bloquee", "a_faire"])
        self.assertEqual([t[n]["priorite"] for n in (1, 2, 5)], ["haute", "normale", "basse"])
        self.assertEqual((t[1]["echeance"], t[2]["echeance"], t[1]["assignee_nom"], t[1]["github_statut"]), ("2026-12-24", "2027-01-10", "Admin", "En revue"))
        self.assertEqual((t[2]["depend_de"], t[5]["assignee"], t[5]["github_assignes"]), (t[1]["id"], None, "inconnu"))
        self.assertIn("Blocked", t[4]["blocage"])
        self.assertIn("Locale", t)
        self.assertEqual(self.synchro(), {"nombre": 5, "crees": 0, "modifies": 0})  # relançable
        # Choix locaux gardés, champs de GitHub protégés
        ici = f"projets/{self.cle}/taches/{t[4]['id']}"
        self.admin.ok("POST", ici, {"blocage": "Attend le fournisseur", "assignee": t[1]["assignee"]})
        self.assertEqual(self.admin("POST", ici, {"statut": "terminee"})[0], 400)
        self.assertEqual(self.admin("POST", ici + "/supprimer")[0], 400)
        self.tickets[0] = ticket(1, "Connexion sûre", "CLOSED")
        self.tickets[1]["blockedBy"]["nodes"] = []
        del self.tickets[4]
        self.assertEqual(self.synchro(), {"nombre": 4, "crees": 0, "modifies": 1})
        t = self.taches()
        self.assertEqual((t[1]["titre"], t[1]["statut"], t[2]["depend_de"]), ("Connexion sûre", "terminee", None))
        self.assertEqual((t[4]["blocage"], t[4]["assignee"]), ("Attend le fournisseur", t[1]["cree_par"] or self.admin.ok("GET", "session")["utilisateur"]["id"]))
        self.assertIsNone(t["Sans tableau"]["github_id"])  # ticket disparu : la tâche reste, à gérer ici

    def test_travail_a_valider_et_date_du_tableau(self):
        jalon = {"title": "Installation", "dueOn": "2026-12-16T00:00:00Z"}
        dates = ["Date de début", "Date cible"]
        self.tickets = [ticket(1, "À valider", colonne="To Validate", echeance="2026-12-14", champ_echeance="Date cible", champs_date=dates, milestone=jalon),
                        ticket(2, "Après la livraison", colonne="À valider", champs_date=dates, milestone=jalon),
                        ticket(3, "Tableau sans échéance", colonne="Invalid", champs_date=dates[:1], milestone=jalon)]
        self.synchro()
        t = self.taches()
        self.assertEqual([t[n]["statut"] for n in (1, 2, 3)], ["en_cours", "en_cours", "a_faire"])
        self.assertEqual([t[n]["echeance"] for n in (1, 2, 3)], ["2026-12-14", None, "2026-12-16"])
        retards = [a["pourquoi"] for a in self.admin.ok("GET", "alertes") if "est en retard" in a["titre"]]
        self.assertTrue(any("« To Validate » sur GitHub" in r for r in retards), retards)

    def test_depot_d_autrui_et_erreur_expliques(self):
        self.droit = "READ"
        self.tickets = [ticket(1, "Inconnu")]
        code, c = self.admin("POST", f"projets/{self.cle}/taches/github")
        self.assertEqual(code, 400)
        self.assertIn("quelqu'un d'autre", c["erreur"])
        d = self.admin.ok("GET", f"projets/{self.cle}")
        self.assertEqual(d["taches"], [])
        self.assertIn("quelqu'un d'autre", d["github"]["erreur"])

    def test_un_membre_ne_lit_pas_un_autre_depot(self):
        marie = self.compte("marie")
        sien = marie.ok("POST", "projets", {"nom": "Sien", "depot": "https://github.com/moi/app"})["cle"]
        self.assertEqual(marie("POST", f"projets/{sien}/taches/github")[0], 400)
        self.assertEqual(marie("POST", f"projets/{sien}", {"github_taches": True})[0], 403)
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "responsable"})
        marie.ok("POST", f"projets/{self.cle}", {"depot": "https://github.com/moi/secret"})
        self.assertEqual(marie("POST", f"projets/{self.cle}/taches/github")[0], 400)

    def test_adresses_reconnues(self):
        for a in ("https://github.com/moi/app", "https://github.com/moi/app.git", "git@github.com:moi/app.git", "ssh://git@github.com/moi/app.git"):
            self.assertEqual(suivi_github.depot_de(a), ("moi", "app"), a)
        for a in ("", "https://gitlab.com/moi/app", "https://exemple.org/github.com/moi/app", "https://github.com/moi"):
            self.assertIsNone(suivi_github.depot_de(a), a)


class EtatDuCode(Base):
    def test_branche_modifications_et_commits(self):
        d = os.path.join(self.t, "code")
        amont = os.path.join(self.t, "amont.git")
        temoin = os.path.join(self.t, "temoin")

        def git(*a, ou=d):
            subprocess.run(["git", "-C", ou, "-c", "user.name=Léa", "-c", "user.email=l@x", *a], check=True, capture_output=True)
        os.makedirs(d)
        os.makedirs(amont)
        git("init", "-q", "--bare", ou=amont)
        git("init", "-qb", "main")
        with open(os.path.join(d, "a.txt"), "w") as f:
            f.write("1")
        git("add", "-A")
        git("commit", "-qm", "Premier")
        git("remote", "add", "origin", amont)
        git("push", "-qu", "origin", "main")
        git("commit", "-q", "--allow-empty", "-m", "Deuxième | pas | envoyé")
        with open(os.path.join(d, "b.txt"), "w") as f:
            f.write("2")
        git("config", "core.fsmonitor", f"touch {temoin}")  # un dépôt ne doit rien pouvoir exécuter
        cle = self.admin.ok("POST", "projets", {"nom": "Code", "dossier": d})["cle"]
        c = self.admin.ok("GET", f"projets/{cle}/code")
        self.assertEqual((c["branche"], c["modifies"], c["suivie"], c["a_envoyer"], c["a_recevoir"]), ("main", 1, True, 1, 0))
        self.assertEqual(c["distant"], "inconnu")  # dépôt du projet non comparable : jamais « à jour » par défaut
        etat = decouverte.etat_code(d)
        for sha, attendu in ((etat["connu"], "a_jour"), ("f" * 40, "nouveau"), ("", "supprimee"), (None, "inconnu")):
            with mock.patch.object(decouverte, "tete_distante", return_value=sha):
                self.assertEqual(decouverte.comparer_distant(dict(etat), amont)["distant"], attendu)
                self.assertEqual(decouverte.comparer_distant(dict(etat), "https://github.com/autre/depot")["distant"], "inconnu")
        self.assertEqual(decouverte._adresse("git@github.com:Moi/App.git"), decouverte._adresse("https://github.com/moi/app"))
        self.assertIsNone(decouverte.tete_distante("ext::sh -c 'touch /tmp/x'", "main"))
        self.assertEqual([(x["titre"], x["auteur"]) for x in c["commits"]], [("Deuxième | pas | envoyé", "Léa"), ("Premier", "Léa")])
        self.assertFalse(os.path.exists(temoin))
        self.assertEqual(self.compte("marie")("GET", f"projets/{cle}/code")[0], 403)

    def test_sans_dossier(self):
        cle = self.admin.ok("POST", "projets", {"nom": "Distant"})["cle"]
        self.assertEqual(self.admin.ok("GET", f"projets/{cle}/code"), {"branche": ""})


class Automatisation(Base):
    def depot(self, fichiers, *branches):
        d = os.path.join(self.t, f"depot-{len(os.listdir(self.t))}")
        os.makedirs(d)
        self.git(d, "init", "-qb", "main")
        for n, t in fichiers.items():
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        self.git(d, "add", "-A")
        self.git(d, "commit", "-qm", "init")
        for b in branches:
            self.git(d, "branch", b)
        return d

    @staticmethod
    def git(d, *a):
        subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)

    def creer(self, d, **plus):
        return self.admin.ok("POST", "projets", {"nom": "App", "dossier": d, **plus})

    def projet(self, cle):
        return self.admin.ok("GET", f"projets/{cle}")

    def prochaine(self, cle):
        return next((x for x in self.projet(cle)["guide"] if not x["fait"] and not x["facultatif"]), None)

    def test_projet_rempli_a_la_creation(self):
        d = self.depot({"package.json": '{"scripts":{"test":"node t.js"}}', "README.md": "# App\n\nUne boutique en ligne.\n"}, "develop", "staging")
        p = self.creer(d)
        x = self.projet(p["cle"])
        envs = {e["nom"]: (e["branche"], e["protege"]) for e in x["environnements"]}
        self.assertEqual(envs, {"development": ("develop", 0), "recette": ("staging", 0), "production": ("main", 1)})
        self.assertEqual((x["projet"]["description"], x["pipeline"]["valide"]), ("Une boutique en ligne.", 0))
        self.assertIn("Tests", [e["nom"] for e in x["pipeline"]["etapes"]])
        self.assertEqual(x["executions"], [])  # rien n'a été exécuté
        # Ce que l'utilisateur retire ne revient pas, ce qu'il a écrit reste
        self.admin.ok("POST", f"projets/{p['cle']}/environnements/recette/supprimer")
        self.admin.ok("POST", f"projets/{p['cle']}", {"description": "La mienne"})
        self.app.auto.tour()
        x = self.projet(p["cle"])
        self.assertEqual((len(x["environnements"]), x["projet"]["description"]), (2, "La mienne"))

    def test_projet_ancien_complete_une_seule_fois(self):
        d = self.depot({"Cargo.toml": "[package]"})
        cle = self.creer(d, description="Écrite à la main")["cle"]
        self.app.base.ecrire("UPDATE projets SET prepare = NULL, depot = ''")
        self.app.base.ecrire("DELETE FROM pipelines")
        self.git(d, "remote", "add", "origin", "https://moi:jeton@exemple.org/moi/app.git")
        self.app.auto.tour()
        x = self.projet(cle)
        self.assertEqual((x["projet"]["depot"], x["projet"]["description"]), ("https://exemple.org/moi/app.git", "Écrite à la main"))
        self.assertTrue(x["pipeline"]["etapes"])
        self.app.base.ecrire("DELETE FROM pipelines")
        self.app.auto.tour()
        self.assertEqual(self.projet(cle)["pipeline"]["etapes"], [])

    def test_variables_attendues_sans_secret(self):
        d = self.depot({".env.example": "# commentaire\nAPI_URL=http://localhost:8080 # dev\nexport MODE='dev'\nDB_PASSWORD=azerty\nDATABASE=postgres://u:motdepasse@h/b\n", ".env": "API_URL=vrai\nAUTRE=1\n"})
        v = {x["nom"]: x for x in automatique.variables_attendues(d)}
        self.assertEqual(set(v), {"API_URL", "MODE", "DB_PASSWORD", "DATABASE"})  # .env n'est jamais lu
        self.assertEqual((v["API_URL"]["exemple"], v["MODE"]["exemple"]), ("http://localhost:8080", "dev"))
        self.assertTrue(v["DB_PASSWORD"]["sensible"] and v["DATABASE"]["sensible"])
        self.assertNotRegex(json.dumps(v), "azerty|motdepasse")

    def test_guide_suit_l_avancement(self):
        d = self.depot({"index.html": "x", ".env.example": "MODE=dev\n"})
        cle = self.creer(d)["cle"]
        agent = self.admin.ok("GET", "agents")[0]
        self.admin.ok("POST", f"agents/{agent['id']}", {"actif": False})
        self.assertEqual(self.prochaine(cle)["cle"], "pipeline")
        pl = self.admin.ok("GET", "pipelines-a-valider")[0]
        self.assertEqual((pl["cle"], pl["etapes"][0]["commande"]), (cle, "test -f index.html"))
        self.assertEqual(self.admin("POST", f"projets/{cle}/pipeline/valider", {"modifie": pl["modifie"] - 1})[0], 400)  # version non lue
        self.admin.ok("POST", f"projets/{cle}/pipeline/valider", {"modifie": pl["modifie"]})
        self.assertEqual(self.admin.ok("GET", "pipelines-a-valider"), [])
        self.assertEqual(self.prochaine(cle)["action"], {"nom": "Activer", "agent": agent["id"]})
        self.admin.ok("POST", f"agents/{agent['id']}", {"actif": True})
        self.assertEqual(self.prochaine(cle)["action"], {"nom": "Lancer", "lancer": "development"})
        self.app.base.ecrire("INSERT INTO executions (projet, environnement, statut, cree, erreur) VALUES (1, 1, 'echec', 1, 'Étape « Tests » : code 1')")
        self.assertEqual(self.prochaine(cle)["titre"], "Corriger le dernier échec")
        self.app.base.ecrire("INSERT INTO executions (projet, environnement, statut, cree) VALUES (1, 1, 'reussi', 1)")
        self.assertIsNone(self.prochaine(cle))
        self.assertEqual([x["cle"] for x in self.projet(cle)["guide"] if not x["fait"]], ["variables", "auto"])

    def test_lancement_a_chaque_commit(self):
        d = self.depot({"index.html": "x"})
        cle = self.creer(d)["cle"]
        ici = f"projets/{cle}/environnements/development/auto"
        self.assertEqual(self.admin("POST", ici, {"actif": True})[0], 400)  # pipeline pas encore validé
        self.admin.ok("POST", f"projets/{cle}/pipeline/valider", {"modifie": self.projet(cle)["pipeline"]["modifie"]})
        self.admin.ok("POST", ici, {"actif": True})
        self.assertEqual(self.app.auto.surveiller(), 0)  # le commit déjà là ne lance rien
        self.git(d, "commit", "-q", "--allow-empty", "-m", "un")
        self.git(d, "commit", "-q", "--allow-empty", "-m", "deux")
        self.assertEqual(self.app.auto.surveiller(), 1)  # deux commits, un lancement
        x = self.attendre(cle)
        self.assertEqual((x["statut"], x["auto"], len(self.projet(cle)["executions"])), ("reussi", 1, 1))
        self.assertEqual(self.app.auto.surveiller(), 0)
        # Agent désactivé : expliqué, puis lancé dès que la cause est réglée
        self.admin.ok("POST", "agents/1", {"actif": False})
        self.git(d, "commit", "-q", "--allow-empty", "-m", "trois")
        self.assertEqual(self.app.auto.surveiller(), 0)
        self.assertIn("désactivé", self.projet(cle)["environnements"][0]["auto_erreur"])
        self.admin.ok("POST", "agents/1", {"actif": True})
        self.assertEqual(self.app.auto.surveiller(), 1)
        self.attendre(cle)
        # Changer la branche ou protéger coupe ce qui avait été accepté
        e = self.projet(cle)["environnements"][0]
        self.admin.ok("POST", f"projets/{cle}/environnements", {**e, "cible": "ailleurs"})
        self.assertEqual(self.projet(cle)["environnements"][0]["auto"], 1)
        self.admin.ok("POST", f"projets/{cle}/environnements", {**e, "protege": True})
        self.assertEqual(self.projet(cle)["environnements"][0]["auto"], 0)
        self.assertEqual(self.admin("POST", ici, {"actif": True})[0], 400)

    def attendre(self, cle):
        for _ in range(200):
            x = self.projet(cle)["executions"][0]
            if x["statut"] not in ("en_attente", "en_cours"):
                return x
            time.sleep(0.05)
        self.fail("exécution trop longue")

    def test_un_membre_n_automatise_pas_la_machine_de_saqrflow(self):
        d = self.depot({"index.html": "x"})
        cle = self.creer(d)["cle"]
        self.admin.ok("POST", f"projets/{cle}/pipeline/valider", {"modifie": self.projet(cle)["pipeline"]["modifie"]})
        marie = self.compte("marie")
        self.assertEqual(marie.ok("GET", "pipelines-a-valider"), [])
        self.admin.ok("POST", f"projets/{cle}/membres", {"identifiant": "marie", "role": "responsable"})
        self.assertEqual(marie("POST", f"projets/{cle}/environnements/development/auto", {"actif": True})[0], 403)

    def test_pistes_d_un_echec(self):
        for journal, titre in (("sh: 1: pnpm: not found", "L'outil « pnpm » est absent de l'agent"), ("bash: ligne 1: pnpm : commande introuvable", "L'outil « pnpm » est absent de l'agent"), ('npm error Missing script: "test"', "Le script « test » n'existe pas dans package.json"),
                               ("Error: listen EADDRINUSE: address already in use :::3000", "Un port est déjà utilisé"), ("ModuleNotFoundError: No module named 'flask'", "Le module « flask » est introuvable"),
                               ("connect ECONNREFUSED 127.0.0.1:5432", "Un service attendu ne répond pas")):
            self.assertEqual([x["titre"] for x in diagnostic.pistes("début\n" + journal + "\nfin")], [titre], journal)
        self.assertEqual(diagnostic.pistes("$ grep 'Permission denied' f\ntout va bien"), [])


class Migrations(unittest.TestCase):
    def test_base_neuve_puis_reouverture(self):
        with tempfile.TemporaryDirectory() as t:
            b = base.Base(os.path.join(t, "s.db"))
            self.assertEqual(b.version(), len(base.MIGRATIONS))
            b.fermer()
            b2 = base.Base(os.path.join(t, "s.db"))
            self.assertEqual(b2.version(), len(base.MIGRATIONS))
            b2.fermer()

    def test_montee_de_version_garde_les_donnees_et_sauvegarde(self):
        with tempfile.TemporaryDirectory() as t:
            chemin = os.path.join(t, "s.db")
            c = sqlite3.connect(chemin)
            c.executescript(base.MIGRATIONS[0] + "; PRAGMA user_version = 1;")
            c.execute("INSERT INTO utilisateurs (identifiant, nom, mot_de_passe, role, cree) VALUES ('ancien','Ancien','x','admin',1)")
            c.commit()
            c.close()
            b = base.Base(chemin)
            self.assertEqual(b.version(), len(base.MIGRATIONS))
            self.assertEqual(b.un("SELECT nom FROM utilisateurs")["nom"], "Ancien")
            b.fermer()
            sauvegarde = next(f for f in os.listdir(t) if f.startswith("s.db.avant-v2-"))
            with closing(sqlite3.connect(os.path.join(t, sauvegarde))) as c:
                self.assertEqual(c.execute("SELECT nom FROM utilisateurs").fetchone()[0], "Ancien", "la sauvegarde contient les données d'avant")

    def test_base_trop_recente_refusee(self):
        with tempfile.TemporaryDirectory() as t:
            chemin = os.path.join(t, "s.db")
            with closing(sqlite3.connect(chemin)) as c:
                c.execute(f"PRAGMA user_version = {len(base.MIGRATIONS) + 1}")
            with self.assertRaises(RuntimeError):
                base.Base(chemin)


class Comptes(Base):
    def test_connexion_et_refus(self):
        anonyme = Client(self.app)
        self.assertEqual(anonyme("GET", "projets")[0], 401)
        self.assertEqual(anonyme("POST", "connexion", {"identifiant": "admin", "mot": "faux-mot-de-passe"})[0], 401)
        self.assertEqual(anonyme("POST", "premier-compte", {"identifiant": "x", "mot": MOT})[0], 403)
        anonyme.ok("POST", "connexion", {"identifiant": "ADMIN", "mot": MOT})  # identifiant sans casse
        self.assertEqual(anonyme.ok("GET", "session")["utilisateur"]["role"], "admin")
        anonyme.ok("POST", "deconnexion", {})
        self.assertEqual(anonyme("GET", "projets")[0], 401)

    def test_premier_compte_depuis_la_machine_seulement(self):
        with tempfile.TemporaryDirectory() as t:
            app = appli(t)
            try:
                distant = Client(app, local=False)
                self.assertEqual(distant("POST", "premier-compte", {"identifiant": "a", "mot": MOT})[0], 403)
            finally:
                app.base.fermer()

    def test_administration_reservee(self):
        membre = self.compte("marie")
        lecteur = self.compte("leo", "lecteur")
        for c in (membre, lecteur):
            self.assertEqual(c("GET", "comptes")[0], 403)
            self.assertEqual(c("GET", "journal")[0], 403)
            self.assertEqual(c("POST", "comptes", {"identifiant": "pirate", "mot": MOT, "role": "admin"})[0], 403)
            self.assertEqual(c("POST", "agents", {"nom": "x", "type": "ssh", "adresse": "h"})[0], 403)
        self.assertEqual(lecteur("POST", "projets", {"nom": "Interdit"})[0], 403)

    def test_suspension_coupe_la_session(self):
        marie = self.compte("marie")
        i = next(x["id"] for x in self.admin.ok("GET", "comptes") if x["identifiant"] == "marie")
        self.admin.ok("POST", f"comptes/{i}", {"statut": "suspendu"})
        self.assertEqual(marie("GET", "projets")[0], 401)
        code, c = Client(self.app)("POST", "connexion", {"identifiant": "marie", "mot": MOT})
        self.assertEqual(code, 403)
        self.assertIn("suspendu", c["erreur"])
        journal = [x["action"] for x in self.admin.ok("GET", "journal")]
        self.assertIn("compte suspendu", journal)
        self.assertIn("compte créé", journal)

    def test_dernier_administrateur_protege(self):
        i = self.admin.ok("GET", "session")["utilisateur"]["id"]
        code, c = self.admin("POST", f"comptes/{i}", {"role": "membre"})
        self.assertEqual(code, 400)

    def test_mot_de_passe_trop_court_et_essais_limites(self):
        self.assertEqual(self.admin("POST", "comptes", {"identifiant": "z", "mot": "court"})[0], 400)
        c = Client(self.app)
        for _ in range(10):
            c("POST", "connexion", {"identifiant": "admin", "mot": "mauvais-mot-de-passe"})
        self.assertEqual(c("POST", "connexion", {"identifiant": "admin", "mot": MOT})[0], 403)

    def test_profil(self):
        marie = self.compte("marie")
        autre = Client(self.app)
        autre.ok("POST", "connexion", {"identifiant": "marie", "mot": MOT})
        p = marie.ok("GET", "profil")
        self.assertEqual((p["identifiant"], p["sessions"]), ("marie", 2))
        self.assertNotIn("mot_de_passe", p)
        # Le rôle et le statut ne se changent pas depuis son propre profil
        marie.ok("POST", "profil", {"nom": " Marie D. ", "role": "admin", "statut": "suspendu"})
        p = marie.ok("GET", "profil")
        self.assertEqual((p["nom"], p["role"]), ("Marie D.", "membre"))
        self.assertEqual(marie("POST", "profil", {"nom": "  "})[0], 400)
        marie.ok("POST", "profil/autres-sessions", {})
        self.assertEqual(autre("GET", "profil")[0], 401)
        self.assertEqual(marie.ok("GET", "profil")["sessions"], 1)
        self.admin.ok("GET", "profil")  # les sessions des autres comptes restent ouvertes
        self.assertEqual(Client(self.app)("GET", "profil")[0], 401)

    def test_mot_stocke_hache(self):
        h = self.app.base.un("SELECT mot_de_passe FROM utilisateurs WHERE identifiant = 'admin'")["mot_de_passe"]
        self.assertTrue(h.startswith("scrypt$"))
        self.assertNotIn(MOT, h)


class Projets(Base):
    def test_parcours_projet_tache_alertes(self):
        marie, paul, leo = self.compte("marie"), self.compte("paul"), self.compte("leo")
        p = marie.ok("POST", "projets", {"nom": "Boutique en ligne", "description": "Site et API"})
        self.assertEqual(p["cle"], "boutique-en-ligne")
        cle = p["cle"]
        self.assertEqual(paul("GET", f"projets/{cle}")[0], 403)  # pas membre
        marie.ok("POST", f"projets/{cle}/membres", {"identifiant": "paul", "role": "contributeur"})
        marie.ok("POST", f"projets/{cle}/membres", {"identifiant": "leo", "role": "observateur"})
        uid_paul = next(m["id"] for m in marie.ok("GET", f"projets/{cle}")["membres"] if m["identifiant"] == "paul")
        hier = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        demain = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
        t1 = paul.ok("POST", f"projets/{cle}/taches", {"titre": "Paiement", "assignee": uid_paul, "echeance": hier, "priorite": "haute"})
        t2 = paul.ok("POST", f"projets/{cle}/taches", {"titre": "Catalogue", "echeance": demain})
        self.assertEqual(leo("POST", f"projets/{cle}/taches", {"titre": "Interdit"})[0], 403)
        self.assertEqual(paul("POST", f"projets/{cle}/taches/{t2['id']}", {"statut": "bloquee"})[0], 400)  # sans raison
        paul.ok("POST", f"projets/{cle}/taches/{t2['id']}", {"statut": "bloquee", "depend_de": t1["id"]})
        self.assertEqual(paul("POST", f"projets/{cle}/taches/{t2['id']}", {"assignee": 99999})[0], 400)
        a = {x["titre"]: x for x in marie.ok("GET", "alertes")}
        self.assertEqual(a["« Paiement » est en retard"]["niveau"], "grave")
        self.assertIn("dépassée de 1 jour", a["« Paiement » est en retard"]["pourquoi"])
        self.assertEqual(a["« Paiement » est en retard"]["lien"], f"#projet/{cle}/taches/{t1['id']}")
        self.assertIn("Attend la tâche « Paiement »", a["« Catalogue » est bloquée"]["pourquoi"])
        self.assertIn("« Catalogue » arrive à échéance", a)
        paul.ok("POST", f"projets/{cle}/taches/{t1['id']}", {"statut": "terminee"})
        av = marie.ok("GET", f"projets/{cle}")["avancement"]
        self.assertEqual((av["terminee"], av["total"], av["pourcent"]), (1, 2, 50))
        self.assertNotIn("« Paiement » est en retard", {x["titre"] for x in marie.ok("GET", "alertes")})
        self.assertEqual(paul("POST", f"projets/{cle}/membres", {"identifiant": "leo", "role": "responsable"})[0], 403)
        self.assertEqual(marie("POST", f"projets/{cle}/membres/{marie.ok('GET', 'session')['utilisateur']['id']}/retirer", {})[0], 400)

    def test_tableau_personnel(self):
        marie, paul = self.compte("marie"), self.compte("paul")
        a = marie.ok("POST", "projets", {"nom": "A"})["cle"]
        b = paul.ok("POST", "projets", {"nom": "B"})["cle"]
        uid = marie.ok("GET", "session")["utilisateur"]["id"]
        marie.ok("POST", f"projets/{a}/taches", {"titre": "À moi", "assignee": uid})
        marie.ok("POST", f"projets/{a}/taches", {"titre": "Personne"})
        marie.ok("POST", f"projets/{a}/taches", {"titre": "Finie", "assignee": uid, "statut": "terminee"})
        paul.ok("POST", f"projets/{b}/taches", {"titre": "Chez Paul"})
        self.assertEqual([t["titre"] for t in marie.ok("GET", "mes-taches")], ["À moi"])
        self.assertEqual(marie.ok("GET", "mes-taches")[0]["cle"], a)
        self.assertEqual(marie.ok("GET", "executions-recentes"), [])
        self.assertEqual({p["cle"] for p in marie.ok("GET", "projets")}, {a})

    def test_branche_prise_dans_le_dossier(self):
        src = os.path.join(self.t, "ancien")
        depot_git(src, {"README.md": "x"})
        subprocess.run(["git", "-C", src, "branch", "-m", "master"], check=True)
        self.assertEqual(self.admin.ok("POST", "projets", {"nom": "Ancien", "dossier": src})["branche"], "master")
        self.assertEqual(self.admin.ok("POST", "projets", {"nom": "Ancien 2", "dossier": src, "branche": "dev"})["branche"], "dev")
        self.assertEqual(self.admin.ok("POST", "projets", {"nom": "Distant", "depot": "https://exemple.org/x.git"})["branche"], "main")

    def test_refus_explique_en_clair(self):
        lecteur = self.compte("leo", "lecteur")
        self.assertEqual(lecteur("GET", "comptes")[1]["erreur"], "Action réservée aux administrateurs.")

    def test_import_de_tous_les_projets(self):
        espace = os.path.join(self.t, "espace")
        depot_git(os.path.join(espace, "api"), {"requirements.txt": "", "README.md": "# API\n\n![logo](x.png)\n\nGère les **commandes**<sup>1</sup> du [site](https://exemple.org).\n"})
        depot_git(os.path.join(espace, "notes"), {"a.txt": "x"})
        depot_git(os.path.join(espace, "ancien"), {"a.txt": "x"})
        os.makedirs(os.path.join(espace, "vrac"))
        archive = self.admin.ok("POST", "projets", {"nom": "Ancien", "dossier": os.path.join(espace, "ancien")})["cle"]
        self.admin.ok("POST", f"projets/{archive}/archiver")
        pid = self.app.base.un("SELECT id FROM projets")["id"]
        x = self.app.base.ecrire("INSERT INTO executions (projet, statut, etapes, cree) VALUES (?, 'en_cours', '[]', 1)", pid)
        commande = [sys.executable, "-m", "saqrflow", "importer", espace]
        lance = lambda *a: subprocess.run([*commande, *a], cwd=os.path.join(os.path.dirname(__file__), ".."), capture_output=True, text=True, check=True).stdout  # noqa: E731
        self.assertIn("serait importé", lance("--simulation"))
        self.assertEqual(len(self.admin.ok("GET", "projets")), 0)
        sortie = lance()
        self.assertRegex(sortie, r"api +importé, pipeline à valider : python-pip")
        self.assertRegex(sortie, r"notes +importé, aucune technologie")
        self.assertRegex(sortie, r"ancien +déjà présent")
        self.assertNotIn("vrac", sortie)
        p = self.admin.ok("GET", "projets/api")
        self.assertEqual(p["projet"]["description"], "Gère les commandes1 du site.")
        self.assertTrue(p["pipeline"]["etapes"])
        self.assertFalse(p["pipeline"]["valide"])
        self.assertEqual(p["executions"], [])
        self.assertEqual(self.app.base.un("SELECT statut FROM executions WHERE id = ?", x)["statut"], "en_cours")  # le serveur n'est pas perturbé
        self.assertNotIn("importé,", lance())
        self.assertEqual(len(self.admin.ok("GET", "projets")), 2)

    def test_lancement_local(self):
        src = os.path.join(self.t, "site")
        code = ("import http.server, os, subprocess, sys\n"
                "enfant = subprocess.Popen(['sleep', '300'])\n"
                "s = http.server.HTTPServer(('127.0.0.1', 0), http.server.SimpleHTTPRequestHandler)\n"
                "print('enfant', enfant.pid, 'cle', os.environ['CLE'], 'mode', os.environ['MODE'], 'donnees', os.environ.get('SAQRFLOW_DONNEES'))\n"
                "print(f'\\x1b[32mServing on http://0.0.0.0:{s.server_port}/\\x1b[0m', flush=True)\n"
                "s.serve_forever()\n")
        depot_git(src, {"app.py": code, "requirements.txt": ""})
        cle = self.admin.ok("POST", "projets", {"nom": "Site", "dossier": src})["cle"]
        self.admin.ok("POST", f"projets/{cle}/environnements", {"nom": "development", "variables": {"MODE": "dev"}})
        self.admin.ok("POST", f"projets/{cle}/environnements/development/secrets", {"nom": "CLE", "valeur": "tres-secret"})
        base = f"projets/{cle}/local"
        lu = self.admin.ok("GET", base)
        self.assertEqual((lu["propositions"][0]["commande"], lu["etat"]["statut"], lu["branche"]), ("python3 app.py", "arrete", "main"))
        # Membre, même responsable du projet : la machine de SaqrFlow reste réservée aux administrateurs
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{cle}/membres", {"identifiant": "marie", "role": "responsable"})
        self.assertEqual(marie("POST", base + "/demarrer", {"commande": "id"})[0], 403)
        self.assertFalse(marie.ok("GET", base)["permis"])
        self.assertEqual(self.admin("POST", base + "/demarrer", {"commande": " "})[0], 400)
        self.assertEqual(self.admin("POST", base + "/demarrer", {"commande": "id", "dossier": "../.."})[0], 400)
        self.admin.ok("POST", base + "/demarrer", lu["propositions"][0])
        fin = time.time() + 20
        while not (e := self.admin.ok("GET", base)["etat"])["adresse"] and time.time() < fin:
            time.sleep(0.05)
        self.assertRegex(e["adresse"], r"^http://localhost:\d+/$")
        with urllib.request.urlopen(e["adresse"], timeout=5) as rep:
            self.assertEqual(rep.status, 200)
        self.assertEqual(self.admin.ok("GET", "en-marche"), {cle: e["adresse"]})
        self.assertEqual(self.admin("POST", base + "/demarrer", {"commande": "id"})[0], 400)  # déjà en marche
        self.assertEqual(self.admin("POST", f"projets/{cle}/archiver")[0], 400)
        j = self.admin.ok("GET", base + "/journal")
        self.assertIn("mode dev donnees None", j)
        self.assertNotIn("tres-secret", j)
        self.assertNotIn("\x1b", j)
        enfant = int(re.search(r"enfant (\d+)", j).group(1))
        self.assertEqual(self.admin.ok("POST", base + "/arreter")["statut"], "arrete")
        fin = time.time() + 10
        while self.vivant(enfant) and time.time() < fin:
            time.sleep(0.05)
        self.assertFalse(self.vivant(enfant), "processus enfant resté en marche")
        self.assertEqual(self.admin("POST", base + "/arreter")[0], 400)
        # Commande en erreur : code gardé, commande proposée la fois suivante, tout s'arrête avec SaqrFlow
        self.admin.ok("POST", base + "/demarrer", {"commande": "exit 3"})
        fin = time.time() + 10
        while (e := self.admin.ok("GET", base)["etat"])["statut"] == "marche" and time.time() < fin:
            time.sleep(0.05)
        self.assertEqual((e["statut"], e["code"]), ("termine", 3))
        self.assertEqual(self.admin.ok("GET", base)["commande"], "exit 3")
        self.admin.ok("POST", base + "/demarrer", {"commande": "sleep 300"})
        self.app.local.tout_arreter()
        self.assertEqual(self.admin.ok("GET", base)["etat"]["statut"], "arrete")
        # Les journaux des lancements précédents restent lisibles, horodatés, même si SaqrFlow redémarre ; les plus vieux partent
        s = self.admin.ok("GET", "journaux")[0]
        self.assertEqual((s["cle"], len(s["lancements"])), (cle, 3))
        self.assertIn("mode dev donnees None", self.admin.ok("GET", f"{base}/journal?lancement={s['lancements'][-1]['id']}"))
        self.assertRegex(j, r"(?m)^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z enfant")
        for _ in range(4):
            self.admin.ok("POST", base + "/demarrer", {"commande": "echo ERROR: raté; echo warning"})
            fin = time.time() + 10
            while not self.admin.ok("GET", base)["etat"]["fin"] and time.time() < fin:
                time.sleep(0.02)
        autre = demarrage.Demarrages(self.app.base, self.app.comptes, self.app.projets, self.app.pipelines, self.app.r)
        fin = time.time() + 10
        while autre.sources(self.app.projets.visibles(self.admin.ok("GET", "session")["utilisateur"]))[0]["lancements"][0]["alertes"] != 1 and time.time() < fin:
            time.sleep(0.02)
        l = self.admin.ok("GET", "journaux")[0]["lancements"]
        self.assertEqual((len(l), l[0]["erreurs"], l[0]["alertes"]), (5, 1, 1))
        self.assertEqual(self.compte("paul").ok("GET", "journaux"), [])  # hors du projet : rien
        self.assertEqual(self.app.projets.par_cle(cle)["nom"], "Site")

    def test_niveaux_des_journaux(self):
        for ligne, n in (("java.lang.IllegalStateException: x", ""), ("Exception in thread main", "ko"), ("ERROR: x", "ko"), ("0 errors, 2 warnings", "att"), ("Tests run: 3, Failures: 0", ""),
                         ('{"level":"info","error":null}', ""), ("ts=1 level=error msg=x", "ko"), ("2026 INFO o.s.Boot : error page registered", ""), ("npm WARN deprecated x", "att"),
                         ("échec du paiement", "ko"), ("tout va bien", ""), ("(node:7) [DEP0060] DeprecationWarning: The `util._extend` API is deprecated.", ""),
                         ("(Use `node --trace-deprecation ...` to show where the warning was created)", ""), ("(node:7) Warning: fuite possible", "att")):
            self.assertEqual(journaux.niveau(ligne), n, ligne)
        self.assertEqual(journaux.compter("2026-01-01T00:00:00.000Z $ echo error\n2026-01-01T00:00:00.1Z error\nRésultat : échec\n"), (1, 0))
        f, c = os.path.join(self.t, "x.log"), journaux.Compteur()
        with open(f, "w") as g:
            g.write("error 1\nerror en cours d'éc")
        self.assertEqual(c.lire(f), {"erreurs": 1, "alertes": 0})
        with open(f, "a") as g:
            g.write("riture\nwarning\n")
        self.assertEqual(c.lire(f), {"erreurs": 2, "alertes": 1})
        self.assertEqual(c.lire(f + ".absent"), {"erreurs": 0, "alertes": 0})

    @staticmethod
    def vivant(pid):
        try:
            with open(f"/proc/{pid}/stat") as f:
                return f.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False

    def test_commandes_de_lancement_proposees(self):
        cas = {
            "node": ({"package.json": '{"scripts": {"start": "x", "dev": "y"}, "dependencies": {"a": "1"}}', "package-lock.json": "{}"}, ["npm ci && npm run dev"]),
            "spring": ({"pom.xml": "<parent>spring-boot-starter-parent</parent>", "mvnw": ""}, ["./mvnw spring-boot:run"]),
            "bibliotheque": ({"pom.xml": "<project/>"}, []),
            "rust": ({"Cargo.toml": '[workspace]\nmembers = ["crates/*"]', "crates/app/Cargo.toml": '[package]\nname = "mon-app"', "crates/app/src/main.rs": "",
                      "crates/lib/Cargo.toml": '[package]\nname = "lib"', "crates/lib/src/lib.rs": ""}, ["cargo run -p mon-app"]),
            "mixte": ({"compose.yaml": "", "api/pom.xml": "spring-boot", "web/package.json": '{"scripts": {"dev": "vite"}}'}, ["docker compose up", "mvn spring-boot:run", "npm run dev"]),
            "casse": ({"package.json": "{", "Cargo.toml": "["}, []),
        }
        for nom, (fichiers, attendu) in cas.items():
            d = os.path.join(self.t, nom)
            depot_git(d, fichiers)
            self.assertEqual([x["commande"] for x in demarrage.propositions(d)], attendu, nom)
        for ligne, attendue in (("  ➜  Local:   http://localhost:5173/", "http://localhost:5173/"), ("Tomcat started on port 8080 (http)", "http://localhost:8080/"),
                                ("voir https://exemple.org", ""), ("http://127.0.0.1:8000.", "http://127.0.0.1:8000")):
            self.assertEqual(demarrage.adresse_dans(ligne), attendue)

    def test_analyse_et_import_d_un_dossier(self):
        espace = os.path.join(self.t, "espace")
        depot_git(os.path.join(espace, "api"), {"pom.xml": "<project/>"})
        depot_git(os.path.join(espace, "client", "mobile"), {"package.json": "{}"})
        os.makedirs(os.path.join(espace, "sans-git"))
        with open(os.path.join(espace, "sans-git", "Cargo.toml"), "w") as f:
            f.write("[package]")
        subprocess.run(["git", "-C", os.path.join(espace, "api"), "worktree", "add", "-q", "-b", "essai", os.path.join(espace, "api-essai")], check=True)
        os.makedirs(os.path.join(espace, "node_modules", "x", ".git"))
        os.symlink(self.t, os.path.join(espace, "boucle"))
        lire = lambda c, d: c("GET", f"dossiers/analyser?chemin={d}")  # noqa: E731
        code, r = lire(self.admin, espace)
        self.assertEqual((code, r["type"], r["copies"], r["complet"]), (200, "lot", 1, True))
        self.assertEqual([(p["relatif"], p["git"], p["modeles"]) for p in r["projets"]], [("api", True, ["maven"]), ("client/mobile", True, ["node"]), ("sans-git", False, ["rust"])])
        self.assertEqual(lire(self.admin, os.path.join(espace, "api"))[1]["type"], "projet")
        vide = os.path.join(self.t, "vide")
        os.makedirs(os.path.join(vide, "photos"))
        self.assertEqual([lire(self.admin, vide)[1][k] for k in ("type", "sous")], ["vide", ["photos"]])
        self.assertEqual(lire(self.admin, "")[0], 400)
        # Import : sans doublon, pipeline à valider
        un = {"dossier": os.path.join(espace, "client", "mobile")}
        subprocess.run(["git", "-C", un["dossier"], "remote", "add", "origin", "https://moi:jeton-secret@exemple.org/moi/mobile.git"], check=True)
        subprocess.run(["git", "-C", un["dossier"], "switch", "-qc", "recette"], check=True)
        g = next(p for p in lire(self.admin, espace)[1]["projets"] if p["nom"] == "mobile")
        self.assertEqual((g["branche"], sorted(g["branches"]), g["depot"]), ("recette", ["main", "recette"], "https://exemple.org/moi/mobile.git"))
        x = self.admin.ok("POST", "dossiers/importer", un)
        self.assertEqual((x["statut"], x["cle"]), ("importe", "mobile"))
        d = self.admin.ok("GET", "projets/mobile")
        self.assertFalse(d["pipeline"]["valide"])
        self.assertEqual((d["projet"]["branche"], d["projet"]["depot"]), ("recette", "https://exemple.org/moi/mobile.git"))
        self.admin.ok("POST", "projets/mobile", {"depot": ""})
        self.assertIn("dépôt Git ajoutée", self.admin.ok("POST", "dossiers/importer", un)["message"])
        self.assertTrue(self.admin.ok("GET", "projets/mobile/detecter")["composants"])  # lu dans le dossier, pas sur le réseau
        self.assertEqual(self.admin.ok("POST", "dossiers/importer", un)["statut"], "present")
        self.assertTrue(next(p for p in lire(self.admin, espace)[1]["projets"] if p["nom"] == "mobile")["importe"])
        self.assertEqual(self.admin("POST", "dossiers/importer", {"dossier": espace})[0], 400)
        self.assertEqual(self.admin("POST", "dossiers/importer", {"dossier": os.path.join(espace, "sans-git")})[0], 400)
        self.assertEqual(sorted(self.admin.ok("GET", "projets/mobile/branches")), ["main", "recette"])
        # Un membre reste dans l'espace configuré, et il n'y en a pas ici
        marie = self.compte("marie")
        self.assertEqual(lire(marie, espace)[0], 403)
        self.app.r["projets"]["espace"] = espace
        self.assertEqual(lire(marie, espace)[0], 200)
        self.assertEqual(lire(marie, self.t)[0], 403)
        self.assertEqual(marie("POST", "dossiers/importer", {"dossier": vide})[0], 403)

    def test_dossier_de_plusieurs_projets_refuse(self):
        espace = os.path.join(self.t, "espace")
        for n in ("boutique", "api"):
            depot_git(os.path.join(espace, n), {"src/README.md": "x"})
        code, c = self.admin("POST", "projets", {"nom": "Tout", "dossier": espace})
        self.assertEqual(code, 400)
        self.assertIn("plusieurs projets", c["erreur"])
        self.assertIn(os.path.join("espace", "api"), c["erreur"])
        self.assertIn("Un dossier de projets", c["erreur"])
        for i, d in enumerate(("api", os.path.join("api", "src"))):
            self.admin.ok("POST", "projets", {"nom": f"Un {i}", "dossier": os.path.join(espace, d)})

    def test_dossier_local_reserve(self):
        marie = self.compte("marie")
        code, c = marie("POST", "projets", {"nom": "X", "dossier": self.t})
        self.assertEqual(code, 403)
        code, c = marie("POST", "projets", {"nom": "X", "depot": "/etc"})
        self.assertEqual(code, 403)
        self.assertEqual(marie("POST", "projets", {"nom": "X", "depot": "https://exemple.org/x.git"})[0], 200)


class Detection(unittest.TestCase):
    def depot(self, fichiers):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for n, t in fichiers.items():
            os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        return d

    def test_stacks(self):
        cas = {
            "maven": {"pom.xml": "<project><properties><java.version>21</java.version></properties></project>", "mvnw": ""},
            "gradle": {"build.gradle.kts": "plugins { java }\njava { toolchain { languageVersion = JavaLanguageVersion.of(17) } }", "gradlew": ""},
            "android": {"app/build.gradle": "plugins { id 'com.android.application' }", "build.gradle": "", "gradlew": ""},
            "node": {"package.json": json.dumps({"scripts": {"build": "vite build", "test": "vitest", "lint": "eslint ."}}), "pnpm-lock.yaml": ""},
            "python-poetry": {"pyproject.toml": "[tool.poetry]\nname='x'\n[tool.poetry.dependencies]\npython='^3.11'\n"},
            "python-pip": {"requirements.txt": "flask\n", "tests/test_a.py": ""},
            "rust": {"Cargo.toml": "[package]\nname='x'\n", "Cargo.lock": ""},
            "statique": {"index.html": "<a href=\"a.html\">a</a>", "a.html": ""},
        }
        for attendu, fichiers in cas.items():
            with self.subTest(attendu):
                c = modeles.detecter(self.depot(fichiers))
                self.assertEqual(c[0]["modele"], attendu)

    def test_projet_mixte_et_versions(self):
        d = self.depot({"backend/pom.xml": "<project><properties><maven.compiler.release>21</maven.compiler.release></properties></project>",
                        "frontend/package.json": json.dumps({"scripts": {"build": "vite build", "test": "vitest"}, "engines": {"node": ">=22"}}),
                        "frontend/package-lock.json": "{}", "docker-compose.yml": ""})
        c = modeles.detecter(d)
        self.assertEqual({(x["dossier"], x["modele"]) for x in c}, {("backend", "maven"), ("frontend", "node")})
        p = modeles.construire(d, c)
        self.assertEqual(p["outils"], {"java": "21", "maven": "", "node": "22"})
        dossiers = {e["dossier"] for e in p["etapes"]}
        self.assertEqual(dossiers, {"backend", "frontend"})
        self.assertEqual([e["type"] for e in p["etapes"]], sorted((e["type"] for e in p["etapes"]), key=list(modeles.TYPES).index))
        self.assertIn("backend/target/*.jar", p["artefacts"])
        self.assertFalse(next(e for e in p["etapes"] if e["type"] == "deployer")["actif"])

    def test_paquet_node_selon_le_package(self):
        def paquet(pkg):
            return next(e for e in modeles.MODELES["node"][2](self.depot({"package.json": json.dumps(pkg)}))["etapes"] if e["type"] == "empaqueter")
        self.assertEqual(paquet({"name": "lib", "version": "1.0.0"})["commande"], "npm pack")
        sans_version = paquet({"name": "site", "scripts": {"build": "vite build"}})
        self.assertEqual((sans_version["commande"], sans_version["actif"]), ("tar -czf site.tar.gz dist", True))
        self.assertEqual(paquet({"name": "app", "version": "1.0.0", "private": True, "scripts": {"build": "x"}})["commande"], "tar -czf site.tar.gz dist")
        self.assertFalse(paquet({"name": "outil"})["actif"], "rien à empaqueter sans construction ni version")

    def test_prerequis(self):
        m = ag.comparer({"java": "21", "node": "22", "android": "", "git": ""}, {"java": "17.0", "node": "24.1", "git": "2.43"})
        self.assertEqual({x["outil"] for x in m}, {"java", "android"})
        self.assertIn("17.0 trouvé, 21 ou plus demandé", next(x for x in m if x["outil"] == "java")["message"])

    def test_sondes_lues(self):
        self.assertEqual(ag.lire_sondes('java\topenjdk version "21.0.2" 2024\nnode\tv22.11.0\nbruit\n'), {"java": "21.0", "node": "22.11"})


class Executions(Base):
    def setUp(self):
        super().setUp()
        self.src = os.path.join(self.t, "projet")
        depot_git(self.src, {"build.sh": "echo construit > sortie.txt\n", "README.md": "x"})
        p = self.admin.ok("POST", "projets", {"nom": "Démo", "dossier": self.src})
        self.cle = p["cle"]
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", {"etapes": [
            {"type": "compiler", "nom": "Construire", "commande": "sh build.sh && mkdir -p dist && cp sortie.txt dist/"},
            {"type": "tester", "nom": "Afficher", "commande": 'echo "env=$SAQRFLOW_ENV mode=$MODE cible=$SAQRFLOW_CIBLE jeton=$JETON"'},
            {"type": "deployer", "nom": "Déployer", "commande": 'echo "déployé vers $SAQRFLOW_CIBLE"', "environnements": ["recette"]}],
            "artefacts": "dist/*", "valide": True})
        local = next(a["id"] for a in self.admin.ok("GET", "agents") if a["type"] == "local")
        self.admin.ok("POST", f"projets/{self.cle}/environnements", {"nom": "development", "agent": local, "variables": {"MODE": "dev"}, "cible": "/srv/dev"})
        self.admin.ok("POST", f"projets/{self.cle}/environnements", {"nom": "recette", "agent": local, "variables": {"MODE": "recette"}, "cible": "/srv/recette", "protege": True})
        self.admin.ok("POST", f"projets/{self.cle}/environnements/recette/secrets", {"nom": "JETON", "valeur": "secret-tres-prive"})

    def test_journal_par_morceaux_sans_couper_un_caractere(self):
        x = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")
        self.attendre(self.admin, self.cle, x["id"])
        chemin = os.path.join(self.app.pipelines.dossier_exec, f"{x['id']}.log")
        with open(chemin, "wb") as f:
            f.write("début é".encode()[:-1])  # le « é » final est coupé en deux
        lu = self.admin.ok("GET", f"projets/{self.cle}/executions/{x['id']}/journal")
        self.assertEqual(lu, "début ")
        with open(chemin, "ab") as f:
            f.write("é".encode()[-1:] + b" fin")
        suite = self.admin.ok("GET", f"projets/{self.cle}/executions/{x['id']}/journal?depuis={len(lu.encode())}")
        self.assertEqual(lu + suite, "début é fin")

    def test_copie_echouee_ne_laisse_rien(self):
        self.admin.ok("POST", f"projets/{self.cle}", {"branche": "inexistante"})
        code, c = self.admin("GET", f"projets/{self.cle}/detecter")
        self.assertEqual(code, 502)
        self.assertIn("fatal:", c["erreur"])
        self.assertEqual(os.listdir(self.app.pipelines.dossier_travail), [])

    def test_meme_pipeline_deux_environnements(self):
        x1 = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")
        x2 = self.admin.ok("POST", f"projets/{self.cle}/lancer/recette")
        r1, r2 = self.attendre(self.admin, self.cle, x1["id"]), self.attendre(self.admin, self.cle, x2["id"])
        self.assertEqual((r1["statut"], r2["statut"]), ("reussi", "reussi"))
        j1 = self.admin.ok("GET", f"projets/{self.cle}/executions/{x1['id']}/journal")
        j2 = self.admin.ok("GET", f"projets/{self.cle}/executions/{x2['id']}/journal")
        self.assertIn("env=development mode=dev cible=/srv/dev jeton=", j1)
        self.assertIn("env=recette mode=recette cible=/srv/recette jeton=••••", j2)
        self.assertNotIn("secret-tres-prive", j2)
        self.assertNotIn("déployé vers", j1)
        self.assertIn("déployé vers /srv/recette", j2)
        self.assertEqual(len(r1["etapes"]), 2)
        self.assertEqual(r2["artefacts"], ["dist/sortie.txt"])
        self.assertTrue(r2["revision"])
        fichier = os.path.join(self.app.r["donnees"], "secrets.json")
        self.assertEqual(oct(os.stat(fichier).st_mode & 0o777), "0o600")
        self.assertNotIn("secret-tres-prive", json.dumps(self.admin.ok("GET", f"projets/{self.cle}")))

    def test_echec_alerte_et_droits(self):
        p = self.admin.ok("GET", f"projets/{self.cle}")["pipeline"]
        p["etapes"][1]["commande"] = "echo avant; exit 3"
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", {**p, "valide": True})
        x = self.attendre(self.admin, self.cle, self.admin.ok("POST", f"projets/{self.cle}/lancer/development")["id"])
        self.assertEqual(x["statut"], "echec")
        self.assertEqual([e["statut"] for e in x["etapes"]], ["reussi", "echec"])
        a = next(a for a in self.admin.ok("GET", "alertes") if a["type"] == "pipeline")
        self.assertIn("étape « Afficher » en échec", a["pourquoi"])
        self.assertEqual(a["lien"], f"#projet/{self.cle}/executions/{x['id']}")
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "contributeur"})
        code, c = marie("POST", f"projets/{self.cle}/lancer/recette")
        self.assertEqual(code, 403)
        self.assertIn("protégé", c["erreur"])
        code, c = marie("POST", f"projets/{self.cle}/lancer/development")
        self.assertEqual(code, 403)
        self.assertIn("agent local", c["erreur"])

    def test_pipeline_propose_a_valider(self):
        q = self.admin.ok("POST", "projets", {"nom": "Auto", "dossier": self.src})
        d = self.admin.ok("GET", f"projets/{q['cle']}/detecter")
        self.assertEqual(d["composants"], [])  # rien de reconnu : modèle personnalisé proposé
        self.admin.ok("POST", f"projets/{q['cle']}/pipeline/proposer", {"composants": [{"modele": "statique"}]})
        code, c = self.admin("POST", f"projets/{q['cle']}/lancer/development")
        self.assertEqual(code, 400)
        self.assertIn("pas encore validé", c["erreur"])
        self.assertIn("Pipeline proposé, à valider", {a["titre"] for a in self.admin.ok("GET", "alertes")})

    def test_arret(self):
        p = self.admin.ok("GET", f"projets/{self.cle}")["pipeline"]
        p["etapes"][0]["commande"] = "sleep 30"
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", {**p, "valide": True})
        x = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")
        time.sleep(1)
        self.admin.ok("POST", f"projets/{self.cle}/executions/{x['id']}/arreter")
        r = self.attendre(self.admin, self.cle, x["id"], 20)
        self.assertEqual(r["statut"], "annule")

    def test_prerequis_agent_local(self):
        r = self.admin.ok("GET", f"projets/{self.cle}/prerequis/development?frais=1")
        self.assertTrue(r["joignable"])
        self.assertIn("git", r["presents"])

    def test_artefact_hors_dossier_refuse(self):
        x = self.attendre(self.admin, self.cle, self.admin.ok("POST", f"projets/{self.cle}/lancer/development")["id"])
        code, _ = self.admin("GET", f"projets/{self.cle}/executions/{x['id']}/artefacts/../../saqrflow.db")
        self.assertEqual(code, 404)

    # --- Revue de la logique -----------------------------------------------------
    def lancer(self, env="development", qui=None):
        return (qui or self.admin).ok("POST", f"projets/{self.cle}/lancer/{env}")

    def pipeline_de(self, *commandes, **plus):
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "autre", "nom": f"E{i}", "commande": c} for i, c in enumerate(commandes, 1)], "valide": True, **plus})

    def journal_de(self, x):
        return self.admin.ok("GET", f"projets/{self.cle}/executions/{x['id']}/journal")

    def test_arret_avant_la_premiere_etape_n_est_pas_une_reussite(self):
        pl, copie = self.app.pipelines, self.app.pipelines._copie

        def copie_puis_arret(*a, **k):
            for e in pl.arrets.values():
                e.set()  # l'arrêt arrive pendant la copie des fichiers
            return copie(*a, **k)
        pl._copie = copie_puis_arret
        r = self.attendre(self.admin, self.cle, self.lancer()["id"])
        self.assertEqual(r["statut"], "annule")
        self.assertEqual({e["statut"] for e in r["etapes"]}, {"ignoree"})
        self.assertEqual(r["artefacts"], [])

    def test_arret_en_attente_d_une_place(self):
        pl = self.app.pipelines
        pl.places = threading.Semaphore(0)
        x = self.lancer()
        self.admin.ok("POST", f"projets/{self.cle}/executions/{x['id']}/arreter")
        r = self.attendre(self.admin, self.cle, x["id"], 20)
        self.assertEqual(r["statut"], "annule")
        self.assertIn("Résultat : annulé", self.journal_de(x))
        self.assertNotIn(x["id"], pl.arrets)
        self.assertEqual({e["statut"] for e in r["etapes"]}, {"ignoree"})

    def test_delai_depasse_est_un_echec_meme_si_la_commande_sort_proprement(self):
        pl, arret, sortie = self.app.pipelines, threading.Event(), []
        session = ag.Session({"type": "local"}, self.src, "t")
        code = pl._etape(session, {"commande": "trap 'exit 0' TERM; while :; do sleep 0.1; done", "dossier": ""}, {}, sortie.append, arret, 1)
        self.assertNotEqual(code, 0)
        self.assertIn("dépassé", "".join(sortie))

    def test_une_execution_a_la_fois_par_environnement(self):
        self.pipeline_de("while [ ! -e \"$FIN\" ]; do sleep 0.1; done")
        fin = os.path.join(self.t, "fin")
        for nom in ("development", "recette"):
            e = next(x for x in self.admin.ok("GET", f"projets/{self.cle}")["environnements"] if x["nom"] == nom)
            self.admin.ok("POST", f"projets/{self.cle}/environnements", {**e, "variables": {"FIN": fin}})
        x = self.lancer()
        code, c = self.admin("POST", f"projets/{self.cle}/lancer/development")
        self.assertEqual(code, 400)
        self.assertIn(f"n°{x['id']}", c["erreur"])
        self.assertEqual(self.admin("POST", f"projets/{self.cle}/archiver", {})[0], 400)
        y = self.lancer("recette")  # un autre environnement n'attend pas
        with open(fin, "w"):
            pass
        for z in (x, y):
            self.assertEqual(self.attendre(self.admin, self.cle, z["id"])["statut"], "reussi")
        self.attendre(self.admin, self.cle, self.lancer()["id"])

    def test_secret_de_plusieurs_lignes_masque(self):
        cle = "-----BEGIN KEY-----\nligne-privee-un\nligne-privee-deux\n-----END KEY-----"
        self.admin.ok("POST", f"projets/{self.cle}/environnements/development/secrets", {"nom": "CLE_PRIVEE", "valeur": cle})
        self.pipeline_de('echo "$CLE_PRIVEE"; echo visible')
        x = self.lancer()
        self.attendre(self.admin, self.cle, x["id"])
        j = self.journal_de(x)
        self.assertNotIn("ligne-privee", j)
        self.assertIn("visible", j)

    def test_variable_de_l_hote_reservee_et_exigee(self):
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "responsable"})
        chemin = f"projets/{self.cle}/environnements/development/secrets"
        self.assertEqual(marie("POST", chemin, {"nom": "X", "valeur": "hote:HOME"})[0], 403)
        marie.ok("POST", chemin, {"nom": "X", "valeur": "normale"})
        self.admin.ok("POST", chemin, {"nom": "X", "valeur": "hote:SAQRFLOW_ESSAI_ABSENTE"})
        code, c = self.admin("POST", f"projets/{self.cle}/lancer/development")
        self.assertEqual(code, 400)
        self.assertIn("SAQRFLOW_ESSAI_ABSENTE", c["erreur"])

    def test_lancement_automatique_coupe_si_un_autre_change_ce_qui_s_execute(self):
        marie = self.compte("marie")  # responsable du projet, mais sans droit sur l'agent local
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "responsable"})
        env = f"projets/{self.cle}/environnements"

        def auto():
            return next(e for e in self.admin.ok("GET", f"projets/{self.cle}")["environnements"] if e["nom"] == "development")
        pipeline = {"etapes": [{"type": "autre", "nom": "Intrus", "commande": "id"}], "valide": True}
        self.admin.ok("POST", f"{env}/development/auto", {"actif": True})
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", pipeline)
        self.assertTrue(auto()["auto"], "un administrateur garde l'activation")
        for chemin, corps in ((f"projets/{self.cle}/pipeline", pipeline), (f"{env}/development/secrets", {"nom": "BASH_ENV", "valeur": "/tmp/x"}),
                              (env, {**auto(), "agent": None, "variables": {"BASH_ENV": "/tmp/x"}}), (f"projets/{self.cle}", {"branche": "autre"})):
            with self.subTest(chemin):
                self.admin.ok("POST", f"projets/{self.cle}", {"branche": "main"})
                self.admin.ok("POST", f"{env}/development/auto", {"actif": True})
                marie.ok("POST", chemin, corps)
                e = auto()
                self.assertFalse(e["auto"])
                self.assertIn("réactive", e["auto_erreur"])

    def test_artefacts_jamais_hors_du_dossier(self):
        with open(os.path.join(self.t, "dehors.txt"), "w") as f:
            f.write("x")
        for motif in ("../*", "/etc/hostname", "dist/../../x"):
            self.assertEqual(self.admin("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "autre", "nom": "A", "commande": "true"}], "artefacts": motif})[0], 400, motif)
        dest = os.path.join(self.t, "dest", "art")
        self.assertEqual(ag.Session({"type": "local"}, self.src, "t").recuperer("../*.txt", dest, print), [])
        self.assertFalse(os.path.exists(os.path.join(self.t, "dest", "dehors.txt")))
        # Un conteneur choisit les noms qu'il annonce : ceux qui sortiraient du dossier sont ignorés.
        self.assertEqual(ag.chemins_surs(["dist/a", "../b", "/c", "d/../../e", "", "f\\..\\..\\g", "./h"]), ["dist/a", "./h"])

    def test_agent_utilise_ne_se_supprime_pas(self):
        a = self.admin.ok("POST", "agents", {"nom": "distant", "type": "ssh", "adresse": "moi@machine"})
        self.admin.ok("POST", f"projets/{self.cle}/environnements", {"nom": "production", "agent": a["id"]})
        code, c = self.admin("POST", f"agents/{a['id']}/supprimer", {})
        self.assertEqual(code, 400)
        self.assertIn("Démo (production)", c["erreur"])
        self.admin.ok("POST", f"projets/{self.cle}/environnements/production/supprimer", {})
        self.admin.ok("POST", f"agents/{a['id']}/supprimer", {})
        b = self.admin.ok("POST", "agents", {"nom": "autre", "type": "ssh", "adresse": "moi@machine"})
        self.assertEqual(self.admin("POST", f"agents/{b['id']}", {"nom": "local"})[0], 400)
        local = next(x["id"] for x in self.admin.ok("GET", "agents") if x["type"] == "local")
        self.assertEqual(self.admin("POST", f"agents/{local}", {"type": "ssh", "adresse": "ailleurs"})[0], 400)

    def test_obstacle_annonce_avant_de_lancer(self):
        def obstacles(qui):
            return {e["nom"]: e["obstacle"] for e in qui.ok("GET", f"projets/{self.cle}")["environnements"]}
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "contributeur"})
        self.assertEqual(obstacles(self.admin), {"development": "", "recette": ""})
        self.assertIn("agent local", obstacles(marie)["development"])
        self.assertIn("protégé", obstacles(marie)["recette"])
        local = next(x["id"] for x in self.admin.ok("GET", "agents") if x["type"] == "local")
        self.admin.ok("POST", f"agents/{local}", {"actif": False})
        self.assertIn("désactivé", obstacles(self.admin)["development"])

    def test_archiver_puis_restaurer(self):
        self.admin.ok("POST", f"projets/{self.cle}/environnements/development/auto", {"actif": True})
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{self.cle}/archiver", {})
        self.assertEqual([p["cle"] for p in self.admin.ok("GET", "projets-archives")], [self.cle])
        self.assertEqual(marie.ok("GET", "projets-archives"), [])
        self.assertEqual(marie("POST", f"projets-archives/{self.cle}/restaurer", {})[0], 403)
        self.admin.ok("POST", f"projets-archives/{self.cle}/restaurer", {})
        p = self.admin.ok("GET", f"projets/{self.cle}")
        self.assertTrue(p["pipeline"]["valide"])
        self.assertFalse(any(e["auto"] for e in p["environnements"]), "rien ne repart tout seul après une restauration")

    def test_sous_dossier_et_copie_de_travail_suivent_git(self):
        """Seuls les fichiers suivis de la bonne branche partent dans le pipeline, jamais un .env ignoré."""
        depot = os.path.join(self.t, "mono")
        depot_git(depot, {"api/a.txt": "api", ".gitignore": ".env\n"})
        copie = os.path.join(self.t, "copie")
        subprocess.run(["git", "-C", depot, "worktree", "add", "-q", "-b", "autre", copie], check=True)
        for d in (os.path.join(depot, "api"), copie):
            with open(os.path.join(d, ".env"), "w") as f:
                f.write("MOT=prive")
        for nom, d, branche in (("Sous", os.path.join(depot, "api"), "main"), ("Copie", copie, "autre")):
            self.cle = self.admin.ok("POST", "projets", {"nom": nom, "dossier": d, "branche": branche})["cle"]
            self.pipeline_de("ls -A > liste.txt", artefacts="liste.txt")
            r = self.attendre(self.admin, self.cle, self.lancer()["id"])
            self.assertEqual((r["statut"], len(r["revision"])), ("reussi", 40), r["erreur"])
            with open(os.path.join(self.app.pipelines.dossier_art, str(r["id"]), "liste.txt")) as f:
                noms = f.read().split()
            self.assertNotIn(".env", noms)
            self.assertIn("a.txt" if nom == "Sous" else "api", noms)

    def test_resultats_des_tests(self):
        rapport = '<testsuites><testsuite><testcase classname="a.B" name="ok" time="0.5"/><testcase name="ignore"><skipped/></testcase>' \
                  '<testcase classname="a.B" name="rate" time="1"><failure message="attendu 1 jeton secret-dev-1"/></testcase></testsuite></testsuites>'
        depot_git(os.path.join(self.t, "avec"), {"target/surefire-reports/TEST-vieux.xml": rapport, "r.txt": rapport})
        self.cle = self.admin.ok("POST", "projets", {"nom": "Avec", "dossier": os.path.join(self.t, "avec")})["cle"]
        self.admin.ok("POST", f"projets/{self.cle}/environnements/development/secrets", {"nom": "S", "valeur": "secret-dev-1"})
        self.pipeline_de("true")
        self.assertIsNone(self.attendre(self.admin, self.cle, self.lancer()["id"])["tests"], "un rapport du dépôt n'est pas un résultat")
        self.pipeline_de("mkdir -p x/test-results && cp r.txt x/test-results/r.xml; exit 1")
        r = self.attendre(self.admin, self.cle, self.lancer()["id"])
        self.assertEqual(r["statut"], "echec")
        self.assertEqual({k: r["tests"][k] for k in ("total", "reussis", "echecs", "ignores", "duree")}, {"total": 3, "reussis": 1, "echecs": 1, "ignores": 1, "duree": 1.5})
        self.assertEqual(r["tests"]["liste"], [{"nom": "a.B › rate", "message": "attendu 1 jeton ••••"}])
        self.pipeline_de("mkdir -p x/test-results && cp r.txt x/test-results/r.xml")  # la commande cache l'échec
        self.attendre(self.admin, self.cle, self.lancer()["id"])
        p = next(p for p in self.admin.ok("GET", "projets") if p["cle"] == self.cle)
        self.assertEqual(p["sante"]["niveau"], "att")
        self.assertEqual([x["statut"] for x in p["suite"]], ["reussi", "echec", "reussi"])

    def test_rapports_hostiles_ignores(self):
        bombe = b'<!DOCTYPE x [<!ENTITY a "aaaa">]><testsuite><testcase name="&a;"/></testsuite>'
        self.assertIsNone(resultats.lire([bombe, b"<pas ferme", b"", b"<autre/>"]))
        self.assertEqual(list(resultats.archive(b"pas une archive")), [])

    def test_archive_de_rapports_d_un_agent_distant(self):
        """La commande envoyée aux agents ssh et docker, jouée ici par sh."""
        d, marque = os.path.join(self.t, "distant"), os.path.join(self.t, "marque")
        for n in ("a/test-results/neuf.xml", "node_modules/test-results/non.xml", "pom.xml", "a/test-results/avec espace.xml"):
            os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
            with open(os.path.join(d, n), "w") as f:
                f.write('<testsuite><testcase name="t"/></testsuite>')
        with open(marque, "w"):
            pass
        os.utime(marque, (1, 1))
        vieux = os.path.join(d, "a", "test-results", "vieux.xml")
        with open(vieux, "w") as f:
            f.write('<testsuite><testcase name="v"/></testsuite>')
        os.utime(vieux, (0, 0))
        r = subprocess.run(["sh", "-c", resultats.commande_archive(marque)], cwd=d, capture_output=True, check=True)
        self.assertEqual(resultats.lire(x[1] for x in resultats.archive(r.stdout))["total"], 2)

    def test_lancement_planifie(self):
        env, lundi = f"projets/{self.cle}/environnements", datetime.datetime(2026, 12, 14, 2, 30)
        t = int(lundi.timestamp())
        self.assertEqual(automatique.echeance("1 02:30", t - 60), 0)
        self.assertEqual(automatique.echeance("1 02:30", t + 60), t)
        self.assertEqual(automatique.echeance("234567 02:30", t + 60), 0)
        self.assertEqual(self.admin("POST", f"{env}/development/planif", {"planif": "8 25:00"})[0], 400)
        self.assertEqual(self.admin("POST", f"{env}/recette/planif", {"planif": "1 02:30"})[0], 400, "environnement protégé")

        def regler(vu):
            self.admin.ok("POST", f"{env}/development/planif", {"planif": "1 02:30"})
            self.app.base.ecrire("UPDATE environnements SET planif_vu = ? WHERE nom = 'development'", vu)

        def lu():
            return next(e for e in self.admin.ok("GET", f"projets/{self.cle}")["environnements"] if e["nom"] == "development")
        regler(t - 90)
        self.app.auto.horaires(t + 60)
        self.app.auto.horaires(t + 90)  # une seule fois
        x = self.admin.ok("GET", f"projets/{self.cle}/executions")
        self.assertEqual([y["auto"] for y in x], [2])
        self.attendre(self.admin, self.cle, x[0]["id"])
        regler(t - 90)
        self.app.auto.horaires(t + 7200)
        self.assertIn("manqué", lu()["planif_erreur"])
        self.assertEqual(len(self.admin.ok("GET", f"projets/{self.cle}/executions")), 1)
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "responsable"})
        marie.ok("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "autre", "nom": "I", "commande": "id"}], "valide": True})
        self.assertEqual(lu()["planif"], "", "coupé si quelqu'un sans droit de lancement change le pipeline")

    def test_duree_prevue(self):
        self.attendre(self.admin, self.cle, self.lancer()["id"])
        self.app.base.ecrire("UPDATE executions SET fin = debut + 40")
        self.pipeline_de("sleep 20")
        x = self.lancer()
        self.assertEqual(self.admin.ok("GET", f"projets/{self.cle}/executions/{x['id']}")["prevu"]["total"], 40)
        self.admin.ok("POST", f"projets/{self.cle}/executions/{x['id']}/arreter")
        self.attendre(self.admin, self.cle, x["id"])

    def etapes(self, *l, **plus):
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "autre", "dossier": "", **e} for e in l], "valide": True, **plus})

    def jouer(self, env="development", **options):
        x = self.admin.ok("POST", f"projets/{self.cle}/lancer/{env}", options)
        return self.attendre(self.admin, self.cle, x["id"])

    def journal(self, x):
        return self.admin.ok("GET", f"projets/{self.cle}/executions/{x['id']}/journal")

    def attendre_accord(self, i):
        for _ in range(100):
            if self.admin.ok("GET", f"projets/{self.cle}/executions/{i}")["a_approuver"]:
                return
            time.sleep(0.1)
        raise AssertionError("aucun accord demandé")

    def test_etapes_simultanees_et_journaux_separes(self):
        # Chacune attend le signal de l'autre : jouées l'une après l'autre, elles échoueraient.
        attend = "touch {0}; for n in $(seq 80); do [ -f {1} ] && break; sleep .05; done; [ -f {1} ] && echo {0}-1 && sleep .1 && echo {0}-2 $JETON"
        self.etapes({"nom": "A", "commande": attend.format("a", "b")}, {"nom": "B", "commande": attend.format("b", "a"), "parallele": True}, {"nom": "Fin", "commande": "echo fin"})
        x = self.jouer("recette")
        self.assertEqual([e["statut"] for e in x["etapes"]], ["reussi"] * 3)
        j = self.journal(x)
        reperes = [j.index(t) for t in ("▶ A", "a-1", "a-2 ••••", "◀ A", "▶ B", "b-1", "b-2 ••••", "◀ B", "▶ Fin")]
        self.assertEqual(reperes, sorted(reperes))
        self.assertNotIn("secret-tres-prive", j)

    def test_tampon_sans_secret_sur_le_disque(self):
        lu = []
        s = moteur.Sorties(2, lu.append, self.t, lambda t: t.replace("prive", "••••"))
        s.ecrire(1, "un mot prive\n")
        s.tampons[1].seek(0)
        self.assertEqual(s.tampons[1].read(), "un mot ••••\n")
        s.ecrire(0, "d'abord\n")
        s.finir(0)
        s.finir(1)
        s.fermer()
        self.assertEqual("".join(lu), "d'abord\nun mot ••••\n")

    def test_etape_retiree_ne_change_pas_les_vagues(self):
        # B se joue avec A ; A n'existe qu'en recette. En développement, B ne doit pas rejoindre « Avant ».
        self.etapes({"nom": "Avant", "commande": "sleep .4; touch pret"}, {"nom": "A", "commande": "true", "environnements": ["recette"]}, {"nom": "B", "commande": "test -f pret", "parallele": True})
        self.assertEqual(self.jouer()["statut"], "reussi")

    def test_echec_dans_une_vague(self):
        self.etapes({"nom": "A", "commande": "exit 4"}, {"nom": "B", "commande": "sleep .3; echo b-fini", "parallele": True}, {"nom": "C", "commande": "true"}, {"nom": "Ranger", "commande": "echo range", "toujours": True})
        x = self.jouer()
        self.assertEqual((x["statut"], x["erreur"]), ("echec", "Étape « A » : code 4"))
        self.assertEqual([e["statut"] for e in x["etapes"]], ["echec", "reussi", "ignoree", "reussi"])
        self.assertIn("range", self.journal(x))

    def test_etape_facultative(self):
        self.etapes({"nom": "Style", "commande": "exit 2", "facultative": True}, {"nom": "Suite", "commande": "true"})
        x = self.jouer()
        self.assertEqual((x["statut"], [e["statut"] for e in x["etapes"]], x["etapes"][0]["toleree"]), ("reussi", ["echec", "reussi"], True))
        self.assertFalse([a for a in self.admin.ok("GET", "alertes") if a["niveau"] == "grave"])

    def test_nouvel_essai(self):
        with mock.patch.object(moteur, "PAUSE_ESSAI", 0):
            self.etapes({"nom": "Capricieuse", "commande": "[ -f deja ] || { touch deja; exit 1; }", "essais": 3})
            x = self.jouer()
            self.assertEqual((x["statut"], x["etapes"][0]["essai"]), ("reussi", 2))
            self.etapes({"nom": "Cassée", "commande": "echo tentative; exit 1", "essais": 2})
            x = self.jouer()
            self.assertEqual((x["statut"], self.journal(x).count("\ntentative")), ("echec", 2))

    def test_delai_propre_a_une_etape(self):
        self.etapes({"nom": "Longue", "commande": "sleep 30", "delai_min": 1})
        with mock.patch.object(self.app.pipelines, "_etape", return_value=0) as e:
            self.jouer()
        self.assertEqual(e.call_args.args[-1], 60)

    def test_options_contradictoires_refusees(self):
        for premiere, seconde, dit in (({"parallele": True}, {}, "pas de précédente"), ({}, {"parallele": True, "approbation": True}, "propre accord"),
                                       ({"toujours": True, "approbation": True}, {}, "même après un échec"), ({"essais": 9}, {}, "entre 1 et 5"), ({"delai_min": "x"}, {}, "entre 1 et 1440")):
            code, c = self.admin("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "autre", "nom": "A", "commande": "true", **premiere}, {"type": "autre", "nom": "B", "commande": "true", **seconde}]})
            self.assertEqual(code, 400)
            self.assertIn(dit, c["erreur"])

    def test_accord_avant_de_deployer(self):
        self.etapes({"nom": "Construire", "commande": "true"}, {"nom": "Déployer", "commande": "echo livre", "approbation": True})
        marie = self.compte("marie")
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "marie", "role": "contributeur"})
        i = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")["id"]
        self.attendre_accord(i)
        self.assertEqual([a["titre"] for a in self.admin.ok("GET", "alertes") if a["type"] == "accord"], ["« Déployer » attend un accord"])
        self.assertNotIn("livre\n◀", self.journal({"id": i}))
        self.assertEqual(marie("POST", f"projets/{self.cle}/executions/{i}/accord", {"accord": True})[0], 403)
        self.assertEqual(self.admin("POST", f"projets/{self.cle}/executions/{i}/accord", {"accord": "non"})[0], 400)
        # La place est libre pendant l'attente : deux autres exécutions passent alors qu'il n'y a que deux places.
        self.assertTrue(self.app.pipelines.places.acquire(timeout=1) and self.app.pipelines.places.acquire(timeout=1))
        self.app.pipelines.places.release(2)
        self.admin.ok("POST", f"projets/{self.cle}/executions/{i}/accord", {"accord": True})
        x = self.attendre(self.admin, self.cle, i)
        self.assertEqual((x["statut"], x["etapes"][1]["accord"]), ("reussi", "Admin"))
        self.assertEqual(self.admin("POST", f"projets/{self.cle}/executions/{i}/accord", {"accord": True})[0], 400)
        self.assertEqual(self.app.pipelines.places._value, 2)

    def test_refus_et_arret_pendant_l_attente(self):
        self.etapes({"nom": "Déployer", "commande": "echo livre > /dev/null", "approbation": True}, {"nom": "Suite", "commande": "true"}, {"nom": "Ranger", "commande": "true", "toujours": True})
        i = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")["id"]
        self.attendre_accord(i)
        self.admin.ok("POST", f"projets/{self.cle}/executions/{i}/accord", {"accord": False})
        x = self.attendre(self.admin, self.cle, i)
        self.assertEqual((x["statut"], x["erreur"], [e["statut"] for e in x["etapes"]]), ("annule", "« Déployer » refusée par Admin.", ["ignoree", "ignoree", "reussi"]))
        i = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")["id"]
        self.attendre_accord(i)
        self.admin.ok("POST", f"projets/{self.cle}/executions/{i}/arreter")
        x = self.attendre(self.admin, self.cle, i)
        self.assertEqual((x["statut"], {e["statut"] for e in x["etapes"]}), ("annule", {"ignoree"}))
        self.assertEqual(self.app.pipelines.places._value, 2)

    def test_redemarrage_pendant_un_accord(self):
        self.etapes({"nom": "Déployer", "commande": "true", "approbation": True})
        i = self.admin.ok("POST", f"projets/{self.cle}/lancer/development")["id"]
        self.attendre_accord(i)
        self.app.pipelines._reprendre()
        x = self.admin.ok("GET", f"projets/{self.cle}/executions/{i}")
        self.assertEqual((x["statut"], x["etapes"][0]["statut"], x["a_approuver"]), ("annule", "ignoree", ""))
        self.app.pipelines.arrets[i].set()
        while i in self.app.pipelines.arrets:
            time.sleep(0.05)

    def commit(self, texte, branche=None):
        g = ["git", "-C", self.src, "-c", "user.email=t@t", "-c", "user.name=Nora"]
        if branche:
            subprocess.run([*g, "checkout", "-q", "-b", branche], check=True)
        with open(os.path.join(self.src, "README.md"), "w") as f:
            f.write(texte)
        subprocess.run([*g, "commit", "-qam", texte], check=True)

    def test_choix_de_la_branche_et_des_variables(self):
        self.commit("sur essai", "essai")
        subprocess.run(["git", "-C", self.src, "checkout", "-q", "main"], check=True)
        self.etapes({"nom": "Lire", "commande": 'echo "lu=$(cat README.md) mode=$MODE"'})
        x = self.jouer(branche="essai", variables={"MODE": "special"})
        self.assertIn("lu=sur essai mode=special", self.journal(x))
        self.assertEqual((x["branche"], x["variables"]), ("essai", {"MODE": "special"}))
        self.assertIn("lu=x mode=dev", self.journal(self.jouer()))  # le réglage de l'environnement n'a pas bougé
        for mauvais, dit in (({"branche": "--upload-pack=x"}, "invalide"), ({"variables": {"NODE_OPTIONS": "x"}}, "n'est pas une variable")):
            code, c = self.admin("POST", f"projets/{self.cle}/lancer/development", mauvais)
            self.assertEqual(code, 400)
            self.assertIn(dit, c["erreur"])

    def test_rejouer_le_meme_commit_et_changements(self):
        self.etapes({"nom": "Lire", "commande": 'echo "lu=$(cat README.md)"'})
        x1 = self.jouer()
        self.assertIsNone(self.admin.ok("GET", f"projets/{self.cle}/executions/{x1['id']}/changements"))
        self.commit("deux")
        self.commit("trois")
        x2 = self.jouer()
        self.assertIn("lu=trois", self.journal(x2))
        c = self.admin.ok("GET", f"projets/{self.cle}/executions/{x2['id']}/changements")
        self.assertEqual((c["depuis"], c["total"], c["retires"], [y["titre"] for y in c["commits"]], c["commits"][0]["auteur"]), (x1["id"], 2, 0, ["trois", "deux"], "Nora"))
        x3 = self.jouer("recette", rejouer=x1["id"])  # livrer ailleurs le commit déjà vérifié
        self.assertIn("lu=x", self.journal(x3))
        self.assertEqual((x3["revision"], x3["rejoue"]), (x1["revision"], x1["id"]))
        x4 = self.jouer(rejouer=x1["id"])
        c = self.admin.ok("GET", f"projets/{self.cle}/executions/{x4['id']}/changements")
        self.assertEqual((c["total"], c["retires"]), (0, 2))

    def test_tests_instables(self):
        def x(i, rev, echecs, total=10):
            return {"id": i, "revision": rev, "environnement": 1, "tests": {"total": total, "echecs": len(echecs), "liste": [{"nom": n, "message": "m"} for n in echecs]}}
        r = {t["nom"]: t for t in moteur.tests_suivis([x(5, "c", ["casse"]), x(4, "b", []), x(3, "b", ["hasard"]), x(2, "a", ["corrige"]), x(1, "a", [], 3)])}
        self.assertTrue(r["hasard"]["instable"])
        self.assertFalse(r["casse"]["instable"] or r["corrige"]["instable"])  # moins de tests joués ne prouve rien
        self.assertEqual([r[n]["en_echec"] for n in ("casse", "hasard", "corrige")], [True, False, False])

    def test_dependances_sans_boucle_et_reprise(self):
        t = f"projets/{self.cle}/taches"
        a, b, c = (self.admin.ok("POST", t, {"titre": x})["id"] for x in "abc")
        self.admin.ok("POST", f"{t}/{b}", {"depend_de": a})
        self.admin.ok("POST", f"{t}/{c}", {"depend_de": b, "statut": "bloquee"})
        self.assertEqual(self.admin("POST", f"{t}/{a}", {"depend_de": c})[0], 400)
        self.admin.ok("POST", f"{t}/{b}", {"statut": "terminee"})
        self.assertIn("« c » peut reprendre", {x["titre"] for x in self.admin.ok("GET", "alertes")})


class NomsPrudents(unittest.TestCase):
    def test_ni_adresse_ni_image_ne_passe_pour_une_option(self):
        from saqrflow import agents  # noqa: PLC0415
        for x in ("-oProxyCommand", "--privileged", "hote\n", ""):
            self.assertIsNone(agents.ADRESSE.match(x), x)
            self.assertIsNone(agents.IMAGE.match(x), x)
        self.assertTrue(agents.ADRESSE.match("ci@192.0.2.10"))
        self.assertTrue(agents.IMAGE.match("ghcr.io/moi/outil:1.2@sha256:ab"))


if __name__ == "__main__":
    unittest.main()
