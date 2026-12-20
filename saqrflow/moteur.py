"""Règles d'exécution des étapes : options, vagues d'étapes simultanées, journal lisible malgré le parallélisme, tests instables.

Une étape sans option se joue comme avant : après la précédente, une seule fois, et son échec arrête le pipeline.
"""
import re
import tempfile
import threading

from . import agents, bilans, couverture, resultats

MAX_ESSAIS, MAX_DELAI, MAX_VAGUE = 5, 1440, 6
PAUSE_ESSAI = 5  # secondes avant un nouvel essai : le temps qu'un réseau ou un service revienne
ACCORD_HEURES = 12  # sans réponse passé ce délai, l'exécution est annulée
DECLENCHEURS = ("manuel", "commit", "planifie")  # dans l'ordre de la colonne « auto » des exécutions
MOTIF_BRANCHE = re.compile(r"[\w*][\w.*/+@#-]{0,199}")
BRANCHE = re.compile(r"[\w][\w./+@#-]{0,199}")


def options(e, rang):
    """Options d'une étape saisie, sans celles qui gardent leur valeur par défaut. ValueError si elles se contredisent."""
    ou = f"Étape {rang + 1}"
    o = {k: True for k in ("parallele", "facultative", "toujours", "approbation", "tests_exiges") if e.get(k)}
    for cle, maxi, nom in (("essais", MAX_ESSAIS, "nombre d'essais"), ("delai_min", MAX_DELAI, "délai en minutes"), ("couverture_min", 100, "couverture minimale en pourcentage")):
        brut = str(e.get(cle) or "").strip()
        if not brut:
            continue
        if not brut.isdecimal() or not 1 <= int(brut) <= maxi:
            raise ValueError(f"{ou} : {nom} entre 1 et {maxi}.")
        if cle != "essais" or int(brut) > 1:
            o[cle] = int(brut)
    niveau = str(e.get("niveau") or "")
    if niveau:
        if niveau not in bilans.NIVEAUX:
            raise ValueError(f"{ou} : niveau de tests attendu : {', '.join(bilans.NIVEAUX)}.")
        if e.get("type") != "tester":
            raise ValueError(f"{ou} : le niveau ne concerne qu'une étape de type Tests.")
        o["niveau"] = niveau
    for cle, nom, extension in (("rapports", "rapports de tests", ".xml"), ("preuves", "preuves", ""), ("couverture", "couverture", couverture.EXTENSIONS)):
        chemins = resultats.motifs(e.get(cle), f"{ou}, {nom}", extension)
        if chemins:
            o[cle] = chemins
    image = str(e.get("image") or "").strip()
    if image:
        if not agents.IMAGE.match(image):
            raise ValueError(f"{ou} : image Docker invalide.")
        o["image"] = image
    if o.get("couverture_min") and not o.get("couverture"):
        raise ValueError(f"{ou} : une couverture minimale demande le chemin du rapport de couverture.")
    o.update(_conditions(e, ou))
    if o.get("parallele") and rang == 0:
        raise ValueError(f"{ou} : la première étape n'a pas de précédente avec laquelle se jouer.")
    if o.get("approbation") and o.get("parallele"):
        raise ValueError(f"{ou} : une étape jouée en même temps que la précédente ne peut pas attendre son propre accord. Choisis l'un ou l'autre.")
    if o.get("approbation") and o.get("toujours"):
        raise ValueError(f"{ou} : une étape jouée même après un échec ne peut pas attendre un accord. Choisis l'un ou l'autre.")
    return o


def _conditions(e, ou):
    """Branches et déclencheurs d'une étape ; rien si elle se joue toujours."""
    branches, declencheurs = ([str(x).strip() for x in e.get(k) or []] for k in ("branches", "declencheurs"))
    for b in branches:
        if not MOTIF_BRANCHE.fullmatch(b):
            raise ValueError(f"{ou} : nom de branche invalide : {b[:80]}")
    if len(branches) > 10:
        raise ValueError(f"{ou} : 10 branches au plus.")
    if set(declencheurs) - set(DECLENCHEURS):
        raise ValueError(f"{ou} : déclencheurs attendus : manuel, commit ou planifie.")
    gardes = [d for d in DECLENCHEURS if d in declencheurs]
    return {**({"branches": branches} if branches else {}), **({"declencheurs": gardes} if gardes and len(gardes) < len(DECLENCHEURS) else {})}


