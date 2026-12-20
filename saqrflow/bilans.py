"""Bilan des tests d'une exécution : quels résultats viennent de quelle étape, et lesquels doivent arrêter le pipeline.

Les rapports sont relevés après chaque vague d'étapes : deux étapes qui écrivent le même fichier gardent chacune leurs résultats.
"""
import gzip
import hashlib
import json

from . import couverture, resultats

NIVEAUX = ("unitaires", "integration", "fonctionnels", "e2e")
DETAIL = 20_000  # tests gardés dans le détail d'une exécution
COMPTES = ("total", "reussis", "echecs", "ignores", "duree")


class Collecte:
    def __init__(self, session, etapes, masquer, ecrire):
        self.session, self.masquer, self.ecrire = session, masquer, ecrire
        self.exprs = {s["id"]: resultats.expressions(s.get("rapports"), s["dossier"]) for s in etapes}
        self.couverts, self.vus_c = {}, {}  # id d'étape : couverture ; rapports déjà comptés
        self.vus, self.tests, self.prevenu = {}, [], False  # tests : [(étape ou None, tests)], dans l'ordre des vagues

    def relever(self, etapes, journaux=None):
        """Rapports écrits pendant cette vague, ou à défaut résultats lus dans le journal. Renvoie {id d'étape: résumé}."""
        rapports, complet = self.session.rapports([x for l in self.exprs.values() for x in l])
        if not complet and not self.prevenu:
            self.prevenu = True
            self.ecrire("\nRapports de tests trop nombreux ou trop gros : le compte des tests est incomplet\n")
        par_etape = {}
        for chemin, octets, date in rapports:
            marque = (date, hashlib.sha256(octets).digest())
            if self.vus.get(chemin) != marque:  # déjà relevé après une vague précédente
                self.vus[chemin] = marque
                s = self._auteur(chemin, etapes)
                par_etape.setdefault(s and s["id"], (s, []))[1].extend(resultats.cas(octets, self.masquer))
        for s in etapes:
            if s["id"] not in par_etape and (journaux or {}).get(s["id"]):
                par_etape[s["id"]] = (s, resultats.cas_cargo(journaux[s["id"]], self.masquer))
        self.tests += par_etape.values()
        return {i: resultats.resumer(t) for i, (_s, t) in par_etape.items()}

    def couvrir(self, etapes):
        """Couverture écrite pendant cette vague par les étapes qui en déclarent une. Renvoie {id d'étape: résumé}."""
        exprs = {s["id"]: resultats.expressions(s["couverture"], s["dossier"]) for s in etapes if s.get("couverture")}
        if not exprs:
            return {}
        rapports, complet = self.session.rapports([x for l in exprs.values() for x in l], True)
        if not complet:
            self.ecrire("\nRapports de couverture trop nombreux ou trop gros : le calcul est incomplet\n")
        neufs = []
        for chemin, octets, date in rapports:
            marque = (date, hashlib.sha256(octets).digest())
            if self.vus_c.get(chemin) != marque:
                self.vus_c[chemin] = marque
                neufs.append((chemin, octets))
        r = {i: couverture.resumer([o for chemin, o in neufs if resultats.correspond(chemin, l)]) for i, l in exprs.items()}
        r = {i: c for i, c in r.items() if c}
        self.couverts.update(r)
        return r

    def _auteur(self, chemin, etapes):
        """Étape qui a écrit ce rapport, ou None si plusieurs étapes simultanées ont pu le faire."""
        if len(etapes) == 1:
            return etapes[0]
        declarees = [s for s in etapes if resultats.correspond(chemin, self.exprs[s["id"]])]
        if declarees:
            return declarees[0]
        possibles = [s for s in etapes if s["type"] == "tester" and not self.exprs[s["id"]]]
        if len(possibles) > 1:  # projet mixte : le dossier le plus précis
            dedans = [s for s in possibles if not s["dossier"] or chemin.startswith(s["dossier"] + "/")]
            precis = max((len(s["dossier"]) for s in dedans), default=0)
            possibles = [s for s in dedans if len(s["dossier"]) == precis]
        return possibles[0] if len(possibles) == 1 else None

    def resume(self):
        """Résumé de l'exécution, avec une ligne par étape, ou None sans test."""
        r = resultats.resumer([t for _s, l in self.tests for t in l])
        if r:
            r["etapes"] = [{"id": s["id"] if s else "", "nom": s["nom"] if s else "", "niveau": s.get("niveau", "") if s else "", **{k: b[k] for k in COMPTES}}
                           for s, l in self.tests if (b := resultats.resumer(l))]
        return r

    def ecrire_detail(self, chemin):
        """Tous les tests, dans un fichier compressé à côté du journal."""
        reste, etapes = DETAIL, []
        for s, l in self.tests:
            if l:
                # Les échecs d'abord : si la liste est coupée, ce sont eux qu'il faut garder.
                etapes.append({"nom": s["nom"] if s else "", "tests": sorted(l, key=lambda t: t[1] != "echec")[:reste]})
                reste -= len(etapes[-1]["tests"])
        with gzip.open(chemin, "wt", encoding="utf-8") as f:
            json.dump({"etapes": etapes, "complet": reste > 0 and not self.prevenu}, f, ensure_ascii=False)


def lire_detail(chemin):
    try:
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"etapes": [], "complet": True}


def refus(etape, resume):
    """Pourquoi les tests de cette étape doivent la faire échouer alors que sa commande a réussi, ou chaîne vide."""
    if not etape.get("tests_exiges"):
        return ""
    if not resume or resume["total"] == resume["ignores"]:
        return "aucun test joué"
    return f"{resume['echecs']} test(s) en échec" if resume["echecs"] else ""
