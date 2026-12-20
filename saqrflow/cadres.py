"""Outils de tests reconnus, décrits chacun par un fichier TOML : comment les détecter, la commande à proposer, où sont leurs rapports.

Les fichiers viennent de saqrflow/outils et du dossier « outils » des données, réservé à qui administre la machine : le même nom remplace
l'outil fourni. Ils ne contiennent aucun code à charger, et leur commande est seulement proposée : un responsable la valide avant tout lancement.
"""
import glob
import json
import os
import re
import tomllib

from . import agents, bilans, couverture, resultats

FOURNIS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outils")
# Clé -> type attendu, section par section. Une clé inconnue est une faute de frappe : elle est refusée.
SECTIONS = {
    "": {"nom": str, "niveau": str, "modeles": list, "remplace": list, "actif": bool, "note": str},
    "detection": {"fichiers": list, "dependances": list, "textes": dict},
    "execution": {"programmes": list, "commande": str, "image": str},
    "rapports": {"tests": str, "preuves": str, "exiges": bool, "couverture": str},
}
LIBELLES = {"unitaires": "Tests unitaires", "integration": "Tests d'intégration", "fonctionnels": "Tests fonctionnels", "e2e": "Tests de bout en bout"}
TAILLE = 300_000
# Scripts de package.json qui lancent des tests, d'après les mots de leur nom.
MOTS_TESTS = {"test", "tests", "e2e", "spec"}
MOTS_EXCLUS = {"watch", "ui", "debug", "update", "headed", "coverage", "cov", "open", "report", "install", "build", "serve", "dev", "codegen", "lint", "types"}
MOTS_NIVEAU = {"e2e": "e2e", "playwright": "e2e", "cypress": "e2e", "integration": "integration", "it": "integration", "functional": "fonctionnels", "acceptance": "fonctionnels", "unit": "unitaires"}
COMPOSE = re.compile(r"[&|;<>$`\n]|\breporters?\b|\bwatch\b|--ui\b")  # ni simple à compléter, ni sûr à recopier ailleurs que dans le script


def _lire(d, n):
    try:
        with open(os.path.join(d, n), encoding="utf-8", errors="replace") as f:
            return f.read(TAILLE)
    except OSError:
        return ""


def lire(texte, ident):
    """Description d'un outil, vérifiée. ValueError si elle est incomplète ou contient une clé inconnue."""
    try:
        brut = tomllib.loads(texte)
    except tomllib.TOMLDecodeError as x:
        raise ValueError(str(x)) from None
    o = {"id": ident}
    for section, cles in SECTIONS.items():
        contenu = brut if not section else brut.get(section, {})
        if not isinstance(contenu, dict):
            raise ValueError(f"[{section}] attend des lignes clé = valeur.")
        for k, v in contenu.items():
            if not section and k in SECTIONS:
                continue
            if k not in cles:
                raise ValueError(f"« {k} » n'est pas une clé connue.")
            if type(v) is not cles[k] or (cles[k] in (list, dict) and not all(isinstance(x, str) and x for x in (v.values() if cles[k] is dict else v))):
                raise ValueError(f"« {k} » n'a pas le bon type de valeur.")
        o[section or "general"] = contenu if section else {k: v for k, v in contenu.items() if k not in SECTIONS}
    g = o.pop("general")
    if not g.get("nom") or not o["execution"].get("commande"):
        raise ValueError("« nom » et « commande » sont obligatoires.")
    if g.get("niveau") not in bilans.NIVEAUX:
        raise ValueError("« niveau » attend unitaires, integration, fonctionnels ou e2e.")
    if o["execution"].get("image") and not agents.IMAGE.match(o["execution"]["image"]):
        raise ValueError("Image Docker invalide.")
    chemins = [*o["detection"].get("fichiers", []), *o["detection"].get("textes", {})]
    if any(os.path.isabs(c) or ".." in re.split(r"[/\\]", c) or "**" in c for c in chemins):
        raise ValueError("[detection] attend des chemins relatifs, sans « .. » ni « ** ».")
    if not chemins and not o["detection"].get("dependances") and not o["execution"].get("programmes"):
        raise ValueError("[detection] est vide : l'outil ne serait jamais reconnu.")
    for x in o["detection"].get("textes", {}).values():
        try:
            re.compile(x)
        except re.error as e:
            raise ValueError(f"expression invalide : {e}") from None
    for k, extension in (("tests", ".xml"), ("preuves", ""), ("couverture", couverture.EXTENSIONS)):
        o["rapports"][k] = resultats.motifs(o["rapports"].get(k), f"« {k} »", extension)
    return {**o, "modeles": [], "remplace": [], "actif": True, "note": "", **g}


def charger(dossier=""):
    """(outils, erreurs) : ceux de SaqrFlow puis ceux du dossier donné. Un fichier invalide est signalé sans gêner les autres."""
    outils, erreurs = {}, []
    for d in (FOURNIS, dossier):
        for f in sorted(glob.glob(os.path.join(glob.escape(d), "*.toml"))) if d else []:
            ident = os.path.basename(f)[:-5]
            try:
                with open(f, encoding="utf-8") as h:
                    outils[ident] = lire(h.read(TAILLE), ident)
            except (OSError, ValueError) as x:
                erreurs.append(f"{os.path.basename(f)} : {x}")
    return list(outils.values()), erreurs


def _paquet(d):
    try:
        p = json.loads(_lire(d, "package.json") or "{}")
    except ValueError:
        return {}, {}
    if not isinstance(p, dict):
        return {}, {}
    def table(cle):
        return p[cle] if isinstance(p.get(cle), dict) else {}
    return {**table("dependencies"), **table("devDependencies")}, {str(k): v for k, v in table("scripts").items() if isinstance(v, str)}


