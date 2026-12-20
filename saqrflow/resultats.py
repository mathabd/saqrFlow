"""Résultats des tests, lus dans les rapports JUnit que les outils écrivent (Maven, Gradle, pytest, Vitest, Playwright, PHPUnit…).

Les rapports viennent du projet : ils sont lus en mémoire, sans entité XML, avec des tailles bornées, et jamais extraits sur le disque.
"""
import contextlib
import io
import math
import os
import re
import shlex
import tarfile
import xml.etree.ElementTree as ET

DOSSIERS = ("surefire-reports", "failsafe-reports", "test-results", "test-reports")
FICHIERS, OCTETS, TOTAL, LISTE = 3000, 5_000_000, 50_000_000, 50  # rapports lus, taille de chacun, de tous, échecs résumés
OCTETS_COUVERTURE = 20_000_000  # un rapport de couverture cite chaque ligne du code
SANS_INTERET = {".git", "node_modules", ".venv", "venv"}
CARGO_TEST = re.compile(r"\bcargo\s+(?:\+\S+\s+)?test\b")
MOTIF = re.compile(r"[\w.*?@+=/-]{1,200}")


def motifs(texte, nom, extension=""):
    """Chemins saisis, séparés par des espaces et relatifs au dossier de l'étape ; * et ** permis. ValueError si l'un en sort."""
    l = str(texte or "").split()
    for m in l:
        if not MOTIF.fullmatch(m) or m[0] in "/-" or ".." in m.split("/") or not m.endswith(extension):
            raise ValueError(f"{nom} : « {m[:80]} » n'est pas un chemin relatif{' de fichier ' + (extension if isinstance(extension, str) else ' ou '.join(extension)) if extension else ''}.")
    if len(l) > 10:
        raise ValueError(f"{nom} : 10 chemins au plus.")
    return " ".join(l)


