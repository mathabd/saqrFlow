"""Serveur web réel lancé sur un port libre, données neuves, sans intégration : connexion, refus et protections HTTP."""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

os.environ["SAQRFLOW_SERVEUR_LANGUE"] = "fr"  # phrases de référence, quelle que soit la langue de la machine

ICI = os.path.dirname(os.path.abspath(__file__))
MOT = "un-mot-de-passe-solide"


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Serveur(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.mkdtemp()
        cls.port = port_libre()
        env = {**os.environ, "SAQRFLOW_DONNEES": os.path.join(cls.t, "donnees"), "SAQRFLOW_SERVEUR_PORT": str(cls.port),
               "SAQRFLOW_INTEGRATIONS_PLATEFORME_CI": "non", "SAQRFLOW_INTEGRATIONS_GITHUB": "non", "SAQRFLOW_INTEGRATIONS_DOCKER": "non", "SAQRFLOW_INTEGRATIONS_NOTIFICATIONS": "non"}
        cls.proc = subprocess.Popen([sys.executable, os.path.join(ICI, "..", "tableau", "serveur.py"), "--sans-navigateur"], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        fin = time.time() + 20
        while time.time() < fin:
            try:
                socket.create_connection(("127.0.0.1", cls.port), timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            cls.tearDownClass()
            raise RuntimeError("le serveur n'a pas démarré")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.communicate(timeout=10)
        shutil.rmtree(cls.t, ignore_errors=True)

    def appel(self, methode, chemin, corps=None, cookie=None, page=True, hote=None, plus=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        entetes = {"Host": hote or f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        if page:
            entetes["X-Tableau"] = "1"
        if cookie:
            entetes["Cookie"] = cookie
        entetes.update(plus or {})
        try:
            c.request(methode, chemin, json.dumps(corps).encode() if corps is not None else None, entetes)
            r = c.getresponse()
            texte = r.read().decode()
            return r.status, r.getheader("Set-Cookie"), (json.loads(texte) if "json" in (r.getheader("Content-Type") or "") else texte)
        finally:
            c.close()

    def session(self, identifiant):
        code, cookie, _ = self.appel("POST", "/api/sf/connexion", {"identifiant": identifiant, "mot": MOT})
        self.assertEqual(code, 200)
        return cookie.split(";")[0]

    def test_parcours(self):
        # Avant tout compte : la page se charge, les données non.
        self.assertEqual(self.appel("GET", "/")[0], 200)
        self.assertEqual(self.appel("GET", "/gestion.js")[0], 200)
        code, _, c = self.appel("GET", "/api/etat")
        self.assertEqual((code, c.get("connexion")), (401, True))
        self.assertTrue(self.appel("GET", "/api/sf/session")[2]["premier"])
        # Une page d'un autre site (sans l'en-tête de la page) ou un autre nom d'hôte est refusé.
        self.assertEqual(self.appel("POST", "/api/sf/premier-compte", {"identifiant": "x", "mot": MOT}, page=False)[0], 403)
        self.assertEqual(self.appel("GET", "/api/sf/session", hote="attaquant.example")[0], 403)
        # Derrière un proxy, même local, le visiteur n'est pas « la machine » : pas de premier compte par le web.
        relaye = self.appel("POST", "/api/sf/premier-compte", {"identifiant": "x", "mot": MOT}, plus={"X-Forwarded-For": "203.0.113.9"})
        self.assertEqual(relaye[0], 403)
        self.assertIn("premier-compte", relaye[2]["erreur"])
        # Premier compte depuis la machine, puis connexion par cookie.
        code, cookie, _ = self.appel("POST", "/api/sf/premier-compte", {"identifiant": "admin", "nom": "Admin", "mot": MOT})
        self.assertEqual(code, 200)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        admin = cookie.split(";")[0]
        code, _, e = self.appel("GET", "/api/etat", cookie=admin)
        self.assertEqual((code, e["utilisateur"]["role"], e["places"]), (200, "admin", 2))
        self.assertEqual(self.appel("POST", "/api/sf/premier-compte", {"identifiant": "y", "mot": MOT})[0], 403)
        # Mauvais mot de passe.
        self.assertEqual(self.appel("POST", "/api/sf/connexion", {"identifiant": "admin", "mot": "mauvais-mot-de-passe"})[0], 401)
        # Un membre : pas d'administration, ni Docker.
        self.assertEqual(self.appel("POST", "/api/sf/comptes", {"identifiant": "marie", "nom": "Marie", "mot": MOT, "role": "membre"}, cookie=admin)[0], 200)
        marie = self.session("marie")
        self.assertEqual(self.appel("GET", "/api/sf/comptes", cookie=marie)[0], 403)
        self.assertEqual(self.appel("GET", "/api/sf/journal", cookie=marie)[0], 403)
        self.assertIn(self.appel("GET", "/api/docker", cookie=marie)[0], (403, 404))
        self.assertEqual(self.appel("GET", "/api/etat", cookie=marie)[0], 200)
        # Pages en direct : réservées aux comptes connectés ; un changement arrive sans attendre.
        self.assertEqual(self.appel("GET", "/api/sf/direct")[0], 401)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/api/sf/direct", headers={"Host": f"127.0.0.1:{self.port}", "Cookie": marie})
        r = c.getresponse()
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "text/event-stream; charset=utf-8"))
        self.assertEqual([r.readline() for _ in range(3)], [b"retry: 2000\n", b"data: etat\n", b"\n"])
        self.assertEqual(self.appel("POST", "/api/sf/projets", {"nom": "Vu en direct"}, cookie=admin)[0], 200)
        self.assertEqual(r.readline(), b"data: etat\n")
        c.close()
        # Déconnexion : la session ne vaut plus rien.
        self.assertEqual(self.appel("POST", "/api/sf/deconnexion", cookie=marie)[0], 200)
        self.assertEqual(self.appel("GET", "/api/etat", cookie=marie)[0], 401)
        # Le journal garde la trace des changements sensibles.
        actions = {x["action"] for x in self.appel("GET", "/api/sf/journal", cookie=admin)[2]}
        self.assertTrue({"compte créé", "connexion", "connexion refusée"} <= actions, actions)


class Console(unittest.TestCase):
    """python -m saqrflow : commandes pour qui a la main sur la machine (Docker, serveur distant)."""

    def commande(self, donnees, *args, entree=""):
        env = {**os.environ, "SAQRFLOW_DONNEES": donnees}
        return subprocess.run([sys.executable, "-m", "saqrflow", *args], cwd=os.path.join(ICI, ".."), env=env, input=entree,
                              capture_output=True, text=True, timeout=60, check=False)

    def test_premier_compte_puis_mot_de_passe(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIn("SaqrFlow", self.commande(t, "version").stdout)
            r = self.commande(t, "premier-compte", "chef", "--nom", "Chef", entree=f"{MOT}\n{MOT}\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            again = self.commande(t, "premier-compte", "autre", entree=f"{MOT}\n{MOT}\n")
            self.assertNotEqual(again.returncode, 0)
            self.assertIn("existe déjà", again.stderr)
            self.assertNotEqual(self.commande(t, "mot-de-passe", "chef", entree="court\ncourt\n").returncode, 0)
            self.assertEqual(self.commande(t, "mot-de-passe", "chef", entree="nouveau-mot-solide\nnouveau-mot-solide\n").returncode, 0)
            sys.path.insert(0, os.path.join(ICI, ".."))
            from saqrflow import api, config  # noqa: PLC0415
            os.environ["SAQRFLOW_DONNEES"] = t
            try:
                app = api.App(config.lire())
                try:
                    r = app.traiter("POST", "/api/sf/connexion", None, json.dumps({"identifiant": "chef", "mot": "nouveau-mot-solide"}).encode(), "127.0.0.1", True)
                    self.assertEqual(r.code, 200)
                    self.assertEqual(r.corps["utilisateur"]["role"], "admin")
                    self.assertIn("console de l'hôte", {x["identifiant"] for x in app.comptes.journal()})
                finally:
                    app.base.fermer()
            finally:
                os.environ.pop("SAQRFLOW_DONNEES", None)


if __name__ == "__main__":
    unittest.main()
