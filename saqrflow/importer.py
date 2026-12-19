"""Import de projets locaux : crée le projet et propose son pipeline, « à valider ». Rien n'est exécuté.

Relançable sans risque : un projet déjà présent (même archivé) n'est pas recréé ; seule l'adresse de son dépôt Git est ajoutée si elle manque.
"""
import os

from . import decouverte


def connus(app):
    """Dossiers déjà importés, archives comprises."""
    return {os.path.realpath(p["dossier"]) for p in app.base.tous("SELECT dossier FROM projets WHERE dossier != ''")}


def importer_un(app, u, dossier):
    """Importe un projet : {statut, cle, message}. statut : present, importe, sans_pipeline."""
    chemin = app.valider_dossier(u, dossier)
    if not decouverte.dans_un_depot(chemin):
        raise ValueError("Ce dossier n'est pas un dépôt Git : il n'est pas importé.")
    git = decouverte.infos_git(chemin)
    if chemin in connus(app):
        ancien = next((p for p in app.projets.visibles(u) if p["dossier"] and os.path.realpath(p["dossier"]) == chemin), None)
        if ancien and not ancien["depot"] and git["depot"]:
            app.projets.modifier(u, ancien["cle"], {"depot": git["depot"]})
            return {"statut": "present", "cle": ancien["cle"], "message": "déjà présent, adresse du dépôt Git ajoutée"}
        return {"statut": "present", "cle": "", "message": "déjà présent, inchangé"}
    p = app.creer_projet(u, {"nom": os.path.basename(chemin), "description": decouverte.resume(chemin), "dossier": chemin, "depot": git["depot"], "branche": git["branche"]})
    r = {"statut": "sans_pipeline", "cle": p["cle"]}
    try:
        composants = app.pipelines.detecter(u, p["cle"])["composants"]
        if not composants:
            return {**r, "message": "importé, aucune technologie reconnue"}
        app.pipelines.proposer(u, p["cle"], composants)
    except (ValueError, RuntimeError, OSError) as e:
        return {**r, "message": f"importé, sans pipeline : {str(e)[:300]}"}
    app.auto.preparer(u, p)
    return {**r, "statut": "importe", "message": "importé, pipeline à valider : " + ", ".join(dict.fromkeys(c["modele"] for c in composants))}


def importer(app, u, espace, simulation=False):
    """Tous les projets Git du dossier, un par un : (chemin relatif, résultat)."""
    base = os.path.realpath(os.path.expanduser(espace))
    if not os.path.isdir(base):
        raise ValueError(f"Dossier introuvable : {espace}")
    for p in decouverte.analyser(base, connus(app))["projets"]:
        nom = p["relatif"] or p["nom"]
        if not p["git"] and not p["importe"]:
            yield nom, "ignoré : pas de dépôt Git"
        elif simulation and not p["importe"]:
            yield nom, "serait importé"
        else:
            yield nom, importer_un(app, u, p["chemin"])["message"]
