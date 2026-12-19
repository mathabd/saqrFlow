"""Recherche des projets d'un dossier : un seul projet, un dossier qui en contient plusieurs, ou rien de connu.

Lecture seule : noms de fichiers, fichiers de construction (pom.xml, package.json…) et début du README. Rien n'est exécuté.
"""
import os
import re
import subprocess
import time

from . import modeles

PROFONDEUR = 3       # workspace/client/projet : au-delà, l'utilisateur choisit un dossier plus précis
PROJETS_MAX = 200
DOSSIERS_MAX = 5000  # un dossier immense (dossier personnel entier) ne bloque pas la page
RESUME_MAX = 200
BRANCHES_MAX = 100
DEPOT = re.compile(r"^(https://|http://|ssh://|git@)[^\s]{3,480}$")


def est_depot(d):
    return os.path.isdir(os.path.join(d, ".git"))


def est_copie(d):
    """Copie de travail Git (worktree) ou sous-module : .git y est un fichier ; c'est une autre vue d'un dépôt."""
    return os.path.isfile(os.path.join(d, ".git"))


def racine_depot(chemin):
    """Dossier du dépôt Git (ou de la copie de travail) qui contient ce dossier, ou chaîne vide."""
    while not os.path.exists(os.path.join(chemin, ".git")):
        parent = os.path.dirname(chemin)
        if parent == chemin:
            return ""
        chemin = parent
    return chemin


def dans_un_depot(chemin):
    return bool(racine_depot(chemin))


def sous_dossiers(d):
    try:
        with os.scandir(d) as it:
            return sorted((x.name for x in it if x.is_dir(follow_symlinks=False) and not x.name.startswith(".") and x.name not in modeles.IGNORES), key=str.casefold)
    except OSError:
        return []


def chercher(racine):
    """({chemin, git} de chaque projet, copies Git ignorées, recherche complète ?). On ne descend pas dans un projet trouvé."""
    projets, copies, vus = [], 0, 0
    file = [(racine, 0)]
    while file:
        d, niveau = file.pop(0)
        for nom in sous_dossiers(d):
            c = os.path.join(d, nom)
            vus += 1
            if vus > DOSSIERS_MAX or len(projets) >= PROJETS_MAX:
                return projets, copies, False
            if est_copie(c):
                copies += 1
            elif est_depot(c):
                projets.append({"chemin": c, "git": True})
            elif modeles.reconnaitre(c) and not _contient_depot(c):
                projets.append({"chemin": c, "git": False})
            elif niveau + 1 < PROFONDEUR:
                file.append((c, niveau + 1))
    return projets, copies, True


def _contient_depot(d):
    return any(est_depot(os.path.join(d, n)) for n in sous_dossiers(d))


def lecteur_git(chemin):
    """Commandes git en lecture seule : aucun verrou pris, aucun programme du dépôt (fsmonitor) lancé. Chaîne vide en cas d'échec."""
    def git(*a):
        try:
            r = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", f"safe.directory={chemin}", "-C", chemin, *a],
                               check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
            return r.stdout.strip("\n") if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""
    return git


distants, PAUSE_DISTANT = {}, 120


