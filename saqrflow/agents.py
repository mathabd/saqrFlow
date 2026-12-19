"""Agents d'exécution : la machine qui exécute les pipelines, distincte de celle qui héberge SaqrFlow.

- local  : la machine de SaqrFlow (sh/bash ; sous Windows, bash de Git for Windows s'il existe, sinon PowerShell) ;
- ssh    : une machine joignable par « ssh adresse » (clé déjà installée), avec un shell POSIX ;
- docker : un conteneur créé pour l'exécution, détruit à la fin, à partir de l'image de l'agent ou du pipeline.

Les variables (dont les secrets) ne passent jamais en argument de commande : environnement du processus, ou script
envoyé sur l'entrée standard (ssh), ou « docker exec -e NOM » qui lit la valeur dans l'environnement local.
"""
import contextlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import time

from . import resultats

NOM = re.compile(r"^[A-Za-z0-9._-]{1,60}$")
# Jamais de tiret au début : ssh et docker y liraient une option.
ADRESSE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._@:-]{0,199}\Z")
IMAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,199}\Z")

# Outil -> (commande, motif de version). La version est cherchée dans la sortie et l'erreur.
SONDES = {
    "git": ("git --version", r"(\d+\.\d+)"),
    "java": ("java -version", r'version "?(\d+(?:\.\d+)?)'),
    "maven": ("mvn -v", r"Apache Maven (\d+\.\d+)"),
    "gradle": ("gradle --version", r"Gradle (\d+\.\d+)"),
    "node": ("node --version", r"v(\d+\.\d+)"),
    "npm": ("npm --version", r"(\d+\.\d+)"),
    "python": ("python3 --version", r"Python (\d+\.\d+)"),
    "poetry": ("poetry --version", r"(\d+\.\d+)"),
    "cargo": ("cargo --version", r"cargo (\d+\.\d+)"),
    "docker": ("docker --version", r"(\d+\.\d+)"),
    "android": ('sh -c \'d="${ANDROID_HOME:-$ANDROID_SDK_ROOT}"; [ -n "$d" ] && [ -d "$d" ] && echo "sdk 1.0"\'', r"sdk (\d+\.\d+)"),
    "bash": ("bash --version", r"version (\d+\.\d+)"),
}
NOMS = {"git": "Git", "java": "Java (JDK)", "maven": "Maven", "gradle": "Gradle", "node": "Node.js", "npm": "npm", "python": "Python",
        "poetry": "Poetry", "cargo": "Rust (cargo)", "docker": "Docker", "android": "SDK Android (ANDROID_HOME)", "bash": "bash"}


def coquille_locale():
    """Interpréteur des commandes sur l'agent local."""
    b = shutil.which("bash")
    if b:
        return [b, "-c"]
    if platform.system() == "Windows":
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
    return ["/bin/sh", "-c"]


def script_sondes():
    """Script POSIX qui affiche « outil<TAB>sortie » pour chaque outil présent (agents ssh et docker)."""
    lignes = [f"o=$({cmd} 2>&1) && printf '%s\\t%s\\n' {nom} \"$(echo $o | head -c 300)\"" for nom, (cmd, _) in SONDES.items()]
    return "\n".join(x + " || true" for x in lignes) + "\n"


def lire_sondes(sortie):
    r = {}
    for ligne in sortie.splitlines():
        if "\t" in ligne:
            nom, texte = ligne.split("\t", 1)
            m = nom in SONDES and re.search(SONDES[nom][1], texte)
            if m:
                r[nom] = m[1]
    return r


def sonder_local():
    r = {}
    for nom, (cmd, motif) in SONDES.items():
        if nom == "android":
            d = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
            if d and os.path.isdir(d):
                r[nom] = "1.0"
            continue
        if not shutil.which(cmd.split()[0]):
            continue
        try:
            p = subprocess.run(shlex.split(cmd), check=False, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            m = re.search(motif, p.stdout + p.stderr)
            if m:
                r[nom] = m[1]
        except (OSError, subprocess.SubprocessError):
            pass
    return r


def sonder(agent, image=""):
    """Outils présents sur l'agent et leur version. Lève RuntimeError si l'agent ne répond pas."""
    t = agent["type"]
    if t == "local":
        return sonder_local()
    if t == "ssh":
        p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", agent["adresse"], "sh", "-s"],
                           check=False, input=script_sondes(), capture_output=True, text=True, timeout=90)
        if p.returncode == 255:
            raise RuntimeError(f"SSH vers {agent['adresse']} impossible : {(p.stderr.strip().splitlines() or ['sans détail'])[-1][:200]}")
        return lire_sondes(p.stdout)
    if t == "docker":
        img = agent.get("image") or image
        if not img:
            raise RuntimeError("Aucune image : indique-la sur l'agent ou dans le pipeline.")
        if not shutil.which("docker"):
            raise RuntimeError("Docker n'est pas installé sur la machine de SaqrFlow.")
        p = subprocess.run(["docker", "run", "--rm", "-i", "--entrypoint", "sh", img, "-s"], check=False, input=script_sondes(), capture_output=True, text=True, timeout=600)
        if p.returncode and not p.stdout:
            raise RuntimeError(f"Image {img} inutilisable : {(p.stderr.strip().splitlines() or ['sans détail'])[-1][:200]}")
        return lire_sondes(p.stdout)
    raise ValueError("type d'agent inconnu")


