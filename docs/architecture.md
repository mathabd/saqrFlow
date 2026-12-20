# Architecture

Python standard library and plain JavaScript: no dependency, no build step. The code, its comments and its settings are in French; the interface is translated from it.

```mermaid
flowchart LR
  NAV["browser<br/>desktop or phone"]
  subgraph HOST["host machine"]
    WEB["web server<br/>tableau/serveur.py"]
    API["core: saqrflow/<br/>accounts · projects · pipelines"]
    DB[("saqrflow.db<br/>SQLite")]
    SEC[("secrets.json<br/>0600")]
    EXE["runs<br/>logs · artifacts"]
  end
  LOC["local agent"]
  SSH["SSH agent"]
  DOC["Docker agent<br/>fresh container"]
  GIT["Git repository"]
  NAV -- "local HTTP or HTTPS proxy" --> WEB --> API
  API --> DB
  API --> SEC
  API --> EXE
  EXE -- "copies the commit" --> GIT
  EXE --> LOC
  EXE --> SSH
  EXE --> DOC
```

| File | Role |
|---|---|
| `saqrflow/base.py` | SQLite, numbered migrations, a copy before each one |
| `saqrflow/comptes.py` | accounts, sessions, roles, activity log |
| `saqrflow/projets.py` | projects, members, tasks, alerts |
| `saqrflow/decouverte.py`, `modeles.py`, `importer.py` | finding projects, recognising the stack, templates |
| `saqrflow/cadres.py`, `saqrflow/outils/*.toml` | test tools it recognises: one description file per tool, no code |
| `saqrflow/couverture.py` | code coverage: LCOV, Cobertura and JaCoCo reports, minimum rate |
| `saqrflow/agents.py` | local, SSH and Docker agents |
| `saqrflow/pipelines.py`, `moteur.py` | pipelines, environments, secrets, queue, parallel steps, approvals |
| `saqrflow/fichier.py` | the `.saqrflow.toml` file of a repository |
| `saqrflow/resultats.py`, `bilans.py` | JUnit reports: finding, reading, attaching them to the step that wrote them |
| `saqrflow/automatique.py` | runs on every commit or at a set time, project guide |
| `saqrflow/demarrage.py` | running an application locally |
| `saqrflow/suivi_github.py` | GitHub issues, read with the `gh` command |
| `saqrflow/langue.py` | language of the console and notifications |
| `saqrflow/api.py` | `/api/sf/…` routes; rights are checked on each call |
| `tableau/serveur.py`, `docker.py`, `rapport.py` | web server, Docker page and report |
| `tableau/*.js` | the page; `i18n.js` translates it, `voliere.js` and `fantaisie.js` hold the playful parts |

**A run.** SaqrFlow checks the rights, copies the branch, sends it to the agent, then plays each active step with the environment's variables and secrets, under a time limit. The log is written as it comes, secrets masked. Artifacts are brought back, then the copy and the container are removed.

**Parallel steps.** Steps marked "at the same time as the previous one" form a wave of up to six, in the same folder. Their logs follow one another instead of mixing.

**Tests.** Reports are read after each wave, so two steps may write the same file. A report goes to the step that declares it (`rapports`), otherwise to the test step with the closest folder; if several simultaneous steps could have written it, it only counts in the total. The full list is in `executions/<n>.tests.json.gz`; the summary per step is in the `bilans_tests` table, kept longer than runs.

**Approval.** The step waits up to 12 hours for an owner, and gives its slot back meanwhile.

**Live pages.** A change in the database wakes open pages through Server-Sent Events. The message carries no data: the page reads again what it shows, with the usual checks.

**Languages.** French sentences are the keys of `tableau/langues/en.json` and `ar.json`. The page is translated just before it is painted, so other scripts don't need to know about it. A test fails if a sentence has no translation.
