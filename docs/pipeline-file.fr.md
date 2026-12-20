# Décrire son pipeline dans un fichier : `.saqrflow.toml`

[English](pipeline-file.md) · **Français** · [العربية](pipeline-file.ar.md)

`.saqrflow.toml` joue le rôle d'un Jenkinsfile : il décrit les étapes du pipeline, il vit à la racine du projet et il se relit avec le code.
Il est **facultatif** : tout ce qu'il contient se règle aussi dans l'onglet **Pipeline**.

Le format est TOML, un format de configuration simple. La logique s'écrit dans `commande`, en shell, et s'exécute sur l'agent.
Le fichier lui-même n'exécute rien sur le serveur de SaqrFlow.

## Tutoriel : un premier pipeline avec des tests

**1. Crée `.saqrflow.toml` à la racine du projet.** Exemple pour un projet Node.js avec Vitest et Playwright :

```toml
image = "node:22"          # utile seulement pour un agent Docker

[outils]
node = "22"                # version minimale attendue sur l'agent

[[etapes]]
type = "compiler"
nom = "Dépendances"
commande = "npm ci"

[[etapes]]
type = "tester"
nom = "Tests unitaires"
niveau = "unitaires"
commande = "npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/unitaires.xml"
rapports = "reports/unitaires.xml"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Parcours dans le navigateur"
niveau = "e2e"
commande = '''
npx playwright install chromium
PLAYWRIGHT_JUNIT_OUTPUT_FILE=reports/e2e.xml npx playwright test --reporter=list,junit
'''
rapports = "reports/e2e.xml"
preuves = "test-results/**"
tests_exiges = true
essais = 2
delai_min = 20

[[etapes]]
type = "deployer"
nom = "Déployer"
commande = "./deployer.sh"
environnements = ["production"]
approbation = true
```

**2. Commite-le** sur la branche principale du projet.

**3. Valide-le.** Onglet **Pipeline** : SaqrFlow montre ce que le fichier changerait. Relis, puis **Valider la version du dépôt**.
Rien ne s'exécute avant cette validation, faite par un responsable.

**4. Lance** avec ▶. Dans l'exécution, la carte **Tests** donne les résultats par étape ; **Voir tous les tests** ouvre la liste complète.
Après un échec, les captures et traces sont dans **Preuves de l'échec**.

**5. Modifie-le quand tu veux.** Après un commit qui le change, l'ancienne version validée continue à servir et une alerte te demande de relire la nouvelle.

Tu as déjà un pipeline dans SaqrFlow ? Onglet Pipeline, **Copier** ou **Télécharger** : le fichier est écrit pour toi. Enregistre-le sous le nom `.saqrflow.toml`.

## Laisser SaqrFlow reconnaître les tests

Onglet **Pipeline**, **Détecter la stack** : SaqrFlow lit les fichiers du projet, sous-dossiers compris, et liste les tests reconnus.
Coche ceux à garder, puis **Proposer ce pipeline**. Rien n'est exécuté, et un pipeline déjà validé ne change pas tant que tu n'en proposes pas un nouveau.

| Niveau | Outils reconnus |
|---|---|
| Unitaires | JUnit (Maven, Gradle, Android), pytest, Vitest, Jest, `node --test`, Cargo |
| Intégration | Failsafe, tâche Gradle `integrationTest` |
| Fonctionnels | Behave, Robot Framework |
| De bout en bout | Playwright, Cypress, Espresso (proposé inactif : il faut un appareil) |

Les scripts de `package.json` comptent aussi : `test:unit`, `test:integration`, `test:e2e`… donnent chacun une étape au bon niveau.
`cargo test` n'écrit pas de rapport : SaqrFlow lit alors ses résultats dans le journal, sans les durées.

## Ajouter un outil de tests

Un outil se décrit dans un fichier, sans toucher au code de SaqrFlow. Exemple pour PHPUnit :