def concernee(e, environnement, auto, nom_branche=None):
    """Cette étape se joue-t-elle ici ? Sans branche, seuls l'environnement et le déclencheur comptent."""
    return (e["actif"] and (not e["environnements"] or environnement in e["environnements"])
            and (not e.get("declencheurs") or DECLENCHEURS[int(auto)] in e["declencheurs"])
            and (nom_branche is None or not e.get("branches") or any(re.fullmatch(resultats.expression(m), nom_branche) for m in e["branches"])))


def vagues(etapes):
    """Étapes groupées : celles d'une même vague se jouent en même temps. À calculer sur le pipeline entier, avant de retirer
    les étapes inactives : sinon une étape rejoindrait une vague qui n'est pas la sienne."""
    groupes = []
    for e in etapes:
        if e.get("parallele") and groupes:
            groupes[-1].append(e)
        else:
            groupes.append([e])
    return groupes


def verifier_vagues(etapes):
    for v in vagues(etapes):
        if len(v) > MAX_VAGUE:
            raise ValueError(f"« {v[0]['nom']} » : {MAX_VAGUE} étapes au plus en même temps.")


def branche(nom):
    """Branche choisie pour un lancement ; jamais une option de git."""
    nom = str(nom or "").strip()
    if nom and (not BRANCHE.fullmatch(nom) or ".." in nom or nom.endswith((".lock", "/"))):
        raise ValueError(f"Nom de branche invalide : {nom[:80]}")
    return nom


class Sorties:
    """Journal d'une vague. La première étape s'écrit en direct ; les suivantes attendent leur tour dans un fichier temporaire,
    pour que leurs lignes ne se mélangent pas."""

    def __init__(self, nombre, ecrire, dossier, masquer=lambda t: t):
        self.masquer = masquer  # avant le disque : le tampon ne contient jamais un secret
        self.ecrire_final, self.verrou, self.tour, self.finies = ecrire, threading.Lock(), 0, set()
        self.tampons = [None] + [tempfile.TemporaryFile("w+", encoding="utf-8", dir=dossier) for _ in range(nombre - 1)]

    def ecrire(self, k, texte):
        with self.verrou:
            if k == self.tour:
                self.ecrire_final(texte)
            else:
                self.tampons[k].write(self.masquer(texte))

    def finir(self, k):
        with self.verrou:
            self.finies.add(k)
            while self.tour in self.finies and self.tour + 1 < len(self.tampons):
                self.tour += 1
                t = self.tampons[self.tour]
                t.seek(0)
                while bloc := t.read(1_000_000):
                    self.ecrire_final(bloc)

    def fermer(self):
        for t in self.tampons[1:]:
            t.close()


def tests_suivis(executions, maxi=20):
    """Tests qui ont échoué dans ces exécutions (de la plus récente à la plus ancienne) : [{nom, echecs, dernier, message, en_echec, instable}].

    « instable » : le même commit, sur le même environnement, l'a vu échouer puis réussir. Le code n'explique donc pas l'échec.
    Une exécution dont la liste d'échecs est tronquée, ou qui a joué moins de tests, ne prouve pas une réussite.
    """
    jouees = [x for x in executions if x["tests"]]
    suivis = {}
    for x in jouees:
        for t in x["tests"]["liste"]:
            s = suivis.setdefault(t["nom"], {"nom": t["nom"], "echecs": 0, "dernier": x["id"], "message": t["message"], "en_echec": False, "instable": False, "vus": []})
            if not s["vus"] or s["vus"][-1] is not x:
                s["echecs"] += 1
                s["vus"].append(x)
    derniere = {}
    for x in jouees:
        derniere.setdefault(x["environnement"], x["id"])
    for s in suivis.values():
        vus = s.pop("vus")
        rates = {x["id"] for x in vus}
        s["en_echec"] = any(derniere[x["environnement"]] == x["id"] for x in vus)
        s["instable"] = any(x["revision"] and y["id"] not in rates and (y["revision"], y["environnement"]) == (x["revision"], x["environnement"])
                            and y["tests"]["echecs"] == len(y["tests"]["liste"]) and y["tests"]["total"] >= x["tests"]["total"] for x in vus for y in jouees)
    return sorted(suivis.values(), key=lambda s: (not s["instable"], not s["en_echec"], -s["echecs"], s["nom"]))[:maxi]
