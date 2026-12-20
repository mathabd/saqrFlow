"""Modèles de pipeline par technologie et détection de la stack d'après les fichiers du dépôt. Lecture seule.

Une étape : {id, nom, type, commande, dossier, actif, environnements}. « dossier » est relatif à la racine du dépôt,
ce qui permet les projets mixtes (backend Java + frontend React…). « environnements » vide = tous.
Les commandes reçoivent SAQRFLOW_ENV, SAQRFLOW_CIBLE, SAQRFLOW_REVISION et les variables de l'environnement.
"""
import json
import os
import re
import tomllib

from . import cadres

TYPES = {"compiler": "Compilation", "tester": "Tests", "analyser": "Analyse", "empaqueter": "Packaging", "deployer": "Déploiement", "autre": "Autre"}
DEPLOIEMENT = 'echo "Déploiement de $SAQRFLOW_REVISION vers $SAQRFLOW_CIBLE ($SAQRFLOW_ENV) : remplace cette commande par la tienne."'


def _e(type_, nom, commande, actif=True):
    return {"type": type_, "nom": nom, "commande": commande, "actif": actif}


def lire(d, n, taille=300_000):
    try:
        with open(os.path.join(d, n), errors="replace") as f:
            return f.read(taille)
    except OSError:
        return ""


def existe(d, n):
    return os.path.exists(os.path.join(d, n))


# --- Modèles -----------------------------------------------------------------
def maven(d):
    m = "./mvnw" if existe(d, "mvnw") else "mvn"
    outils = {"java": version_java(d) or ""} | ({} if m == "./mvnw" else {"maven": ""})
    return {"outils": outils, "artefacts": "target/*.jar target/*.war", "image": f"maven:3-eclipse-temurin-{outils['java'] or '21'}", "etapes": [
        _e("compiler", "Compiler", f"{m} -B -q -DskipTests compile"), _e("tester", "Tests", f"{m} -B test"),
        _e("analyser", "Contrôles de pom.xml", f"{m} -B -DskipTests verify"), _e("empaqueter", "Paquet", f"{m} -B -DskipTests package"),
        _e("deployer", "Déployer", DEPLOIEMENT, False)]}


def gradle(d):
    g = "./gradlew" if existe(d, "gradlew") else "gradle"
    outils = {"java": version_java(d) or ""} | ({} if g == "./gradlew" else {"gradle": ""})
    return {"outils": outils, "artefacts": "build/libs/*.jar", "image": f"gradle:jdk{outils['java'] or '21'}", "etapes": [
        _e("compiler", "Compiler", f"{g} --no-daemon assemble"), _e("tester", "Tests", f"{g} --no-daemon test"),
        _e("analyser", "Contrôles Gradle", f"{g} --no-daemon check -x test"), _e("empaqueter", "Paquet", f"{g} --no-daemon build -x test"),
        _e("deployer", "Déployer", DEPLOIEMENT, False)]}


def android(d):
    g = "./gradlew" if existe(d, "gradlew") else "gradle"
    return {"outils": {"java": version_java(d) or "17", "android": ""} | ({} if g == "./gradlew" else {"gradle": ""}),
            "artefacts": "app/build/outputs/apk/**/*.apk app/build/outputs/bundle/**/*.aab", "image": "ghcr.io/cirruslabs/android-sdk:34", "etapes": [
        _e("compiler", "Compiler (debug)", f"{g} --no-daemon assembleDebug"), _e("tester", "Tests unitaires", f"{g} --no-daemon testDebugUnitTest"),
        _e("analyser", "Lint Android", f"{g} --no-daemon lintDebug"), _e("empaqueter", "Paquet (release)", f"{g} --no-daemon assembleRelease"),
        _e("deployer", "Publier", DEPLOIEMENT, False)]}


def paquet(d):
    try:
        p = json.loads(lire(d, "package.json") or "{}")
    except ValueError:
        return {}
    return p if isinstance(p, dict) else {}