```toml
nom = "PHPUnit"
niveau = "unitaires"

[detection]
fichiers = ["phpunit.xml", "phpunit.xml.dist"]

[execution]
commande = "composer install --no-interaction && vendor/bin/phpunit --log-junit reports/phpunit.xml"

[rapports]
tests = "reports/phpunit.xml"
exiges = true
```

Dépose-le sous le nom `phpunit.toml` dans le sous-dossier `outils` du dossier des données (`python3 -m saqrflow config` en donne le chemin).
Il sert dès la détection suivante, sans redémarrage. Un fichier du même nom qu'un outil fourni le remplace. Une erreur dans le fichier s'affiche au moment de la détection.

| Clé | Rôle |
|---|---|
| `nom`, `niveau` | obligatoires ; mêmes niveaux que ci-dessus |
| `modeles` | technologies concernées (`maven`, `node`, `python-pip`…) ; absent : toute technologie sans modèle |
| `actif` | `false` propose l'étape inactive |
| `note` | conseil affiché à côté de l'outil |
| `[detection]` | `fichiers`, `dependances` (de `package.json`) ou `[detection.textes]` (fichier = expression régulière) ; un seul suffit |
| `[execution]` | `commande`, obligatoire ; `image`, image Docker de l'étape |
| `[rapports]` | `tests` (fichiers JUnit), `preuves`, `exiges`, `couverture` |

Les outils fournis sont dans `saqrflow/outils` : ils servent de modèles. Ces fichiers proposent des commandes à exécuter : seule la personne qui administre la machine doit pouvoir écrire dans ce dossier.

## Couverture et conditions : exemple

```toml
[[etapes]]
type = "tester"
nom = "Tests et couverture"
niveau = "unitaires"
commande = "python -m pytest --junitxml=reports/pytest.xml --cov=. --cov-report=xml:reports/coverage.xml"
rapports = "reports/pytest.xml"
tests_exiges = true
couverture = "reports/coverage.xml"
couverture_min = 80

[[etapes]]
type = "deployer"
nom = "Déployer"
commande = "./deployer.sh"
branches = ["main", "release/*"]
declencheurs = ["manuel", "commit"]
```

La première étape échoue sous 80 % de lignes couvertes, ou si le rapport de couverture manque.
La seconde ne se joue que sur `main` et les branches `release/…`, jamais pour un lancement planifié.

| Outil | `commande` | `couverture` |
|---|---|---|
| pytest (pytest-cov) | `python -m pytest --cov=. --cov-report=xml:reports/coverage.xml` | `reports/coverage.xml` |
| Vitest (@vitest/coverage-v8) | `npx vitest run --coverage --coverage.reporter=lcov` | `coverage/lcov.info` |
| Node.js | `mkdir -p coverage && node --test --experimental-test-coverage --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination=coverage/lcov.info` | `coverage/lcov.info` |
| Maven (JaCoCo) | `mvn -B test jacoco:report` | `**/target/site/jacoco/jacoco.xml` |

Pour Maven, le projet doit déjà configurer `jacoco-maven-plugin` avec son objectif `prepare-agent`.
Formats lus : LCOV, Cobertura et JaCoCo (XML), 20 Mo au plus par rapport. Le taux compte les lignes et s'arrondit vers le bas.
S'il y a plusieurs rapports, leurs lignes s'additionnent : indiques-en un par module, pas deux sur le même code.

## Une image Docker par étape

```toml
image = "maven:3-eclipse-temurin-21"

[[etapes]]
type = "compiler"
nom = "Backend"
dossier = "backend"
commande = "mvn -B package"

[[etapes]]
type = "compiler"
nom = "Frontend"
dossier = "frontend"
image = "node:22"
commande = "npm ci && npm run build"
```

Sur un agent Docker, l'étape « Frontend » se joue dans `node:22`, les autres dans l'image du pipeline.
Les fichiers du projet sont partagés : une étape voit ce que les précédentes ont produit. Le reste ne l'est pas, par exemple un outil installé dans `/usr`.

