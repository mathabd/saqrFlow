# Installer SaqrFlow

[English](installation.md) · **Français** · [العربية](installation.ar.md)

SaqrFlow tourne sur une **machine hôte** (page web, comptes, projets) et joue les pipelines sur des **agents** : l’hôte lui-même, une autre machine par SSH, ou un conteneur Docker neuf.

## 1. Installer

Il faut Python 3.11 ou plus récent, et Git. OpenSSH et Docker sont facultatifs, pour les agents correspondants.

**Linux, macOS**

```sh
git clone https://github.com/mathabd/saqrFlow.git && cd saqrFlow
python3 -m saqrflow
```

**Windows** : installe [Python](https://www.python.org/downloads/) et [Git for Windows](https://git-scm.com/download/win). Git apporte le bash dont l’agent local se sert pour exécuter les étapes.

```powershell
git clone https://github.com/mathabd/saqrFlow.git; cd saqrFlow
py -m saqrflow
```

SaqrFlow est développé et testé sous Linux. macOS et Windows ont été bien moins essayés ; tes retours sont bienvenus.

**Docker**

```sh
docker compose up -d --build
docker compose exec saqrflow python -m saqrflow premier-compte admin
```

Le port est publié sur `127.0.0.1` seulement et les données sont dans le volume `saqrflow-data`. Pour que l’agent local voie tes projets, monte leur dossier en lecture seule (`~/projets:/projets:ro`) et règle `SAQRFLOW_PROJETS_ESPACE=/projets`. Le conteneur n’a ni Node.js, ni Java, etc. : depuis là, préfère des agents SSH.

**Serveur distant** : place-le derrière un proxy HTTPS, jamais directement sur Internet. Avec [Caddy](https://caddyserver.com) :

```
saqrflow.example.org {
    reverse_proxy 127.0.0.1:8790
}
```

Règle ensuite `hotes = "saqrflow.example.org"` et `https = true` dans `saqrflow.toml`. Derrière un proxy, le premier compte se crée en console : `python3 -m saqrflow premier-compte admin`.

## 2. Premier pipeline

1. Ouvre <http://127.0.0.1:8790> sur l’hôte et crée le compte administrateur.
2. **Projets → Ajouter des projets** : un projet, ou tout un dossier. Seuls les projets Git sont ajoutés.
3. Onglet **Pipeline** : relis les étapes proposées, corrige-les, puis **Enregistrer et valider**. Rien ne peut s’exécuter avant.
4. Touche **▶ development** en haut du projet. Le journal défile en direct ; les artefacts se téléchargent à la fin.
5. Onglet **Environnements** : ajoute `staging` ou `production` avec leur branche, variables, secrets et cible. Les étapes de déploiement des modèles sont désactivées et ne font qu’afficher un message : mets ta propre commande à la place.

Les résultats des tests s’affichent quand une étape écrit un rapport JUnit ; Maven, Gradle et les modèles pytest le font déjà.

Pour garder le pipeline avec le code et décrire chaque niveau de tests : [guide de `.saqrflow.toml`](pipeline-file.fr.md).

Les étapes reçoivent ces variables, plus celles de l’environnement :

| Variable | Contenu |
|---|---|
| `SAQRFLOW_ENV`, `SAQRFLOW_CIBLE` | environnement, cible de déploiement |
| `SAQRFLOW_BRANCHE`, `SAQRFLOW_REVISION` | branche, commit |
| `SAQRFLOW_PROJET`, `SAQRFLOW_EXECUTION` | projet, numéro d’exécution |

## 3. Rôles

| Compte | Peut |
|---|---|
| Administrateur | tout, y compris les comptes, les agents et l’agent local |
| Membre | créer des projets et travailler dans les siens |
| Lecteur | lire les projets dont il est membre |

Dans un projet : **responsable** (réglages, pipeline, environnements protégés, membres), **contributeur** (tâches, exécutions), **observateur** (lecture seule).

## 4. Agents

| Agent | Exécute sur | À préparer |
|---|---|---|
| local | l’hôte, avec l’utilisateur qui lance SaqrFlow | les outils de tes projets ; administrateurs seulement par défaut |
| SSH | une autre machine, dans un dossier de travail | une clé déjà acceptée (`ssh hote` marche sans mot de passe), `sh`, `tar`, les outils |
| Docker | un conteneur neuf, supprimé à la fin | Docker sur l’hôte, une image comme `maven:3-eclipse-temurin-21` |

## 5. Réglages

`python3 -m saqrflow config` affiche le dossier des données et crée un `saqrflow.toml` commenté. Une variable d’environnement `SAQRFLOW_<SECTION>_<CLE>` l’emporte sur le fichier.

| Clé | Sens | Par défaut |
|---|---|---|
| `serveur.ecoute`, `serveur.port` | adresse d’écoute, port | `127.0.0.1`, `8790` |
| `serveur.hotes`, `serveur.https` | noms d’hôte acceptés, derrière un proxy HTTPS | vide, `false` |
| `serveur.langue` | langue de la console et des notifications : `auto`, `en`, `fr`, `ar` | `auto` |
| `projets.espace` | dossier de tes projets | vide |
| `pipelines.paralleles` | exécutions en même temps | `2` |
| `pipelines.delai_etape_min` | délai d’une étape, en minutes | `60` |
| `pipelines.executions_gardees` | exécutions gardées par projet | `50` |
| `pipelines.tests_jours` | durée de l’historique des tests, en jours | `365` |
| `pipelines.local_pour_tous` | les membres peuvent utiliser l’agent local | `false` |
| `integrations.docker`, `.github`, `.notifications` | `auto`, `oui`, `non` | `auto` |

Chacun choisit la langue de la page à la connexion ou dans le menu du profil.

Dossier des données, ou `SAQRFLOW_DONNEES` : `~/.local/share/saqrflow` (Linux), `~/Library/Application Support/SaqrFlow` (macOS), `%APPDATA%\SaqrFlow` (Windows).

## 6. En prendre soin

- **Sauvegarder** : arrête SaqrFlow et copie le dossier des données. Il contient tes secrets : protège la copie.
- **Mettre à jour** : `git pull`, puis redémarre. La base évolue seule, après avoir fait une copie.
- **Mot de passe perdu** : `python3 -m saqrflow mot-de-passe IDENTIFIANT` sur l’hôte.
- **« git clone … impossible »** : la branche de l’environnement n’existe pas, ou l’hôte ne peut pas lire le dépôt (clé SSH, jeton).
- **Outil manquant** : le bouton **Vérifier** de l’environnement le nomme.