def gestionnaire(d):
    """(installer, jouer un script, jouer un programme du projet) selon npm, pnpm ou yarn."""
    gestion = str(paquet(d).get("packageManager", ""))
    if existe(d, "pnpm-lock.yaml") or gestion.startswith("pnpm"):
        return "npx --yes pnpm install --frozen-lockfile", "npx --yes pnpm run", "npx --yes pnpm exec"
    if existe(d, "yarn.lock") or gestion.startswith("yarn"):
        return "npx --yes yarn install", "npx --yes yarn run", "npx --yes yarn run"
    return "npm ci" if existe(d, "package-lock.json") else "npm install", "npm run", "npx"


def contexte(d):
    """Ce que les commandes des outils de tests peuvent contenir entre accolades."""
    _, run, lanceur = gestionnaire(d)
    return {"maven": "./mvnw" if existe(d, "mvnw") else "mvn", "gradle": "./gradlew" if existe(d, "gradlew") else "gradle", "run": run, "lanceur": lanceur,
            "activer": f"{{ {ACTIVER}; }} && ", "verrou": " --locked" if existe(d, "Cargo.lock") else ""}


def node(d):
    p = paquet(d)
    s = p.get("scripts") or {}
    inst, run, _ = gestionnaire(d)
    test = s.get("test", "")
    etapes = [_e("compiler", "Dépendances", inst)]
    if "build" in s:
        etapes.append(_e("compiler", "Construire", f"{run} build"))
    if test and "no test specified" not in test:
        etapes.append(_e("tester", "Tests", f"{run} test"))
    for k in ("lint", "typecheck", "type-check"):
        if k in s:
            etapes.append(_e("analyser", f"Script {k}", f"{run} {k}"))
    # npm pack exige un nom et une version publiables ; sinon on archive le résultat de la construction.
    publiable = not p.get("private") and p.get("name") and p.get("version")
    sortie = next((x for x in ("dist", "build", "out") if existe(d, x)), "dist")
    etapes += [_e("empaqueter", "Paquet", "npm pack" if publiable else f"tar -czf site.tar.gz {sortie}", bool(publiable or "build" in s)),
               _e("deployer", "Déployer", DEPLOIEMENT, False)]
    v = version_node(d)
    return {"outils": {"node": v or ""}, "artefacts": "*.tgz site.tar.gz dist/**", "image": f"node:{v or 22}", "etapes": etapes}


# Environnement virtuel : .venv/bin sous Linux et macOS, .venv/Scripts sous Windows (Git Bash).
ACTIVER = ". .venv/bin/activate 2>/dev/null || . .venv/Scripts/activate"


def python_pip(d):
    inst = ["python3 -m venv .venv", f"{{ {ACTIVER}; }}", "python -m pip install -q --upgrade pip"]
    if existe(d, "requirements.txt"):
        inst.append("python -m pip install -q -r requirements.txt")
    if existe(d, "pyproject.toml") or existe(d, "setup.py"):
        inst.append("python -m pip install -q -e .")
    v = version_python(d)
    return {"outils": {"python": v or "3"}, "artefacts": "dist/*", "image": f"python:{v or '3.12'}", "etapes": [
        _e("compiler", "Installer", " && ".join(inst)), _e("tester", "Tests", f"{{ {ACTIVER}; }} && python -m pip install -q pytest && python -m pytest -q --junitxml=junit.xml"),
        _e("analyser", "Ruff", f"{{ {ACTIVER}; }} && python -m pip install -q ruff && python -m ruff check ."),
        _e("empaqueter", "Paquet", f"{{ {ACTIVER}; }} && python -m pip install -q build && python -m build", existe(d, "pyproject.toml") or existe(d, "setup.py")),
        _e("deployer", "Déployer", DEPLOIEMENT, False)]}