def tete_distante(depot, branche):
    """Commit en tête d'une branche du dépôt distant : "" si elle n'y est plus, None si le dépôt n'a pas répondu. Rien n'est téléchargé.
    L'adresse est celle du projet et la commande part de la racine : la configuration Git du dossier ne peut rien faire exécuter."""
    quand, sha = distants.get((depot, branche), (0, None))
    if DEPOT.match(depot) and time.time() - quand > PAUSE_DISTANT:
        try:
            r = subprocess.run(["git", "ls-remote", "--", depot, f"refs/heads/{branche}"], check=False, capture_output=True, text=True, timeout=8, cwd=os.path.abspath(os.sep),
                               stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=5"})
            sha = r.stdout.split("\t")[0].strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            sha = None
        distants[(depot, branche)] = (time.time(), sha)
    return sha


def comparer_distant(c, depot):
    """Complète etat_code : le dépôt distant a-t-il du code que ce dossier n'a pas encore reçu ? « inconnu » plutôt que « à jour » dans le doute."""
    memes = {_adresse(c.pop("origine")), _adresse(depot)}
    branche, connu = c.pop("distante"), c.pop("connu")
    sha = tete_distante(depot, branche) if c["suivie"] and branche and depot and len(memes) == 1 else None
    return {**c, "distant": "inconnu" if sha is None else "supprimee" if not sha else "a_jour" if sha == connu else "nouveau"}


def _adresse(a):
    """Même dépôt, qu'il soit écrit en https ou en ssh."""
    return re.sub(r"^(?:https?://|ssh://)?(?:[^@/]+@)?([^/:]+)[:/]", r"\1/", a.strip()).removesuffix("/").removesuffix(".git").lower()


def etat_code(dossier):
    """Où en est le code du dossier : branche, fichiers modifiés, commits à envoyer ou à recevoir (au dernier « git fetch »), derniers commits."""
    chemin = os.path.abspath(os.path.expanduser(dossier))
    if not dans_un_depot(chemin):
        return None
    git = lecteur_git(chemin)
    lignes = git("status", "--porcelain=v2", "--branch", "--untracked-files=normal").splitlines()
    tete = dict(x[2:].split(" ", 1) for x in lignes if x.startswith("# ") and " " in x[2:])
    ecart = re.fullmatch(r"\+(\d+) -(\d+)", tete.get("branch.ab", ""))
    commits = [dict(zip(("court", "quand", "auteur", "titre"), x.split("\x1f"), strict=True)) for x in git("log", "-8", "--format=%h%x1f%ct%x1f%an%x1f%s").splitlines() if x.count("\x1f") == 3]
    for x in commits:
        x["quand"] = int(x["quand"])
    branche = tete.get("branch.head", "")
    return {"branche": "" if branche == "(detached)" else branche, "modifies": sum(not x.startswith("#") for x in lignes), "suivie": ecart is not None, "distante": git("config", f"branch.{branche}.merge").removeprefix("refs/heads/") if ecart else "", "connu": git("rev-parse", "@{u}") if ecart else "",
            "origine": git("config", "--get", "remote.origin.url") if ecart and git("config", f"branch.{branche}.remote") == "origin" else "",
            "a_envoyer": int(ecart[1]) if ecart else 0, "a_recevoir": int(ecart[2]) if ecart else 0, "commits": commits}


def infos_git(dossier):
    """Branche extraite, branches connues (la plus récente d'abord) et adresse du dépôt distant, sans identifiant ni jeton."""
    chemin = os.path.abspath(os.path.expanduser(dossier))
    git = lecteur_git(chemin)
    if not dans_un_depot(chemin):
        return {"branche": "", "branches": [], "depot": ""}
    depot = re.sub(r"^(https?://)[^/@]*@", r"\1", git("config", "--get", "remote.origin.url"))
    return {"branche": git("symbolic-ref", "--short", "HEAD"), "depot": depot if DEPOT.match(depot) else "",
            "branches": git("for-each-ref", "--sort=-committerdate", f"--count={BRANCHES_MAX}", "--format=%(refname:short)", "refs/heads").splitlines()}


def resume(dossier):
    """Première phrase de texte du README, pour la description du projet."""
    try:
        nom = next(n for n in sorted(os.listdir(dossier)) if n.lower() in ("readme.md", "readme.txt", "readme"))
        with open(os.path.join(dossier, nom), encoding="utf-8", errors="replace") as f:
            blocs = re.split(r"\n\s*\n", re.sub(r"```.*?(```|\Z)|<!--.*?-->", "", f.read(20000), flags=re.S))
    except (OSError, StopIteration):
        return ""
    for b in blocs:
        t = " ".join(x for x in b.splitlines() if not x.startswith("#")).strip()
        t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)                 # images
        t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)             # liens : garder le texte
        t = re.sub(r"[*`\\]|^>\s*|</?\w[^>]*>", "", t).strip()     # mise en forme, balises
        if len(t) > 10 and t[0] not in "<|-":
            return t if len(t) <= RESUME_MAX else t[:RESUME_MAX].rsplit(" ", 1)[0] + "…"
    return ""


def analyser(racine, connus=frozenset()):
    """Ce que contient le dossier. type : « projet » (lui-même), « lot » (il en contient) ou « vide »."""
    projets, copies, complet = [], 0, True
    seul = dans_un_depot(racine)
    if not seul:
        projets, copies, complet = chercher(racine)
        if not any(p["git"] for p in projets) and modeles.reconnaitre(racine):
            seul = True  # projet sans Git, éventuellement en plusieurs parties (backend, frontend)
    if seul:
        projets, copies, complet = [{"chemin": racine, "git": dans_un_depot(racine)}], 0, True
    for p in projets:
        c = p["chemin"]
        p["nom"] = os.path.basename(c) or c
        p["relatif"] = "" if c == racine else os.path.relpath(c, racine).replace(os.sep, "/")
        p["importe"] = os.path.realpath(c) in connus
        p["description"] = resume(c)
        p.update(infos_git(c))
        p["modeles"] = list(dict.fromkeys(x["modele"] for x in modeles.detecter(c)))
    projets.sort(key=lambda p: (p["importe"], not p["git"], p["relatif"].casefold()))
    return {"type": "projet" if seul else "lot" if projets else "vide", "chemin": racine, "projets": projets, "copies": copies, "complet": complet,
            "sous": [] if projets else sous_dossiers(racine)[:60]}