- Deux étapes de même image partagent le même conteneur. Tous sont supprimés à la fin.
- L'image doit contenir `sh` et travailler avec l'utilisateur root, sinon elle ne peut pas écrire dans les fichiers partagés.
- L'image d'une étape passe avant celle de l'agent. Un agent local ou SSH l'ignore et le dit dans le journal.
- Une seule image suffit ? Garde-la : chaque image de plus se télécharge et prend de la place.

## Toutes les clés

### En haut du fichier

| Clé | Rôle |
|---|---|
| `image` | image Docker, pour les agents Docker |
| `artefacts` | fichiers à garder après une réussite, séparés par des espaces |
| `[outils]` | versions minimales attendues sur l'agent, une par ligne : `java = "21"` |
| `[[etapes]]` | une étape ; elles se jouent dans l'ordre du fichier |

### Dans une étape

| Clé | Valeur | Rôle |
|---|---|---|
| `type` | `compiler`, `tester`, `analyser`, `empaqueter`, `deployer`, `autre` | obligatoire |
| `nom` | texte | obligatoire |
| `commande` | shell ; plusieurs lignes entre `'''` | obligatoire. Un code de sortie différent de 0 est un échec |
| `dossier` | chemin relatif | où jouer la commande ; la racine par défaut |
| `actif` | `false` | garde l'étape sans la jouer |
| `environnements` | `["recette", "production"]` | ne la joue que sur ces environnements |
| `branches` | `["main", "release/*"]` | ne la joue que sur ces branches ; `*` s'arrête au `/`, `**` le traverse |
| `declencheurs` | `["manuel", "commit", "planifie"]` | ne la joue que pour ces lancements ; tous par défaut |
| `image` | `"node:22"` | image Docker de cette étape, sur un agent Docker ; celle du pipeline par défaut |
| `parallele` | `true` | en même temps que la précédente |
| `approbation` | `true` | attend l'accord d'un responsable |
| `facultative` | `true` | son échec est signalé, sans arrêter le pipeline |
| `toujours` | `true` | jouée même après un échec |
| `essais` | 1 à 5 | recommence si la commande échoue |
| `delai_min` | 1 à 1440 | durée maximale, en minutes |

### Pour les tests

| Clé | Valeur | Rôle |
|---|---|---|
| `niveau` | `unitaires`, `integration`, `fonctionnels`, `e2e` | sépare les résultats ; seulement avec `type = "tester"` |
| `rapports` | `"reports/*.xml"` | fichiers JUnit à lire, depuis `dossier`. Sans cette clé, SaqrFlow cherche les noms habituels (`TEST-*.xml`, `*junit*.xml`, dossiers `surefire-reports`, `failsafe-reports`, `test-results`, `test-reports`) |
| `tests_exiges` | `true` | l'étape échoue si un test a échoué **ou si aucun test n'a été joué**, même quand la commande finit bien |
| `couverture` | `"coverage/lcov.info"` | rapport LCOV (`.info`), Cobertura ou JaCoCo (`.xml`), depuis `dossier` |
| `couverture_min` | 1 à 100 | l'étape échoue sous ce pourcentage de lignes couvertes, ou sans rapport ; demande `couverture` |
| `preuves` | `"test-results/**"` | fichiers gardés si l'étape échoue : captures, traces, vidéos |

Dans `rapports` et `preuves`, sépare les chemins par des espaces. `*` remplace une partie d'un nom, `**` traverse les dossiers.

## Bloquer ou seulement signaler

| Ce que tu veux | À écrire |
|---|---|
| Arrêter si la commande échoue | rien, c'est le comportement normal |
| Arrêter aussi si un test échoue en silence, ou si aucun n'est joué | `tests_exiges = true` |
| Arrêter si la couverture est trop basse | `couverture` et `couverture_min = 80` |
| Signaler l'échec et continuer | `facultative = true` |

`essais` ne recommence que si la commande elle-même échoue, pas si `tests_exiges` ou `couverture_min` refuse le résultat.

