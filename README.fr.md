<p align="center"><img src="tableau/faucon/logo-256.webp" alt="Un faucon coiffé d’un fez rouge" width="120"></p>
<h1 align="center">SaqrFlow</h1>
<p align="center"><b>Tes projets, de la première tâche à la production, sur ta propre machine.</b><br>
Tâches, pipelines CI/CD, environnements, journaux et Docker sur une seule page, sous l’œil d’un faucon en fez.</p>
<p align="center"><a href="README.md">English</a> · <b>Français</b> · <a href="README.ar.md">العربية</a></p>

![SaqrFlow en action](docs/media/demo-fr.gif)

[Voir la vidéo complète](docs/media/demo-fr.mp4)

*Saqr* (صقر) veut dire « faucon » en arabe. *Flow*, c’est le chemin d’une tâche jusqu’à l’application en marche.

## Essayer en une minute

Il faut Python 3.11 ou plus récent, et Git. Rien d’autre à installer : SaqrFlow n’utilise que la bibliothèque standard de Python.

```sh
git clone https://github.com/mathabd/saqrFlow.git
cd saqrFlow
python3 -m saqrflow
```

Ouvre <http://127.0.0.1:8790>, crée le compte administrateur, puis choisis le dossier où se trouvent tes projets.

Ou avec Docker :

```sh
docker compose up -d --build
docker compose exec saqrflow python -m saqrflow premier-compte admin
```

## Ce qu’il fait

- **Il trouve tes projets.** Montre-lui un dossier : il reconnaît Maven, Gradle, Android, Node.js, Python, Rust, Docker et les sites statiques, et propose un pipeline. Rien ne s’exécute avant ta validation.
- **Il exécute tes pipelines** sur cette machine, sur une autre par SSH, ou dans un conteneur Docker neuf. Étapes simultanées, nouveaux essais, accord humain, horaires, lancement à chaque commit, secrets masqués dans les journaux.
- **Il livre.** Développement, recette, production : le même pipeline, d’autres réglages. Tu vois quel commit est où, et tu peux rejouer une version qui marchait.
- **Il suit le travail.** Tâches, blocages, échéances, et tes tickets GitHub si tu veux. Chaque alerte dit pourquoi elle est là.
- **Il s’explique.** « En clair » décrit chaque page avec des mots de tous les jours, pour qui n’écrit pas de code.
- **Il montre Docker.** Une carte des conteneurs, images et volumes, et un nettoyage prudent qui ne supprime jamais de données tout seul.
- **Il a de l’humour.** Les exécutions en attente sont des oiseaux sur un fil ; le faucon vole pendant un pipeline, boude quand il échoue et distribue des trophées. Un clic coupe tout ça.

Tes données restent chez toi : pas de cloud, pas de télémétrie, aucun compte à créer ailleurs. Ordinateur et téléphone, thème clair ou sombre, anglais, français et arabe (de droite à gauche).

## Est-ce pour toi ?

SaqrFlow convient à un développeur, un étudiant ou une petite équipe qui veut un outil CI/CD lisible, chez soi ou sur un petit serveur. Il est jeune. Il ne remplace pas Jenkins ou GitHub Actions dans une grande entreprise : pas de greffons, pas de grappe de serveurs, pas d’authentification unique.

Ce n’est pas non plus un outil d’automatisation générale comme n8n : son domaine, c’est le code, les tests et les déploiements.

> [!IMPORTANT]
> Un pipeline exécute des commandes avec les droits de son agent. Ne valide que des pipelines que tu as relus, et n’expose jamais SaqrFlow directement sur Internet. Voir [Sécurité](docs/security.md) (en anglais).

## Documentation

| | |
|---|---|
| Installer, premier pipeline, agents, réglages | [English](docs/installation.md) · [Français](docs/installation.fr.md) · [العربية](docs/installation.ar.md) |
| Le pipeline dans un fichier, comme un Jenkinsfile : tutoriel, clés, tests | [English](docs/pipeline-file.md) · [Français](docs/pipeline-file.fr.md) · [العربية](docs/pipeline-file.ar.md) |
| Protection des comptes, secrets et exécutions | [Security](docs/security.md) (en anglais) |
| Organisation du code | [Architecture](docs/architecture.md) (en anglais) |
| Participer, traduire, signaler un problème | [Contributing](CONTRIBUTING.md) (en anglais) |

## Licence

[AGPL-3.0](LICENSE). Utilise-le, modifie-le et partage-le, au travail aussi. Si tu proposes une version modifiée à d’autres, même par le réseau, partage aussi son code source.