def _version(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def comparer(outils_requis, presents):
    """Prérequis manquants ou trop anciens : [{outil, nom, demande, trouve, message}]."""
    manque = []
    for o, demande in sorted(outils_requis.items()):
        if o not in SONDES:
            continue
        trouve = presents.get(o)
        if trouve is None:
            manque.append({"outil": o, "nom": NOMS[o], "demande": demande, "trouve": None,
                           "message": f"{NOMS[o]}{' ' + demande if demande else ''} absent de l'agent."})
        elif demande and _version(trouve)[:len(_version(demande))] < _version(demande):
            manque.append({"outil": o, "nom": NOMS[o], "demande": demande, "trouve": trouve,
                           "message": f"{NOMS[o]} {trouve} trouvé, {demande} ou plus demandé."})
    return manque


def chemins_surs(noms):
    """Garde les chemins relatifs qui restent dans leur dossier : un motif ou un conteneur ne doit pas faire écrire ailleurs sur la machine."""
    return [n for n in noms if n and not re.match(r"[/\\~]|[A-Za-z]:", n) and ".." not in re.split(r"[/\\]", n)]


# --- Exécution ----------------------------------------------------------------
class Session:
    """Une exécution sur un agent : préparer les fichiers, lancer les étapes, récupérer les artefacts, nettoyer."""

    def __init__(self, agent, source, ident, image="", travail_distant="saqrflow-travail"):
        self.a, self.source, self.ident, self.image = agent, source, ident, image
        self.conteneur = f"saqrflow-{ident}"
        self.distant = f"{(agent.get('dossier') or travail_distant).rstrip('/')}/{ident}"
        self.processus, self.marque = None, None

    def _distante(self, commande, **k):
        """Commande dans le dossier de travail d'un agent ssh ou docker."""
        if self.a["type"] == "ssh":
            argv = ["ssh", "-o", "BatchMode=yes", self.a["adresse"], f"cd {shlex.quote(self.distant)} && {commande}"]
        else:
            argv = ["docker", "exec", "-w", "/travail", self.conteneur, "sh", "-c", commande]
        return subprocess.run(argv, check=False, capture_output=True, timeout=120, **k)

    def marquer(self):
        """Note le début des étapes : seuls les rapports de tests écrits ensuite comptent."""
        if self.a["type"] == "local":
            self.marque = os.path.join(self.source + ".marque")
            with open(self.marque, "w"):
                pass
        else:
            self.marque = ".saqrflow-marque"  # dans la copie de travail, supprimée avec elle
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                self._distante(f"touch {self.marque}")

    def rapports(self):
        """Contenu des rapports de tests de cette exécution ; rien si l'agent ne répond plus."""
        if self.a["type"] == "local":
            return list(resultats.locaux(self.source, os.stat(self.marque).st_mtime_ns))
        try:
            return list(resultats.archive(self._distante(resultats.commande_archive(self.marque)).stdout))
        except (OSError, subprocess.SubprocessError):
            return []

    def preparer(self, ecrire):
        t = self.a["type"]
        if t == "ssh":
            ecrire(f"Copie des fichiers vers {self.a['adresse']}:{self.distant}\n")
            tar = subprocess.Popen(["tar", "-C", self.source, "-cf", "-", "."], stdout=subprocess.PIPE)
            p = subprocess.run(["ssh", "-o", "BatchMode=yes", self.a["adresse"], f"mkdir -p {shlex.quote(self.distant)} && tar -C {shlex.quote(self.distant)} -xf -"],
                               check=False, stdin=tar.stdout, capture_output=True, text=True, timeout=1800)
            tar.wait()
            if p.returncode:
                raise RuntimeError(f"Copie impossible : {p.stderr.strip()[-300:]}")
        elif t == "docker":
            img = self.a.get("image") or self.image
            if not img or not IMAGE.match(img):
                raise RuntimeError("Image Docker absente ou invalide.")
            ecrire(f"Conteneur {self.conteneur} à partir de {img}\n")
            for cmd in (["docker", "create", "--name", self.conteneur, "--entrypoint", "sh", "-w", "/travail", img, "-c", "sleep 86400"],
                        ["docker", "cp", f"{self.source}{os.sep}.", f"{self.conteneur}:/travail"], ["docker", "start", self.conteneur]):
                p = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=1800)
                if p.returncode:
                    raise RuntimeError(f"Docker : {p.stderr.strip()[-300:]}")

    def commande(self, commande, dossier, env):
        """Processus qui exécute une étape ; renvoie (argv, entrée, environnement, cwd)."""
        t = self.a["type"]
        if t == "local":
            cwd = os.path.join(self.source, *[x for x in dossier.split("/") if x])
            return coquille_locale() + [commande], None, {**os.environ, **env}, cwd
        if t == "ssh":
            exports = "".join(f"export {k}={shlex.quote(v)}\n" for k, v in env.items())
            script = f"set -e\n{exports}cd {shlex.quote(self.distant + ('/' + dossier if dossier else ''))}\n{commande}\n"
            return ["ssh", "-o", "BatchMode=yes", self.a["adresse"], "sh", "-s"], script, dict(os.environ), None
        argv = ["docker", "exec", "-i", "-w", "/travail" + ("/" + dossier if dossier else "")]
        for k in env:
            argv += ["-e", k]
        return argv + [self.conteneur, "sh", "-c", commande], None, {**os.environ, **env}, None

    def recuperer(self, motifs, destination, ecrire):
        """Copie les fichiers qui correspondent aux motifs (glob, ** permis) dans destination."""
        motifs = chemins_surs(motifs.split())
        if not motifs:
            return []
        os.makedirs(destination, exist_ok=True)
        liste = "for m in " + " ".join(shlex.quote(m) for m in motifs) + "; do for f in $m; do [ -f \"$f\" ] && echo \"$f\"; done; done"
        t = self.a["type"]
        try:
            if t == "local":
                import glob
                trouves = sorted({os.path.relpath(f, self.source) for m in motifs for f in glob.glob(os.path.join(self.source, m), recursive=True) if os.path.isfile(f)})
                for f in trouves[:200]:
                    os.makedirs(os.path.dirname(os.path.join(destination, f)) or destination, exist_ok=True)
                    shutil.copy2(os.path.join(self.source, f), os.path.join(destination, f))
                return trouves[:200]
            if t == "ssh":
                p = subprocess.run(["ssh", "-o", "BatchMode=yes", self.a["adresse"], f"cd {shlex.quote(self.distant)} && shopt -s globstar 2>/dev/null; {liste}"],
                                   check=False, capture_output=True, text=True, timeout=120)
                trouves = chemins_surs(p.stdout.splitlines())[:200]
                if trouves:
                    tar = subprocess.Popen(["ssh", "-o", "BatchMode=yes", self.a["adresse"], f"cd {shlex.quote(self.distant)} && tar -cf - " + " ".join(shlex.quote(x) for x in trouves)], stdout=subprocess.PIPE)
                    subprocess.run(["tar", "-C", destination, "-xf", "-"], stdin=tar.stdout, timeout=1800, check=False)
                    tar.wait()
                return trouves
            p = subprocess.run(["docker", "exec", "-w", "/travail", self.conteneur, "sh", "-c", liste], check=False, capture_output=True, text=True, timeout=120)
            trouves = chemins_surs(p.stdout.splitlines())[:200]
            for f in trouves:
                cible = os.path.join(destination, *f.split("/"))
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                subprocess.run(["docker", "cp", f"{self.conteneur}:/travail/{f}", cible], check=False, capture_output=True, timeout=600)
            return trouves
        except (OSError, subprocess.SubprocessError) as e:
            ecrire(f"Artefacts non récupérés : {e}\n")
            return []

    def nettoyer(self):
        t = self.a["type"]
        try:
            if t == "ssh":
                subprocess.run(["ssh", "-o", "BatchMode=yes", self.a["adresse"], f"rm -rf {shlex.quote(self.distant)}"], check=False, capture_output=True, timeout=120)
            elif t == "docker":
                subprocess.run(["docker", "rm", "-f", self.conteneur], check=False, capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            pass


def valider(d):
    """Contrôle d'un agent saisi par un administrateur."""
    a = {"nom": str(d.get("nom", "")).strip(), "type": d.get("type"), "adresse": str(d.get("adresse", "")).strip(),
         "image": str(d.get("image", "")).strip(), "dossier": str(d.get("dossier", "")).strip(), "description": str(d.get("description", "")).strip()[:300]}
    if not NOM.match(a["nom"]):
        raise ValueError("Nom d'agent : lettres, chiffres, point, tiret (60 au plus).")
    if a["type"] not in ("local", "ssh", "docker"):
        raise ValueError("Type d'agent : local, ssh ou docker.")
    if a["type"] == "ssh" and not ADRESSE.match(a["adresse"]):
        raise ValueError("Adresse SSH attendue : machine, utilisateur@machine ou alias de ~/.ssh/config.")
    if a["image"] and not IMAGE.match(a["image"]):
        raise ValueError("Nom d'image Docker invalide.")
    if a["dossier"] and (not re.match(r"^[A-Za-z0-9._/~-]{1,200}$", a["dossier"]) or ".." in a["dossier"]):
        raise ValueError("Dossier de travail invalide.")
    return a


def resume(agent):
    a = dict(agent)
    a["outils"] = json.loads(a.get("outils") or "{}")
    a["age_verification"] = int(time.time() - a["verifie"]) if a.get("verifie") else None
    return a
