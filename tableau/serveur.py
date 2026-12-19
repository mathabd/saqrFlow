#!/usr/bin/env python3
"""Serveur web de SaqrFlow : pages, API du cœur (saqrflow/) et page Docker facultative.

Le socket Docker reste côté serveur. Toute route de données exige une session ; les actions vérifient le rôle côté serveur.
"""
import contextlib
import functools
import html
import json
import os
import re
import signal
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, ".."))
from saqrflow import api as sf_api  # noqa: E402
from saqrflow import config as sf_config  # noqa: E402
from saqrflow import journaux, langue  # noqa: E402
import docker  # noqa: E402

SF = sf_config.lire()
PORT, ECOUTE = int(SF["serveur"]["port"]), SF["serveur"]["ecoute"]
# Noms acceptés dans l'en-tête Host (le port importe peu : un conteneur peut être publié sur un autre port).
HOTES = {"127.0.0.1", "localhost", "[::1]"} | {h.lower() for h in SF["serveur"]["hotes"].split()}
HOTE = re.compile(r"^(\[[0-9a-fA-F:]+\]|[A-Za-z0-9.-]+)(:\d{1,5})?$")
APP = None  # créée au démarrage (main) : l'import seul ne crée aucun fichier
INTEGRATIONS = {"docker": sf_config.actif(SF["integrations"]["docker"], os.path.exists(docker.SOCKET))}
moteur = docker.Moteur()  # le socket Docker reste côté serveur : la page ne reçoit que des données choisies

# Images du logo servies telles quelles : liste fermée, aucun chemin venu de la requête.
FAUCON = sorted(f for f in os.listdir(os.path.join(ICI, "faucon")) if re.fullmatch(r"[\w.-]+\.(png|webp|ico|webmanifest)", f))
TYPES = {"png": "image/png", "webp": "image/webp", "ico": "image/x-icon", "webmanifest": "application/manifest+json"}
PAGES = ("app", "theme", "i18n", "erreurs", "aide", "journal", "docker", "messages", "clair", "voliere", "fantaisie", "gestion")
FICHIERS = {"": ("index.html", "text/html"), "style.css": ("style.css", "text/css"), **{f"{n}.js": (f"{n}.js", "text/javascript") for n in PAGES},
            **{f"langues/{n}.json": (f"langues/{n}.json", "application/json") for n in ("en", "ar")},
            **{f"faucon/{f}": (f"faucon/{f}", TYPES[f.rsplit(".", 1)[1]]) for f in FAUCON}}


