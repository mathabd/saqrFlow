// Aide de SaqrFlow, chargée seulement à l'ouverture de la page Aide.
// Texte fixe écrit ici ; les seules données vivantes viennent de /api/etat (variable D du tableau).
'use strict';
(() => {
const S = {projets: [], agents: [], execs: [], alertes: []}; // données SaqrFlow lues à l'ouverture de l'aide
const enCours = () => S.execs.find(x => ['en_attente', 'en_cours'].includes(x.statut));
const FLUX = [
  {titre:'Projet', texte:'Un dépôt Git ou un dossier, des membres avec un rôle, des tâches à suivre jusqu’au bout.',
    vif: () => `${S.projets.length} projet(s)`},
  {titre:'Pipeline', texte:'SaqrFlow lit les fichiers du dépôt, reconnaît la technologie et propose les étapes. Un responsable les relit et les valide : rien ne s’exécute avant.',
    vif: () => { const n = S.alertes.filter(a => a.type === 'pipeline' && a.niveau === 'info').length; return n ? `${n} à valider` : 'rien à valider'; }},
  {titre:'Environnement', texte:'Développement, recette, production : le même pipeline, avec d’autres variables, secrets, branche et cible de déploiement.',
    vif: () => { const e = [...new Set(S.execs.map(x => x.environnement).filter(Boolean))]; return e.length ? h(e.slice(0, 3).join(' · ')) : 'aucun lancement'; }},
  {titre:'Agent', texte:'La machine qui exécute : celle de SaqrFlow, une autre machine par SSH, ou un conteneur Docker neuf à chaque fois.',
    vif: () => { const x = enCours(); return x ? `${h(x.projet)} en cours` : `${S.agents.filter(a => a.actif).length} agent(s) actif(s)`; }},
  {titre:'Résultat', texte:'Le journal défile en direct, les artefacts se téléchargent, et un échec apparaît dans « À traiter » avec le lien vers l’exécution.',
    vif: () => { const x = S.execs.find(y => y.fin); return x ? `${h(NOMS_X[x.statut] || x.statut)} · ${h(x.projet)}` : 'aucune exécution'; }},
];
const NOMS_X = {reussi:'Réussi', echec:'Échec', annule:'Annulé'};
const TACHES = [
  {titre:'Comprendre pourquoi une application ne va pas', sous:'Journaux, erreurs, moment du problème', i:'journaux', etapes:['Ouvre <a href="#journaux">Journaux</a> : les sources avec des erreurs sont en rouge.', 'Touche une source. Les barres montrent quand les lignes ont été écrites ; le rouge, quand les erreurs ont commencé.', 'Touche une barre pour ne voir que ce moment, ou « erreurs » pour ne garder qu’elles.', 'Compare avec un lancement précédent grâce à la liste en haut du journal.'], aller:['#journaux','Ouvrir les journaux']},
  {titre:'Par où commencer ?', sous:'Les trois premiers gestes', i:'', etapes:['<b>Ajoute tes projets</b> : <a href="#projets/nouveau/lot">un dossier de projets</a> les ajoute tous d’un coup.', '<b>Lance-en un</b> pour l’essayer : ouvre-le, onglet Lancer, puis Démarrer.', '<b>Valide son pipeline</b> : onglet Pipeline, relis les étapes, « Enregistrer et valider ». Le bouton ▶ construit et teste alors une copie propre du projet.', 'Agents et Administration peuvent attendre : ils ne servent qu’avec plusieurs machines ou plusieurs personnes.'], aller:['#projets','Mes projets']},
  {titre:'Lancer un projet sur cette machine', sous:'Démarrer, voir, arrêter', i:'projets', etapes:['Ouvre le projet, onglet <b>Lancer en local</b>.', 'SaqrFlow propose la commande d’après les fichiers du projet. Corrige-la si besoin.', '<b>Démarrer</b> : le journal s’affiche, et le lien « Ouvrir l’application » apparaît quand elle annonce son adresse.', '<b>Arrêter</b> ferme l’application. Elle s’arrête aussi avec SaqrFlow.'], aller:['#projets','Mes projets']},
  {titre:'Ajouter un projet, ou tous', sous:'Dépôt Git, dossier, ou dossier de projets', i:'projets', etapes:['Ouvre <a href="#projets/nouveau">Projets → Ajouter des projets</a>.', '<b>Un projet</b> : choisis son dossier, le reste se remplit tout seul. Ou donne l’adresse de son dépôt Git.', '<b>Un dossier de projets</b> : SaqrFlow trouve les projets Git, tu coches ceux à ajouter. Les dossiers sans Git sont listés à part.', 'Tu deviens responsable du projet ; ajoute les autres personnes dans l’onglet Paramètres et membres.'], aller:['#projets/nouveau','Ajouter des projets']},
  {titre:'Assigner une tâche et suivre son avancement', sous:'Statut, responsable, échéance', i:'projets', etapes:['Dans le projet, onglet Tâches : écris le titre puis Entrée.', 'Touche la tâche pour choisir la personne, l’échéance, la priorité et la tâche dont elle dépend.', 'Change le statut directement sur sa carte ; la barre du projet montre l’avancement.'], aller:['#projets','Ouvrir les projets']},
  {titre:'Suivre ses tickets GitHub', sous:'Repris tout seuls dans les tâches', i:'projets', etapes:['Si le dépôt du projet est sur GitHub, ses tickets deviennent des tâches, avec le statut et la priorité de ton tableau GitHub.', 'La mise à jour se fait toute seule ; « Synchroniser » la fait tout de suite.', 'GitHub fait référence : change le ticket là-bas, avec le lien « #12 ↗ ». SaqrFlow n’écrit rien sur GitHub.', 'Pour arrêter : onglet Paramètres du projet.'], aller:['#projets','Choisir le projet']},
  {titre:'Savoir quoi faire ensuite', sous:'Le guide de chaque projet', i:'projets', etapes:['En haut de chaque projet, <b>Prochaine étape</b> dit quoi faire, pourquoi, et donne le bouton.', 'SaqrFlow remplit seul la description, le dépôt, le pipeline et les environnements, d’après les fichiers et les branches. Il ne remplace jamais ce que tu as écrit.', 'Plusieurs pipelines à valider ? L’Accueil les montre ensemble avec <a href="#projets/valider">Tout relire</a>.', 'Quand une exécution échoue, les <b>Pistes</b> proposent une explication tirée du journal.'], aller:['#projets','Choisir un projet']},
  {titre:'Lancer à chaque commit', sous:'Le pipeline part tout seul', i:'projets', etapes:['Valide le pipeline du projet.', 'Onglet Environnements, « Lancement automatique » : <b>Activer</b>.', 'Chaque nouveau commit de la branche lance le pipeline. Un environnement protégé se lance toujours à la main.'], aller:['#projets','Choisir un projet']},
  {titre:'Aller vite', sous:'Recherche, filtres, raccourcis', i:'', etapes:['<b>Ctrl K</b>, depuis n’importe quelle page : écris « boutique lancer » ou le titre d’une tâche, puis Entrée.', '<b>/</b> place le curseur dans le filtre des projets ou des tâches.', 'Glisse une carte vers une autre colonne pour changer son statut. Les tâches venues de GitHub se changent sur GitHub.', 'En haut de chaque projet : la branche du dossier, les fichiers modifiés et les commits à envoyer.'], aller:['#projets','Voir les projets']},
  {titre:'Comprendre ce qui bloque', sous:'Alertes avec leur raison', i:'', etapes:['L’<a href="#">Accueil</a> liste ce qui demande ton attention : retard, échéance proche, tâche bloquée, pipeline en échec.', 'Chaque alerte dit pourquoi elle apparaît ; « Ouvrir » mène à la tâche ou à l’exécution.', 'Une tâche « Bloquée » demande la raison, ou la tâche dont elle dépend.'], aller:['#','Voir l’accueil']},
  {titre:'Préparer le pipeline d’un projet', sous:'Détection, relecture, validation', i:'projets', etapes:['Onglet Pipeline : « Détecter la stack ». Rien n’est exécuté pendant la lecture.', 'Corrige le modèle ou le dossier de chaque partie (projets mixtes).', 'Coche les tests à jouer parmi ceux reconnus, puis « Proposer ce pipeline ».', 'Relis les étapes, adapte les commandes, puis « Enregistrer et valider ».'], aller:['#projets','Choisir le projet']},
  {titre:'Déployer en recette ou en production', sous:'Même pipeline, autre environnement', i:'projets', etapes:['Onglet Environnements : ajoute « recette » ou « production » avec son agent et sa branche.', 'Renseigne les variables, les secrets et la cible ; coche « Protégé » pour la production.', 'Active l’étape « Déployer » du pipeline et limite-la à ces environnements, puis lance avec ▶.'], aller:['#projets','Choisir le projet']},
  {titre:'Demander un accord avant de déployer', sous:'Le pipeline se met en pause', i:'projets', etapes:['Onglet Pipeline, étape « Déployer », <b>Options</b> : coche « Attendre l’accord d’un responsable ».', 'Au moment de déployer, l’exécution s’arrête et l’Accueil le signale.', 'Ouvre-la, puis <b>Accepter</b> ou <b>Refuser</b>. Sans réponse après 12 heures, elle est annulée.'], aller:['#projets','Choisir un projet']},
  {titre:'Garder le pipeline avec le code', sous:'Un fichier relu comme le reste', i:'projets', etapes:['Onglet Pipeline : « Copier », puis colle dans <code>.saqrflow.toml</code> à la racine du projet et commite.', 'De retour dans l’onglet, « Suivre ce fichier ».', 'S’il change, SaqrFlow te prévient et montre la différence. La version validée sert jusqu’à ta relecture.'], aller:['#projets','Ouvrir les projets']},
  {titre:'Décrire ses tests dans .saqrflow.toml', sous:'Comme un Jenkinsfile', i:'projets', etapes:['Une étape par niveau de tests : <code>type = "tester"</code>, puis <code>niveau = "unitaires"</code>, <code>"integration"</code>, <code>"fonctionnels"</code> ou <code>"e2e"</code>.', '<code>commande</code> est ton script ; entre trois apostrophes, il peut tenir sur plusieurs lignes.', '<code>rapports = "reports/*.xml"</code> indique les résultats JUnit ; <code>tests_exiges = true</code> bloque la suite si un test échoue ou si aucun n’est joué.', '<code>preuves = "test-results/**"</code> garde les captures et traces d’un échec.', 'Commite le fichier, puis valide-le dans l’onglet Pipeline. Guide complet : <code>docs/pipeline-file.md</code>.'], aller:['#projets','Ouvrir les projets']},
  {titre:'Livrer une version déjà vérifiée', sous:'Le parcours de livraison', i:'projets', etapes:['Onglet Exécutions, en haut : chaque environnement montre le commit de sa dernière réussite.', 'Entre deux environnements, le nombre de commits à livrer.', '« Livrer » joue le pipeline sur le suivant, avec exactement le même commit.'], aller:['#projets','Ouvrir les projets']},
  {titre:'Être prévenu sans surveiller la page', sous:'Notifications du bureau', i:'admin', etapes:['<a href="#admin">Administration</a> : « Tester » envoie une notification sur le bureau de la machine de SaqrFlow.', 'Tu es prévenu pour un échec, un retour au vert et un accord attendu. Une suite de réussites reste silencieuse.', '« Ouvrir » mène droit à l’exécution. « Couper » arrête tout.'], aller:['#admin','Ouvrir Administration']},
  {titre:'Gagner des trophées', sous:'Ou faire taire le faucon', i:'projets', etapes:['Onglet Exécutions d’un projet : les trophées se gagnent avec tes 50 dernières exécutions. Survole un cadenas pour savoir comment.', 'Un retour au vert, une première réussite ou une série de cinq se fêtent.', 'Trop, au bureau ? <a href="#compte">Mon compte</a>, Apparence : passe en mode sérieux.'], aller:['#compte','Ouvrir Mon compte']},
  {titre:'Revenir à une version qui marchait', sous:'Rejouer un ancien commit', i:'projets', etapes:['Onglet Exécutions : ouvre la dernière qui a réussi.', '« Rejouer ce commit… », puis choisis l’environnement. Le code est celui de cette exécution, avec le pipeline d’aujourd’hui.', 'Le même bouton livre en production la version déjà vérifiée en recette.'], aller:['#projets','Choisir un projet']},
  {titre:'Aller plus vite', sous:'Des étapes en même temps', i:'projets', etapes:['Onglet Pipeline : sur une étape qui n’a pas besoin de la précédente, Options, « En même temps que la précédente ».', 'Elles partagent le même dossier : évite deux étapes qui écrivent les mêmes fichiers.', 'L’onglet Exécutions montre la durée de chacune.'], aller:['#projets','Choisir un projet']},
  {titre:'Vérifier les outils d’une machine', sous:'Versions de Java, Node, Python…', i:'agents', etapes:['Dans un environnement, bouton « Vérifier » : SaqrFlow compare ce que demande le pipeline à ce que l’agent possède.', 'Il liste les outils absents et les versions trop anciennes.', 'Installe-les sur l’agent, ou choisis un agent Docker avec une image qui les a.'], aller:['#agents','Voir les agents']},
  {titre:'À quoi servent les agents ?', sous:'Et quand en ajouter un', i:'agents', etapes:['Un agent est une machine qui exécute les pipelines. « local » est celle de SaqrFlow : il marche déjà, sans réglage.', 'Ajoute-en un pour utiliser un autre ordinateur (SSH), ou un environnement neuf à chaque fois (Docker).', 'Administrateur : <a href="#agents">Agents</a> → « Ajouter une autre machine ».', 'SSH : la clé doit déjà être acceptée (<code>ssh machine</code> marche sans mot de passe).', 'Docker : un conteneur neuf par exécution, avec l’image du pipeline.', 'Choisis ensuite cet agent dans l’onglet Environnements du projet.'], aller:['#agents','Ouvrir Agents']},
  {titre:'Gérer les comptes', sous:'Rôles, suspension, mot de passe', i:'admin', etapes:['Touche ton nom en haut à droite, puis <a href="#admin">Administration</a>.', 'Crée le compte avec un mot de passe provisoire et choisis le rôle.', 'Suspendre ferme ses sessions tout de suite ; tout est noté dans le journal.'], aller:['#admin','Ouvrir Administration']},
];
const ETATS = [['success','Réussi : toutes les étapes sont passées.'], ['failure','Échec : une étape a renvoyé une erreur ; le journal montre laquelle.'], ['in_progress','En cours : l’agent l’exécute en ce moment.'],
  ['queued','En attente : une place se libère bientôt.'], ['cancelled','Annulé : arrêté à la demande.'], ['skipped','Ignorée : étape non jouée après un échec ou un arrêt.']];
const MOTS = [
  ['Journaux','Les lignes écrites par tes applications, tes conteneurs Docker et tes pipelines. Les erreurs sont en rouge, les avertissements en orange. Les 5 derniers lancements de chaque projet sont gardés.'],
  ['Couleurs','Rouge : à traiter maintenant. Orange : à surveiller. Vert : vérifié et bon. Bleu : en cours. Gris : rien ne permet encore de juger ; ce n’est jamais une réussite.'],
  ['Résultats des tests','Lus dans les rapports JUnit que Maven, Gradle ou pytest écrivent pendant le pipeline. Pour un autre outil, indique le fichier dans les options de l’étape, « Rapports de tests ».'],
  ['Lancement planifié','Le pipeline part tout seul à heure fixe, par exemple chaque nuit. SaqrFlow doit être ouvert à ce moment ; un lancement manqué est signalé.'],
  ['Projet','Un dépôt ou un dossier, ses membres, ses tâches, son pipeline et ses environnements.'],
  ['Lancer','Démarrer l’application du projet sur la machine de SaqrFlow, dans son vrai dossier.'],
  ['Tâche bloquée','Une tâche qui ne peut pas avancer. Sa raison, ou la tâche dont elle dépend, est toujours indiquée.'],
  ['Dépendance','La tâche qui doit être finie avant celle-ci.'],
  ['Pipeline','La suite d’étapes jouée à chaque exécution : compilation, tests, analyse, packaging, déploiement.'],
  ['Modèle','Un pipeline prêt pour une technologie (Maven, Gradle, Node.js, Python, Rust…), à adapter.'],
  ['Étape','Une commande du pipeline, jouée dans un dossier du dépôt. Elle peut être réservée à certains environnements.'],
  ['Environnement','Développement, recette, production… : agent, branche, variables, secrets et cible propres.'],
  ['Étape facultative','Son échec est signalé en orange, sans arrêter le pipeline ni le faire échouer.'],
  ['Test instable','Il a échoué puis réussi sur le même commit. Le code n’a pas changé : la cause est dans le test ou la machine.'],
  ['Environnement protégé','Seuls les responsables du projet y lancent le pipeline.'],
  ['Agent','La machine qui exécute le pipeline : celle de SaqrFlow, une machine SSH ou un conteneur Docker.'],
  ['Prérequis','Les outils et versions dont le pipeline a besoin sur l’agent.'],
  ['Variable','Une valeur donnée aux étapes, différente selon l’environnement (ex. MODE=recette).'],
  ['Secret','Une valeur cachée (jeton, mot de passe) : jamais affichée, masquée « •••• » dans les journaux.'],
  ['Cible','L’endroit où l’environnement déploie (serveur, URL…), donné aux étapes dans SAQRFLOW_CIBLE.'],
  ['Artefact','Un fichier produit par une exécution (paquet, rapport), à télécharger.'],
  ['Responsable','Règle le projet, valide le pipeline, gère les membres et les environnements protégés.'],
  ['Contributeur','Fait avancer les tâches et lance le pipeline.'],
  ['Observateur','Lit le projet sans rien changer.'],
];
const LAT = I18N.langue === 'fr' ? s => s : s => s.replace('premier-compte', 'first-account').replace('mot-de-passe', 'password').replace('importer', 'import').replace('IDENTIFIANT', 'USERNAME').replace('projets', 'projects'); // mêmes commandes, nom anglais
const FAQ = [
  ['Quelle différence entre « Lancer en local » et « Pipeline ▶ » ?','« Lancer en local » ouvre l’application dans son vrai dossier, pour l’utiliser. Le bouton ▶ joue le pipeline : il construit et teste une copie propre, puis s’arrête avec un résultat.'],
  ['Dois-je régler les agents ?','Non, pas pour commencer : l’agent « local » exécute déjà tes pipelines sur la machine de SaqrFlow.'],
  ['Un de mes dossiers n’est pas proposé','Seuls les projets Git sont ajoutés. Les autres sont listés sous « Sans Git » : crée leur dépôt, puis relance l’analyse.'],
  ['Le bouton ▶ ne lance rien','Le pipeline doit d’abord être validé par un responsable (onglet Pipeline). Un environnement protégé ne se lance que par un responsable.'],
  ['« git clone … impossible »','La branche de l’environnement n’existe pas dans le dépôt, ou la machine de SaqrFlow n’y a pas accès (clé SSH, jeton).'],
  ['Un outil manque sur l’agent','Bouton « Vérifier » de l’environnement : il dit quoi installer. Ou utilise un agent Docker avec une image qui a l’outil.'],
  ['« Action réservée… »','Ton rôle ne le permet pas : demande à un responsable du projet ou à un administrateur.'],
  ['J’ai oublié mon mot de passe','Un administrateur t’en donne un nouveau (Administration). Pour l’administrateur : <code>' + LAT('python -m saqrflow mot-de-passe IDENTIFIANT') + '</code> sur la machine de SaqrFlow.'],
  ['Où sont les secrets ?','Dans le fichier secrets.json du dossier des données, lisible seulement par l’utilisateur de SaqrFlow ; jamais dans la base, le dépôt ou les journaux.'],
];
const CMDS = [['python -m saqrflow','Lance SaqrFlow'], ['python -m saqrflow config','Dossier des données et fichier de réglages'],
  ['python -m saqrflow premier-compte admin','Crée le compte administrateur en console'], ['python -m saqrflow mot-de-passe admin','Nouveau mot de passe pour un compte'], ['python -m saqrflow importer ~/projets','Ajoute tous les projets Git d’un dossier']];
const VISITES = [
  ['#menu a[href="#"]','Accueil','Ce qui demande ton attention, tes tâches, les dernières exécutions et l’avancement des projets.'],
  ['#menu a[href="#projets"]','Projets','Ajoute un projet ou tout un dossier. Chacun a ses tâches, son lancement, son pipeline et ses environnements.'],
  ['#menu a[href="#agents"]','Agents','Les machines qui exécutent les pipelines. « local » est déjà prêt : rien à régler pour commencer.'],
];
const VISITE_FIN = [
  ['#moi','Ton profil','Ton compte, le thème, l’administration et la déconnexion.'],
  ['#aide-lien','Aide','Tu reviens ici quand tu veux. Les petits « ? » à côté des titres expliquent aussi chaque chiffre.'],
];
const VISITE = VISITES.concat(VISITE_FIN);
const etape = () => enCours() ? 3 : -1;
async function lireSF() {
  const [p, a, x, al] = await Promise.all(['projets', 'agents', 'executions-recentes', 'alertes'].map(u => json('/api/sf/' + u).catch(() => [])));
  Object.assign(S, {projets: p, agents: a, execs: x, alertes: al});
}
const norm = s => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
let ouvert = 0, tache = null, mot = null, visite = -1;

function dessinerFlux() {
  poser('#aide-flux', '<div class="flux-ligne" aria-hidden="true"><i></i></div>' + FLUX.map((f,i) => `<button type="button" class="flux-pas" data-a="aide-flux" data-v="${i}" aria-pressed="${i === ouvert}"><b>${i+1}</b><span>${f.titre}</span><small data-vif="${i}"></small></button>`).join(''));
}
async function init() {
  await lireSF(); if (R.vue !== 'aide') return;
  dessinerFlux();
  poser('#aide-taches', TACHES.map((t,i) => `<div class="tache" data-cherche><button type="button" class="tache-tete" data-a="aide-tache" data-v="${i}" aria-expanded="false"><svg viewBox="0 0 16 16" aria-hidden="true">${I[t.i] || ''}</svg><span><b>${t.titre}</b><small>${t.sous}</small></span></button><div class="tache-corps" hidden><ol>${t.etapes.map(e => `<li>${e}</li>`).join('')}</ol><a class="act fort" href="${t.aller[0]}">${t.aller[1]}</a></div></div>`).join(''));
  poser('#aide-etats', ETATS.map(([e,t]) => `<div class="legende" data-cherche>${etat(e)}<span>${t}</span></div>`).join(''));
  poser('#aide-dico', Object.entries(CLAIR.DICO).map(([m, [e, vu, vrai]]) => `<button type="button" class="carte-d" data-a="aide-dico" aria-pressed="false" data-cherche><span class="emo" aria-hidden="true">${e}</span><b>${m}</b><span class="recto">${h(vu)}</span><span class="verso">${h(vrai)}</span></button>`).join(''));
  quiz = null; dessinerQuiz();
  poser('#aide-mots', MOTS.map(([m,d],i) => `<button type="button" class="puce" data-a="aide-mot" data-v="${i}" aria-pressed="false" data-cherche>${m}</button>`).join(''));
  poser('#aide-faq', FAQ.map(([q,r]) => `<details class="faq" data-cherche><summary>${q}</summary><div>${r}</div></details>`).join(''));
  poser('#aide-cmds', CMDS.map(([c,t]) => [LAT(c),t]).map(([c,t]) => `<div class="cmd" data-cherche><code>${c}</code><span>${t}</span><button type="button" class="act" data-a="copier-texte" data-v="${c}" aria-label="Copier ${c}">Copier</button></div>`).join(''));
  if (R.a) $('#aide-' + R.a)?.scrollIntoView();
  vif();
}
// Cinq questions tirées du dictionnaire : l'image est donnée, le mot est à trouver.
let quiz = null;
const melange = l => l.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
function dessinerQuiz() {
  const z = $('#aide-quiz'); if (!z) return;
  if (!quiz) return poser(z, `<section class="carte quiz">${CLAIR.faucon('surveille')}<div><h3>Quiz du faucon</h3><p class="doux">Cinq images, cinq mots à retrouver. Rien n’est noté, promis.</p><button type="button" class="act fort" data-a="quiz-jouer">Jouer</button></div></section>`);
  const q = quiz.l[quiz.i];
  if (!q) return poser(z, `<section class="carte quiz">${CLAIR.faucon(quiz.bons >= 3 ? 'content' : 'cherche')}<div><h3>${quiz.bons} sur 5</h3><p>${['Le faucon aussi a commencé dans l’œuf.', 'Un début. Les cartes sont juste au-dessus.', 'Les plumes poussent.', 'Solide. Tu peux suivre une réunion technique.', 'Presque un sans-faute !', 'Sans faute. Le faucon te prête son tarbouche.'][quiz.bons]}</p><button type="button" class="act fort" data-a="quiz-jouer">Rejouer</button></div></section>`);
  const [e, vu, vrai] = CLAIR.DICO[q.mot];
  poser(z, `<section class="carte quiz"><span class="emo" aria-hidden="true">${e}</span><div><h3>Question ${quiz.i + 1} sur 5</h3><p>${h(vu)}</p><div class="puces" role="group" aria-label="Réponses">${q.choix.map(m => `<button type="button" class="puce${quiz.dit && m === q.mot ? ' juste' : quiz.dit === m ? ' fausse' : ''}" data-a="quiz-dire" data-v="${m}"${quiz.dit ? ' disabled' : ''}>${m}</button>`).join('')}</div>${quiz.dit ? `<p aria-live="polite"><b>${quiz.dit === q.mot ? 'Oui !' : `C’était « ${q.mot} ».`}</b> ${h(vrai)}</p><button type="button" class="act fort" data-a="quiz-suite">${quiz.i === 4 ? 'Voir le résultat' : 'Suivante'}</button>` : ''}</div></section>`);
}
function vif() {
  if (!$('#aide-flux .flux-pas')) return;
  const e = etape();
  FLUX.forEach((f,i) => { poser(`[data-vif="${i}"]`, f.vif()); $(`.flux-pas[data-v="${i}"]`).classList.toggle('actif', i === e); });
  $('#aide-flux').classList.toggle('calme', etape() < 0);
  poser('#aide-flux-texte', `<b>${FLUX[ouvert].titre}</b> — ${FLUX[ouvert].texte}`);
}
function filtrer() {
  const q = norm($('#aide-q').value.trim()); let n = 0;
  for (const x of $$('[data-cherche]', $('#page'))) { const ok = !q || norm(x.textContent).includes(q); x.hidden = !ok; n += ok; if (q && ok && x.matches('details')) x.open = true; }
  for (const s of $$('.aide-bloc')) s.hidden = !!q && !$$('[data-cherche]', s).some(x => !x.hidden);
  let message = '';
  if (q) message = n ? `${n} résultat(s)` : 'Rien trouvé. Essaie un autre mot.';
  poser('#aide-n', message);
}

// Visite guidée : met en avant chaque zone, avec une carte à côté.
function placer(v, c) {
  const r = c.getBoundingClientRect(), w = v.offsetWidth, hv = v.offsetHeight;
  let x = r.right + 12, y = r.top + r.height/2 - hv/2;
  if (x + w > innerWidth - 8) {
    x = Math.min(innerWidth - w - 8, Math.max(8, r.left + r.width/2 - w/2));
    y = r.bottom + hv + 18 > innerHeight ? r.top - hv - 10 : r.bottom + 10;
  }
  v.style.left = Math.max(8, x) + 'px'; v.style.top = Math.max(8, Math.min(innerHeight - hv - 8, y)) + 'px';
}
function montrerVisite(i, sens = 1) {
  $$('.visite-cible').forEach(x => x.classList.remove('visite-cible'));
  if (i < 0 || i >= VISITE.length) { visite = -1; $('#visite')?.remove(); if (innerWidth <= 860) panneau(false); return; }
  const [sel, titre, texte] = VISITE[i], etroit = innerWidth <= 860;
  if (etroit) panneau(/^#(menu|cote|file|executeurs)/.test(sel));
  const c = $(sel);
  if (!c?.getClientRects().length) return montrerVisite(i + sens, sens);
  visite = i; c.classList.add('visite-cible'); c.scrollIntoView({block:'nearest'});
  let v = $('#visite');
  if (!v) { v = document.createElement('div'); v.id = 'visite'; v.setAttribute('role', 'dialog'); v.setAttribute('aria-label', 'Visite guidée'); document.body.append(v); }
  const fin = i + 1 >= VISITE.length;
  v.innerHTML = `<div class="doux petit">Étape ${i+1} sur ${VISITE.length}</div><b>${titre}</b><p>${texte}</p><div class="visite-boutons"><button type="button" class="act" data-a="visite" data-v="-1">Fermer</button>${i ? `<button type="button" class="act" data-a="visite" data-v="${i-1}" data-s="-1">Précédent</button>` : ''}<button type="button" class="act fort" data-a="visite" data-v="${fin ? -1 : i+1}">${fin ? 'Terminer' : 'Suivant'}</button></div>`;
  setTimeout(() => { placer(v, c); $('.fort', v).focus({preventScroll:true}); }, etroit ? 260 : 0);
}
addEventListener('keydown', e => {
  if (visite < 0) return;
  if (e.key === 'Escape') { e.stopImmediatePropagation(); montrerVisite(-1); }
  else if (e.key === 'ArrowRight') montrerVisite(visite + 1 < VISITE.length ? visite + 1 : -1);
  else if (e.key === 'ArrowLeft' && visite) montrerVisite(visite - 1, -1);
}, true);
addEventListener('hashchange', () => { if (visite >= 0) montrerVisite(-1); });
addEventListener('resize', () => { const c = $('.visite-cible'), v = $('#visite'); if (c && v) placer(v, c); });

Object.assign(A, {
  'aide-flux': b => { ouvert = +b.dataset.v; $$('.flux-pas').forEach(x => x.setAttribute('aria-pressed', String(x === b))); vif(); },
  'aide-tache': b => {
    const i = +b.dataset.v, encore = tache !== i; tache = encore ? i : null;
    $$('.tache').forEach((t,k) => { const o = encore && k === i; t.classList.toggle('ouverte', o); $('.tache-tete', t).setAttribute('aria-expanded', String(o)); $('.tache-corps', t).hidden = !o; });
  },
  'aide-mot': b => {
    const i = +b.dataset.v; mot = mot === i ? null : i;
    $$('#aide-mots .puce').forEach(x => x.setAttribute('aria-pressed', String(+x.dataset.v === mot)));
    poser('#aide-mot', mot == null ? '' : `<b>${MOTS[mot][0]}</b> — ${MOTS[mot][1]}`);
  },
  'aide-dico': b => b.setAttribute('aria-pressed', String(b.getAttribute('aria-pressed') !== 'true')),
  'quiz-jouer': () => { const m = Object.keys(CLAIR.DICO); quiz = {i: 0, bons: 0, dit: '', l: melange(m).slice(0, 5).map(mot => ({mot, choix: melange([mot, ...melange(m.filter(x => x !== mot)).slice(0, 2)])}))}; dessinerQuiz(); },
  'quiz-dire': b => { quiz.dit = b.dataset.v; quiz.bons += quiz.dit === quiz.l[quiz.i].mot; dessinerQuiz(); $('#aide-quiz .fort').focus({preventScroll: true}); },
  'quiz-suite': () => { quiz.i++; quiz.dit = ''; dessinerQuiz(); if (quiz.i === 5 && quiz.bons === 5) FANTAISIE.feter(); $('#aide-quiz button')?.focus({preventScroll: true}); },
  'aide-visite': () => montrerVisite(0),
  visite: b => montrerVisite(+b.dataset.v, +(b.dataset.s || 1)),
});
window.AIDE = {init, vif, filtrer};
})();
