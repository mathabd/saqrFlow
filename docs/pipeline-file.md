# Describe your pipeline in a file: `.saqrflow.toml`

**English** · [Français](pipeline-file.fr.md) · [العربية](pipeline-file.ar.md)

`.saqrflow.toml` plays the part of a Jenkinsfile: it describes the steps of the pipeline, lives at the root of the project and is reviewed with the code.
It is **optional**: everything in it can also be set in the **Pipeline** tab.

The format is TOML, a simple configuration format. Your logic goes in `commande`, as shell, and runs on the agent. The file itself runs nothing on the SaqrFlow server. Key names are in French, the language of the code; the tables below explain each one.

## Tutorial: a first pipeline with tests

**1. Create `.saqrflow.toml` at the root of the project.** Example for a Node.js project with Vitest and Playwright:

```toml
image = "node:22"          # only used by a Docker agent

[outils]
node = "22"                # minimum version expected on the agent

[[etapes]]
type = "compiler"
nom = "Dependencies"
commande = "npm ci"

[[etapes]]
type = "tester"
nom = "Unit tests"
niveau = "unitaires"
commande = "npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/unit.xml"
rapports = "reports/unit.xml"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Browser journeys"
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
nom = "Deploy"
commande = "./deploy.sh"
environnements = ["production"]
approbation = true
```

**2. Commit it** on the project's main branch.

**3. Approve it.** In the **Pipeline** tab, SaqrFlow shows what the file would change. Review it, then approve the version from the repository. Nothing runs before an owner has approved it.

**4. Run it** with ▶. In the run, the **Tests** card gives the results of each step; **See all tests** opens the full list. After a failure, screenshots and traces are under **Evidence of the failure**.

**5. Change it whenever you like.** After a commit that changes it, the approved version keeps running and an alert asks you to review the new one.

Already have a pipeline in SaqrFlow? In the Pipeline tab, **Copy** or **Download** writes the file for you. Save it as `.saqrflow.toml`.

## Let SaqrFlow recognise the tests

In the **Pipeline** tab, **Detect the stack**: SaqrFlow reads the project's files, subfolders included, and lists the tests it recognises. Tick the ones to keep, then **Suggest this pipeline**. Nothing is run, and an approved pipeline does not change until you suggest a new one.

| Level | Recognised tools |
|---|---|
| Unit | JUnit (Maven, Gradle, Android), pytest, Vitest, Jest, `node --test`, Cargo |
| Integration | Failsafe, the Gradle task `integrationTest` |
| Functional | Behave, Robot Framework |
| End to end | Playwright, Cypress, Espresso (suggested inactive: it needs a device) |

Scripts of `package.json` count too: `test:unit`, `test:integration`, `test:e2e`… each give a step at the right level. `cargo test` writes no report: SaqrFlow reads its results from the log instead, without durations.

## Add a test tool

A tool is described in a file, without touching SaqrFlow's code. Example for PHPUnit:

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

Save it as `phpunit.toml` in the `outils` subfolder of the data folder (`python3 -m saqrflow config` gives its path). It is used from the next detection, without a restart. A file with the name of a built-in tool replaces it. A mistake in the file is shown when you run the detection.

| Key | Role |
|---|---|
| `nom`, `niveau` | required: name and level, with the same levels as above |
| `modeles` | technologies concerned (`maven`, `node`, `python-pip`…); without it, any technology that has no template |
| `actif` | `false` suggests the step as inactive |
| `note` | advice shown next to the tool |
| `[detection]` | `fichiers` (files), `dependances` (from `package.json`) or `[detection.textes]` (file = regular expression); one is enough |
| `[execution]` | `commande`, required; `image`, Docker image of the step |
| `[rapports]` | `tests` (JUnit files), `preuves` (evidence), `exiges` (require passing tests), `couverture` (coverage) |

The built-in tools are in `saqrflow/outils` and can serve as examples. These files suggest commands to run: only the person who administers the machine should be able to write in this folder.

## Coverage and conditions: example

