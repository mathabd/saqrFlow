"""Langue de ce que SaqrFlow dit hors de la page : console, notifications du bureau, rapport Docker.

Mêmes catalogues et mêmes règles que tableau/i18n.js : le français est la clé, « {} » une valeur, « {0|un;plusieurs} » un pluriel.
Les messages de l'API restent en français : c'est la page, dans la langue de chacun, qui les traduit.
"""
import functools
import json
import os
import re

LANGUES = ("fr", "en", "ar")
DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tableau", "langues")
_FIN = r"\([a-zà-ü]{1,3}\)|\[[a-zà-ü]{1,3}\]"


def choisie(reglage="auto"):
    """Réglage « serveur.langue », sinon la langue du système ; l'anglais par défaut."""
    for v in (reglage, *(os.environ.get(k) or "" for k in ("LC_ALL", "LC_MESSAGES", "LANG"))):
        if str(v)[:2].lower() in LANGUES:
            return str(v)[:2].lower()
    return "en"


@functools.cache
def _catalogue(langue):
    if langue == "fr":
        return {}, []
    with open(os.path.join(DOSSIER, f"{langue}.json"), encoding="utf-8") as f:
        mots = json.load(f)
    modeles = []
    for k, v in mots.items():
        bouts = re.split(rf"(\{{\}}|{_FIN})", k)
        if len(bouts) > 1:
            motif = "".join("(.*?)" if b == "{}" else f"(?:{re.escape(b)}|{b[1:-1]})?" if re.fullmatch(_FIN, b) else re.escape(b) for b in bouts)
            poids = len(re.sub(r"[\W\d_]", "", "".join(bouts[::2])))
            modeles.append((poids, max(bouts[::2], key=len), re.compile(motif, re.S), v))
    return mots, sorted(modeles, key=lambda m: -m[0])


def _pluriel(langue, n, formes):
    m = re.search(r"\d+(?:[.,]\d+)?", re.sub(r"\s", "", n))
    x = float(m[0].replace(",", ".")) if m else 0
    i = (0 if x == 1 else 1 if x == 2 else 2 if 3 <= x % 100 <= 10 else 3) if langue == "ar" else (0 if x == 1 else 1)  # noqa: PLR2004 - règles des langues
    return formes[min(i, len(formes) - 1)].replace("#", n)


def _remplir(langue, v, args):
    suite = iter(args)
    return re.sub(r"\{(?:(\d+)(?:\|([^{}]*))?)?\}",
                  lambda m: _pluriel(langue, args[int(m[1])], m[2].split(";")) if m[2] else args[int(m[1])] if m[1] else next(suite, ""), v)


def _chercher(s, langue, niveau=0):
    mots, modeles = _catalogue(langue)
    if s in mots and "{" not in mots[s]:
        return mots[s]
    if niveau > 4 or not re.search(r"[^\W\d_]{2}|\d [^\W\d_]|n°\d", s):  # noqa: PLR2004 - garde-fou
        return None
    for poids, repere, motif, v in modeles:
        m = motif.fullmatch(s) if repere in s else None
        if m and (poids > 8 or all(re.match(r"[\d#«]", a) or not a.strip() for a in m.groups())):  # noqa: PLR2004 - modèle très court : valeurs chiffrées seulement
            return _remplir(langue, v, [_chercher(a, langue, niveau + 1) or a for a in m.groups()])
    for sep, entre in ((r"(?<=[.!?…]) ", " "), (" ; ", "؛ " if langue == "ar" else "; "), (" : ", ": "), (", ", "، " if langue == "ar" else ", ")):
        bouts = re.split(sep, s)
        if len(bouts) > 1:
            t = [_chercher(b, langue, niveau + 1) for b in bouts]
            if any(t):
                return entre.join(x or b for x, b in zip(t, bouts, strict=True))
    return None


def tr(texte, langue):
    """Traduit un texte, ligne par ligne. Ce qui n'est pas connu reste tel quel."""
    if langue == "fr":
        return texte

    def ligne(x):
        debut, coeur, fin = re.fullmatch(r"(\s*(?:[-#]+ )?)(.*?)(\s*)", x, re.S).groups()
        if coeur.startswith("| ") and coeur.endswith(" |"):  # tableau du rapport : une case à la fois
            return f"| {' | '.join(ligne(c) for c in coeur[2:-2].split(' | '))} |"
        return debut + (coeur and _chercher(re.sub(r"\s+", " ", coeur).replace("'", "’"), langue) or coeur) + fin
    return "\n".join(ligne(x) for x in texte.split("\n"))