class Page(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, code, corps, type_="application/json; charset=utf-8", plus=None):
        if not isinstance(corps, bytes):
            if code >= 400 and self.command == "GET" and "text/html" in (self.headers.get("Accept") or "") and (p := self.page_erreur(code, corps)):
                corps, type_ = p, "text/html; charset=utf-8"
            else:
                corps = (corps if isinstance(corps, str) else json.dumps(corps, ensure_ascii=False)).encode()
        self.send_response(code)
        for k, v in {"Content-Type": type_, "Content-Length": len(corps), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                     "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                     "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; manifest-src 'self'", **(plus or {})}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(corps)

    def page_erreur(self, code, corps):
        """Une personne qui ouvre une adresse dans son navigateur voit une page, pas du JSON. Les appels des pages gardent le JSON."""
        with contextlib.suppress(OSError, ValueError, AttributeError):
            detail = (json.loads(corps) if isinstance(corps, str) else corps).get("erreur", "")
            with open(os.path.join(ICI, "erreur.html"), encoding="utf-8") as f:
                return f.read().replace("{code}", str(int(code))).replace("{detail}", html.escape(str(detail)[:300])).encode()
        return None

    def corps(self, maxi=10000):
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n < maxi:
            raise ValueError("contenu absent ou trop gros")
        return json.loads(self.rfile.read(n))

    def local(self):  # refuse une page web extérieure qui viserait cette adresse (rebinding DNS)
        m = HOTE.match(self.headers.get("Host") or "")
        return bool(m) and m.group(1).lower() in HOTES

    def jeton(self):
        for morceau in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = morceau.strip().partition("=")
            if k == sf_api.COOKIE:
                return v
        return None

    def machine_locale(self):
        """Requête de la machine elle-même. Derrière un proxy (même local), tout visiteur paraîtrait venir de 127.0.0.1 : refusé."""
        relaye = any(self.headers.get(k) for k in ("X-Forwarded-For", "Forwarded", "X-Real-IP"))
        return self.client_address[0] in ("127.0.0.1", "::1") and not relaye and not SF["serveur"]["https"]

    def handle(self):
        """Chaque connexion a son fil et sa connexion SQLite : on la ferme quand la connexion HTTP se termine."""
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            pass  # page quittée avant la fin de la réponse
        finally:
            if APP:
                APP.base.fermer()

    def coeur(self, methode):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 400_000:
            return self.rendre(413, {"erreur": "contenu trop gros"})
        r = APP.traiter(methode, self.path, self.jeton(), self.rfile.read(n) if n else None, self.client_address[0], self.machine_locale())
        corps = r.corps if isinstance(r.corps, (bytes, str)) else json.dumps(r.corps, ensure_ascii=False)
        return self.rendre(r.code, corps, r.type, r.entetes)

    def direct(self):
        """Signal « il y a du nouveau », gardé ouvert. Une page de trop reçoit 204 : elle en reste au rafraîchissement régulier."""
        if not APP.direct.ouvrir():
            return self.rendre(204, b"")

        def valide():
            with contextlib.suppress(sf_api.NonConnecte):
                return bool(APP.utilisateur(self.jeton()))
            return False
        try:
            self.send_response(200)
            for k, v in (("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Accel-Buffering", "no")):
                self.send_header(k, v)
            self.end_headers()
            for message in APP.direct.flux(valide):
                self.wfile.write(message.encode())
        finally:
            APP.direct.fermer()
        return None

    def utilisateur(self, minimum="lecteur"):
        """Session obligatoire pour les données ; renvoie None après avoir répondu 401/403."""
        try:
            u = APP.utilisateur(self.jeton())
        except sf_api.NonConnecte as e:
            self.rendre(401, {"erreur": str(e), "connexion": True})
            return None
        try:
            sf_api.exiger_role(u, minimum)
        except sf_api.Refus as e:
            self.rendre(403, {"erreur": str(e)})
            return None
        return u

    def do_GET(self):
        if not self.local():
            return self.rendre(403, {"erreur": "refusé"})
        c = [x for x in self.path.split("?")[0].split("/") if x]
        try:
            if "/".join(c) in FICHIERS:
                f, t = FICHIERS["/".join(c)]
                with open(os.path.join(ICI, f), "rb") as h:
                    return self.rendre(200, h.read(), t + ("; charset=utf-8" if t.startswith("text") or t.endswith("json") else ""),
                                       {"Cache-Control": "private, max-age=3600"} if t.startswith("image") else None)
            if c == ["api", "sf", "direct"]:
                return self.direct() if self.utilisateur() else None
            if c[:2] == ["api", "sf"]:
                return self.coeur("GET")
            if c[:1] == ["api"] and not (u := self.utilisateur()):
                return None
            if c == ["api", "etat"]:
                return self.rendre(200, {"maintenant": int(time.time()), "integrations": INTEGRATIONS, "utilisateur": u,
                                         "places": int(SF["pipelines"]["paralleles"]), **APP.vols(u)})
            if c[:2] == ["api", "docker"] and not (INTEGRATIONS["docker"] and self.utilisateur("admin")):
                return None if INTEGRATIONS["docker"] else self.rendre(404, {"erreur": "introuvable"})
            if c == ["api", "docker"]:
                v = moteur.vue()
                return self.rendre(200, {**v, "nettoyage": docker.nettoyage(v)})
            if c == ["api", "docker", "rapport"]:
                demandee = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("langue", ["fr"])[0]
                return self.rendre(200, langue.tr(moteur.rapport(), langue.choisie(demandee)), "text/markdown; charset=utf-8",
                                   {"Content-Disposition": f'attachment; filename="rapport-docker-{time.strftime("%Y-%m-%d")}.md"'})
            if len(c) == 4 and c[:3] == ["api", "docker", "journal"]:
                return self.rendre(200, moteur.journal(c[3], depuis=urllib.parse.parse_qs(self.path.partition("?")[2]).get("depuis", [""])[0]), "text/plain; charset=utf-8")
            if len(c) == 4 and c[:3] == ["api", "docker", "detail"]:
                return self.rendre(200, moteur.detail(c[3]))
            if c == ["api", "docker", "journaux"]:
                return self.rendre(200, moteur.sources(journaux.compter))
        except (KeyError, ValueError, IndexError):
            return self.rendre(404, {"erreur": "introuvable"})
        except docker.Injoignable as e:
            return self.rendre(503, {"erreur": str(e)})
        except Exception as e:  # noqa: BLE001
            return self.rendre(502, {"erreur": str(e)[:200]})
        self.rendre(404, {"erreur": "introuvable"})

    def do_POST(self):
        # L'en-tête propre à la page empêche un autre site de déclencher une action.
        if not self.local() or self.headers.get("X-Tableau") != "1":
            return self.rendre(403, {"erreur": "refusé"})
        c = [x for x in self.path.split("?")[0].split("/") if x]
        if c[:2] == ["api", "sf"]:
            return self.coeur("POST")
        # Docker : toucher aux conteneurs de la machine demande un administrateur.
        if not INTEGRATIONS["docker"]:
            return self.rendre(404, {"erreur": "introuvable"})
        if not (u := self.utilisateur("admin")):
            return None
        try:
            if len(c) == 4 and c[:3] == ["api", "docker", "supprimer"]:
                d = self.corps()
                r = moteur.supprimer(c[3], d.get("id"), str(d.get("confirme") or ""))
                APP.comptes.noter(u, f"Docker : {c[3]} supprimé", r["nom"], f"{r['libere']} octets" if r["libere"] else "")
                return self.rendre(200, r)
            elif len(c) == 4 and c[:2] == ["api", "docker"] and c[2] in docker.ACTIONS:
                moteur.agir(c[2], c[3])
            else:
                return self.rendre(404, {"erreur": "introuvable"})
            self.rendre(200, {"ok": True})
        except (KeyError, ValueError) as e:
            self.rendre(400, {"erreur": f"Demande invalide : {e}"})
        except Exception as e:  # noqa: BLE001
            self.rendre(502, {"erreur": str(e)[:200]})


def main():
    global APP
    APP = sf_api.App(SF)
    APP.github.demarrer()
    APP.auto.demarrer()
    actives = ", ".join(k for k, v in INTEGRATIONS.items() if v) or "aucune"
    dire = functools.partial(langue.tr, langue=langue.choisie(SF["serveur"]["langue"]))
    print(dire(f"SaqrFlow sur http://{'127.0.0.1' if ECOUTE in ('127.0.0.1', '0.0.0.0') else ECOUTE}:{PORT} (données : {SF['donnees']} ; intégrations : {actives})"), flush=True)
    if ECOUTE not in ("127.0.0.1", "::1", "localhost") and not SF["serveur"]["https"]:
        print(dire(f"Attention : SaqrFlow écoute sur {ECOUTE} sans HTTPS. Ouvre ce port à cette machine seulement (127.0.0.1), "
              "ou place-le derrière un proxy HTTPS et règle serveur.https = true."), flush=True)
    serveur = ThreadingHTTPServer((ECOUTE, PORT), Page)
    serveur.daemon_threads = True
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # arrêt par systemd ou Docker : passe par « finally »
    try:
        # HTTP voulu : écoute locale par défaut ; pour le réseau, un proxy HTTPS (docs/installation.md), averti plus haut.
        serveur.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)
    finally:
        APP.local.tout_arreter()


if __name__ == "__main__":
    main()