```toml
[[etapes]]
type = "tester"
nom = "Tests and coverage"
niveau = "unitaires"
commande = "python -m pytest --junitxml=reports/pytest.xml --cov=. --cov-report=xml:reports/coverage.xml"
rapports = "reports/pytest.xml"
tests_exiges = true
couverture = "reports/coverage.xml"
couverture_min = 80

[[etapes]]
type = "deployer"
nom = "Deploy"
commande = "./deployer.sh"
branches = ["main", "release/*"]
declencheurs = ["manuel", "commit"]
```

The first step fails below 80% of lines covered, or if the coverage report is missing. The second one only runs on `main` and the `release/…` branches, never for a scheduled run.

| Tool | `commande` | `couverture` |
|---|---|---|
| pytest (pytest-cov) | `python -m pytest --cov=. --cov-report=xml:reports/coverage.xml` | `reports/coverage.xml` |
| Vitest (@vitest/coverage-v8) | `npx vitest run --coverage --coverage.reporter=lcov` | `coverage/lcov.info` |
| Node.js | `mkdir -p coverage && node --test --experimental-test-coverage --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination=coverage/lcov.info` | `coverage/lcov.info` |
| Maven (JaCoCo) | `mvn -B test jacoco:report` | `**/target/site/jacoco/jacoco.xml` |

For Maven, the project must already configure `jacoco-maven-plugin` with its `prepare-agent` goal. Formats read: LCOV, Cobertura and JaCoCo (XML), 20 MB at most per report. The rate counts lines and is rounded down. With several reports, their lines are added up: give one per module, not two for the same code.

## One Docker image per step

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

On a Docker agent, the “Frontend” step runs in `node:22` and the others in the pipeline's image. The project's files are shared: a step sees what the previous ones produced. Everything else is not, for example a tool installed in `/usr`.

- Two steps with the same image share the same container. All are removed at the end.
- The image must contain `sh` and work as the root user, otherwise it cannot write to the shared files.
- A step's image takes precedence over the agent's. A local or SSH agent ignores it and says so in the log.
- Is one image enough? Keep it: each extra image is downloaded and takes up space.

## Every key

### At the top of the file

| Key | Role |
|---|---|
| `image` | Docker image, for Docker agents |
| `artefacts` | files to keep after a success, separated by spaces |
| `[outils]` | minimum versions expected on the agent, one per line: `java = "21"` |
| `[[etapes]]` | a step; steps are played in the order of the file |

### In a step

| Key | Value | Role |
|---|---|---|
| `type` | `compiler` (build), `tester` (test), `analyser` (analysis), `empaqueter` (package), `deployer` (deploy), `autre` (other) | required |
| `nom` | text | required: the name of the step |
| `commande` | shell; several lines between `'''` | required. An exit code other than 0 is a failure |
| `dossier` | relative path | where to run the command; the root by default |
| `actif` | `false` | keeps the step without playing it |
| `environnements` | `["staging", "production"]` | only play it on these environments |
| `branches` | `["main", "release/*"]` | only runs on these branches; `*` stops at `/`, `**` goes through it |
| `declencheurs` | `["manuel", "commit", "planifie"]` | only runs for these triggers: on demand, new commit, scheduled; all by default |
| `image` | `"node:22"` | Docker image of this step, on a Docker agent; the pipeline's by default |
| `parallele` | `true` | at the same time as the previous step |
| `approbation` | `true` | waits for an owner's approval |
| `facultative` | `true` | its failure is reported without stopping the pipeline |
| `toujours` | `true` | played even after a failure |
| `essais` | 1 to 5 | tries again if the command fails |
| `delai_min` | 1 to 1440 | time limit, in minutes |

### For tests

