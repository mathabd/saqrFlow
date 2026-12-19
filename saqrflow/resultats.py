"""Résultats des tests, lus dans les rapports JUnit que les outils écrivent (Maven, Gradle, pytest, Vitest, PHPUnit…).

Les rapports viennent du projet : ils sont lus en mémoire, sans entité XML, avec des tailles bornées, et jamais extraits sur le disque.
"""
import contextlib
import io
import os
import tarfile
import xml.etree.ElementTree as ET

DOSSIERS = ("surefire-reports", "failsafe-reports", "test-results", "test-reports")
FICHIERS, OCTETS, LISTE = 300, 5_000_000, 50
SANS_INTERET = {".git", "node_modules", ".venv", "venv"}


def est_rapport(chemin):
    """Nom habituel d'un rapport (TEST-….xml, …junit….xml), ou fichier XML d'un dossier de rapports."""
    *dossiers, nom = chemin.replace(os.sep, "/").lower().split("/")
    return nom.endswith(".xml") and (nom.startswith("test-") or "junit" in nom or any(d in DOSSIERS for d in dossiers))


def locaux(source, depuis_ns):
    """Rapports écrits dans ce dossier depuis l'instant donné : un rapport déjà présent dans le dépôt n'est pas un résultat."""
    n = 0
    for racine, dossiers, noms in os.walk(source):
        dossiers[:] = [d for d in dossiers if d not in SANS_INTERET]
        for nom in noms:
            chemin = os.path.join(racine, nom)
            if n >= FICHIERS or not est_rapport(os.path.relpath(chemin, source)) or os.path.islink(chemin):
                continue
            s = os.stat(chemin)
            if s.st_mtime_ns > depuis_ns and s.st_size <= OCTETS:
                n += 1
                with open(chemin, "rb") as f:
                    yield f.read()


def archive(octets):
    """Rapports d'une archive tar produite par un agent distant."""
    try:
        with tarfile.open(fileobj=io.BytesIO(octets)) as t:
            for m in t:
                if m.isfile() and m.size <= OCTETS:
                    yield t.extractfile(m).read()
    except tarfile.TarError:
        return


def commande_archive(marque):
    """Commande POSIX qui envoie sur sa sortie une archive des rapports plus récents que le fichier « marque »."""
    noms = f"/(TEST-[^/]*|[^/]*junit[^/]*)\\.xml$|/({'|'.join(DOSSIERS)})/.*\\.xml$"
    return (f"find . -type d \\( -name .git -o -name node_modules \\) -prune -o -type f -name '*.xml' -size -{OCTETS // 1024}k -newer {marque} -print "
            f"| grep -iE '{noms}' | head -n {FICHIERS} > {marque}.liste; [ -s {marque}.liste ] && tar -cf - -T {marque}.liste; true")


def lire(rapports, masquer=lambda t: t):
    """{total, reussis, echecs, ignores, duree, liste} ou None si aucun test n'a été trouvé. « liste » : les échecs."""
    r = {"total": 0, "reussis": 0, "echecs": 0, "ignores": 0, "duree": 0.0, "liste": []}
    for octets in rapports:
        if b"<!DOCTYPE" in octets or b"<!ENTITY" in octets:
            continue
        try:
            racine = ET.fromstring(octets)  # noqa: S314 - ni DOCTYPE ni entité, taille bornée
        except ET.ParseError:
            continue
        for t in racine.iter("testcase"):
            r["total"] += 1
            with contextlib.suppress(ValueError):
                r["duree"] += float((t.get("time") or "0").replace(",", ""))
            rate = t.find("failure") if t.find("failure") is not None else t.find("error")
            if rate is not None:
                r["echecs"] += 1
                if len(r["liste"]) < LISTE:
                    message = (rate.get("message") or (rate.text or "").strip().split("\n")[0]).strip()
                    r["liste"].append({"nom": masquer(" › ".join(x for x in (t.get("classname"), t.get("name")) if x))[:300], "message": masquer(message)[:400]})
            elif t.find("skipped") is not None:
                r["ignores"] += 1
    r["reussis"] = r["total"] - r["echecs"] - r["ignores"]
    r["duree"] = round(r["duree"], 2)
    return r if r["total"] else None