def expression(motif, dossier=""):
    """Expression équivalente au motif, comprise à la fois par Python et par « grep -E »."""
    def fixe(t):
        return re.sub(r"([.+^$(){}|\[\]\\])", r"\\\1", t)
    r = fixe(dossier + "/") if dossier else ""
    for m in re.finditer(r"\*\*/|\*\*|\*|\?|[^*?]+", motif.removeprefix("./")):
        r += {"**/": "(.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(m[0]) or fixe(m[0])
    return r


def expressions(texte, dossier=""):
    return [expression(m, dossier) for m in (texte or "").split()]


def correspond(chemin, exprs):
    return any(re.fullmatch(x, chemin, re.I) for x in exprs)


def est_rapport(chemin):
    """Nom habituel d'un rapport (TEST-….xml, …junit….xml), ou fichier XML d'un dossier de rapports."""
    *dossiers, nom = chemin.replace(os.sep, "/").lower().split("/")
    return nom.endswith(".xml") and (nom.startswith("test-") or "junit" in nom or any(d in DOSSIERS for d in dossiers))


def recents(source, depuis_ns):
    """(chemin relatif, taille, date) des vrais fichiers écrits depuis l'instant donné, toujours dans le même ordre."""
    for racine, dossiers, noms in os.walk(source):
        dossiers[:] = sorted(d for d in dossiers if d not in SANS_INTERET)
        for nom in sorted(noms):
            chemin = os.path.join(racine, nom)
            with contextlib.suppress(FileNotFoundError):  # un processus de l'étape peut encore ranger derrière lui
                s = os.lstat(chemin)
                if os.path.isfile(chemin) and not os.path.islink(chemin) and s.st_mtime_ns > depuis_ns:
                    yield os.path.relpath(chemin, source).replace(os.sep, "/"), s.st_size, s.st_mtime_ns


def locaux(source, depuis_ns, exprs=(), couverture=False):
    """(chemin, contenu, date) des rapports écrits dans ce dossier depuis l'instant donné : un rapport déjà présent dans le dépôt n'est pas un résultat.
    « couverture » : seulement les chemins demandés, avec une taille plus grande."""
    n, total, maxi = 0, 0, OCTETS_COUVERTURE if couverture else OCTETS
    for chemin, taille, date in recents(source, depuis_ns):
        if taille <= maxi and (correspond(chemin, exprs) or (not couverture and est_rapport(chemin))):
            with open(os.path.join(source, chemin), "rb") as f:
                yield chemin, f.read(maxi), date
            n, total = n + 1, total + taille
            if n >= FICHIERS or total >= TOTAL:
                return


def archive(octets, maxi=OCTETS):
    """(chemin, contenu, date) des rapports d'une archive tar produite par un agent distant."""
    try:
        with tarfile.open(fileobj=io.BytesIO(octets)) as t:
            for m in t:
                if m.isfile() and m.size <= maxi:
                    yield m.name.removeprefix("./"), t.extractfile(m).read(), m.mtime
    except tarfile.TarError:
        return


def _trouver(marque, filtre=""):
    return f"find . -type d \\( -name .git -o -name node_modules \\) -prune -o -type f {filtre}-newer {marque} -print"


def commande_archive(marque, exprs=(), couverture=False):
    """Commande POSIX qui envoie sur sa sortie une archive des rapports plus récents que le fichier « marque »."""
    noms = "|".join([*([] if couverture else [f"/(TEST-[^/]*|[^/]*junit[^/]*)\\.xml$|/({'|'.join(DOSSIERS)})/.*\\.xml$"]), *(f"^\\./{x}$" for x in exprs)])
    filtre = f"-size -{OCTETS_COUVERTURE // 1024}k " if couverture else f"-name '*.xml' -size -{OCTETS // 1024}k "
    return (f"{_trouver(marque, filtre)} | grep -iE {shlex.quote(noms)} | head -n {FICHIERS} > {marque}.liste; "
            f"[ -s {marque}.liste ] && tar -cf - -T {marque}.liste | head -c {TOTAL}; true")


def commande_preuves(marque, exprs, nombre, octets):
    """Commande POSIX qui envoie une archive des preuves récentes, jusqu'au nombre de fichiers et à la taille donnés."""
    noms = "|".join(f"^\\./{x}$" for x in exprs)
    return (f"{_trouver(marque)} | grep -iE {shlex.quote(noms)} | head -n {nombre} | {{ t=0; while IFS= read -r f; do t=$((t + $(wc -c < \"$f\"))); "
            f"[ $t -le {octets} ] || break; printf '%s\\n' \"$f\"; done; }} > {marque}.preuves; [ -s {marque}.preuves ] && tar -cf - -T {marque}.preuves; true")


def xml_sur(octets, doctype=False):
    """Peut-on donner ce texte au lecteur XML ? Ni entité, ni déclaration interne, ni codage qui les cacherait (UTF-16)."""
    if b"\0" in octets or b"<!ENTITY" in octets:
        return False
    return b"<!DOCTYPE" not in octets or (doctype and not re.search(rb"<!DOCTYPE[^>]*\[", octets))


def cas(octets, masquer=lambda t: t):
    """Tests d'un rapport : [(nom, « reussi », « echec » ou « ignore », durée, message)]. Vide si le rapport est illisible ou douteux."""
    if not xml_sur(octets):
        return []
    try:
        racine = ET.fromstring(octets)  # noqa: S314 - ni DOCTYPE ni entité, taille bornée
    except ET.ParseError:
        return []
    r = []
    for t in racine.iter("testcase"):
        duree = 0.0
        with contextlib.suppress(ValueError):
            duree = float((t.get("time") or "0").replace(",", ""))
        rate = t.find("failure") if t.find("failure") is not None else t.find("error")
        nom = masquer(" › ".join(x for x in (t.get("classname"), t.get("name")) if x))[:300]
        message = masquer((rate.get("message") or (rate.text or "").strip().split("\n")[0]).strip())[:400] if rate is not None else ""
        r.append((nom, "echec" if rate is not None else "ignore" if t.find("skipped") is not None else "reussi", duree if math.isfinite(duree) and duree > 0 else 0.0, message))
    return r


def cas_cargo(lignes, masquer=lambda t: t):
    """Tests affichés par « cargo test », qui n'écrit pas de rapport : ni durée ni message, ils sont dans le journal."""
    r = [re.match(r"test (.+?) \.\.\. (ok|FAILED|ignored)\b", x) for x in lignes]
    return [(masquer(m[1])[:300], {"ok": "reussi", "FAILED": "echec"}.get(m[2], "ignore"), 0.0, "") for m in r if m]


def resumer(tests):
    """{total, reussis, echecs, ignores, duree, liste} ou None sans test. « liste » : les échecs."""
    if not tests:
        return None
    n = {k: sum(1 for t in tests if t[1] == k) for k in ("reussi", "echec", "ignore")}
    return {"total": len(tests), "reussis": n["reussi"], "echecs": n["echec"], "ignores": n["ignore"], "duree": round(sum(t[2] for t in tests), 2),
            "liste": [{"nom": t[0], "message": t[3]} for t in tests if t[1] == "echec"][:LISTE]}


def lire(rapports, masquer=lambda t: t):
    """Résumé de plusieurs rapports, ou None si aucun test n'a été trouvé."""
    return resumer([t for octets in rapports for t in cas(octets, masquer)])