| Key | Value | Role |
|---|---|---|
| `niveau` | `unitaires` (unit), `integration`, `fonctionnels` (functional), `e2e` | separates the results; only with `type = "tester"` |
| `rapports` | `"reports/*.xml"` | JUnit files to read, from `dossier`. Without it, SaqrFlow looks for the usual names (`TEST-*.xml`, `*junit*.xml`, folders `surefire-reports`, `failsafe-reports`, `test-results`, `test-reports`) |
| `tests_exiges` | `true` | the step fails if a test failed **or if no test was run**, even when the command ends well |
| `couverture` | `"coverage/lcov.info"` | LCOV (`.info`), Cobertura or JaCoCo (`.xml`) coverage report, from `dossier` |
| `couverture_min` | 1 to 100 | the step fails below this percentage of lines covered, or without a report; needs `couverture` |
| `preuves` | `"test-results/**"` | files kept if the step fails: screenshots, traces, videos |

In `rapports` and `preuves`, separate paths with spaces. `*` replaces part of a name, `**` goes through folders.

## Block, or only report

| What you want | What to write |
|---|---|
| Stop if the command fails | nothing, this is the normal behaviour |
| Also stop if a test fails silently, or if none was run | `tests_exiges = true` |
| Stop if coverage is too low | `couverture` and `couverture_min = 80` |
| Report the failure and carry on | `facultative = true` |

`essais` only tries again when the command itself fails, not when `tests_exiges` or `couverture_min` refuses the result.

## Commands ready to copy

| Tool | `commande` | `rapports` |
|---|---|---|
| Maven, unit | `mvn -B test` | not needed |
| Maven, unit and integration | `mvn -B verify` | not needed |
| Gradle | `./gradlew test` | not needed |
| pytest | `python -m pytest --junitxml=reports/pytest.xml` | `reports/pytest.xml` |
| Vitest | `npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/vitest.xml` | `reports/vitest.xml` |
| Playwright | `PLAYWRIGHT_JUNIT_OUTPUT_FILE=reports/e2e.xml npx playwright test --reporter=list,junit` | `reports/e2e.xml` |
| Cypress | `npx cypress run --reporter junit --reporter-options "mochaFile=reports/cypress-[hash].xml"` | `reports/*.xml` |
| Node.js | `mkdir -p reports && node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=junit --test-reporter-destination=reports/node.xml` | `reports/node.xml` |

For Maven, `verify` only runs integration tests if the project has set up the Failsafe plugin. Any other tool works if it can write a JUnit report.

## Example: Java backend and frontend in one repository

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

## Example: report without blocking

```toml
[[etapes]]
type = "tester"
nom = "Unit tests"
niveau = "unitaires"
commande = "python -m pytest --junitxml=reports/pytest.xml"
rapports = "reports/pytest.xml"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Slow journeys"
niveau = "e2e"
commande = "./journeys.sh"
facultative = true

[[etapes]]
type = "autre"
nom = "Clean up"
commande = "rm -rf tmp"
toujours = true
```

## Variables you can use

`SAQRFLOW_ENV`, `SAQRFLOW_CIBLE` (deployment target), `SAQRFLOW_BRANCHE`, `SAQRFLOW_REVISION`, `SAQRFLOW_PROJET`, `SAQRFLOW_EXECUTION` (run number), and the variables and secrets of the chosen environment. **Never write a secret in this file**: add it in the **Environments** tab, then use `$ITS_NAME` in the command.

## What is kept

- Logs, list of tests, artifacts and evidence: for the project's latest runs (50, setting `pipelines.executions_gardees`).
- Number of tests, failures and coverage rate per step: one year (setting `pipelines.tests_jours`).
- Evidence: 200 files and 100 MB at most per step. Secrets are **not** masked in it, so only the project's contributors can open it.

## Troubleshooting

| What you see | Cause |
|---|---|
| A key is not known | a typo, or a SaqrFlow version too old for this key |
| “no test was run” | the tool wrote no report, or `rapports` points to the wrong place. The path starts from `dossier` |
| “No step to run…” | `branches` or `declencheurs` leaves out every step for this run |
| “no coverage found” | the tool wrote no report there, or it is unreadable or too big |
| “is not a relative path to a .xml file” | only JUnit reports in `.xml` are read |
| No evidence kept with Playwright | `test-results` is created next to `package.json`, not always next to its configuration |
| The pipeline did not change after my commit | the new version is waiting for a review in the Pipeline tab |
