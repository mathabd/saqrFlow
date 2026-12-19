"""Commandes de SaqrFlow : python -m saqrflow [demarrer | config | premier-compte ID | mot-de-passe ID | importer DOSSIER | version].

En anglais : start, first-account, password, import.

- demarrer (par défaut) : lance le serveur web ; la première visite depuis la machine crée le compte administrateur.
- config : affiche le dossier des données et crée un saqrflow.toml commenté s'il n'existe pas.
- premier-compte : crée le compte administrateur depuis la console (Docker, serveur distant, derrière un proxy).
- mot-de-passe : nouveau mot de passe pour un compte, depuis la machine qui héberge SaqrFlow (compte perdu, admin bloqué).
- importer : ajoute tous les projets Git d'un dossier et propose leurs pipelines, à valider ensuite dans la page.
"""
import argparse
import getpass
import os
import sys

from . import VERSION, config, langue

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def dire(texte):
    """Dans la langue de la console."""
    return langue.tr(texte, langue.choisie(config.lire()["serveur"]["langue"]))


def demarrer():
    sys.path.insert(0, os.path.join(RACINE, "tableau"))
    import serveur  # noqa: PLC0415 - le serveur ne se charge que pour cette commande

    serveur.main()


def montrer_config():
    r = config.lire()
    chemin = os.path.join(r["donnees"], "saqrflow.toml")
    os.makedirs(r["donnees"], exist_ok=True)
    if not os.path.exists(chemin):
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(config.EXEMPLE if langue.choisie(config.lire()["serveur"]["langue"]) == "fr" else config.EXEMPLE_EN)
        print(dire(f"Réglages d'exemple créés : {chemin}"))
    print(dire(f"Données : {r['donnees']}\nRéglages : {chemin}\nAdresse : http://{r['serveur']['ecoute']}:{r['serveur']['port']}"))


def _demander_mot():
    mot = getpass.getpass(dire("Mot de passe (10 caractères au moins) : "))
    if mot != getpass.getpass(dire("Encore une fois : ")):
        raise SystemExit(dire("Les deux mots de passe sont différents."))
    return mot


def _comptes(creer=False):
    from .base import Base  # noqa: PLC0415
    from .comptes import Comptes  # noqa: PLC0415

    r = config.lire()
    chemin = os.path.join(r["donnees"], "saqrflow.db")
    if not creer and not os.path.exists(chemin):
        raise SystemExit(dire(f"Pas de base SaqrFlow dans {r['donnees']} (SAQRFLOW_DONNEES ?)."))
    os.makedirs(r["donnees"], exist_ok=True)
    b = Base(chemin)
    return b, Comptes(b, int(r["serveur"]["session_heures"]))


def premier_compte(identifiant, nom):
    b, c = _comptes(creer=True)
    try:
        if not c.vide():
            raise SystemExit(dire("Un compte existe déjà : utilise la page d'administration, ou « mot-de-passe » pour reprendre la main."))
        try:
            c.creer(identifiant, nom or identifiant, _demander_mot(), "admin", {"id": None, "identifiant": "console de l'hôte"})
        except ValueError as e:
            raise SystemExit(dire(str(e))) from e
        print(dire(f"Compte administrateur « {identifiant} » créé. Connecte-toi sur la page de SaqrFlow."))
    finally:
        b.fermer()


def nouveau_mot(identifiant):
    b, c = _comptes()
    try:
        u = b.un("SELECT id FROM utilisateurs WHERE identifiant = ?", identifiant)
        if not u:
            raise SystemExit(dire(f"Aucun compte « {identifiant} »."))
        mot = _demander_mot()
        try:
            c.changer_mot(u["id"], mot, {"id": None, "identifiant": "console de l'hôte"})
        except ValueError as e:
            raise SystemExit(dire(str(e))) from e
        print(dire("Mot de passe changé ; les sessions ouvertes de ce compte sont fermées."))
    finally:
        b.fermer()


def importer_projets(espace, identifiant, simulation):
    from .api import App  # noqa: PLC0415
    from .importer import importer  # noqa: PLC0415

    r = config.lire()
    if not os.path.exists(os.path.join(r["donnees"], "saqrflow.db")):
        raise SystemExit(dire(f"Pas de base SaqrFlow dans {r['donnees']} : crée d'abord le compte administrateur."))
    app = App(r, reprise=False)
    try:
        admins = app.base.tous("SELECT * FROM utilisateurs WHERE role = 'admin' AND statut = 'actif' ORDER BY id")
        u = next((a for a in admins if identifiant in ("", a["identifiant"])), None)
        if not u:
            raise SystemExit(dire(f"Aucun administrateur actif{f' « {identifiant} »' if identifiant else ''} : il sera responsable des projets importés."))
        try:
            for nom, resultat in importer(app, u, espace, simulation):
                print(f"{nom:<28} {dire(resultat)}", flush=True)
        except ValueError as e:
            raise SystemExit(dire(str(e))) from e
    finally:
        app.base.fermer()


def main(argv=None):
    p = argparse.ArgumentParser(prog="saqrflow", description=dire("Projets, tâches et pipelines CI/CD."))
    s = p.add_subparsers(dest="commande")
    s.add_parser("demarrer", aliases=["start"], help=dire("lance le serveur web (par défaut)"))
    s.add_parser("config", help=dire("dossier des données et fichier de réglages"))
    pc = s.add_parser("premier-compte", aliases=["first-account"], help=dire("crée le compte administrateur depuis la console"))
    pc.add_argument("identifiant")
    pc.add_argument("--nom", "--name", default="")
    m = s.add_parser("mot-de-passe", aliases=["password"], help=dire("nouveau mot de passe pour un compte, depuis cette machine"))
    m.add_argument("identifiant")
    i = s.add_parser("importer", aliases=["import"], help=dire("ajoute tous les projets Git d'un dossier, pipelines à valider"))
    i.add_argument("espace")
    i.add_argument("--compte", "--account", default="", help=dire("administrateur responsable des projets (par défaut : le premier)"))
    i.add_argument("--simulation", "--dry-run", action="store_true", help=dire("montre ce qui serait importé"))
    s.add_parser("version")
    a = p.parse_args(argv)
    if a.commande == "config":
        montrer_config()
    elif a.commande in ("premier-compte", "first-account"):
        premier_compte(a.identifiant, a.nom)
    elif a.commande in ("mot-de-passe", "password"):
        nouveau_mot(a.identifiant)
    elif a.commande in ("importer", "import"):
        importer_projets(a.espace, a.compte, a.simulation)
    elif a.commande == "version":
        print(f"SaqrFlow {VERSION}")
    else:
        demarrer()


if __name__ == "__main__":
    main()