## Commandes prêtes à copier

| Outil | `commande` | `rapports` |
|---|---|---|
| Maven, unitaires | `mvn -B test` | inutile |
| Maven, unitaires et intégration | `mvn -B verify` | inutile |
| Gradle | `./gradlew test` | inutile |
| pytest | `python -m pytest --junitxml=reports/pytest.xml` | `reports/pytest.xml` |
| Vitest | `npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/vitest.xml` | `reports/vitest.xml` |
| Playwright | `PLAYWRIGHT_JUNIT_OUTPUT_FILE=reports/e2e.xml npx playwright test --reporter=list,junit` | `reports/e2e.xml` |
| Cypress | `npx cypress run --reporter junit --reporter-options "mochaFile=reports/cypress-[hash].xml"` | `reports/*.xml` |
| Node.js | `mkdir -p reports && node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=junit --test-reporter-destination=reports/node.xml` | `reports/node.xml` |

Pour Maven, `verify` ne joue les tests d'intégration que si le projet a configuré le plugin Failsafe.
Un autre outil convient s'il sait écrire un rapport au format JUnit.

## Exemple : backend Java et frontend dans le même dépôt

```toml
[[etapes]]
type = "tester"
nom = "Backend"
niveau = "integration"
dossier = "backend"
commande = "./mvnw -B verify"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Frontend"
niveau = "unitaires"
dossier = "frontend"
commande = '''
npm ci
npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/vitest.xml
'''
rapports = "reports/vitest.xml"
tests_exiges = true
parallele = true
```

## Exemple : signaler sans bloquer

```toml
[[etapes]]
type = "tester"
nom = "Tests unitaires"
niveau = "unitaires"
commande = "python -m pytest --junitxml=reports/pytest.xml"
rapports = "reports/pytest.xml"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Parcours lents"
niveau = "e2e"
commande = "./parcours.sh"
facultative = true

[[etapes]]
type = "autre"
nom = "Ranger"
commande = "rm -rf tmp"
toujours = true
```

## Variables disponibles

`SAQRFLOW_ENV`, `SAQRFLOW_CIBLE`, `SAQRFLOW_BRANCHE`, `SAQRFLOW_REVISION`, `SAQRFLOW_PROJET`, `SAQRFLOW_EXECUTION`,
et les variables et secrets de l'environnement choisi. **N'écris jamais un secret dans ce fichier** : ajoute-le dans l'onglet
**Environnements**, puis utilise `$SON_NOM` dans la commande.

## Ce qui est gardé

- Journaux, liste des tests, artefacts et preuves : pour les dernières exécutions du projet (50, réglage `pipelines.executions_gardees`).
- Nombre de tests, d'échecs et taux de couverture par étape : un an (réglage `pipelines.tests_jours`).
- Preuves : 200 fichiers et 100 Mo au plus par étape. Les secrets n'y sont **pas** masqués, donc seuls les contributeurs du projet peuvent les ouvrir.

## Dépannage

| Message | Cause |
|---|---|
| « … n'est pas une clé connue » | faute de frappe, ou version de SaqrFlow trop ancienne pour cette clé |
| « aucun test joué » | l'outil n'a pas écrit de rapport, ou `rapports` ne pointe pas au bon endroit. Le chemin part de `dossier` |
| « Aucune étape à jouer… » | `branches` ou `declencheurs` écarte toutes les étapes pour ce lancement |
| « aucune couverture trouvée » | l'outil n'a pas écrit de rapport à cet endroit, ou celui-ci est illisible ou trop gros |
| « n'est pas un chemin relatif de fichier .xml » | seuls les rapports JUnit en `.xml` sont lus |
| « 0 fichier(s) gardé(s) » avec Playwright | `test-results` est créé à côté de `package.json`, pas toujours à côté de sa configuration |
| Le pipeline n'a pas changé après mon commit | la nouvelle version attend sa relecture dans l'onglet Pipeline |