def python_poetry(d):
    v = version_python(d)
    return {"outils": {"python": v or "3", "poetry": ""}, "artefacts": "dist/*", "image": f"python:{v or '3.12'}", "etapes": [
        _e("compiler", "Installer", "poetry install --no-interaction"), _e("tester", "Tests", "poetry run pytest -q --junitxml=junit.xml"),
        _e("analyser", "Vérifier pyproject", "poetry check"), _e("empaqueter", "Paquet", "poetry build"),
        _e("deployer", "Déployer", DEPLOIEMENT, False)]}


def rust(d):
    verrou = " --locked" if existe(d, "Cargo.lock") else ""
    return {"outils": {"cargo": ""}, "artefacts": "target/release/*", "image": "rust:1", "etapes": [
        _e("compiler", "Compiler", f"cargo build{verrou}"), _e("tester", "Tests", f"cargo test{verrou}"),
        _e("analyser", "Clippy", "cargo clippy --all-targets -- -D warnings"), _e("empaqueter", "Version optimisée", f"cargo build --release{verrou}"),
        _e("deployer", "Déployer", DEPLOIEMENT, False)]}


def statique(d):
    return {"outils": {}, "artefacts": "site.tar.gz", "image": "alpine:3", "etapes": [
        _e("tester", "Page d'accueil présente", "test -f index.html"),
        _e("analyser", "Liens internes", "grep -rhoE 'href=\"[^\"#:]+\"' --include=*.html . | sed 's/href=\"//;s/\"$//' | sort -u | while read -r f; do [ -e \"$f\" ] || { echo \"Lien cassé : $f\"; exit 1; }; done"),
        _e("empaqueter", "Archive du site", ": > site.tar.gz && tar -czf site.tar.gz --exclude=.git --exclude=./site.tar.gz ."),
        _e("deployer", "Publier", 'rsync -a --delete --exclude=.git ./ "$SAQRFLOW_CIBLE"', False)]}


def docker_image(d):
    return {"outils": {"docker": ""}, "artefacts": "", "image": "docker:27-cli", "etapes": [
        _e("empaqueter", "Image Docker", 'docker build -t "${SAQRFLOW_PROJET}:${SAQRFLOW_REVISION}" .'),
        _e("deployer", "Pousser l'image", 'docker push "${SAQRFLOW_REGISTRE}/${SAQRFLOW_PROJET}:${SAQRFLOW_REVISION}"', False)]}


def personnalise(d):
    return {"outils": {}, "artefacts": "", "image": "", "etapes": [_e("autre", "Ma commande", 'echo "Écris ici la commande de ton projet."')]}


MODELES = {
    "maven": ("Java (Maven)", "Compilation, tests et paquet avec Maven ou le wrapper mvnw.", maven),
    "gradle": ("Java / Kotlin (Gradle)", "Compilation, tests et paquet avec Gradle ou le wrapper gradlew.", gradle),
    "android": ("Android (Gradle + SDK)", "APK de debug, tests unitaires, lint et paquet de release. Le SDK Android doit être présent sur l'agent.", android),
    "node": ("JavaScript / TypeScript (Node.js)", "npm, pnpm ou yarn selon le fichier de verrouillage ; scripts build, test, lint du package.json.", node),
    "python-pip": ("Python (pip)", "Environnement virtuel, requirements.txt ou pyproject, pytest et ruff.", python_pip),
    "python-poetry": ("Python (Poetry)", "poetry install, pytest, poetry build.", python_poetry),
    "rust": ("Rust (Cargo)", "cargo build, test, clippy et version optimisée.", rust),
    "statique": ("Site statique", "Vérifie les pages et les liens, archive le site, publie avec rsync.", statique),
    "docker": ("Image Docker", "Construit l'image du Dockerfile, puis la pousse vers un registre.", docker_image),
    "personnalise": ("Pipeline personnalisé", "Pour une technologie sans modèle : écris tes propres étapes.", personnalise),
}


