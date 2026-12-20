"""Le pipeline dans le dépôt : un fichier .saqrflow.toml, relu et versionné avec le code.

Le fichier ne s'exécute jamais de lui-même : un responsable valide ce qu'il contient. S'il change ensuite, SaqrFlow continue
avec la version validée et le signale. Les secrets, les variables et les agents restent dans SaqrFlow.
"""
import difflib
import hashlib
import json
import os
import re
import tomllib

NOM = ".saqrflow.toml"
TAILLE_MAX = 200_000
CLES = {"artefacts", "image", "outils", "etapes"}
CLES_ETAPE = ("type", "nom", "commande", "dossier", "image", "environnements", "actif", "parallele", "approbation", "facultative", "toujours", "essais", "delai_min",
              "branches", "declencheurs", "niveau", "rapports", "preuves", "tests_exiges", "couverture", "couverture_min")
BOOLEENS, ENTIERS = {"actif", "parallele", "approbation", "facultative", "toujours", "tests_exiges"}, {"essais", "delai_min", "couverture_min"}
LISTES = {"environnements", "branches", "declencheurs"}
ENTETE = "# Pipeline de ce projet, lu par SaqrFlow. Après une modification, un responsable la relit et la valide."


def _valeur(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_valeur(x) for x in v) + "]"
    v = str(v)
    if "\n" in v and "'''" not in v and not v.endswith("'") and not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", v):
        return f"'''\n{v}'''"  # tel quel : une commande de plusieurs lignes reste lisible
    return json.dumps(v, ensure_ascii=False).replace("\x7f", "\\u007f")


def ecrire(pl):
    """Texte du fichier pour un pipeline ; toujours le même pour un même contenu."""
    lignes = [ENTETE]
    lignes += [f"{k} = {_valeur(pl[k])}" for k in ("image", "artefacts") if pl.get(k)]
    if pl.get("outils"):
        lignes += ["", "[outils]"] + [f"{_valeur(k) if not re.fullmatch(r'[A-Za-z0-9_-]+', k) else k} = {_valeur(v)}" for k, v in sorted(pl["outils"].items())]
    for e in pl["etapes"]:
        lignes += ["", "[[etapes]]"]
        for k in CLES_ETAPE:
            v = e.get(k)
            if (k == "actif" and v is False) or (k != "actif" and v):
                lignes.append(f"{k} = {_valeur(v)}")
    return "\n".join(lignes) + "\n"


def lire(texte):
    """Contenu du fichier, prêt à être vérifié comme une saisie. ValueError si une clé est inconnue : une faute de frappe changerait le pipeline en silence."""
    try:
        d = tomllib.loads(texte)
    except tomllib.TOMLDecodeError as x:
        raise ValueError(f"{NOM} : {x}") from None
    inconnues = sorted(set(d) - CLES)
    if inconnues:
        raise ValueError(f"{NOM} : « {inconnues[0]} » n'est pas une clé connue.")
    if not isinstance(d.get("etapes"), list) or not all(isinstance(e, dict) for e in d["etapes"]):
        raise ValueError(f"{NOM} : il faut au moins une étape [[etapes]].")
    if not isinstance(d.get("outils", {}), dict):
        raise ValueError(f"{NOM} : [outils] attend des lignes outil = \"version\".")
    for n, e in enumerate(d["etapes"], 1):
        _verifier_etape(n, e)
    return d


def _verifier_etape(n, e):
    for k, v in e.items():
        if k not in CLES_ETAPE:
            raise ValueError(f"{NOM}, étape {n} : « {k} » n'est pas une clé connue.")
        attendu = bool if k in BOOLEENS else int if k in ENTIERS else list if k in LISTES else str
        if type(v) is not attendu or (attendu is list and not all(isinstance(x, str) for x in v)):
            raise ValueError(f"{NOM}, étape {n} : « {k} » attend {({bool: 'true ou false', int: 'un nombre entier', list: 'une liste de noms', str: 'un texte'})[attendu]}.")


def charger(dossier):
    """Texte du fichier dans ce dossier, ou None. Un lien symbolique est refusé : il pourrait montrer un fichier de la machine."""
    chemin = os.path.join(dossier, NOM)
    if not os.path.lexists(chemin):
        return None
    if os.path.islink(chemin) or not os.path.isfile(chemin) or os.path.getsize(chemin) > TAILLE_MAX:
        raise ValueError(f"{NOM} : un vrai fichier de {TAILLE_MAX // 1000} Ko au plus est attendu.")
    with open(chemin, encoding="utf-8", errors="strict") as f:
        try:
            return f.read()
        except UnicodeDecodeError:
            raise ValueError(f"{NOM} : texte UTF-8 attendu.") from None


def empreinte(pl):
    """Empreinte du contenu : un commentaire ou une mise en page différente ne compte pas comme un changement."""
    return hashlib.sha256(ecrire(pl).encode("utf-8", "replace")).hexdigest()[:32]


def ecarts(avant, apres):
    """Lignes qui changent de l'un à l'autre, avec leur contexte."""
    return [x.rstrip("\n") for x in difflib.unified_diff(ecrire(avant).splitlines(), ecrire(apres).splitlines(), lineterm="", n=2)][2:]
