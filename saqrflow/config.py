"""Réglages de SaqrFlow : valeurs par défaut, fichier saqrflow.toml du dossier de données, variables d'environnement.

Ordre de priorité : variable SAQRFLOW_* > saqrflow.toml > valeur par défaut.
Rien ici ne dépend d'une machine précise : chemins, adresses et noms viennent des réglages.
"""
import copy
import os
import platform
import tomllib

DEFAUTS = {
    "serveur": {
        "ecoute": "127.0.0.1",       # 0.0.0.0 pour un accès depuis le réseau (derrière un proxy HTTPS)
        "port": 8790,
        "hotes": "",                 # noms acceptés en plus de 127.0.0.1 et localhost, séparés par des espaces
        "https": False,              # vrai derrière un proxy HTTPS : cookie « Secure »
        "session_heures": 12,
        "langue": "auto",            # console, notifications et rapport : auto (système), fr, en, ar ; la page suit chaque navigateur
    },
    "projets": {
        "espace": "",                # dossier des projets locaux proposés à l'import ; vide : aucun
        "echeance_proche_jours": 3,  # une tâche due dans ce délai déclenche une alerte
        "github_minutes": 10,        # reprise des tickets GitHub dans les tâches : intervalle, en minutes
    },
    "pipelines": {
        "agent_defaut": "local",
        "delai_etape_min": 60,       # durée maximale d'une étape
        "executions_gardees": 50,    # exécutions gardées par projet (journaux et artefacts)
        "tests_jours": 365,          # durée de l'historique des tests, gardé après l'effacement des exécutions
        "paralleles": 2,             # exécutions simultanées sur l'hôte
        "local_pour_tous": False,    # l'agent local exécute sur l'hôte : réservé aux administrateurs sauf si vrai
    },
    "integrations": {
        "github": "auto",            # reprise des tickets GitHub dans les tâches avec « gh » : auto, oui, non
        "docker": "auto",            # page Docker de l'hôte : auto, oui, non
        "notifications": "auto",     # notifications du bureau de la machine de SaqrFlow (notify-send) : auto, oui, non
    },
}


def dossier_donnees():
    """Dossier des données de l'utilisateur, selon le système (remplaçable par SAQRFLOW_DONNEES)."""
    if os.environ.get("SAQRFLOW_DONNEES"):
        return os.path.abspath(os.path.expanduser(os.environ["SAQRFLOW_DONNEES"]))
    s = platform.system()
    if s == "Windows":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "SaqrFlow")
    if s == "Darwin":
        return os.path.expanduser("~/Library/Application Support/SaqrFlow")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "saqrflow")


def _fusion(base, plus):
    for k, v in plus.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _fusion(base[k], v)
        else:
            base[k] = v
    return base


def _convertir(valeur, modele):
    if isinstance(modele, bool):
        return str(valeur).strip().lower() in ("1", "oui", "vrai", "true", "yes", "on")
    if isinstance(modele, int):
        return int(valeur)
    return str(valeur)


def lire(dossier=None):
    """Réglages complets. Une erreur dans le fichier est remontée avec son emplacement."""
    d = dossier or dossier_donnees()
    r = copy.deepcopy(DEFAUTS)
    chemin = os.path.join(d, "saqrflow.toml")
    if os.path.exists(chemin):
        with open(chemin, "rb") as f:
            try:
                _fusion(r, tomllib.load(f))
            except tomllib.TOMLDecodeError as e:
                raise ValueError(f"{chemin} : {e}") from e
    for section, valeurs in DEFAUTS.items():
        for cle, modele in valeurs.items():
            v = os.environ.get(f"SAQRFLOW_{section}_{cle}".upper())
            if v is not None:
                r[section][cle] = _convertir(v, modele)
    r["donnees"] = d
    return r


def actif(valeur, present):
    """Intégration : « oui » force, « non » coupe, « auto » suit la présence de l'outil."""
    v = str(valeur).lower()
    return present if v == "auto" else v in ("oui", "true", "1", "vrai", "yes", "on")


EXEMPLE = """# Réglages de SaqrFlow. Toutes les lignes sont facultatives : sans elles, les valeurs par défaut s'appliquent.

[serveur]
ecoute = "127.0.0.1"   # "0.0.0.0" pour un accès depuis le réseau, derrière un proxy HTTPS
port = 8790
hotes = ""             # noms acceptés, ex. "saqrflow.maison.lan"
https = false          # true derrière un proxy HTTPS
langue = "auto"        # console et notifications : auto, fr, en, ar

[projets]
espace = ""            # dossier de tes projets locaux, ex. "~/projets"
echeance_proche_jours = 3
github_minutes = 10    # reprise des tickets GitHub dans les tâches

[pipelines]
agent_defaut = "local"
delai_etape_min = 60
executions_gardees = 50
tests_jours = 365      # historique des tests
paralleles = 2
local_pour_tous = false # true : les membres peuvent aussi utiliser l'agent local

[integrations]
docker = "auto"
notifications = "auto" # bureau de la machine de SaqrFlow : échec, retour au vert, accord attendu
"""

EXEMPLE_EN = """# SaqrFlow settings. Every line is optional: without it, the default value applies.

[serveur]              # web server
ecoute = "127.0.0.1"   # listening address; "0.0.0.0" for network access, behind an HTTPS proxy
port = 8790
hotes = ""             # accepted host names, e.g. "saqrflow.home.lan"
https = false          # true behind an HTTPS proxy
langue = "auto"        # console and notifications: auto, fr, en, ar

[projets]              # projects
espace = ""            # folder holding your local projects, e.g. "~/projects"
echeance_proche_jours = 3  # days before a due date triggers an alert
github_minutes = 10    # minutes between two readings of GitHub issues

[pipelines]
agent_defaut = "local"
delai_etape_min = 60   # time limit of a step, in minutes
executions_gardees = 50 # runs kept per project
paralleles = 2         # runs at the same time
local_pour_tous = false # true: members may use the local agent too

[integrations]         # auto, yes, no
docker = "auto"
notifications = "auto" # desktop of the SaqrFlow machine: failure, back to green, approval awaited
"""
