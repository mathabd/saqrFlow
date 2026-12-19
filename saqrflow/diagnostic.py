"""Pistes pour comprendre un échec, d'après la fin du journal. Ce sont des pistes : le journal fait foi."""
import re

REGLES = (
    (r"(?:^|[ :/])([\w.+-]+): (?:command )?not found|([\w.+-]+)\s*: commande introuvable|impossible de lancer la commande.*'([^']+)'", "L'outil « {} » est absent de l'agent", "Installe-le sur l'agent, ou choisis un agent Docker dont l'image le contient (onglet Environnements)."),
    (r"Missing script: \"?([\w:-]+)", "Le script « {} » n'existe pas dans package.json", "Corrige le nom dans l'étape du pipeline, ou ajoute le script au projet."),
    (r"npm ci.*can only install|package\.json and package-lock\.json.*(?:in sync|not in sync)|lockfile.*(?:out of date|not up to date)", "Le fichier de verrouillage ne correspond plus à package.json", "Relance l'installation en local, puis enregistre le fichier de verrouillage dans Git."),
    (r"the lock file .*needs to be updated but --locked", "Cargo.lock n'est pas à jour", "Lance « cargo build » en local, puis enregistre Cargo.lock dans Git."),
    (r"(?:Cannot find module|ModuleNotFoundError: No module named) ['\"]([^'\"]+)", "Le module « {} » est introuvable", "Ajoute-le aux dépendances du projet, ou vérifie que l'étape d'installation passe avant."),
    (r"EADDRINUSE.*?(\d{2,5})|[Pp]ort (\d{2,5}) (?:is )?already in use|Address already in use|Adresse déjà utilisée", "Un port est déjà utilisé", "Arrête le programme qui l'occupe, ou change le port dans les variables de l'environnement."),
    (r"ECONNREFUSED|Connection refused|Connexion refusée|could not connect to server", "Un service attendu ne répond pas", "Base de données, cache ou API : démarre-le avant les tests, ou corrige son adresse dans les variables."),
    (r"(?:Could not resolve host|Temporary failure in name resolution|ENOTFOUND)", "Une adresse réseau est introuvable", "Vérifie la connexion de l'agent et l'adresse demandée."),
    (r"release version (\d+) not supported|invalid target release: (\d+)|Unsupported class file major version", "La version de Java de l'agent ne convient pas", "Installe la version demandée, ou utilise un agent Docker avec la bonne image."),
    (r"No space left on device|Aucun espace disponible|ENOSPC", "Le disque de l'agent est plein", "Libère de la place, puis relance."),
    (r"OutOfMemoryError|JavaScript heap out of memory|signal: 9, SIGKILL", "La mémoire a manqué", "Ferme d'autres programmes sur l'agent, ou réduis le nombre de tâches en parallèle."),
    (r"Permission denied|Permission non accordée|EACCES", "Un accès a été refusé", "Vérifie les droits du fichier cité (« chmod +x » pour un script), ou ceux de la clé SSH."),
    (r"Délai de \d+ min dépassé", "L'étape a dépassé le temps permis", "Cherche une commande qui attend une réponse, ou un serveur qui ne s'arrête jamais."),
    (r"no tests ran|collected 0 items", "Aucun test n'a été trouvé", "Ajoute des tests, ou désactive l'étape Tests dans le pipeline."),
)


def pistes(journal, maxi=3):
    """[{titre, conseil, ligne}] dans l'ordre des règles ; « ligne » est le passage du journal qui a donné la piste."""
    trouvees = []
    lignes = [x for x in journal.splitlines()[-300:] if not x.startswith("$ ")]  # la commande elle-même n'est pas un symptôme
    for regle, titre, conseil in REGLES:
        m, ligne = next(((m, x) for x in lignes if (m := re.search(regle, x[:2000]))), (None, ""))
        if m:
            trouvees.append({"titre": titre.format(next((g for g in m.groups() if g), "?")), "conseil": conseil, "ligne": ligne.strip()[:300]})
            if len(trouvees) == maxi:
                break
    return trouvees
