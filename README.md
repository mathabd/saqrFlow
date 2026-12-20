<p align="center"><img src="tableau/faucon/logo-256.webp" alt="A falcon wearing a red fez" width="120"></p>
<h1 align="center">SaqrFlow</h1>
<p align="center"><b>Your projects, from the first task to production, on your own machine.</b><br>
Tasks, CI/CD pipelines, environments, logs and Docker in one page, watched over by a falcon in a fez.</p>
<p align="center"><b>English</b> · <a href="README.fr.md">Français</a> · <a href="README.ar.md">العربية</a></p>
<p align="center">
<a href="https://github.com/mathabd/saqrFlow/actions/workflows/checks.yml"><img src="https://github.com/mathabd/saqrFlow/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0-blue" alt="AGPL-3.0 license"></a>
</p>

![SaqrFlow in action](docs/media/demo-en.gif)

[Watch the full video](docs/media/demo-en.mp4)

*Saqr* (صقر) is Arabic for "falcon". *Flow* is the path from a task to a running application.

## Try it in one minute

You need Python 3.11 or later and Git. There is nothing else to install: SaqrFlow only uses Python's standard library.

```sh
git clone https://github.com/mathabd/saqrFlow.git
cd saqrFlow
python3 -m saqrflow
```

Open <http://127.0.0.1:8790>, create the administrator account, then pick the folder that holds your projects.

With Docker instead:

```sh
docker compose up -d --build
docker compose exec saqrflow python -m saqrflow first-account admin
```

## What it does

- **Finds your projects.** Point it at a folder: it recognises Maven, Gradle, Android, Node.js, Python, Rust, Docker and static sites, and suggests a pipeline. Nothing runs until you approve it.
- **Runs your pipelines** on this machine, on another one over SSH, or in a fresh Docker container. Parallel steps, retries, human approval, schedules, a run on every commit, secrets masked in the logs.
- **Delivers.** Development, staging, production: same pipeline, different settings. See which commit is where, and replay a version that worked.
- **Follows the work.** Tasks, blockers, due dates, and your GitHub issues if you want them. Each alert says why it is there.
- **Explains itself.** "In plain words" describes every page in everyday language, for people who don't write code.
- **Shows Docker.** A map of containers, images and volumes, and a careful clean-up that never deletes data on its own.
- **Has a sense of humour.** Runs waiting in line are birds on a wire; the falcon flies while a pipeline runs, sulks when it fails, and hands out trophies. One click switches all of it off.

Your data stays with you: no cloud, no telemetry, no account to create anywhere. Desktop and phone layouts, light and dark themes, English, French and Arabic (right to left).

## Is it for you?

SaqrFlow suits a developer, a student or a small team who wants a readable CI/CD tool at home or on a small server. It is young. It is not a replacement for Jenkins or GitHub Actions in a large company: there are no plugins, no cluster and no single sign-on.

It is also not a general automation tool like n8n: it knows about code, tests and deployments.

> [!IMPORTANT]
> A pipeline runs commands with the rights of its agent. Only approve pipelines you have read, and never expose SaqrFlow directly to the Internet. See [Security](docs/security.md).

## Documentation

| | |
|---|---|
| Install, first pipeline, agents, settings | [English](docs/installation.md) · [Français](docs/installation.fr.md) · [العربية](docs/installation.ar.md) |
| The pipeline as a file, like a Jenkinsfile: tutorial, every key, tests | [English](docs/pipeline-file.md) · [Français](docs/pipeline-file.fr.md) · [العربية](docs/pipeline-file.ar.md) |
| How accounts, secrets and runs are protected | [Security](docs/security.md) |
| How the code is organised | [Architecture](docs/architecture.md) |
| Take part, translate, report a problem | [Contributing](CONTRIBUTING.md) |

## License

[AGPL-3.0](LICENSE). Use it, change it and share it, at work too. If you offer a modified version to others, even over a network, share its source code as well.
