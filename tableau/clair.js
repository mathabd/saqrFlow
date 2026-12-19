// « En clair » : SaqrFlow expliqué à quelqu'un qui n'est pas développeur. Chacun choisit, et change d'avis quand il veut.
// Les phrases viennent des vraies données ; ce qui n'est pas connu n'est pas affirmé.
'use strict';
/* exported CLAIR */ // utilisé par app.js, gestion.js et aide.js
const CLAIR = (() => {
  const lire_c = k => { try { return localStorage.getItem(k); } catch { return null; } }, ecrire = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* vaut alors pour cette visite */ } };
  let profil = lire_c('profil'), lus = new Set((lire_c('clair-lus') || '').split(' ').filter(Boolean)), pas = lire_c('premiers-pas') !== 'non';
  // mot : [dessin, l'image pour comprendre, le sens exact]
  const DICO = {
    projet: ['🏠', 'Une maison en construction : ses plans, ses ouvriers, sa liste de choses à faire.', 'Un dossier de code suivi par Git, avec ses membres, ses tâches et son pipeline.'],
    dépôt: ['🗄️', 'L’armoire où sont rangés les plans, avec toutes leurs anciennes versions.', 'Le dossier Git du projet. GitHub en garde souvent une copie en ligne.'],
    commit: ['📸', 'Une photo du travail à un instant donné. On peut toujours revenir à une photo plus ancienne.', 'Un enregistrement des changements du code, avec un auteur et un titre.'],
    branche: ['🌿', 'Un brouillon à part : on essaie sans abîmer la version au propre.', 'Une suite de commits parallèle à la branche principale.'],
    pipeline: ['👩‍🍳', 'Une recette de cuisine : toujours les mêmes étapes, dans le même ordre, jusqu’au plat.', 'La suite d’étapes jouée à chaque exécution : construire, tester, analyser, livrer.'],
    étape: ['🥕', 'Une ligne de la recette : « éplucher les carottes ». Si elle rate, on ne sert pas le plat.', 'Une commande du pipeline. Son échec arrête la suite, sauf si elle est facultative.'],
    exécution: ['🍲', 'La recette, cuisinée une fois. Elle porte un numéro et se termine bien ou mal.', 'Un passage du pipeline sur un commit, avec son journal et son résultat.'],
    test: ['🧪', 'Goûter avant de servir.', 'Un petit programme qui vérifie qu’une partie de l’application répond comme prévu.'],
    environnement: ['🎭', 'Répétition, générale, première : la même pièce, mais pas le même public.', 'Développement, recette ou production : mêmes étapes, réglages différents.'],
    déployer: ['🚀', 'Ouvrir les portes : la nouvelle version arrive chez les utilisateurs.', 'Installer une version dans un environnement.'],
    agent: ['🔧', 'Le cuisinier : la machine qui fait vraiment le travail.', 'La machine, locale, SSH ou Docker, qui exécute les étapes.'],
    journal: ['📓', 'Le carnet de bord : chaque ligne dit ce que l’application vient de faire.', 'Les lignes écrites par une application ou une étape. Les erreurs sont en rouge.'],
    image: ['📦', 'Le moule à gâteau : il ne se mange pas, il sert à en faire autant qu’on veut.', 'Le modèle à partir duquel Docker crée des conteneurs.'],
    conteneur: ['🍱', 'La boîte-repas : une application et tout ce qu’il lui faut, séparée des autres.', 'Une application lancée à partir d’une image, isolée du reste.'],
    volume: ['🧊', 'Le congélateur : ce qu’on y met reste, même si on jette la boîte-repas.', 'Les données gardées par un conteneur. Le supprimer les efface pour de bon.'],
    secret: ['🗝️', 'La clé de la maison : on s’en sert, on ne la montre pas.', 'Un mot de passe ou une clé, donné au pipeline sans jamais être affiché.'],
  };
  const PAGES = {
    '': 'Ta page du matin. En haut, la santé de chaque [projet] : rouge, il faut agir ; vert, tout va bien ; gris, on ne sait pas encore. Dessous, ce qui t’attend.',
    projets: 'Tous tes projets sur une étagère. Touche une carte pour l’ouvrir. Chaque [projet] a ses tâches et sa recette de cuisine, le [pipeline].',
    'projet/taches': 'La liste de choses à faire. Une carte avance de gauche à droite, jusqu’à « Terminée ». C’est l’onglet le plus utile si tu n’écris pas de code.',
    'projet/local': 'Un bouton pour allumer l’application sur cette machine et l’essayer. L’arrêter ne supprime rien.',
    'projet/pipeline': 'La recette de cuisine du projet : chaque [étape] est jouée dans l’ordre. Un responsable la relit une fois, puis elle sert à chaque [exécution].',
    'projet/executions': 'L’historique des essais. Chaque ligne est une [exécution] du pipeline : vert, elle a réussi ; rouge, elle s’est arrêtée, et on te dit où.',
    'projet/environnements': 'Les scènes où joue l’application : un [environnement] pour essayer, un autre pour le vrai public. On n’ouvre au public que ce qui a réussi avant.',
    'projet/parametres': 'Le nom du projet, son [dépôt] et les personnes qui peuvent le voir ou le modifier.',
    journaux: 'Le carnet de bord de tout ce qui tourne. Tu cherches une panne ? Commence par les lignes rouges du [journal].',
    agents: 'Les machines qui travaillent pour toi. L’[agent] « local » est déjà prêt : tu n’as rien à régler ici pour commencer.',
    docker: 'Les applications rangées en boîtes. Un [conteneur] est une boîte allumée, une [image] est son moule, un [volume] garde les données. Ne supprime jamais un volume sans demander.',
    compte: 'Ton nom, ton mot de passe et l’allure de l’application.',
    admin: 'Qui peut entrer, et avec quels droits. Ici, une erreur se voit : prends ton temps.',
  };
  // Pas de « : » ni de guillemet seul en début de ligne.
  const tenir = t => t.replace(/ ([:;!?»])/g, '\u00a0$1').replace(/« /g, '«\u00a0');
  for (const x of Object.values(DICO)) { x[1] = tenir(x[1]); x[2] = tenir(x[2]); } for (const k in PAGES) PAGES[k] = tenir(PAGES[k]);
  const ETAPE = {compiler: 'assembler l’application', tester: 'vérifier qu’elle marche', analyser: 'relire la qualité du code', empaqueter: 'la mettre en boîte', deployer: 'la mettre en ligne', autre: ''};
  const faucon = (m, c = '') => FANTAISIE.active() ? ERREURS.dessin(m, '', c) : '';
  const mot = (m, t = m) => `<button type="button" class="mot-c" data-b="${h(`${DICO[m][0]} ${DICO[m][1]}`)}">${t}</button>`;
  const cle = () => R.vue === 'projet' ? 'projet/' + (R.b === 'membres' ? 'parametres' : R.b || 'taches') : R.vue;
  return {
    DICO, decouvre: () => profil === 'decouvre', choisi: () => !!profil,
    choisir(p) { profil = p; ecrire('profil', p); if (p === 'decouvre') { lus.clear(); ecrire('clair-lus', null); } },
    // Une phrase en haut de la page, jusqu'à ce que la personne la referme.
    bandeau() {
      const k = cle(); if (profil !== 'decouvre' || !PAGES[k] || lus.has(k || 'accueil')) return '';
      return `<section class="clair" aria-label="En clair">${faucon('accueil')}<p><b>En clair.</b> ${h(I18N.tr(PAGES[k])).replace(/\[([^\]|]+)(?:\|([^\]]+))?\]/g, (_, m, t) => mot(m, t))}</p><button type="button" class="act" data-a="clair-lu" data-v="${h(k || 'accueil')}">Compris</button></section>`;
    },
    lu(k) { lus.add(k); ecrire('clair-lus', [...lus].join(' ')); },
    // Première visite : à qui parle-t-on ? Ensuite, les premiers pas, cochés d'après les vraies données.
    depart({p, x}, peutEcrire) {
      if (!profil) return `<section class="carte clair-choix" aria-label="Choisir le vocabulaire">${faucon('accueil')}<div><h2>On se connaît ?</h2><p class="doux">Dis-moi qui tu es, je choisirai mes mots. Tu changeras d’avis quand tu veux, dans Mon compte.</p><div class="clair-qui">
        <button type="button" data-a="clair-profil" data-v="decouvre"><span class="emo" aria-hidden="true">🐣</span><span><b>Je découvre</b><small>Explique-moi chaque page avec des mots de tous les jours.</small></span></button>
        <button type="button" data-a="clair-profil" data-v="dev"><span class="emo" aria-hidden="true">🛠️</span><span><b>Je développe</b><small>Je connais le métier : va droit au but.</small></span></button></div></div></section>`;
      if (!pas || !peutEcrire) return '';
      const lance = p.some(y => y.suite.length) || x.length, l = [
        ['🥚', 'Ajouter un projet', 'Un dossier suffit, SaqrFlow remplit le reste.', p.length > 0, '#projets/nouveau'],
        ['📝', 'Noter une tâche', 'Même petite : elle apparaîtra dans ton tableau.', p.some(y => y.avancement.total > 0), p[0] ? `#projet/${h(p[0].cle)}/taches` : '#projets'],
        ['👩‍🍳', 'Relire un pipeline', 'La liste des étapes est déjà proposée : lis-la, puis valide-la.', lance || p.some(y => y.modeles.length && !y.a_valider), p.some(y => y.a_valider) ? '#projets/valider' : '#projets'],
        ['🚀', 'Réussir un premier vol', 'Le bouton ▶ en haut d’un projet le lance.', p.some(y => y.suite.some(z => z.statut === 'reussi')), `#projet${p.find(y => !y.a_valider && y.modeles.length) ? `/${h(p.find(y => !y.a_valider && y.modeles.length).cle)}/executions` : 's'}`]];
      const n = l.filter(y => y[3]).length, suivant = l.findIndex(y => !y[3]); if (n === l.length) return '';
      return `<section class="carte pas" aria-label="Premiers pas"><div class="titre-projet"><h2><span aria-hidden="true">${['🥚', '🐣', '🐥', '🦅'][n]}</span> Premiers pas <span class="doux petit">${n} sur ${l.length}</span></h2><button type="button" class="act" data-a="clair-pas">Masquer</button></div><div class="piste" aria-hidden="true"><i data-l="${100 * n / l.length}"></i></div>
        <ol>${l.map(([e, t, s, ok, vers], i) => `<li class="${ok ? 'fait' : i === suivant ? 'suivant' : ''}"><a href="${vers}"><span class="emo" aria-hidden="true">${ok ? '✅' : e}</span><span><b>${t}</b>${ok ? '<span class="cache"> : fait</span>' : ''}<small>${s}</small></span></a></li>`).join('')}</ol></section>`;
    },
    masquerPas() { pas = false; ecrire('premiers-pas', 'non'); },
    remettre() { pas = true; ecrire('premiers-pas', null); },
    // Une exécution racontée sans jargon : ce qui s'est passé, ce que ça change, quoi faire.
    raconter(x, projet, etapes) {
      const type = n => etapes.find(e => e.nom === n)?.type, dit = e => `« ${e.nom} »${ETAPE[type(e.nom)] ? ` (${ETAPE[type(e.nom)]})` : ''}`, livre = x.etapes.filter(e => type(e.nom) === 'deployer'), ou = x.environnement_nom || 'cet environnement';
      const rate = x.etapes.find(e => e.statut === 'echec' && !e.toleree), tolere = x.etapes.filter(e => e.toleree).length, l = [];
      if (x.a_approuver) l.push(`${projet} attend une décision humaine avant « ${x.a_approuver} ».`, 'Rien n’avance tant qu’un responsable n’a pas accepté ou refusé.');
      else if (['en_cours', 'en_attente'].includes(x.statut)) l.push(`Les étapes de ${projet} sont en train de se jouer.`, 'Il n’y a rien à faire. La page se met à jour seule.');
      else if (x.statut === 'reussi') {
        l.push(`${projet} : toutes les étapes obligatoires sont passées.`, livre.some(e => e.statut === 'reussi') ? `La nouvelle version a été envoyée sur « ${ou} ».` : 'Cette exécution n’a rien mis en ligne : elle vérifie seulement que la version est bonne.');
        if (x.tests?.echecs || tolere) l.push('Un point reste à regarder, mais il n’a pas bloqué.');
      } else if (x.statut === 'echec') {
        l.push(rate ? `${projet} : tout s’est arrêté à l’étape ${dit(rate)}.` : `${projet} : l’exécution n’a pas pu aller au bout.`);
        if (rate && type(rate.nom) === 'deployer') l.push(`L’arrêt a eu lieu pendant la mise en ligne : vérifie que l’application répond encore sur « ${ou} ».`);
        else if (livre.length && livre.every(e => !e.debut)) l.push(`La mise en ligne n’a pas commencé : cette exécution n’a rien changé sur « ${ou} ».`);
        l.push(x.pistes[0] ? `Piste : ${x.pistes[0].titre}. ${x.pistes[0].conseil}` : 'À faire : envoie ce résumé à la personne qui développe. La réponse est dans le journal, à la première ligne rouge.');
      } else l.push(`${projet} : l’exécution a été arrêtée avant la fin.`, 'Ce n’est pas une panne. Elle peut être relancée.');
      return l;
    },
    faucon,
  };
})();
Object.assign(A, {
  'clair-profil': b => { CLAIR.choisir(b.dataset.v); if (CLAIR.decouvre()) avis.ok('Parfait. J’explique chaque page, et les mots soulignés s’ouvrent quand tu les touches.'); else avis.ok('Compris, droit au but.'); R.vue === 'compte' ? V.compte.dessiner() : aller(); },
  'clair-lu': b => { CLAIR.lu(b.dataset.v); b.closest('.clair').remove(); $('#page').focus({preventScroll: true}); },
  'clair-pas': () => { CLAIR.masquerPas(); V[''].dessiner(); avis('Masqué. Tu peux les retrouver dans Mon compte, Apparence.'); },
  'clair-pas-oui': () => { CLAIR.remettre(); avis.ok('Les premiers pas sont de retour sur l’accueil.'); },
});