# --- Versions demandées par le projet ---------------------------------------
def version_java(d):
    pom = lire(d, "pom.xml")
    for balise in ("maven.compiler.release", "java.version", "maven.compiler.source", "release"):
        m = re.search(rf"<{re.escape(balise)}>\s*(\d+)", pom)
        if m:
            return m[1]
    for n in ("build.gradle.kts", "build.gradle", "app/build.gradle.kts", "app/build.gradle"):
        m = re.search(r"JavaLanguageVersion\.of\((\d+)\)|VERSION_(\d+)|jvmTarget\s*=\s*['\"](\d+)", lire(d, n))
        if m:
            return next(x for x in m.groups() if x)
    m = re.search(r"(\d+)", lire(d, ".java-version"))
    return m[1] if m else None


def version_node(d):
    for n in (".nvmrc", ".node-version"):
        m = re.search(r"(\d+)", lire(d, n))
        if m:
            return m[1]
    try:
        e = json.loads(lire(d, "package.json") or "{}").get("engines", {}).get("node", "")
    except (ValueError, AttributeError):  # illisible, ou pas un objet
        e = ""
    m = re.search(r"(\d+)", str(e))
    return m[1] if m else None


def version_python(d):
    m = re.search(r"(\d{1,3}\.\d{1,3})", lire(d, ".python-version"))
    if m:
        return m[1]
    try:
        p = tomllib.loads(lire(d, "pyproject.toml") or "")
    except tomllib.TOMLDecodeError:
        p = {}
    r = p.get("project", {}).get("requires-python") or p.get("tool", {}).get("poetry", {}).get("dependencies", {}).get("python", "")
    m = re.search(r"(\d{1,3}\.\d{1,3})", str(r))
    return m[1] if m else None


# --- Détection ----------------------------------------------------------------
IGNORES = {"node_modules", "target", "build", "dist", "venv", ".venv", "vendor", ".git", ".gradle", ".idea", "graphify-out", "__pycache__", "out"}


def reconnaitre(d):
    """Modèles qui conviennent à ce dossier, du plus probable au moins probable, avec la raison."""
    r = []
    gradle_txt = lire(d, "build.gradle") + lire(d, "build.gradle.kts") + lire(d, "app/build.gradle") + lire(d, "app/build.gradle.kts")
    if "com.android.application" in gradle_txt or "com.android.library" in gradle_txt or existe(d, "app/src/main/AndroidManifest.xml"):
        r.append(("android", "plugin Android dans build.gradle"))
    elif existe(d, "build.gradle") or existe(d, "build.gradle.kts"):
        r.append(("gradle", "build.gradle"))
    if existe(d, "pom.xml"):
        r.append(("maven", "pom.xml"))
    if existe(d, "package.json"):
        r.append(("node", "package.json"))
    if existe(d, "Cargo.toml"):
        r.append(("rust", "Cargo.toml"))
    if "[tool.poetry" in lire(d, "pyproject.toml") or existe(d, "poetry.lock"):
        r.append(("python-poetry", "pyproject.toml (Poetry)"))
    elif existe(d, "pyproject.toml") or existe(d, "requirements.txt") or existe(d, "setup.py"):
        r.append(("python-pip", "pyproject.toml ou requirements.txt"))
    if not r and (existe(d, "index.html") or existe(d, "public/index.html")):
        r.append(("statique", "index.html sans outil de construction"))
    if existe(d, "Dockerfile"):
        r.append(("docker", "Dockerfile"))
    return r


FAMILLES = {"maven": "java", "gradle": "java", "android": "java", "python-pip": "python", "python-poetry": "python"}


def composants_de(d, dossier, outils):
    """Composants de ce seul dossier, avec leurs tests. Un outil sans modèle (PHPUnit…) donne une partie personnalisée."""
    r = [{"dossier": dossier, "modele": m, "raison": x, "tests": cadres.detecter(d, m, outils)} for m, x in reconnaitre(d)]
    libres = cadres.detecter(d, "personnalise", outils)
    return r + ([{"dossier": dossier, "modele": "personnalise", "raison": libres[0]["raison"], "tests": libres}] if libres else [])