def _raison(d, o, dependances):
    """Ce qui fait reconnaître l'outil dans ce dossier, ou chaîne vide."""
    for m in o["detection"].get("fichiers", []):
        trouves = sorted(glob.glob(m, root_dir=d))
        if trouves:
            return trouves[0].replace(os.sep, "/")
    for x in o["detection"].get("dependances", []):
        if x in dependances:
            return f"{x} dans package.json"
    for m, motif in o["detection"].get("textes", {}).items():
        for f in sorted(glob.glob(m, root_dir=d)):
            if re.search(motif, re.sub(r"<!--[\s\S]*?-->", "", _lire(d, f))):
                return f.replace(os.sep, "/")
    return ""


def _scripts_de_tests(scripts):
    """{nom: niveau ou « »} des scripts qui lancent des tests, sans ceux qui ne font qu'en appeler d'autres."""
    r = {}
    for nom, texte in scripts.items():
        mots = re.split(r"[:_.-]", nom.lower())
        if MOTS_TESTS & set(mots) and not MOTS_EXCLUS & set(mots) and "no test specified" not in texte:
            r[nom] = next((MOTS_NIVEAU[m] for m in mots if m in MOTS_NIVEAU), "")
    return {n: v for n, v in r.items() if not any(re.search(rf"\b(?:npm|pnpm|yarn)\b[^&|;]*\s{re.escape(a)}(?:\s|$)", scripts[n]) for a in r if a != n)}


def _appels(o, tests, scripts):
    """Façons dont le projet lance déjà cet outil : [(script, niveau, arguments à reprendre, ou None si le script doit être gardé tel quel)]."""
    r = []
    for nom, niveau in tests.items():
        texte = scripts[nom].strip()
        programme = next((p for p in o["execution"].get("programmes", []) if re.search(rf"(?:^|\s|/){re.escape(p)}(?:\s|$)", texte)), None)
        if programme:
            reste = texte[len(programme):].strip() if texte.startswith(programme) else None
            r.append((nom, niveau, None if reste is None or COMPOSE.search(reste) or len(reste) > 500 else reste))
    return [x for x in r if x[1]] or r[:1]  # « test:unit » et « test:e2e » disent mieux que « test », qui les réunit souvent


def detecter(d, modele, outils):
    """Tests reconnus dans ce dossier : [{id, nom, niveau, raison, note, preuves, actif, …}], des plus rapides aux plus longs."""
    dependances, scripts = _paquet(d) if modele == "node" else ({}, {})
    tests, pris, r = _scripts_de_tests(scripts), set(), []
    remplaces = {x for o in outils if modele in o["modeles"] and _raison(d, o, dependances) for x in o["remplace"]}
    for o in outils:
        if modele not in (o["modeles"] or ["personnalise"]) or o["id"] in remplaces:
            continue
        appels, raison = _appels(o, tests, scripts), _raison(d, o, dependances)
        pris |= {n for n in tests for p in o["execution"].get("programmes", []) if p in scripts[n]}
        if not raison and (not appels or o["remplace"]):
            continue
        base = {"nom": o["nom"], "note": o["note"], "actif": o["actif"], "commande": o["execution"]["commande"], "image": o["execution"].get("image", ""), "rapports": o["rapports"]["tests"], "preuves": o["rapports"]["preuves"], "exiges": o["rapports"].get("exiges", False), "couverture": o["rapports"]["couverture"]}
        for script, niveau, arguments in appels or [("", "", "")]:
            x = {**base, "id": f"{o['id']}:{script}" if script else o["id"], "niveau": niveau or o["niveau"], "raison": f"script {script}" if script else raison, "arguments": arguments or ""}
            if arguments is None:  # script composé : le jouer tel quel, sans promettre de rapport
                x.update(commande="{run} " + script, rapports="", exiges=False, couverture="")
            r.append(x)
    r += [{"id": f"script:{n}", "nom": n, "niveau": v, "raison": f"script {n}", "note": "", "actif": True, "commande": "{run} " + n, "arguments": "", "rapports": "", "preuves": "", "exiges": False, "couverture": "", "image": ""}
          for n, v in tests.items() if n not in pris]
    return sorted(r, key=lambda x: rang(x["niveau"]))


def rang(niveau):
    """Place d'un niveau dans le pipeline ; un niveau inconnu passe avec les tests unitaires."""
    return bilans.NIVEAUX.index(niveau) if niveau else 0


def etape(t, contexte, preuves=False):
    """Étape proposée pour un test détecté. « contexte » : {lanceur}, {maven}… selon le projet."""
    commande = t["commande"]
    for k, v in {**contexte, "script": t["arguments"]}.items():
        commande = commande.replace("{" + k + "}", v)
    nom = "Tests" if not t["niveau"] and t["nom"] == "test" else f"{LIBELLES.get(t['niveau'], 'Tests')} ({t['nom']})"
    e = {"type": "tester", "nom": nom, "commande": commande.strip(), "actif": t["actif"]}
    if t["niveau"]:
        e["niveau"] = t["niveau"]
    if t["rapports"]:
        e["rapports"] = t["rapports"]
    if t["image"]:
        e["image"] = t["image"]
    if t["couverture"]:
        e["couverture"] = t["couverture"]
    if t["exiges"]:
        e["tests_exiges"] = True
    if preuves and t["preuves"]:
        e["preuves"] = t["preuves"]
    return e
