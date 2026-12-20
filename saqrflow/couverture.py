"""Couverture de code : part des lignes jouées par les tests, lue dans les rapports LCOV, Cobertura et JaCoCo.

Ces rapports viennent du projet : mêmes précautions que pour les résultats de tests. Un nouveau format s'ajoute dans « lignes ».
"""
import contextlib
import io
import xml.etree.ElementTree as ET

from . import resultats

EXTENSIONS = (".xml", ".info")


def _lcov(octets):
    fichiers, courant = {}, None
    for ligne in octets.decode("utf-8", "replace").splitlines():
        cle, _, v = ligne.strip().partition(":")
        if cle == "SF":
            courant = fichiers.setdefault(v, {})
        elif cle == "DA" and courant is not None:
            n, _, reste = v.partition(",")
            with contextlib.suppress(ValueError):
                courant[int(n)] = courant.get(int(n), False) or int(reste.split(",")[0]) > 0
    return fichiers


def _xml(octets):
    """Cobertura : class[filename]/lines/line[number, hits]. JaCoCo : package/sourcefile/line[nr, ci]. Lu au fil de l'eau."""
    fichiers, module, paquet = {}, "", ""
    for moment, e in ET.iterparse(io.BytesIO(octets), events=("start", "end")):  # noqa: S314 - vérifié par « lignes », taille bornée
        if moment == "start":
            module, paquet = e.get("name", "") if e.tag == "group" else module, e.get("name", "") if e.tag == "package" else paquet
            continue
        if e.tag == "sourcefile":
            nom, numero, compte = (module, paquet, e.get("name")), "nr", "ci"
        elif e.tag == "class":
            nom, numero, compte = e.get("filename"), "number", "hits"
        else:
            continue
        for l in e.iter("line") if nom else ():
            with contextlib.suppress(TypeError, ValueError):
                n, joue = int(l.get(numero)), int(l.get(compte)) > 0
                f = fichiers.setdefault(nom, {})
                f[n] = f.get(n, False) or joue  # une ligne citée deux fois (méthode, classe interne) ne compte qu'une fois
        e.clear()
    return fichiers


def lignes(octets):
    """(lignes couvertes, lignes mesurées) d'un rapport ; (0, 0) s'il est illisible ou douteux."""
    try:
        if not octets.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<"):
            fichiers = _lcov(octets)
        else:  # JaCoCo et Cobertura nomment une DTD : elle n'est jamais chargée
            fichiers = _xml(octets) if resultats.xml_sur(octets, doctype=True) else {}
    except (ET.ParseError, LookupError, ValueError):
        return 0, 0
    return sum(sum(f.values()) for f in fichiers.values()), sum(map(len, fichiers.values()))


def resumer(rapports):
    """{couvertes, lignes, taux} de plusieurs rapports, un par module, ou None sans ligne mesurée. Le taux est arrondi vers le bas."""
    comptes = [lignes(o) for o in rapports]
    couvertes, total = sum(c for c, _ in comptes), sum(t for _, t in comptes)
    return {"couvertes": couvertes, "lignes": total, "taux": 100 * couvertes // total} if total else None


def refus(etape, resume):
    """Pourquoi la couverture de cette étape doit la faire échouer, ou chaîne vide."""
    mini = etape.get("couverture_min")
    if not mini:
        return ""
    if not resume:
        return "aucune couverture trouvée"
    return f"{resume['taux']} % de lignes couvertes, {mini} % exigés" if resume["taux"] < mini else ""
