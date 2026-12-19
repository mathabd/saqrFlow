"""Journaux des applications : niveau de chaque ligne et comptage au fil de l'eau.

Les mêmes règles sont appliquées par la page (tableau/journal.js) : un compte annoncé dans la liste se retrouve à la lecture.
"""
import os
import re
import threading
import time

ERREUR = re.compile(r"\b(?:error|erreur|fatal|panic|exception|traceback|critical|severe|failed|failure)\b|échec|^npm ERR!|\bERR_[A-Z]", re.I)
COMPTES = r"(?:errors?|erreurs?|failures?|failed|échecs?|warnings?|avertissements?)"
SANS = re.compile(rf"\b(?:0|no|aucune?|sans) {COMPTES}|\b{COMPTES}\s?[:=]\s?0\b", re.I)  # « 0 errors » n'est pas une erreur
ALERTE = re.compile(r"\b(?:warn|warnings?|avertissements?|deprecated|attention)\b", re.I)
# Notes de Node.js à ses développeurs (fonction bientôt remplacée, mode d'emploi) : lisibles, mais il n'y a rien à surveiller.
NOTE = re.compile(r"^\(node:\d+\) (?:\[DEP\d+\] )?DeprecationWarning:|^\(Use `[^`]*--trace-(?:deprecation|warnings)\b")
DIT = re.compile(r'\blevel"?\s?[=:]\s?"?([a-z]+)', re.I)  # journaux structurés : level=error, "level":"info"
CALME = re.compile(r"\b(?:INFO|DEBUG|TRACE|NOTICE|LOG)\b")
HEURE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z ?")
REPERES = ("$ ", "▶ ", "◀ ", "Résultat : ", "Tests : ")  # écrits par SaqrFlow, pas par l'application
GARDES = 5  # lancements locaux gardés par projet


def horodater(ligne):
    t = time.time()
    return f"{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(t))}.{int(t * 1000) % 1000:03d}Z {ligne}"


def niveau(ligne):
    """« ko », « att » ou vide. Un niveau écrit par l'application l'emporte sur les mots du message."""
    m = DIT.search(ligne)
    if m:
        n = m.group(1).lower()
        return "ko" if n in ("error", "err", "fatal", "panic", "critical") else "att" if n in ("warn", "warning") else ""
    if CALME.search(ligne[:60]) or NOTE.search(ligne):
        return ""
    ligne = SANS.sub("", ligne)
    if ERREUR.search(ligne):
        return "ko"
    return "att" if ALERTE.search(ligne) else ""


def compter(texte):
    erreurs = alertes = 0
    for brute in texte.splitlines():
        ligne = HEURE.sub("", brute)
        n = "" if ligne.startswith(REPERES) else niveau(ligne)
        erreurs += n == "ko"
        alertes += n == "att"
    return erreurs, alertes


class Compteur:
    """Erreurs et avertissements d'un fichier qui grandit : seule la suite est relue."""

    def __init__(self):
        self.vus, self.verrou = {}, threading.Lock()

    def lire(self, chemin):
        with self.verrou:
            try:
                taille = os.path.getsize(chemin)
                lu, e, a = self.vus.get(chemin, (0, 0, 0))
                if taille < lu:
                    lu = e = a = 0
                if taille > lu:
                    with open(chemin, "rb") as f:
                        f.seek(lu)
                        bloc = f.read(taille - lu)
                    entier = bloc[:bloc.rfind(b"\n") + 1]  # une ligne en cours d'écriture attend la lecture suivante
                    de, da = compter(entier.decode("utf-8", "replace"))
                    lu, e, a = lu + len(entier), e + de, a + da
                self.vus[chemin] = (lu, e, a)
            except FileNotFoundError:
                self.vus.pop(chemin, None)
                return {"erreurs": 0, "alertes": 0}
            return {"erreurs": e, "alertes": a}
