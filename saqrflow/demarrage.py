"""Lancement local d'un projet : l'application tourne dans son vrai dossier, sur la machine de SaqrFlow.

À la différence du pipeline (copie propre, étapes qui se terminent), c'est l'équivalent d'un terminal ouvert dans le projet :
fichiers modifiés compris, branche actuellement extraite. Rien ne démarre sans un clic, et tout s'arrête avec SaqrFlow.
"""
import json
import os
import re
import subprocess
import threading
import time
import tomllib

from . import agents as ag
from . import decouverte, journaux, modeles
from .comptes import Refus, exiger_projet
from .pipelines import _dossier, _tuer, masquer

COMPOSE = ("compose.yaml", "compose.yml", "docker-compose.yaml", "docker-compose.yml")
JOURNAL_MAX = 10_000_000
DELAI_ARRET = 30  # « docker compose up » range ses conteneurs avant de rendre la main
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*\x07|[@-Z\\-_])")
ADRESSE = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\])(?::\d{2,5})?(?:/[^\s\"'<>]*)?")
PORT = re.compile(r"(?:started|listening|running|écoute|démarré)[^\n]{0,60}?\bport\D{0,12}(\d{4,5})\b", re.I)


# --- Commandes proposées ----------------------------------------------------------------
def _paquet(d):
    try:
        x = json.loads(modeles.lire(d, "package.json") or "{}")
    except ValueError:
        return {}
    return x if isinstance(x, dict) else {}


def _node(d):
    scripts = _paquet(d).get("scripts")
    nom = next((s for s in ("dev", "start", "serve") if isinstance(scripts, dict) and scripts.get(s)), None)
    if not nom:
        return []
    outil, installe = next(((o, i) for f, o, i in (("pnpm-lock.yaml", "pnpm", "pnpm install --frozen-lockfile"), ("yarn.lock", "yarn", "yarn install --frozen-lockfile"),
                                                   ("package-lock.json", "npm", "npm ci")) if modeles.existe(d, f)), ("npm", "npm install"))
    avant = "" if os.path.isdir(os.path.join(d, "node_modules")) or not any(_paquet(d).get(k) for k in ("dependencies", "devDependencies")) else f"{installe} && "
    return [("Site ou serveur Node.js", f"{avant}{outil} run {nom}")]


def _maven(d):
    if "spring-boot" not in modeles.lire(d, "pom.xml"):
        return []
    return [("Application Spring Boot", ("./mvnw" if modeles.existe(d, "mvnw") else "mvn") + " spring-boot:run")]


def _gradle(d):
    t = modeles.lire(d, "build.gradle") + modeles.lire(d, "build.gradle.kts")
    g = "./gradlew" if modeles.existe(d, "gradlew") else "gradle"
    if "org.springframework.boot" in t:
        return [("Application Spring Boot", f"{g} bootRun")]
    return [("Application", f"{g} run")] if re.search(r"id\s*\(?['\"]application['\"]|^\s*application\s*$", t, re.M) else []


def _caisse(d):
    """Nom du paquet Cargo s'il produit un programme."""
    try:
        x = tomllib.loads(modeles.lire(d, "Cargo.toml"))
    except tomllib.TOMLDecodeError:
        return ""
    return x.get("package", {}).get("name", "") if modeles.existe(d, "src/main.rs") or x.get("bin") else ""


def _rust(d):
    if _caisse(d):
        return [("Programme Rust", "cargo run")]
    r = []
    for a in decouverte.sous_dossiers(d):
        for b in ("", *decouverte.sous_dossiers(os.path.join(d, a))):
            nom = _caisse(os.path.join(d, a, b)) if modeles.existe(os.path.join(d, a, b), "Cargo.toml") else ""
            if re.fullmatch(r"[A-Za-z0-9_-]+", nom):
                r.append((f"Programme {nom}", f"cargo run -p {nom}"))
    return r[:6]


def _python(d):
    py = next((f"{v}/bin/python" for v in (".venv", "venv") if modeles.existe(d, f"{v}/bin/python")), "python3")
    if modeles.existe(d, "manage.py"):
        return [("Site Django", f"{py} manage.py runserver")]
    return [(f"Programme {f}", f"{py} {f}") for f in ("main.py", "app.py") if modeles.existe(d, f)][:1]


PROPOSEURS = {"node": _node, "maven": _maven, "gradle": _gradle, "rust": _rust, "python-pip": _python, "python-poetry": _python,
              "statique": lambda d: [("Page web", "python3 -m http.server 8000 --bind 127.0.0.1")]}


def propositions(racine):
    """Commandes possibles, lues dans les fichiers du projet : [{nom, commande, dossier}]."""
    r = [{"nom": "Tout le projet avec Docker", "commande": "docker compose up", "dossier": ""}] if any(modeles.existe(racine, f) for f in COMPOSE) else []
    for c in modeles.detecter(racine):
        for nom, commande in PROPOSEURS.get(c["modele"], lambda d: [])(os.path.join(racine, c["dossier"])):
            r.append({"nom": nom + (f" ({c['dossier']})" if c["dossier"] else ""), "commande": commande, "dossier": c["dossier"]})
    return r


def adresse_dans(ligne):
    """Adresse web annoncée par l'application dans son journal."""
    m = ADRESSE.search(ligne)
    if m:
        return re.sub(r"//(0\.0\.0\.0|\[::1?\])", "//localhost", m.group(0)).rstrip(".,;)")
    m = PORT.search(ligne)
    return f"http://localhost:{m.group(1)}/" if m else ""


# --- Processus ------------------------------------------------------------------------------
class Demarrages:
    """Au plus une application par projet ; l'état vit en mémoire, comme les processus eux-mêmes."""

    def __init__(self, base, comptes, projets, pipelines, reglages):
        self.b, self.c, self.p, self.pl, self.r = base, comptes, projets, pipelines, reglages
        self.dossier = os.path.join(reglages["donnees"], "local")
        self.actifs, self.verrou, self.compteur = {}, threading.Lock(), journaux.Compteur()

    def _permis(self, u):
        return u["role"] == "admin" or bool(self.r["pipelines"].get("local_pour_tous"))

    def _exiger(self, u, p):
        exiger_projet(self.b, u, p["id"], "contributeur")
        if not self._permis(u):
            raise Refus("Le projet tournerait sur la machine de SaqrFlow : réservé aux administrateurs.")

    def etat(self, pid):
        a = self.actifs.get(pid)
        if not a:
            return {"statut": "arrete"}
        code = a["proc"].poll()
        statut = "marche" if code is None else "arrete" if a["arret"] else "termine"
        return {"statut": statut, "code": code, "debut": a["debut"], "fin": a["fin"], "adresse": a["adresse"] if code is None else "", "par": a["par"], "commande": a["commande"], "n": a["n"], "lancement": a["lancement"]}

    def en_marche(self, u):
        return {p["cle"]: e["adresse"] for p in self.p.visibles(u) if (e := self.etat(p["id"]))["statut"] == "marche"}

    def lire(self, u, cle):
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "observateur")
        d = self.pl.source_locale(p)
        garde = self.b.un("SELECT commande, dossier FROM locaux WHERE projet = ?", p["id"]) or {"commande": "", "dossier": ""}
        return {"permis": self._permis(u), "dossier_projet": d, "branche": decouverte.infos_git(d)["branche"] if d else "",
                "propositions": propositions(d) if d else [], **garde, "etat": self.etat(p["id"])}

    def demarrer(self, u, cle, d):
        p = self.p.par_cle(cle)
        self._exiger(u, p)
        racine = self.pl.source_locale(p)
        if not racine:
            raise ValueError("Ce projet n'a pas de dossier sur cette machine. Indique-le dans l'onglet Paramètres.")
        commande, sous = str(d.get("commande") or "").strip(), _dossier(d.get("dossier", ""))
        if not commande or len(commande) > 4000:
            raise ValueError("Indique la commande de lancement (4000 caractères au plus).")
        cwd = os.path.join(racine, *sous.split("/")) if sous else racine
        if not os.path.isdir(cwd):
            raise ValueError(f"Le dossier « {sous} » n'existe pas dans le projet.")
        # Environnement de développement du projet ; les réglages de SaqrFlow lui-même ne sont pas transmis.
        e = self.b.un("SELECT id, variables FROM environnements WHERE projet = ? AND nom = 'development'", p["id"])
        secrets = self.pl.secrets.valeurs(p["id"], e["id"]) if e else {}
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("SAQRFLOW_")}, **(json.loads(e["variables"]) if e else {}), **secrets}
        with self.verrou:
            if self.etat(p["id"])["statut"] == "marche":
                raise ValueError("Ce projet tourne déjà. Arrête-le avant de le relancer.")
            os.makedirs(self.dossier, exist_ok=True)
            anciens = self.lancements(p["id"])
            lancement = max(int(time.time()), anciens[0] + 1 if anciens else 0)
            journal = open(self._chemin(p["id"], lancement), "w", encoding="utf-8")  # noqa: SIM115 - fermé par le fil de lecture
            journal.write(journaux.horodater(f"{racine}{'/' + sous if sous else ''}\n") + journaux.horodater(f"$ {masquer(commande, list(secrets.values()))}\n"))
            journal.flush()
            try:
                proc = subprocess.Popen(ag.coquille_locale() + [commande], cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace", bufsize=1, start_new_session=os.name != "nt")
            except OSError as x:
                journal.close()
                raise ValueError(f"Lancement impossible : {x}") from x
            n = self.actifs.get(p["id"], {}).get("n", 0) + 1
            a = self.actifs[p["id"]] = {"proc": proc, "debut": int(time.time()), "fin": None, "adresse": "", "arret": False, "par": u["nom"], "commande": commande, "n": n, "lancement": lancement}
            for vieux in anciens[journaux.GARDES - 1:]:
                os.remove(self._chemin(p["id"], vieux))
        threading.Thread(target=self._suivre, args=(a, journal, list(secrets.values())), daemon=True, name=f"local-{p['id']}").start()
        self.b.ecrire("""INSERT INTO locaux (projet, commande, dossier) VALUES (?,?,?)
                         ON CONFLICT (projet) DO UPDATE SET commande = excluded.commande, dossier = excluded.dossier""", p["id"], commande, sous)
        self.c.noter(u, "projet lancé en local", cle, masquer(commande, list(secrets.values()))[:300])
        return self.etat(p["id"])

    @staticmethod
    def _suivre(a, journal, secrets):
        taille = 0
        with journal, a["proc"].stdout as sortie:
            for brute in sortie:
                ligne = masquer(ANSI.sub("", brute), secrets)
                a["adresse"] = a["adresse"] or adresse_dans(ligne)
                if taille < JOURNAL_MAX:
                    taille += len(ligne)
                    journal.write(journaux.horodater(ligne) if taille < JOURNAL_MAX else "\nJournal trop long : la suite n'est pas gardée.\n")
                    journal.flush()
            code = a["proc"].wait()
            a["fin"] = int(time.time())
            journal.write(journaux.horodater("Arrêté.\n" if a["arret"] else f"Terminé : code {code}.\n"))

    def arreter(self, u, cle):
        p = self.p.par_cle(cle)
        self._exiger(u, p)
        if self.etat(p["id"])["statut"] != "marche":
            raise ValueError("Ce projet ne tourne pas.")
        self._stopper(self.actifs[p["id"]])
        self.c.noter(u, "projet arrêté en local", cle)
        return self.etat(p["id"])

    @staticmethod
    def _stopper(a):
        a["arret"] = True
        _tuer(a["proc"], DELAI_ARRET)

    def tout_arreter(self):
        """À l'arrêt de SaqrFlow : aucune application ne reste orpheline."""
        fils = [threading.Thread(target=self._stopper, args=(a,)) for a in self.actifs.values() if a["proc"].poll() is None]
        for f in fils:
            f.start()
        for f in fils:
            f.join()

    def _chemin(self, pid, lancement):
        return os.path.join(self.dossier, f"{int(pid)}-{int(lancement)}.log")

    def lancements(self, pid):
        """Lancements dont le journal est gardé, le plus récent d'abord."""
        try:
            noms = os.listdir(self.dossier)
        except FileNotFoundError:
            return []
        return sorted((int(m.group(1)) for n in noms if (m := re.fullmatch(rf"{int(pid)}-(\d+)\.log", n))), reverse=True)

    def journal(self, u, cle, depuis, lancement=None):
        """Journal d'un lancement gardé ; par défaut, le dernier."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "observateur")
        lancement = lancement or next(iter(self.lancements(p["id"])), None)
        return self.pl.lire_journal(self._chemin(p["id"], lancement), depuis) if lancement else ""

    def sources(self, visibles):
        """Projets déjà lancés ici, avec les lancements gardés et ce que leurs journaux signalent."""
        r = []
        for p in visibles:
            ids = self.lancements(p["id"])
            if ids:
                r.append({"cle": p["cle"], "nom": p["nom"], "etat": self.etat(p["id"]),
                          "lancements": [{"id": x, **self.compteur.lire(self._chemin(p["id"], x))} for x in ids]})
        return r
