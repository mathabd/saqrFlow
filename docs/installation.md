# Installing SaqrFlow

**English** · [Français](installation.fr.md) · [العربية](installation.ar.md)

SaqrFlow runs on a **host machine** (web page, accounts, projects) and plays pipelines on **agents**: the host itself, another machine over SSH, or a fresh Docker container.

## 1. Install

You need Python 3.11+ and Git. OpenSSH and Docker are optional, for the matching agents.

**Linux, macOS**

```sh
git clone https://github.com/mathabd/saqrFlow.git && cd saqrFlow
python3 -m saqrflow
```

**Windows**: install [Python](https://www.python.org/downloads/) and [Git for Windows](https://git-scm.com/download/win). Git brings the bash that the local agent uses to run steps.

```powershell
git clone https://github.com/mathabd/saqrFlow.git; cd saqrFlow
py -m saqrflow
```

SaqrFlow is developed and tested on Linux. macOS and Windows have had much less testing; reports are welcome.

**Docker**

```sh
docker compose up -d --build
docker compose exec saqrflow python -m saqrflow first-account admin
```

The port is published on `127.0.0.1` only and data lives in the `saqrflow-data` volume. To let the local agent see your projects, mount their folder read-only (`~/projects:/projects:ro`) and set `SAQRFLOW_PROJETS_ESPACE=/projects`. The container has no Node.js, Java, etc.: prefer SSH agents from there.

**Remote server**: put it behind an HTTPS proxy, never directly on the Internet. With [Caddy](https://caddyserver.com):

```
saqrflow.example.org {
    reverse_proxy 127.0.0.1:8790
}
```

Then set `hotes = "saqrflow.example.org"` and `https = true` in `saqrflow.toml`. Behind a proxy, create the first account from the console: `python3 -m saqrflow first-account admin`.

## 2. First pipeline

1. Open <http://127.0.0.1:8790> on the host and create the administrator account.
2. **Projects → Add projects**: a project, or a whole folder. Only Git projects are added.
3. **Pipeline** tab: read the suggested steps, correct them, then **Save and approve**. Nothing can run before that.
4. Press **▶ development** at the top of the project. The log scrolls live; artifacts can be downloaded at the end.
5. **Environments** tab: add `staging` or `production` with their branch, variables, secrets and target. The templates' deployment steps are switched off and only print a message: replace them with your own command.

Test results appear when a step writes a JUnit report; Maven, Gradle and the pytest templates do it already.

To keep the pipeline with the code and describe each level of tests, follow the [`.saqrflow.toml` guide](pipeline-file.md).

Steps receive these variables, plus those of the environment:

| Variable | Content |
|---|---|
| `SAQRFLOW_ENV`, `SAQRFLOW_CIBLE` | environment, deployment target |
| `SAQRFLOW_BRANCHE`, `SAQRFLOW_REVISION` | branch, commit |
| `SAQRFLOW_PROJET`, `SAQRFLOW_EXECUTION` | project, run number |

## 3. Roles

| Account | Can |
|---|---|
| Administrator | everything, including accounts, agents and the local agent |
| Member | create projects and work in the ones they belong to |
| Reader | read the projects they belong to |

Inside a project: **owner** (settings, pipeline, protected environments, members), **contributor** (tasks, runs), **observer** (read only).

## 4. Agents

| Agent | Runs on | Prepare |
|---|---|---|
| local | the host, as the user who starts SaqrFlow | your projects' tools; administrators only by default |
| SSH | another machine, in a working folder | a key already accepted (`ssh host` works without a password), `sh`, `tar`, the tools |
| Docker | a fresh container, removed at the end | Docker on the host, an image such as `maven:3-eclipse-temurin-21` |

## 5. Settings

`python3 -m saqrflow config` shows the data folder and creates a commented `saqrflow.toml`. An environment variable `SAQRFLOW_<SECTION>_<KEY>` wins over the file. Key names are in French, the language of the code:

| Key | Meaning | Default |
|---|---|---|
| `serveur.ecoute`, `serveur.port` | listening address, port | `127.0.0.1`, `8790` |
| `serveur.hotes`, `serveur.https` | accepted host names, behind an HTTPS proxy | empty, `false` |
| `serveur.langue` | language of the console and notifications: `auto`, `en`, `fr`, `ar` | `auto` |
| `projets.espace` | folder holding your projects | empty |
| `pipelines.paralleles` | runs at the same time | `2` |
| `pipelines.delai_etape_min` | time limit of a step, in minutes | `60` |
| `pipelines.executions_gardees` | runs kept per project | `50` |
| `pipelines.tests_jours` | days the test history is kept | `365` |
| `pipelines.local_pour_tous` | members may use the local agent | `false` |
| `integrations.docker`, `.github`, `.notifications` | `auto`, `yes`, `no` | `auto` |

Each person chooses the language of the page from the sign-in screen or the profile menu.

Data folder, or `SAQRFLOW_DONNEES`: `~/.local/share/saqrflow` (Linux), `~/Library/Application Support/SaqrFlow` (macOS), `%APPDATA%\SaqrFlow` (Windows).

## 6. Look after it

- **Back up**: stop SaqrFlow and copy the data folder. It contains your secrets: protect the copy.
- **Update**: `git pull`, then restart. The database upgrades itself after making a copy.
- **Lost password**: `python3 -m saqrflow password USERNAME` on the host.
- **"git clone … impossible"**: the environment's branch does not exist, or the host cannot read the repository (SSH key, token).
- **Missing tool**: the environment's **Check** button lists it.