def _complete(c, d, familles):
    """Un sous-dossier ajoute-t-il quelque chose à une racine déjà reconnue ? Un module du même outil est déjà construit avec elle."""
    m = c["modele"]
    if m in ("docker", "statique") or FAMILLES.get(m, m) in familles:
        return False
    return bool(c["tests"]) or m in ("maven", "gradle", "android", "rust") or (m == "node" and "build" in (paquet(d).get("scripts") or {}))


def detecter(racine, profondeur=2, outils=None):
    """Composants du dépôt : [{dossier, modele, raison, tests}] ; les sous-dossiers servent pour les projets mixtes."""
    outils = cadres.charger()[0] if outils is None else outils
    composants = composants_de(racine, "", outils)
    familles = {FAMILLES.get(c["modele"], c["modele"]) for c in composants} - {"docker"}
    for base, dossiers, _ in os.walk(racine):
        rel = os.path.relpath(base, racine)
        niveau = 0 if rel == "." else rel.count(os.sep) + 1
        dossiers[:] = sorted(x for x in dossiers if x not in IGNORES and not x.startswith("."))
        if niveau == 0:
            continue
        trouve = composants_de(base, rel.replace(os.sep, "/"), outils)
        if familles:
            trouve = [c for c in trouve if _complete(c, base, familles)]
        if trouve:
            composants += trouve
            dossiers[:] = []
        if niveau >= profondeur:
            dossiers[:] = []
        if len(composants) >= 8:
            break
    return composants


def _tests(c, d, outils):
    """Étapes de tests d'un composant, ou None si rien n'est reconnu : celles du modèle servent alors."""
    reconnus = cadres.detecter(d, c["modele"], outils)
    if not reconnus:
        return None
    choisis = {t["id"] if isinstance(t, dict) else t for t in (reconnus if c.get("tests") is None else c["tests"])}
    return [cadres.etape(t, contexte(d), t["id"] in c.get("preuves", ())) for t in reconnus if t["id"] in choisis]


def construire(racine, composants, connus=None):
    """Pipeline à partir des composants choisis (détectés ou corrigés par l'utilisateur). « tests » d'un composant : identifiants gardés, tous s'il est absent."""
    connus = cadres.charger()[0] if connus is None else connus
    etapes, outils, artefacts = [], {}, []
    for c in composants:
        if c["modele"] not in MODELES:
            raise ValueError(f"Modèle inconnu : {c['modele']}")
        dossier = c.get("dossier", "").strip("/")
        d = os.path.join(racine, dossier) if racine and dossier else racine or ""
        d = d if d and os.path.isdir(d) else "/nonexistent"
        m = MODELES[c["modele"]][2](d)
        tests = _tests(c, d, connus)
        if tests is not None:
            m["etapes"] = [e for e in m["etapes"] if e["type"] not in ("tester", "autre")] + tests
        prefixe = f"{dossier} : " if dossier else ""
        for e in m["etapes"]:
            etapes.append({**e, "nom": prefixe + e["nom"], "dossier": dossier, "environnements": []})
        for k, v in m["outils"].items():
            outils[k] = max(outils.get(k, ""), v, key=_cle_version)
        artefacts += [f"{dossier}/{a}" if dossier else a for a in m["artefacts"].split()]
    for i, e in enumerate(etapes):
        e["id"] = f"e{i + 1}"
    ordre = list(TYPES)
    # Les tests rapides d'abord : un échec se voit plus tôt.
    etapes.sort(key=lambda e: (ordre.index(e["type"]), cadres.rang(e.get("niveau")), int(e["id"][1:])))
    return {"etapes": etapes, "outils": outils, "artefacts": " ".join(artefacts), "image": MODELES[composants[0]["modele"]][2]("/nonexistent")["image"] if composants else ""}


def _cle_version(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))) or (-1,)


def catalogue():
    return [{"id": k, "nom": v[0], "description": v[1]} for k, v in MODELES.items()]
