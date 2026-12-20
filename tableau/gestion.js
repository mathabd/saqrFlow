// SaqrFlow : connexion, accueil, projets, tâches, pipelines, environnements, exécutions, agents, administration.
// Toutes les données viennent de /api/sf ; le serveur vérifie chaque droit, la page ne fait qu'adapter l'affichage.
'use strict';
{ // bloc : aucun nom de ce fichier ne déborde sur app.js
const STATUTS_T = {a_faire:'À faire', en_cours:'En cours', bloquee:'Bloquée', terminee:'Terminée'};
const ETAT_X = {en_attente:'queued', en_cours:'in_progress', reussi:'success', echec:'failure', annule:'cancelled', annulee:'cancelled', ignoree:'skipped', a_approuver:'action_required'};
const NOM_X = {en_attente:'En attente', en_cours:'En cours', reussi:'Réussi', echec:'Échec', annule:'Annulé', annulee:'Annulée', ignoree:'Ignorée', a_approuver:'Accord attendu'};
const TYPES_E = {compiler:'Compilation', tester:'Tests', analyser:'Analyse', empaqueter:'Packaging', deployer:'Déploiement', autre:'Autre'};
const ROLES_P = {responsable:'Responsable', contributeur:'Contributeur', observateur:'Observateur'};
const ROLES_G = {admin:'Administrateur', membre:'Membre', lecteur:'Lecteur'};
const NIVEAU = {grave:'failure', attention:'action_required', info:'neutral'};
const OUTILS = ['java','maven','gradle','node','npm','python','poetry','cargo','docker','android','git','bash'];

const ex = s => etat(ETAT_X[s] || 'neutral', NOM_X[s] || s);
const jour = d => d ? new Date(d + 'T00:00').toLocaleDateString(LOCALE) : '';
const quand = t => t ? new Date(t * 1000).toLocaleString(LOCALE, {dateStyle:'short', timeStyle:'short'}) : '–';
const sf = u => json('/api/sf/' + u);
const moiRole = () => D?.utilisateur?.role;
const ecrit = () => moiRole() && moiRole() !== 'lecteur';
const opts = (l, v) => l.map(([k, t]) => `<option value="${h(k)}"${String(k) === String(v ?? '') ? ' selected' : ''}>${h(t)}</option>`).join('');
const retard = t => { if (!t.echeance || t.statut === 'terminee') return ''; const j = Math.round((new Date(t.echeance + 'T00:00') - new Date(new Date().toDateString())) / 864e5); return j < 0 ? 'ko' : j <= 3 ? 'att' : ''; };
async function envoyer(url, corps) {
  const r = await fetch('/api/sf/' + url, {method:'POST', headers:{'X-Tableau':'1', 'Content-Type':'application/json'}, body: JSON.stringify(corps || {})});
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) connexion();
  if (!r.ok) throw Error(d.erreur || 'Action refusée');
  return d;
}
const tenter = async (f, ok) => { try { const r = await f(); if (ok) avis.ok(ok); return r; } catch (e) { avis.ko(e.message); return null; } };

// --- Connexion ------------------------------------------------------------------
window.connexion = async () => {
  if (window.deconnecte) return;
  window.deconnecte = true;
  const s = await fetch('/api/sf/session').then(r => r.json()).catch(() => ({}));
  $('#cadre').hidden = true; $('#ouvrir-menu').hidden = true; $('.cherche').hidden = true; poser('#sante', ''); poser('#chemin', '');
  const porte = document.createElement('main'); porte.id = 'porte'; document.body.insertBefore(porte, $('#bulle'));
  const champ = (n, t, type = 'text', plus = '') => `<label>${t}<input name="${n}" type="${type}" required ${plus}></label>`;
  // Premier compte sans suggestions de saisie : Brave 1.101 (Wayland) plante en affichant leur menu.
  porte.innerHTML = s.premier ? (s.premier_permis
    ? `<form class="carte formulaire porte" data-f="g-premier">${ERREURS.dessin('accueil', 'SaqrFlow')}<h1>Bienvenue dans SaqrFlow</h1><p class="doux">Crée le compte administrateur. Il gère ensuite les autres comptes et leurs rôles.</p>
        ${champ('identifiant', 'Identifiant', 'text', 'autocomplete="off" pattern="[A-Za-z0-9._@\\-]{2,64}" data-regle="Lettres, chiffres, point, tiret, @ ou « _ » : 2 à 64 caractères, sans espace ni accent."')}${champ('nom', 'Nom affiché', 'text', 'autocomplete="off"')}${champ('mot', 'Mot de passe (10 caractères au moins)', 'password', 'autocomplete="new-password" minlength="10"')}${champ('mot2', 'Mot de passe, encore', 'password', 'autocomplete="new-password" minlength="10"')}
        <button class="act fort">Créer le compte et entrer</button></form>`
    : `<div class="carte porte">${ERREURS.dessin('accueil', 'SaqrFlow')}<h1>SaqrFlow n’a pas encore de compte</h1><p>Ouvre SaqrFlow depuis la machine qui l’héberge (adresse 127.0.0.1) pour créer le compte administrateur.</p></div>`)
    : `<form class="carte formulaire porte" data-f="g-connexion">${ERREURS.dessin('accueil', 'SaqrFlow')}<h1>Connexion</h1>
        ${champ('identifiant', 'Identifiant', 'text', 'autocomplete="username" autofocus')}${champ('mot', 'Mot de passe', 'password', 'autocomplete="current-password"')}
        <button class="act fort">Se connecter</button><p class="doux petit">Mot de passe oublié : demande à un administrateur de le réinitialiser.</p></form>`;
  porte.insertAdjacentHTML('beforeend', `<div class="langues-porte">${choixLangue()}</div>`);
  $('input', porte)?.focus();
};
F['g-connexion'] = async (f, d) => { if (await tenter(() => envoyer('connexion', d))) location.reload(); };
F['g-premier'] = async (f, d) => {
  if (d.mot !== d.mot2) return fautif(f.elements.mot2, 'Les deux mots de passe sont différents.');
  if (await tenter(() => envoyer('premier-compte', d))) location.reload();
};

// --- Compte de l'utilisateur (en-tête) ------------------------------------------------
window.moi = () => {
  const u = D?.utilisateur;
  poser('#moi', u ? `<details class="moi"><summary aria-label="Mon compte et réglages"><span class="pastille" aria-hidden="true">${h(u.nom.slice(0, 1).toUpperCase())}</span><span class="moi-nom">${h(u.nom)}</span></summary>
    <div class="menu-moi carte"><div class="qui"><b>${h(u.nom)}</b><span class="doux petit">${h(u.identifiant)} · ${h(ROLES_G[u.role])}</span></div>
      <a href="#compte">Mon compte</a>${u.role === 'admin' ? '<a href="#admin">Administration</a>' : ''}<a href="#aide">Aide</a>
      <div class="ligne-theme"><span>Thème</span>${choixTheme()}</div><div class="ligne-theme"><span>Langue</span>${choixLangue()}</div><button type="button" class="act" data-a="g-sortir">Se déconnecter</button></div></details>` : '');
  marquerTheme();
};
// Le menu du profil se ferme en cliquant ailleurs, sur un de ses liens, ou avec Échap.
document.addEventListener('click', e => { const m = $('details.moi[open]'); if (m && (!m.contains(e.target) || e.target.closest('.menu-moi a'))) m.removeAttribute('open'); });
addEventListener('keydown', e => { const m = e.key === 'Escape' && $('details.moi[open]'); if (m) { m.removeAttribute('open'); $('summary', m).focus(); } });
Object.assign(A, {
  'g-sortir': async () => { await fetch('/api/sf/deconnexion', {method:'POST', headers:{'X-Tableau':'1'}}); location.hash = ''; location.reload(); },
  'g-fermer': b => b.closest('dialog')?.close(),
});
F['g-mdp'] = async (f, d) => {
  if (d.nouveau !== d.encore) return fautif(f.elements.encore, 'Les deux nouveaux mots de passe sont différents.');
  if (await tenter(() => envoyer('mot-de-passe', d), 'Mot de passe changé. Les autres sessions sont fermées.')) { f.reset(); await V.compte.init(); }
};

// --- Aller partout : Ctrl K ---------------------------------------------------------------------
const simple = t => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
let cible = [], rang = 0;
async function ouvrirRecherche() {
  if ($('#g-trouve') || window.deconnecte || $('dialog[open]')) return;
  cible = menu().map(([v, t]) => ({t, s:'Page', l:'#' + v}));
  if (ecrit()) cible.push({t:'Ajouter des projets', s:'Action', l:'#projets/nouveau'});
  const d = dialogue(`<input type="text" id="g-trouve" placeholder="Projet, tâche, page… par exemple « ${h('boutique lancer')} »" aria-label="Rechercher" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="g-trouves"><ul id="g-trouves" role="listbox" aria-label="Résultats"></ul>
    <p class="doux petit aide-clavier"><kbd>↑</kbd> <kbd>↓</kbd> choisir · <kbd>Entrée</kbd> ouvrir · <kbd>Échap</kbd> fermer</p>`);
  d.classList.add('recherche'); d.setAttribute('aria-label', 'Rechercher'); trouver();
  const [p, m] = await Promise.all([sf('projets').catch(() => []), sf('mes-taches').catch(() => [])]);
  for (const x of p) { const l = `#projet/${x.cle}`; cible.push({t:x.nom, s:'Projet', l, plus:x.cle}, ...ONGLETS_P.map(([k, t]) => ({t:`${x.nom} › ${t}`, s:'Projet', l:`${l}/${k}`, fin:true}))); }
  for (const x of m) cible.push({t:x.titre, s:`Tâche · ${x.projet}`, l:`#projet/${x.cle}/taches/${x.id}`, fin:true});
  if (d.open) trouver();
}
// « fin » : proposé seulement quand on a commencé à écrire.
function trouver() {
  const q = simple($('#g-trouve').value).split(/\s+/).filter(Boolean), note = x => { const t = simple(x.t); return (t.startsWith(q[0] || '') ? 0 : 1000) + t.length; };
  let l = cible.filter(x => q.length ? q.every(m => simple(`${x.t} ${x.s} ${x.plus || ''}`).includes(m)) : !x.fin);
  if (q.length) l.sort((a, b) => note(a) - note(b));
  else { const p = l.filter(x => x.s === 'Projet').slice(0, 6); l = [...p, ...l.filter(x => x.s !== 'Projet')]; } // rien d'écrit : quelques projets, puis les pages
  rang = 0; poser('#g-trouves', l.slice(0, 12).map((x, i) => `<li role="option" id="g-t-${i}" aria-selected="${!i}"><a href="${h(x.l)}" tabindex="-1"><span>${h(x.t)}</span><span class="doux petit">${h(x.s)}</span></a></li>`).join('') || '<li class="doux vide">Rien ne correspond.</li>');
  $('#g-trouve').setAttribute('aria-activedescendant', l.length ? 'g-t-0' : '');
}
A['g-chercher'] = ouvrirRecherche;
addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') { e.preventDefault(); void ouvrirRecherche(); return; }
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.target.closest?.('input, textarea, select, dialog')) { const c = $('[data-filtre]'); if (c) { e.preventDefault(); c.focus(); } return; }
  if (e.target.id !== 'g-trouve') return;
  const l = $$('#g-trouves [role=option]'); if (!l.length) return;
  if (e.key === 'Enter') { e.preventDefault(); $('a', l[rang]).click(); }
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault(); rang = (rang + (e.key === 'ArrowDown' ? 1 : -1) + l.length) % l.length;
    l.forEach((x, i) => x.setAttribute('aria-selected', String(i === rang))); l[rang].scrollIntoView({block:'nearest'}); e.target.setAttribute('aria-activedescendant', l[rang].id);
  }
});
document.addEventListener('click', e => { const a = e.target.closest('#g-trouves a'), d = a?.closest('dialog'); if (d) { d.close(); d.remove(); } }); // y compris vers la page déjà ouverte
document.addEventListener('input', e => {
  if (e.target.id === 'g-trouve') trouver();
  else if (e.target.id === 'g-p-q') { filtreP.q = e.target.value; listeProjets(); }
  else if (e.target.id === 'g-t-q') { filtreT.q = e.target.value; dessinerKanban(); }
});

// --- Accueil ------------------------------------------------------------------------------
V[''] = {base: () => `<div><div class="tete"><div><h1 id="g-bonjour">Accueil</h1><div class="doux">Ce qui demande ton attention, tes tâches et l’état des projets.</div></div>
    <span class="actions">${ecrit() ? '<a class="act fort" href="#projets/nouveau">Ajouter des projets</a>' : ''}</span></div>
    <div id="g-depart"></div><section id="g-s-mur"><div class="titre-projet"><h2>Santé des projets</h2><span id="g-bilan" class="bilan" aria-live="polite"></span></div><div id="g-mur" class="mur"></div></section>
    <div id="g-chiffres" class="grille"></div>
    <div class="duo accueil"><section id="g-s-alertes"><h2>À traiter</h2><div id="g-alertes" class="cadre"><div class="vide">Lecture…</div></div></section>
    <div><section id="g-s-mes"><h2>Mes tâches</h2><div id="g-mes" class="cadre"></div></section><section id="g-s-execs"><h2>Dernières exécutions</h2><div id="g-execs" class="cadre"></div></section></div></div>
    <div class="titre-projet"><h2>Projets actifs</h2><a href="#projets">Tous les projets</a></div><div id="g-projets" class="grille projets"></div></div>`,
  async init() {
    const [a, m, p, x, e] = await Promise.all(['alertes', 'mes-taches', 'projets', 'executions-recentes', 'en-marche'].map(u => sf(u).catch(() => null)));
    if (R.vue !== '') return;
    p?.forEach(y => y.marche = y.cle in (e || {}));
    page.acc = {a: a || [], m: m || [], p: p || [], x: x || []}; page.lu = Date.now(); this.dessiner();
  },
  vif() { chemin(['Accueil']); if (D.utilisateur) poser('#g-bonjour', `Bonjour ${h(D.utilisateur.nom)}`); if (page.acc && Date.now() - page.lu > (page.acc.x.some(actif_x) ? 3000 : 15000)) { page.lu = Date.now(); this.init(); } },
  dessiner() {
    const {a, m, p, x} = page.acc, c = (n, v, s, l, vers, cl = '') => `<a class="carte chiffre verdict ${cl}" href="${l}"${vers ? ` data-a="g-vers" data-v="${vers}"` : ''}><div class="nom">${n}</div><div class="val">${v}</div><div class="sous">${s}</div></a>`;
    const retards = a.filter(y => y.type === 'echeance' && y.niveau === 'grave').length, echecs = a.filter(y => y.type === 'pipeline' && y.niveau === 'grave').length;
    poser('#g-depart', CLAIR.depart(page.acc, ecrit())); dessinerMur(p);
    poser('#g-chiffres', c('Projets', p.length, `${p.reduce((s, y) => s + y.avancement.total - y.avancement.terminee, 0)} tâche(s) ouverte(s)`, '#projets')
      + c('Mes tâches', m.length, `${m.filter(t => retard(t) === 'ko').length} en retard`, '#', 'g-s-mes', m.some(t => retard(t) === 'ko') ? 'ko' : '')
      + c('En retard', retards, 'échéances dépassées', '#', 'g-s-alertes', retards ? 'ko' : p.some(y => y.avancement.total) ? 'ok' : '')
      + c('Pipelines en échec', echecs, x.length ? 'dernière exécution' : 'aucun pipeline exécuté', '#', 'g-s-execs', echecs ? 'ko' : x.some(y => y.statut === 'reussi') ? 'ok' : ''));
    // La même alerte sur plusieurs projets tient sur une ligne, avec un lien par projet.
    const groupes = new Map(); for (const y of a) { const k = y.niveau + y.titre; groupes.set(k, [...groupes.get(k) || [], y]); }
    poser('#g-alertes', a.length ? '<ul class="alertes-liste">' + [...groupes.values()].map(g => { const y = g[0], n = g.length; return `<li class="niveau-${y.niveau}${n > 1 ? ' groupe' : ''}">${etat(NIVEAU[y.niveau], '')}<div><b>${h(y.titre)}</b>${n > 1 ? ` <span class="badge">${n} projets</span>` : ''}<div class="doux">${h(y.pourquoi)}</div>${n > 1 ? `<div class="puces">${g.map(z => `<a class="puce" href="${h(z.lien)}">${h(z.projet)}</a>`).join('')}</div>` : ''}</div>${n > 1 ? y.type === 'pipeline' && y.niveau === 'info' && ecrit() ? '<a class="act" href="#projets/valider">Tout relire</a>' : '' : `<span class="doux petit">${h(y.projet)}</span><a class="act" href="${h(y.lien)}">Ouvrir</a>`}</li>`; }).join('') + '</ul>'
      : `<div class="vide avec-faucon">${ERREURS.dessin('content', 'OK')}<div>${etat('success', 'Rien à signaler')}<div class="doux">Aucune échéance proche, aucune tâche bloquée, aucun pipeline en échec.</div></div></div>`);
    poser('#g-mes', m.length ? `<table><tbody>${m.map(t => `<tr><td><a href="#projet/${h(t.cle)}/taches/${t.id}">${h(t.titre)}</a><div class="doux petit">${h(t.projet)}</div></td><td>${h(STATUTS_T[t.statut])}</td><td class="n ${retard(t)}">${jour(t.echeance)}</td></tr>`).join('')}</tbody></table>`
      : '<div class="vide">Aucune tâche ouverte ne t’est assignée.</div>');
    poser('#g-execs', x.length ? `<table><tbody>${x.map(y => `<tr><td><a href="#projet/${h(y.cle)}/executions/${y.id}">${h(y.projet)}</a><div class="doux petit">${h(y.environnement || '–')} · n°${y.id}</div></td><td>${ex(y.statut)}</td><td class="n doux">${depuis(y.fin || y.debut || y.cree)}</td></tr>`).join('')}</tbody></table>`
      : '<div class="vide">Aucune exécution pour l’instant.</div>');
    const ouvertes = y => y.avancement.total - y.avancement.terminee, actifs = [...p].sort((y, z) => (z.marche - y.marche) || ouvertes(z) - ouvertes(y) || (z.derniere?.cree || 0) - (y.derniere?.cree || 0)).slice(0, 8);
    poser('#g-projets', p.length ? actifs.map(carteProjet).join('') : `<div class="carte vide">Aucun projet. ${ecrit() ? '<a href="#projets/nouveau">Crée le premier</a>.' : 'Demande à un responsable de t’ajouter à un projet.'}</div>`);
  }};
// Une tuile par projet, les plus urgents d'abord. La couleur dit quoi faire, la raison dit pourquoi ; jamais la couleur seule.
const SANTE = {ko:['À traiter', 'failure'], att:['À surveiller', 'action_required'], ok:['Vérifié', 'success'], neutre:['Pas encore mesuré', 'neutral']}, RANG_S = Object.keys(SANTE);
function dessinerMur(p) {
  $('#g-s-mur').hidden = !p.length;
  poser('#g-bilan', RANG_S.map(k => [k, p.filter(y => y.sante.niveau === k).length]).filter(([, n]) => n).map(([k, n]) => `<span class="${k === 'neutre' ? 'doux' : k}">${etat(SANTE[k][1], `${n} ${SANTE[k][0].toLowerCase()}${n > 1 && /é$/.test(SANTE[k][0]) ? 's' : ''}`)}</span>`).join(''));
  poser('#g-mur', [...p].sort((a, b) => RANG_S.indexOf(a.sante.niveau) - RANG_S.indexOf(b.sante.niveau) || a.nom.localeCompare(b.nom, LOCALE)).map(y => { const cours = y.suite.find(actif_x), cle = `#projet/${h(y.cle)}`;
    return `<a class="tuile ${y.sante.niveau}" href="${cours ? `${cle}/executions/${cours.id}` : y.sante.raison.startsWith('Pipeline en échec') ? `${cle}/executions/${y.suite.find(x => x.statut === 'echec')?.id || ''}` : y.a_valider && y.sante.niveau === 'neutre' ? `${cle}/pipeline` : cle}"><b>${h(y.nom)}</b><span class="petit">${cours ? etat('in_progress', 'Pipeline en cours') : etat(SANTE[y.sante.niveau][1], y.sante.raison)}</span>${suite(y)}</a>`; }).join(''));
}
// Les dernières exécutions en petites barres : hauteur = durée, couleur = résultat.
function suite(y) {
  const l = y.suite.slice(0, 12).reverse(), max = Math.max(1, ...l.map(temps_x)); if (!l.length) return '';
  return `<span class="suite" role="img" aria-label="${l.filter(x => x.statut === 'reussi').length} réussies sur les ${l.length} dernières">${l.map(x => `<i class="${CL_X[x.statut]}" data-h="${Math.max(18, 100 * temps_x(x) / max)}" title="n°${x.id} · ${NOM_X[x.statut]} · ${secondes(temps_x(x))}"></i>`).join('')}</span>`;
}
// Adresse web d'un dépôt Git, ou rien si elle ne s'en déduit pas.
const web = d => { const m = /^(?:https:\/\/|ssh:\/\/git@|git@)([\w.-]+)[:/]([\w./~-]+?)(?:\.git)?\/?$/.exec(d || ''); return m ? `https://${m[1]}/${m[2]}` : ''; };
const nomWeb = u => new URL(u).hostname === 'github.com' ? 'GitHub' : 'Dépôt';
function carteProjet(y) {
  const v = y.avancement, l = `#projet/${h(y.cle)}`, w = web(y.depot), x = y.derniere, reste = v.total - v.terminee;
  return `<article class="carte projet bord-${y.sante.niveau}"><div class="titre-projet"><a class="etendu" href="${l}${y.marche ? '/local' : ''}"><b>${h(y.nom)}</b></a><span>${y.modeles.map(m => `<span class="badge">${h(m)}</span>`).join(' ')}${y.marche ? ' <span class="badge ok">En marche</span>' : ''}</span></div>
    <div class="doux coupe2">${h(y.description || y.depot || 'Sans description')}</div>
    <div><div class="piste" aria-hidden="true"><i data-l="${v.pourcent}"></i></div><div class="sous">${v.total ? `${reste} à faire · ${v.terminee}/${v.total} terminées` : 'Aucune tâche'}${v.bloquee ? ` · <span class="att">${v.bloquee} bloquée(s)</span>` : ''}</div></div>
    ${y.suite.length ? `<div class="ligne-sante"><span class="petit">${etat(SANTE[y.sante.niveau][1], y.sante.raison)}</span>${suite(y)}</div>` : y.sante.niveau === 'neutre' ? '' : `<div class="petit">${etat(SANTE[y.sante.niveau][1], y.sante.raison)}</div>`}
    <div class="raccourcis"><a href="${l}/local">▶ Lancer en local</a>${y.a_valider ? `<a href="${l}/pipeline" class="att">Pipeline à valider</a>` : x ? `<a href="${l}/executions/${x.id}">${ex(x.statut)}</a>` : `<a href="${l}/pipeline">Pipeline</a>`}${w ? `<a href="${h(w)}" target="_blank" rel="noopener">${nomWeb(w)} ↗</a>` : ''}</div></article>`;
}
A['g-vers'] = b => $('#' + b.dataset.v)?.scrollIntoView({block:'start', behavior:'smooth'});

// --- Liste des projets ------------------------------------------------------------------------
V.projets = {base: () => `<div><div class="tete"><div><h1>Projets</h1><div class="doux">Chaque projet a ses tâches, son pipeline et ses environnements.</div></div>
    <span class="actions">${ecrit() ? '<button class="act fort" data-a="g-nouveau">Ajouter des projets</button>' : ''}</span></div><div id="g-creer"></div><div class="filtres" id="g-p-outils"></div><div id="g-liste" class="grille projets"><div class="carte vide">Lecture…</div></div><div id="g-archives"></div></div>`,
  async init() {
    void archives(); // ne rejette jamais
    const [p, d, m] = await Promise.all([sf('projets'), ecrit() ? sf('dossiers-locaux').catch(() => null) : null, sf('en-marche').catch(() => ({}))]);
    if (R.vue !== 'projets') return;
    p.forEach(x => x.marche = x.cle in m);
    page.dossiers = d; page.p = p; page.lu = Date.now(); outilsProjets(); listeProjets();
    if (R.a === 'valider') return validerLot();
    if (R.a === 'nouveau') ajouter(R.b === 'lot' && lotPermis() ? 'lot' : 'un');
  },
  vif() {
    chemin(['Projets']); if (!page.p || page.charge || Date.now() - page.lu < 10000) return;
    const pg = page; pg.charge = true; // ce qui tourne et l'avancement restent à jour sans recharger la page
    Promise.all([sf('projets'), sf('en-marche')]).then(([p, m]) => { if (pg !== page) return; p.forEach(x => x.marche = x.cle in m); page.p = p; listeProjets(); }).catch(() => {}).finally(() => { pg.charge = false; pg.lu = Date.now(); });
  }};
async function archives() {
  const pg = page, l = ecrit() ? await sf('projets-archives').catch(() => []) : []; if (pg !== page) return;
  poser('#g-archives', l.length ? `<details class="carte"><summary>${pluriel(l.length, 'projet archivé', 'projets archivés')}</summary><ul class="secrets">${l.map(x => `<li><span>${h(x.nom)}</span><button type="button" class="act" data-a="g-restaurer" data-v="${h(x.cle)}" aria-label="Restaurer ${h(x.nom)}">Restaurer</button></li>`).join('')}</ul></details>` : '');
}
A['g-restaurer'] = async b => { if (await tenter(() => envoyer(`projets-archives/${encodeURIComponent(b.dataset.v)}/restaurer`), 'Projet restauré.')) location.hash = `#projet/${b.dataset.v}`; };
const filtreP = {q:'', f:'tous', tri:'nom'}, FILTRES_P = {tous:['Tous', () => true], marche:['En marche', y => y.marche], ouvertes:['Tâches à faire', y => y.avancement.total > y.avancement.terminee], bloques:['Bloqués', y => y.avancement.bloquee], valider:['Pipeline à valider', y => y.a_valider], echec:['À traiter', y => y.sante.niveau === 'ko'], surveiller:['À surveiller', y => y.sante.niveau === 'att']};
const TRIS_P = {nom:['Nom', (a, b) => a.nom.localeCompare(b.nom, LOCALE)], reste:['Plus de tâches à faire', (a, b) => (b.avancement.total - b.avancement.terminee) - (a.avancement.total - a.avancement.terminee)], recent:['Activité du pipeline', (a, b) => (b.derniere?.cree || 0) - (a.derniere?.cree || 0)]};
function outilsProjets() {
  poser('#g-p-outils', page.p.length < 2 ? '' : `<input type="search" id="g-p-q" data-filtre placeholder="Filtrer : nom, techno, description…  ( / )" aria-label="Filtrer les projets" value="${h(filtreP.q)}"><span id="g-p-puces" role="group" aria-label="Filtres"></span>
    <label class="tri">Trier par <select id="g-p-tri">${opts(Object.entries(TRIS_P).map(([k, [t]]) => [k, t]), filtreP.tri)}</select></label>`);
}
document.addEventListener('change', e => { if (e.target.id === 'g-p-tri') { filtreP.tri = e.target.value; listeProjets(); } });
const bascule = (action, k, t, n, oui) => `<button type="button" class="filtre" data-a="${action}" data-v="${k}" aria-pressed="${oui}">${t} <span>${n}</span></button>`;
A['g-p-filtre'] = b => { filtreP.f = b.dataset.v; listeProjets(); };
// Deux façons d'ajouter : un projet, ou un dossier que SaqrFlow analyse pour en importer plusieurs.
const MODES = {un:['Un projet', 'Dépôt Git ou dossier'], lot:['Un dossier de projets', 'SaqrFlow les trouve et les ajoute']};
function listeProjets() {
  const p = page.p, mots = simple(filtreP.q).split(/\s+/).filter(Boolean);
  if (filtreP.f !== 'tous' && !p.some(FILTRES_P[filtreP.f][1])) filtreP.f = 'tous';
  poser('#g-p-puces', Object.entries(FILTRES_P).map(([k, [t, f]]) => [k, t, p.filter(f).length]).filter(([k, , n]) => n || k === 'tous').map(([k, t, n]) => bascule('g-p-filtre', k, t, n, k === filtreP.f)).join(''));
  const l = p.filter(FILTRES_P[filtreP.f][1]).filter(y => mots.every(m => simple(`${y.nom} ${y.cle} ${y.description} ${y.modeles.join(' ')}`).includes(m))).sort(TRIS_P[filtreP.tri][1]);
  poser('#g-liste', l.length ? l.map(carteProjet).join('') : `<div class="carte vide">${p.length ? 'Aucun projet ne correspond au filtre.' : 'Aucun projet pour l’instant.'}</div>`);
}
const lotPermis = () => moiRole() === 'admin' || !!page.dossiers?.espace;
function formulaireProjet() {
  const d = page.dossiers, admin = moiRole() === 'admin', liste = d?.dossiers?.length;
  return `<form class="formulaire colonnes" data-f="g-projet">
    ${liste || admin ? `<label>Dossier sur la machine de SaqrFlow${liste ? `<select name="dossier"><option value="">—</option>${d.dossiers.map(x => `<option value="${h(x.chemin)}"${x.importe ? ' disabled' : ''}>${h(x.nom)}${x.importe ? ' (déjà importé)' : ''}</option>`).join('')}</select>` : `<input name="dossier" placeholder="~/projets/boutique" autocomplete="off" spellcheck="false">`}
      <span class="aide">${liste ? `Projets de ${h(d.espace)}. ` : ''}Seuls les fichiers suivis par Git sont utilisés.</span></label>` : ''}
    <label>Dépôt Git<input name="depot" placeholder="https://… ou git@…:moi/projet.git" autocomplete="off"><span class="aide">${liste || admin ? 'Rempli d’après le dossier choisi. Sans dossier, le code est récupéré à cette adresse.' : 'Le pipeline récupère le code ici, à la branche de chaque environnement.'}</span></label>
    <label>Nom<input name="nom" required maxlength="120" placeholder="Boutique en ligne" autocomplete="off"></label>
    <label>Branche principale<input name="branche" list="g-branches" placeholder="vide : branche actuelle du dossier, sinon main" autocomplete="off"><datalist id="g-branches"></datalist></label>
    <label>Description<textarea name="description" rows="2" maxlength="2000"></textarea></label>
    <div class="boutons"><button type="button" class="act" data-a="g-annuler">Annuler</button><button class="act fort">Créer et préparer le pipeline</button></div></form>`;
}
const formulaireLot = () => `<form class="formulaire" data-f="g-analyser">
    <label>Dossier à analyser<input name="chemin" required value="${h(page.lot?.chemin || page.dossiers?.espace || '')}" placeholder="~/projets" autocomplete="off" spellcheck="false">
      <span class="aide">SaqrFlow cherche les projets dans ce dossier et ses sous-dossiers. Il lit seulement, rien n’est exécuté ni modifié.</span></label>
    <div class="boutons"><button type="button" class="act" data-a="g-annuler">Annuler</button><button class="act fort">Analyser</button></div></form><div id="g-lot" aria-live="polite"></div>`;
function ajouter(mode) {
  page.mode = mode;
  poser('#g-creer', `<section class="carte ajout" aria-label="Ajouter des projets"><h2>Ajouter</h2>
    ${lotPermis() ? `<div class="choix" role="group" aria-label="Que veux-tu ajouter ?">${Object.entries(MODES).map(([k, [t, s]]) => `<button type="button" data-a="g-mode" data-v="${k}" aria-pressed="${k === mode}"><b>${t}</b><span>${s}</span></button>`).join('')}</div>` : ''}
    ${mode === 'lot' ? formulaireLot() : formulaireProjet()}</section>`);
  $('#g-creer form input, #g-creer form select')?.focus();
}
async function validerLot() {
  const pg = page; poser('#g-creer', '<div class="carte vide">Lecture des pipelines…</div>');
  const l = await tenter(() => sf('pipelines-a-valider')); if (pg !== page) return;
  if (!l?.length) return poser('#g-creer', l ? `<div class="carte vide">${etat('success', 'Aucun pipeline à valider.')}</div>` : '');
  page.lots = l;
  poser('#g-creer', `<section class="carte ajout"><div class="tete-lot"><div><h2>Pipelines à valider</h2><p class="doux">Voici ce que chaque pipeline exécutera. Lis les commandes, coche ceux qui conviennent. Valider n’exécute rien : tu lances ensuite.</p></div><a class="act" href="#projets">Fermer</a></div>
    <form data-f="g-valider-lot"><div class="relire">${l.map((p, i) => `<article class="carte"><label><input type="checkbox" name="p" value="${i}"> <b>${h(p.nom)}</b></label><ol>${p.etapes.map(e => `<li>${h(e.nom)}${e.dossier ? ` <span class="doux petit">dans ${h(e.dossier)}</span>` : ''}<code>${h(e.commande)}</code></li>`).join('')}</ol><a class="petit" href="#projet/${h(p.cle)}/pipeline">Modifier</a></article>`).join('')}</div>
    <div class="boutons"><button class="act fort" id="g-valider" disabled>Coche au moins un projet</button></div></form></section>`);
}
document.addEventListener('change', e => { if (!e.target.closest('form[data-f=g-valider-lot]')) return; const n = $$('form[data-f=g-valider-lot] input:checked').length, b = $('#g-valider'); b.disabled = !n; b.textContent = n ? `Valider ${pluriel(n, 'pipeline', 'pipelines')}` : 'Coche au moins un projet'; });
F['g-valider-lot'] = async f => {
  const pg = page, choix = $$('input:checked', f).map(x => pg.lots[+x.value]); $('#g-valider').disabled = true; let n = 0;
  for (const p of choix) if (await tenter(() => envoyer(`projets/${encodeURIComponent(p.cle)}/pipeline/valider`, {modifie: p.modifie}))) n++;
  if (n) avis.ok(`${pluriel(n, 'pipeline validé', 'pipelines validés')}.`);
  if (pg === page) { pg.p = await sf('projets').catch(() => pg.p); if (pg !== page) return; outilsProjets(); listeProjets(); await validerLot(); }
};
A['g-nouveau'] = () => ajouter('un');
A['g-mode'] = b => { if (!page.import) ajouter(b.dataset.v); };
A['g-annuler'] = () => { if (page.import) page.import.arret = true; else { page.lot = null; poser('#g-creer', ''); } };
F['g-projet'] = async (f, d) => {
  const pg = page;
  if (d.dossier && f.elements.dossier.matches('input')) { // chemin tapé à la main : est-ce un projet, ou un dossier qui en contient ?
    const r = await tenter(() => sf('dossiers/analyser?chemin=' + encodeURIComponent(d.dossier))); if (!r || pg !== page) return;
    if (r.type === 'lot') { page.lot = r; ajouter('lot'); dessinerLot(); return avis('Ce dossier contient plusieurs projets : choisis ceux à ajouter.'); }
  }
  const p = await tenter(() => envoyer('projets', d), 'Projet créé et rempli d’après ses fichiers.'); if (p && pg === page) location.hash = `#projet/${p.cle}/pipeline`;
};
F['g-analyser'] = async (f, d) => {
  if (page.import) return;
  const pg = page; poser('#g-lot', '<div class="vide">Recherche des projets…</div>');
  const r = await tenter(() => sf('dossiers/analyser?chemin=' + encodeURIComponent(d.chemin)));
  if (pg !== page || page.mode !== 'lot') return;
  page.lot = r; if (r) dessinerLot(); else poser('#g-lot', '');
};
const pluriel = (n, un, des) => `${n} ${n > 1 ? des : un}`;
const ligneLot = (p, i) => `<li><label><input type="checkbox" name="p" value="${i}"${p.importe ? ' disabled' : ' checked'}>
    <span class="quoi"><b>${h(p.nom)}</b>${p.relatif.includes('/') ? ` <span class="doux petit">${h(p.relatif)}</span>` : ''}<span class="doux petit coupe2">${h(p.description || p.depot || 'Sans description')}</span></span></label>
    <span class="marques">${p.modeles.map(m => `<span class="badge">${h(m)}</span>`).join('') || '<span class="badge">technologie inconnue</span>'}${p.branche ? `<span class="badge" title="Branche actuelle${p.branches.length > 1 ? `, ${p.branches.length} branches au total` : ''}">⎇ ${h(p.branche)}</span>` : ''}</span>
    <span class="suite petit" id="g-lot-${i}">${p.importe ? 'Déjà dans SaqrFlow' : ''}</span></li>`;
function dessinerLot() {
  const r = page.lot, git = r.projets.map((p, i) => [p, i]).filter(([p]) => p.git || p.importe), sans = r.projets.filter(p => !p.git && !p.importe), neufs = git.filter(([p]) => !p.importe).length, deja = git.length - neufs;
  const autres = sans.length ? `<details class="sans-git"${git.length ? '' : ' open'}><summary>Sans Git (${sans.length}) <span class="doux petit">pas ajoutés</span></summary>
    <p class="doux petit">Sans Git, SaqrFlow ne connaît ni les branches ni l’historique. Pour en ajouter un, crée son dépôt (« git init », puis un premier commit), puis relance l’analyse.</p>
    <ul class="lot">${sans.map(p => `<li><span class="quoi"><b>${h(p.nom)}</b>${p.relatif.includes('/') ? ` <span class="doux petit">${h(p.relatif)}</span>` : ''}</span><span class="marques">${p.modeles.map(m => `<span class="badge">${h(m)}</span>`).join('')}</span></li>`).join('')}</ul></details>` : '';
  if (!git.length && sans.length) return poser('#g-lot', `<p><b>Aucun projet Git ici.</b></p>${autres}`);
  if (r.type === 'vide') {
    return poser('#g-lot', `<p><b>Aucun projet trouvé ici.</b> ${r.complet ? '' : 'La recherche s’est arrêtée avant la fin, le dossier est trop grand. '}${r.sous.length ? 'Regarde dans un sous-dossier :' : 'Choisis un autre dossier.'}</p>
      <div class="puces">${r.sous.map(n => `<button type="button" class="puce" data-a="g-sous" data-v="${h(n)}">${h(n)}</button>`).join('')}</div>`);
  }
  const bilan = [r.type === 'projet' ? 'Ce dossier est un seul projet' : pluriel(git.length, 'projet Git trouvé', 'projets Git trouvés'), deja && `${deja} déjà dans SaqrFlow`,
    r.copies && pluriel(r.copies, 'copie de travail Git ignorée', 'copies de travail Git ignorées')].filter(Boolean).join(' · ');
  poser('#g-lot', `<form data-f="g-importer"><div class="tete-lot"><b>${bilan}</b>${neufs > 1 ? '<span><button type="button" class="act" data-a="g-tous" data-v="1">Tout cocher</button> <button type="button" class="act" data-a="g-tous">Tout décocher</button></span>' : ''}</div>
    ${r.complet ? '' : '<p class="att petit">Le dossier est très grand : la recherche s’est arrêtée avant la fin. Choisis un dossier plus précis pour voir le reste.</p>'}
    <ul class="lot">${git.map(([p, i]) => ligneLot(p, i)).join('')}</ul>
    ${neufs ? '<progress id="g-avance" value="0" max="1" hidden aria-label="Avancement de l’ajout"></progress><div class="boutons"><button class="act fort" id="g-importer"></button></div>' : '<p class="doux">Tous ces projets sont déjà dans SaqrFlow.</p>'}</form>${autres}`);
  compterLot();
}
const coches = () => $$('#g-lot input[name=p]:checked');
function compterLot() { const b = $('#g-importer'), n = coches().length; if (!b || page.import) return; b.disabled = !n; b.textContent = n ? `Ajouter ${pluriel(n, 'projet', 'projets')}` : 'Coche au moins un projet'; }
A['g-tous'] = b => { if (page.import) return; $$('#g-lot input[name=p]:not(:disabled)').forEach(x => x.checked = !!b.dataset.v); compterLot(); };
A['g-sous'] = b => { const c = $('#g-creer [name=chemin]'); c.value = page.lot.chemin.replace(/[\\/]$/, '') + '/' + b.dataset.v; c.form.requestSubmit(); };
document.addEventListener('change', e => {
  if (e.target.matches('#g-lot input[name=p]')) compterLot();
  if (e.target.matches('#g-creer form[data-f=g-projet] [name=dossier], form[data-f=g-parametres] [name=dossier]')) void remplir(e.target.form); // affiche lui-même ses erreurs
});
// Dossier choisi : nom, description, dépôt et branches viennent du projet. Ce que l'utilisateur a écrit n'est jamais remplacé.
async function remplir(f) {
  const dossier = f.elements.dossier.value, pg = page; if (!dossier) return;
  const r = await tenter(() => sf('dossiers/analyser?chemin=' + encodeURIComponent(dossier)));
  if (!r || pg !== page || !f.isConnected || f.elements.dossier.value !== dossier || r.type !== 'projet') return;
  const p = r.projets[0]; page.propose ??= {};
  for (const k of ['nom', 'description', 'depot', 'branche']) { const c = f.elements[k]; if (!c.value || c.value === page.propose[k]) c.value = page.propose[k] = p[k]; }
  poser('#g-branches', listeBranches(p.branches));
}
const listeBranches = l => l.map(b => `<option value="${h(b)}"></option>`).join('');
F['g-importer'] = async () => {
  if (page.import) return;
  const pg = page, choix = coches().map(x => +x.value), suivi = page.import = {arret:false}, barre = $('#g-avance'), bilan = {importe:0, sans_pipeline:0, present:0, echec:0};
  if (!choix.length) { page.import = null; return; }
  $$('#g-creer input, #g-creer button:not([data-a=g-annuler])').forEach(x => x.disabled = true);
  $('#g-creer [data-a=g-annuler]').textContent = 'Arrêter'; barre.hidden = false; barre.max = choix.length;
  for (const [n, i] of choix.entries()) { // un par un : l'avancement est réel et chaque échec reste isolé
    if (suivi.arret || pg !== page) break;
    $('#g-importer').textContent = `Ajout ${n + 1} sur ${choix.length}…`; poser(`#g-lot-${i}`, etat('in_progress', 'Ajout…'));
    let r; try { r = await envoyer('dossiers/importer', {dossier: pg.lot.projets[i].chemin}); } catch (e) { r = {statut:'echec', message: e.message}; }
    if (pg !== page) return;
    bilan[r.statut]++; barre.value = n + 1;
    const l = r.cle ? ` <a href="#projet/${h(r.cle)}/pipeline">Ouvrir</a>` : '';
    poser(`#g-lot-${i}`, r.statut === 'importe' ? etat('success', 'Ajouté, pipeline à valider') + l : r.statut === 'echec' ? `${etat('failure', 'Échec')} ${h(r.message)}` : etat('neutral', r.statut === 'present' ? 'Déjà présent' : 'Ajouté sans pipeline') + (r.statut === 'present' ? '' : ` <span class="doux">${h(r.message.replace(/^importé, /, ''))}</span>`) + l);
  }
  if (pg !== page) return;
  page.import = null; const ajoutes = bilan.importe + bilan.sans_pipeline, b = $('#g-importer');
  barre.hidden = true; b.textContent = `${pluriel(ajoutes, 'projet ajouté', 'projets ajoutés')}${bilan.echec ? ` · ${pluriel(bilan.echec, 'échec', 'échecs')}` : ''}`;
  $$('#g-creer [data-a=g-mode], #g-creer [name=chemin], #g-creer form[data-f=g-analyser] button').forEach(x => x.disabled = false); $('#g-creer [data-a=g-annuler]').textContent = 'Fermer';
  const [p, d] = await Promise.all([sf('projets').catch(() => null), sf('dossiers-locaux').catch(() => null)]);
  if (pg === page) { if (p) { p.forEach(x => x.marche = pg.p?.some(y => y.cle === x.cle && y.marche)); page.p = p; outilsProjets(); listeProjets(); } if (d) page.dossiers = d; }
};

// --- Un projet ----------------------------------------------------------------------------------
const ONGLETS_P = [['taches', 'Tâches'], ['local', 'Lancer en local'], ['pipeline', 'Pipeline'], ['executions', 'Exécutions'], ['environnements', 'Environnements'], ['parametres', 'Paramètres et membres']];
V.projet = {base: () => `<div><div class="tete"><div><h1 id="g-titre">Projet</h1><div class="doux" id="g-sous"></div></div><span class="actions" id="g-actions"></span></div>
    <div id="g-code"></div><div id="g-guide"></div><nav class="onglets" id="g-onglets" aria-label="Sections du projet"></nav><div id="g-palertes"></div><div id="g-corps"><div class="vide">Lecture du projet…</div></div></div>`,
  async init() {
    const pg = page; let d, erreur; // la réponse d'un onglet déjà quitté ne touche pas au suivant
    try { d = await sf('projets/' + encodeURIComponent(R.a)); } catch (e) { erreur = e; }
    if (pg !== page) return;
    if (erreur) { chemin(['Projets', '#projets'], [R.a]); panne(erreur); return; }
    page.d = d;
    page.lu = Date.now(); this.dessiner(); void lireCode();
  },
  vif() {
    const d = page.d; if (d && Date.now() - (page.code_lu || Infinity) > 15000) void lireCode(); chemin(['Projets', '#projets'], [d?.projet.nom || R.a]); if (!d) return;
    const gh = d.github, actif = d.executions.some(x => ['en_attente', 'en_cours'].includes(x.statut)) || (gh.possible && gh.actif && !gh.vu);
    if (Date.now() - page.lu > (actif ? 4000 : 30000) && !page.charge) { const cle = R.a, pg = page; page.charge = true; sf('projets/' + encodeURIComponent(cle)).then(n => { if (pg !== page) return; page.d = n; page.lu = Date.now(); if (['executions', 'taches'].includes(onglet()) && !page.edition && !R.c && !page.glisse) this.dessiner(); }).catch(() => {}).finally(() => pg.charge = false); }
    if (onglet() === 'executions' && R.c) void journalExecution(); // ne rejette jamais (try/catch interne)
    if (onglet() === 'local') void suivreLocal(); // idem
  },
  dessiner() {
    const d = page.d, p = d.projet, o = onglet();
    poser('#g-titre', h(p.nom)); chemin(['Projets', '#projets'], [p.nom]);
    poser('#g-sous', `${p.description ? h(p.description) + '<br>' : ''}<span class="doux petit">${[ROLES_P[d.mon_role], p.depot || p.dossier || 'sans source', 'branche principale ' + p.branche].map(h).join(' · ')}</span>`);
    poser('#g-actions', d.environnements.length && d.mon_role !== 'observateur' && moiRole() !== 'lecteur' ? '<span class="doux petit">Pipeline</span>' + d.environnements.map(e => `<button class="act${e.nom === 'development' && !e.obstacle ? ' fort' : ''}" data-a="g-lancer" data-v="${h(e.nom)}" ${e.obstacle ? 'disabled ' : ''}title="${h(e.obstacle || `Lancer le pipeline sur ${e.nom}`)}">▶ ${h(e.nom)}</button>`).join('') + (d.environnements.some(e => !e.obstacle) ? '<button class="act" data-a="g-lancer-choix" title="Choisir la branche et les variables de ce lancement">Choisir…</button>' : '') : '');
    poser('#g-onglets', ONGLETS_P.map(([k, t]) => `<a href="#projet/${h(p.cle)}/${k}"${o === k ? ' aria-current="page"' : ''}>${t}${k === 'taches' ? ` <span class="doux">${d.avancement.total - d.avancement.terminee}</span>` : ''}</a>`).join('')); montrerOnglet($('#g-onglets'));
    dessinerGuide(); const al = d.alertes.filter(y => y.type !== 'pipeline' && y.lien !== location.hash); // le guide parle déjà du pipeline, et la page ouverte de son propre accord
    poser('#g-palertes', al.length ? '<ul class="alertes-liste carte">' + al.slice(0, 5).map(y => `<li class="niveau-${y.niveau}">${etat(NIVEAU[y.niveau], '')}<div><b>${h(y.titre)}</b><div class="doux">${h(y.pourquoi)}</div></div><span></span><a class="act" href="${h(y.lien)}">Ouvrir</a></li>`).join('') + '</ul>' : '');
    ({taches: dessinerTaches, local: dessinerLocal, pipeline: dessinerPipeline, environnements: dessinerEnvironnements, executions: dessinerExecutions, parametres: dessinerParametres})[o]();
  }};
const onglet = () => R.b === 'membres' ? 'parametres' : ONGLETS_P.some(([k]) => k === R.b) ? R.b : 'taches';
const peut = r => { const m = page.d?.mon_role, rang = {observateur:0, contributeur:1, responsable:2}; return moiRole() !== 'lecteur' && rang[m] >= rang[r]; };
// La prochaine étape utile du projet, calculée par le serveur ; les étapes facultatives viennent quand l'essentiel est fait.
function dessinerGuide() {
  const l = page.d.guide, rw = peut('contributeur'), n = l.find(x => !x.fait && !x.facultatif) || l.find(x => !x.fait), faits = l.filter(x => x.fait).length, ouvert = $('#g-guide details')?.open;
  if (!n) return poser('#g-guide', '');
  const geste = (x, fort) => { const a = x.action, c = `act${fort ? ' fort' : ''}`; return !a || x.fait ? '' : a.lien ? `<a class="${c}" href="${h(a.lien)}">${h(a.nom)}</a>` : a.agent && moiRole() !== 'admin' ? '<span class="doux petit">par un administrateur</span>' : !rw ? ''
    : a.agent ? `<button type="button" class="${c}" data-a="g-guide-agent" data-v="${a.agent}">${h(a.nom)}</button>` : a.lancer ? `<button type="button" class="${c}" data-a="g-lancer" data-v="${h(a.lancer)}">▶ ${h(a.nom)}</button>` : `<button type="button" class="${c}" data-a="g-auto" data-v="${h(a.auto)}" data-actif="1">${h(a.nom)}</button>`; };
  poser('#g-guide', `<section class="carte guide${n.facultatif ? ' leger' : ''}" aria-label="Prochaine étape"><div class="guide-tete"><span class="compte" title="${faits} étape(s) faites sur ${l.length}">${faits}/${l.length}</span>
      <div><span class="doux petit">${n.facultatif ? 'Tout est prêt. Tu peux aussi :' : 'Prochaine étape'}</span><div><b>${h(n.titre)}</b></div><div class="doux">${h(n.pourquoi)}</div></div>${geste(n, true)}</div>
    <details${ouvert ? ' open' : ''}><summary>Toutes les étapes</summary><ol>${l.map(x => `<li${x.fait ? ' class="faite"' : ''}>${etat(x.fait ? 'success' : 'neutral', x.titre)}${x.facultatif ? ' <span class="badge">facultatif</span>' : ''}${x === n ? '' : geste(x)}</li>`).join('')}</ol></details></section>`);
}
Object.assign(A, {
  'g-guide-agent': async b => { if (await tenter(() => envoyer(`agents/${b.dataset.v}`, {actif: true}), 'Agent activé.')) await recharger(); },
  'g-auto': async b => {
    const actif = !!b.dataset.actif;
    if (await tenter(() => envoyer(`projets/${R.a}/environnements/${encodeURIComponent(b.dataset.v)}/auto`, {actif}), actif ? 'Activé : le prochain commit lancera le pipeline.' : 'Lancement automatique coupé.')) await recharger();
  },
});
// Le code tel qu'il est dans le dossier : branche, modifications, commits à envoyer, derniers commits.
async function lireCode() {
  const pg = page, p = pg.d.projet; pg.code_lu = Infinity;
  const c = p.dossier ? await sf(`projets/${encodeURIComponent(p.cle)}/code`).catch(() => null) : null; if (pg !== page) return;
  pg.code_lu = Date.now();
  const w = web(p.depot), liens = `${w ? `<a class="act" href="${h(w)}" target="_blank" rel="noopener">${nomWeb(w)} ↗</a>` : ''}${p.dossier ? `<button type="button" class="act" data-a="g-copier" data-v="cd ${h(shell(p.dossier))}" title="${h(p.dossier)}">Copier « cd … »</button>` : ''}`;
  if (!c?.commits) return poser('#g-code', liens ? `<div class="code"><span class="actions">${liens}</span></div>` : '');
  const faits = [c.modifies ? `<span class="att">${pluriel(c.modifies, 'fichier modifié', 'fichiers modifiés')}</span>` : '<span class="ok">Aucune modification en cours</span>', c.a_envoyer && `<span class="att">${pluriel(c.a_envoyer, 'commit à envoyer', 'commits à envoyer')}</span>`,
    c.a_recevoir && `<span class="vif">${pluriel(c.a_recevoir, 'commit à recevoir', 'commits à recevoir')}</span>`, !c.suivie && '<span class="doux">branche locale seulement</span>',
    c.distant === 'nouveau' && '<span class="att" data-b="Ce dossier ne l’a pas encore reçu. Pour le recevoir : git pull, dans ce dossier.">Nouveau code à recevoir</span>', c.distant === 'supprimee' && '<span class="att">Branche supprimée du dépôt distant</span>',
    c.suivie && c.distant === 'inconnu' && '<span class="doux">Dépôt distant non vérifié</span>'].filter(Boolean);
  const ligne = x => `<code>${h(x.court)}</code> <span class="titre-commit">${h(x.titre)}</span> <span class="doux petit">${h(x.auteur)}, ${depuis(x.quand)}</span>`, ouvert = $('#g-code details')?.open;
  poser('#g-code', `<div class="code"><b class="branche">⎇ ${h(c.branche || 'commit détaché')}</b>${faits.join('')}${c.commits.length ? `<details${ouvert ? ' open' : ''}><summary>${ligne(c.commits[0])}</summary><ol>${c.commits.slice(1).map(x => `<li>${ligne(x)}</li>`).join('')}</ol></details>` : ''}<span class="actions">${liens}</span></div>`);
}
const shell = c => /^[\w/.~-]+$/.test(c) ? c : `'${c.replaceAll("'", "'\\''")}'`;
A['g-copier'] = b => navigator.clipboard.writeText(b.dataset.v).then(() => avis.ok('Copié : ' + b.dataset.v), () => avis.ko('Copie refusée par le navigateur.'));
// Une réponse arrivée après que l'utilisateur a changé de page ne doit rien redessiner.
const ici = cle => R.vue === 'projet' && R.a === cle;
const recharger = async () => { const cle = R.a, d = await sf('projets/' + encodeURIComponent(cle)); if (!ici(cle)) return; page.d = d; page.lu = Date.now(); V.projet.dessiner(); };
A['g-lancer'] = async b => {
  const cle = R.a, e = page.d.environnements.find(x => x.nom === b.dataset.v);
  if (e.protege && !await demander(`Lancer le pipeline sur « ${e.nom} » ?`, {texte:'Cet environnement est protégé.', oui:'Lancer', danger:true})) return;
  const x = await tenter(() => envoyer(`projets/${cle}/lancer/${encodeURIComponent(e.nom)}`), `Pipeline lancé sur ${e.nom}.`);
  if (x && ici(cle)) location.hash = `#projet/${cle}/executions/${x.id}`;
};
// Lancement avec des choix : branche et variables pour cette fois, ou le commit exact d'une exécution passée. Les réglages de l'environnement ne bougent pas.
function fenetreLancer(x = null, vers = '') {
  const libres = page.d.environnements.filter(e => !e.obstacle), e0 = libres.find(e => e.nom === (vers || x?.environnement_nom || 'development')) || libres[0]; if (!e0) return avis.att('Aucun environnement ne peut être lancé pour l’instant.');
  const d = dialogue(`<form class="formulaire" data-f="g-lancer-choix"${x ? ` data-rejouer="${x.id}"` : ''}><h2>${x ? 'Rejouer ce commit' : 'Lancer le pipeline'}</h2>
    <p class="doux">${x ? `Commit <code>${h(x.revision.slice(0, 7))}</code> de l’exécution n°${x.id}, avec le pipeline actuel. Pour revenir à une version qui marchait, ou livrer ailleurs la version déjà vérifiée.` : 'Ces choix ne valent que pour ce lancement.'}</p>
    <label>Environnement<select name="env">${opts(libres.map(e => [e.nom, e.nom + (e.protege ? ' (protégé)' : '')]), e0.nom)}</select></label><div class="formulaire" id="g-choix"></div>
    <div class="boutons"><button type="button" class="act" data-a="fermer-fenetre">Annuler</button><button class="act fort">▶ Lancer</button></div></form>`);
  d.setAttribute('aria-label', x ? 'Rejouer ce commit' : 'Lancer le pipeline');
  const champs = () => {
    const e = libres.find(y => y.nom === $('[name=env]', d).value), v = Object.entries(e.variables), passe = x?.environnement_nom === e.nom ? x.variables : {};
    poser($('#g-choix', d), `${x ? '' : `<label>Branche<input name="branche" list="g-choix-branches" autocomplete="off" placeholder="${h(e.branche || page.d.projet.branche)}"><datalist id="g-choix-branches">${(page.branches || []).map(b => `<option value="${h(b)}"></option>`).join('')}</datalist></label>`}
      ${v.length ? `<fieldset class="vars-x"><legend>Variables</legend>${v.map(([k, w]) => `<label><code>${h(k)}</code><input data-var="${h(k)}" value="${h(passe[k] ?? w)}" autocomplete="off"></label>`).join('')}</fieldset>` : ''}`);
  };
  champs(); $('[name=env]', d).addEventListener('change', champs);
  if (!x && !page.branches) { const pg = page; sf(`projets/${encodeURIComponent(R.a)}/branches`).then(l => { if (pg !== page) return; pg.branches = l; const z = $('#g-choix-branches', d); if (z) z.innerHTML = l.map(b => `<option value="${h(b)}"></option>`).join(''); }).catch(() => {}); }
}
A['g-lancer-choix'] = () => fenetreLancer();
A['g-rejouer'] = () => fenetreLancer(page.x);
A['g-livrer'] = b => { const y = page.parcours.find(z => z.nom === b.dataset.v).a_livrer; fenetreLancer({id: y.execution, revision: y.revision, environnement_nom: y.de, variables: {}}, b.dataset.v); };
F['g-lancer-choix'] = async (f, d) => {
  const cle = R.a, e = page.d.environnements.find(y => y.nom === d.env), variables = Object.fromEntries($$('[data-var]', f).filter(i => i.value !== e.variables[i.dataset.var]).map(i => [i.dataset.var, i.value]));
  const x = await tenter(() => envoyer(`projets/${encodeURIComponent(cle)}/lancer/${encodeURIComponent(d.env)}`, f.dataset.rejouer ? {rejouer: +f.dataset.rejouer, variables} : {branche: d.branche || '', variables}), `Pipeline lancé sur ${d.env}.`);
  if (!x) return; f.closest('dialog').close(); if (ici(cle)) location.hash = `#projet/${cle}/executions/${x.id}`;
};

// Tâches : colonnes par statut ; une carte s'ouvre en édition.
function dessinerTaches() {
  const d = page.d, l = d.taches, ouverte = R.c && l.find(t => String(t.id) === R.c), gh = d.github, n = l.filter(t => t.github_id).length;
  const suivi = !gh.possible ? '' : !gh.actif ? `<p class="doux petit">Les tickets GitHub ne sont pas repris. <a href="#projet/${h(d.projet.cle)}/parametres">Activer dans Paramètres</a></p>`
    : `<div class="suivi-gh"><span>${gh.erreur ? `${etat('failure', 'GitHub')} ${h(gh.erreur)}` : gh.vu ? `${etat('success', 'À jour avec GitHub')} <span class="doux petit">${n} ticket${n > 1 ? 's' : ''}, ${depuis(gh.vu)}</span>` : etat('in_progress', 'Première lecture des tickets GitHub…')}</span>${peut('contributeur') ? '<button class="act" data-a="g-synchroniser">Synchroniser</button>' : ''}</div>`;
  if (!$('#g-kanban')) poser('#g-corps', `<div class="barre-taches">${peut('contributeur') ? `<form class="ajout-tache" data-f="g-ajout"><input name="titre" required maxlength="200" placeholder="Nouvelle tâche, puis Entrée" aria-label="Titre de la nouvelle tâche"><button class="act fort">Ajouter</button></form>` : ''}
      <input type="search" id="g-t-q" data-filtre placeholder="Filtrer  ( / )" aria-label="Filtrer les tâches" value="${h(filtreT.q)}"><span id="g-t-puces" role="group" aria-label="Filtres"></span></div>
    <div id="g-suivi"></div><div class="zone-taches"><div id="g-kanban" class="kanban"></div></div>`);
  poser('#g-suivi', suivi); dessinerKanban();
  if (ouverte && !$('#g-edition')) editerTache(ouverte);
}
const filtreT = {q:'', moi:false, haute:false, retard:false};
const FILTRES_T = {moi:['À moi', t => t.assignee === D.utilisateur.id], haute:['Priorité haute', t => t.priorite === 'haute'], retard:['En retard', t => retard(t) === 'ko']};
A['g-t-filtre'] = b => { filtreT[b.dataset.v] = !filtreT[b.dataset.v]; dessinerKanban(); };
function dessinerKanban() {
  const d = page.d, gh = d.github, tenue = t => t.github_id && gh.actif, FINIES = 8, mots = simple(filtreT.q).split(/\s+/).filter(Boolean), actives = d.taches.filter(t => t.statut !== 'terminee');
  for (const k in FILTRES_T) if (!d.taches.some(FILTRES_T[k][1])) filtreT[k] = false; // filtre devenu invisible : il ne cache plus rien
  poser('#g-t-puces', Object.entries(FILTRES_T).filter(([, [, f]]) => d.taches.some(f)).map(([k, [t, f]]) => bascule('g-t-filtre', k, t, actives.filter(f).length, filtreT[k])).join(''));
  const l = d.taches.filter(t => Object.entries(FILTRES_T).every(([k, [, f]]) => !filtreT[k] || f(t)) && mots.every(m => simple(`${t.titre} #${t.github_numero || ''} ${t.assignee_nom || t.github_assignes || ''} ${t.github_statut || ''}`).includes(m)));
  const carte = t => `<article class="tache-k${t.statut === 'bloquee' ? ' bloquee' : ''}${String(t.id) === R.c ? ' ouverte' : ''}"${peut('contributeur') && !tenue(t) ? ` draggable="true" data-id="${t.id}"` : ''}><button class="lien-tache" data-a="g-tache" data-v="${t.id}"><b>${h(t.titre)}</b></button>
    <div class="meta">${t.github_url ? `<a class="badge" href="${h(t.github_url)}" target="_blank" rel="noopener" title="Ouvrir le ticket sur GitHub">#${t.github_numero} ↗</a>` : ''}${tenue(t) && t.github_statut && !['Todo', 'À faire', 'En cours', 'In Progress', 'Fermé', 'Done', 'Terminé'].includes(t.github_statut) ? `<span class="badge">${h(t.github_statut)}</span>` : ''}${t.priorite === 'haute' ? '<span class="badge ko">haute</span>' : ''}${t.echeance ? `<span class="badge ${retard(t)}">${jour(t.echeance)}</span>` : ''}<span class="doux">${h(t.assignee_nom || t.github_assignes || 'personne')}</span></div>
    ${t.statut === 'bloquee' ? `<div class="blocage">${h(t.blocage || (t.depend_titre ? `Attend « ${t.depend_titre} »` : ''))}</div>` : ''}
    ${peut('contributeur') && !tenue(t) ? `<select data-g-statut="${t.id}" aria-label="Statut de ${h(t.titre)}">${opts(Object.entries(STATUTS_T), t.statut)}</select>` : ''}</article>`;
  poser('#g-kanban', Object.entries(STATUTS_T).map(([k, t]) => {
    const c = l.filter(x => x.statut === k); if (k === 'terminee') c.sort((x, y) => (y.termine || 0) - (x.termine || 0));
    return `<section class="colonne${c.length ? c.length > 6 && k !== 'terminee' ? ' pleine' : '' : ' sans'}" data-statut="${k}"><h3><span>${t}</span> <span class="doux">${c.length}</span></h3><div class="cartes">${(k === 'terminee' && !page.finies ? c.slice(0, FINIES) : c).map(carte).join('') || '<div class="doux petit vide">—</div>'}</div>${k === 'terminee' && c.length > FINIES ? `<button class="act" data-a="g-finies">${page.finies ? 'Réduire' : `Voir les ${c.length - FINIES} autres`}</button>` : ''}</section>`;
  }).join(''));
}
// Glisser une carte vers une autre colonne change son statut (la liste de la carte fait la même chose au clavier et au téléphone).
document.addEventListener('dragstart', e => { const c = e.target.closest?.('.tache-k[data-id]'); if (!c) return; page.glisse = c.dataset.id; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', c.dataset.id); c.classList.add('glissee'); });
document.addEventListener('dragover', e => { const c = page.glisse && e.target.closest?.('.colonne[data-statut]'); $$('.colonne.vise').forEach(x => x !== c && x.classList.remove('vise')); if (c) { e.preventDefault(); c.classList.add('vise'); } });
document.addEventListener('dragend', () => { page.glisse = null; $$('.vise, .glissee').forEach(x => x.classList.remove('vise', 'glissee')); });
document.addEventListener('drop', async e => {
  const c = page.glisse && e.target.closest?.('.colonne[data-statut]'); if (!c) return;
  e.preventDefault(); const i = page.glisse, t = page.d.taches.find(x => String(x.id) === i); page.glisse = null;
  if (t && t.statut !== c.dataset.statut) await changerStatut(t, c.dataset.statut);
});
async function changerStatut(t, statut) {
  const d = {statut};
  if (statut === 'bloquee' && !t.blocage && !t.depend_de) { const r = await demander('Qu’est-ce qui bloque cette tâche ?', {champ:{nom:'Raison du blocage'}, oui:'Marquer bloquée'}); if (!r) return false; d.blocage = r; }
  if (!await tenter(() => envoyer(`projets/${R.a}/taches/${t.id}`, d), `Statut : ${STATUTS_T[statut]}.`)) return false;
  await recharger(); return true;
}
// La tâche s'ouvre dans une fenêtre. La fermer avec une saisie non enregistrée demande confirmation.
const saisie = f => JSON.stringify([...new FormData(f)]);
async function fermerTache(sur) {
  const d = $('#g-edition'); if (!d || (!sur && d.depart !== saisie($('form', d)) && !await demander('Fermer sans enregistrer ?', {texte:'Tes changements sur cette tâche seront perdus.', oui:'Fermer', danger:true}))) return;
  d.finir();
}
function editerTache(t) {
  const d = page.d, m = d.membres, rw = peut('contributeur'), gh = t.github_id && d.github.actif;
  const pg = page; page.edition = true;
  const f = dialogue(`<form class="formulaire edition" data-f="g-tache" data-v="${t.id}"><div class="tete"><h2>${rw ? 'Modifier la tâche' : 'Tâche'} n°${t.id}</h2><button type="button" class="act" data-a="g-fermer-tache">Fermer</button></div>
    ${gh ? `<p class="doux">Suit le ticket <a href="${h(t.github_url)}" target="_blank" rel="noopener">#${t.github_numero} sur GitHub ↗</a>. Le titre, le statut, la priorité, l’échéance et la dépendance se changent là-bas.${t.github_statut ? ` Statut GitHub : <b>${h(t.github_statut)}</b>.` : ''}</p>` : ''}
    <label>Titre<input name="titre" value="${h(t.titre)}" required maxlength="200"></label><label>Description<textarea name="description" rows="3" maxlength="5000">${h(t.description)}</textarea></label>
    <div class="cote"><label>Statut<select name="statut">${opts(Object.entries(STATUTS_T), t.statut)}</select></label><label>Priorité<select name="priorite">${opts([['basse','Basse'],['normale','Normale'],['haute','Haute']], t.priorite)}</select></label>
    <label>Assignée à<select name="assignee"><option value="">Personne</option>${opts(m.map(x => [x.id, x.nom]), t.assignee)}</select></label><label>Échéance<input name="echeance" type="date" value="${h(t.echeance || '')}"></label></div>
    <label>Dépend de<select name="depend_de"><option value="">Aucune tâche</option>${opts(d.taches.filter(x => x.id !== t.id).map(x => [x.id, `n°${x.id} ${x.titre}`]), t.depend_de)}</select></label>
    <label>Ce qui bloque<input name="blocage" value="${h(t.blocage)}" maxlength="500" placeholder="Obligatoire pour « Bloquée » sans dépendance"></label>
    ${rw ? `<div class="boutons">${peut('responsable') && !gh ? `<button type="button" class="act danger" data-a="g-supprimer-tache" data-v="${t.id}">Supprimer</button>` : ''}<button class="act fort">Enregistrer</button></div>` : ''}</form>`, 'fenetre');
  f.id = 'g-edition'; f.setAttribute('aria-label', t.titre);
  f.addEventListener('cancel', e => { e.preventDefault(); void fermerTache(); });
  f.addEventListener('pointerdown', e => { if (e.target === f) void fermerTache(); }); // clic à côté
  // Tout de suite, sans attendre l'évènement « close » : une relecture en cours ne doit pas rouvrir la tâche.
  f.finir = () => {
    if (f.finie) return;
    f.finie = true; f.close(); f.remove(); if (pg !== page) return;
    page.edition = false; R.c = null; history.replaceState(null, '', `#projet/${R.a}/taches`); dessinerKanban();
  };
  f.addEventListener('close', f.finir);
  if (!rw) $$('#g-edition input, #g-edition select, #g-edition textarea').forEach(x => x.disabled = true);
  else if (gh) ['titre', 'description', 'statut', 'priorite', 'echeance', 'depend_de'].concat(t.github_assignes ? 'assignee' : [], t.statut === 'bloquee' ? [] : 'blocage').forEach(k => $(`#g-edition [name=${k}]`).disabled = true);
  f.depart = saisie($('form', f));
}
Object.assign(A, {
  'g-finies': () => { page.finies = !page.finies; dessinerKanban(); },
  'g-synchroniser': async b => {
    const pg = page; b.disabled = true; b.textContent = 'Lecture…';
    const x = await tenter(() => envoyer(`projets/${R.a}/taches/github`)); if (pg !== page) return;
    if (x) avis.ok(x.crees || x.modifies ? `${x.crees} tâche(s) ajoutée(s), ${x.modifies} mise(s) à jour.` : 'Déjà à jour avec GitHub.');
    await recharger();
  },
  'g-tache': b => { history.replaceState(null, '', `#projet/${R.a}/taches/${b.dataset.v}`); R.c = b.dataset.v; dessinerKanban(); editerTache(page.d.taches.find(t => String(t.id) === b.dataset.v)); },
  'g-fermer-tache': () => fermerTache(),
  'g-supprimer-tache': async b => { if (await demander('Supprimer cette tâche ?', {texte:'Elle disparaît pour tout le projet.', oui:'Supprimer', danger:true}) && await tenter(() => envoyer(`projets/${R.a}/taches/${b.dataset.v}/supprimer`), 'Tâche supprimée.')) { await fermerTache(true); await recharger(); } },
});
F['g-ajout'] = async (f, d) => { if (await tenter(() => envoyer(`projets/${R.a}/taches`, d), 'Tâche ajoutée.')) { f.reset(); await recharger(); $('.ajout-tache input')?.focus(); } };
F['g-tache'] = async (f, d) => {
  for (const k of ['assignee', 'depend_de', 'echeance']) if (k in d) d[k] = d[k] || null; // champ tenu par GitHub : absent
  if (await tenter(() => envoyer(`projets/${R.a}/taches/${f.dataset.v}`, d), 'Tâche enregistrée.')) { await fermerTache(true); await recharger(); }
};
document.addEventListener('change', async e => {
  const i = e.target.dataset?.gStatut; if (!i) return;
  const t = page.d.taches.find(x => String(x.id) === i); if (!await changerStatut(t, e.target.value)) e.target.value = t.statut;
});

// Pipeline : détection, proposition à valider, éditeur d'étapes.
function dessinerPipeline() {
  const d = page.d, pl = d.pipeline, rw = peut('responsable');
  const etat0 = !pl.etapes.length ? '<div class="carte bandeau">Pas encore de pipeline. Lance la détection : SaqrFlow lit les fichiers du dépôt et propose les étapes. Rien n’est exécuté.</div>'
    : pl.valide ? `<div class="carte bandeau ok">Pipeline validé le ${quand(pl.modifie)}. ${pl.modeles.map(m => h(m.modele) + (m.dossier ? ` (${h(m.dossier)})` : '')).join(', ')}</div>`
    : `<div class="carte bandeau att avec-geste"><span><b>Pipeline proposé, à valider.</b> Relis les étapes, corrige-les si besoin, puis valide. Aucune exécution n’est possible avant.</span>${rw ? ' <button class="act fort" form="g-form-pipeline">Valider le pipeline</button>' : ''}</div>`;
  poser('#g-corps', `${etat0}<div id="g-fichier"></div>${rw ? '<div class="boutons gauche"><button class="act" data-a="g-detecter">Détecter la stack</button></div><div id="g-detection"></div>' : ''}<div id="g-apercu"></div>
    ${pl.etapes.length || rw ? `<form class="formulaire pipeline" id="g-form-pipeline" data-f="g-pipeline"><h2>Étapes</h2><div id="g-etapes">${(pl.etapes.length ? pl.etapes : []).map(etapeHtml).join('')}</div>
      ${rw ? '<button type="button" class="act" data-a="g-ajouter-etape">Ajouter une étape</button>' : ''}
      <div class="deux"><label>Outils requis sur l’agent<textarea name="outils" rows="3" placeholder="java=21&#10;node=22">${h(Object.entries(pl.outils).map(([k, v]) => v ? `${k}=${v}` : k).join('\n'))}</textarea><span class="aide">Un par ligne : outil=version minimale. Outils connus : ${OUTILS.join(', ')}.</span></label>
      <div class="formulaire"><label>Artefacts à garder<input name="artefacts" value="${h(pl.artefacts)}" placeholder="target/*.jar dist/**"></label><label>Image Docker (agents docker)<input name="image" value="${h(pl.image || '')}" placeholder="maven:3-eclipse-temurin-21"></label></div></div>
      ${rw ? '<div class="boutons"><button class="act fort">Enregistrer et valider</button></div>' : ''}</form>` : ''}`);
  if (!rw) $$('#g-corps form input, #g-corps form select, #g-corps form textarea').forEach(x => x.disabled = true);
  apercu(); void lireFichier();
}
// Le schéma du pipeline suit la saisie : on voit l'ordre, ce qui se joue ensemble, les pauses, et ce que chaque environnement joue vraiment.
const lireEtapes = f => $$('.g-etape', f).map(x => ({type: $('[name=type]', x).value, nom: $('[name=nom]', x).value, commande: $('[name=commande]', x).value, dossier: $('[name=dossier]', x).value, image: $('[name=image]', x).value.trim(),
  environnements: $('[name=environnements]', x).value.split(/[\s,]+/).filter(Boolean), actif: $('[name=actif]', x).checked,
  ...Object.fromEntries(OPTIONS_E.map(([k]) => [k, $(`[name=${k}]`, x).checked])), essais: $('[name=essais]', x).value, delai_min: $('[name=delai_min]', x).value,
  niveau: $('[name=type]', x).value === 'tester' ? $('[name=niveau]', x).value : '', rapports: $('[name=rapports]', x).value, preuves: $('[name=preuves]', x).value, couverture: $('[name=couverture]', x).value, couverture_min: $('[name=couverture_min]', x).value,
  branches: $('[name=branches]', x).value.split(/[\s,]+/).filter(Boolean), declencheurs: $$('[name=declencheur]', x).filter(y => y.checked).map(y => y.value)}));
function apercu() {
  const f = $('#g-form-pipeline'), l = f ? lireEtapes(f) : []; if (!l.length) return poser('#g-apercu', '');
  const envs = page.d.environnements.map(e => e.nom), env = envs.includes(page.ap_env) ? page.ap_env : envs[0], conditions = e => [e.branches.length && `seulement sur ${h(e.branches.join(', '))}`, e.declencheurs.length % 3 && e.declencheurs.map(d => DECLENCHEURS_E[d].toLowerCase()).join(', ')], joue = e => e.actif && (!e.environnements.length || e.environnements.includes(env)), vagues = [];
  l.forEach((e, i) => { const x = {...e, i}; if (e.parallele && vagues.length) vagues.at(-1).push(x); else vagues.push([x]); });
  const carte = e => `<button type="button" class="${!joue(e) ? 'm-non saute' : e.approbation ? 'att' : 't-' + e.type}" data-a="g-ap-aller" data-v="${e.i}"><span class="doux petit">${h(TYPES_E[e.type] || e.type)}</span><b>${h(e.nom || 'Sans nom')}</b><span class="doux petit">${!e.actif ? 'inactive' : !joue(e) ? `pas sur ${h(env)}` : [...conditions(e), e.approbation && 'attend un accord', e.facultative && 'facultative', e.toujours && 'même après un échec', +e.essais > 1 && `${h(e.essais)} essais`].filter(Boolean).join(' · ') || 'arrête tout si elle échoue'}</span></button>`;
  const art = $('[name=artefacts]', f).value.trim(), n = l.filter(joue).length;
  poser('#g-apercu', `<section class="carte apercu" aria-label="Schéma du pipeline"><div class="tete"><div><h2>Schéma</h2><span class="doux petit">${pluriel(n, 'étape jouée', 'étapes jouées')}${env ? ` sur ${h(env)}` : ''}. Touche une étape pour la modifier.</span></div>${envs.length > 1 ? `<div class="filtres" role="group" aria-label="Environnement">${envs.map(e => bascule('g-ap-env', h(e), h(e), l.filter(x => x.actif && (!x.environnements.length || x.environnements.includes(e))).length, e === env)).join('')}</div>` : ''}</div>
    <ol class="flux-x"><li class="bout">⎇<span>Commit</span></li>${vagues.map(v => `<li class="${v.length > 1 ? 'ensemble' : ''}">${v.length > 1 ? `<div role="group" aria-label="En même temps">${v.map(carte).join('')}</div>` : carte(v[0])}</li>`).join('')}<li class="bout">✓<span title="${h(art)}">${art ? 'Artefacts' : 'Fini'}</span></li></ol></section>`);
}
A['g-ap-env'] = b => { page.ap_env = b.dataset.v; apercu(); };
A['g-ap-aller'] = b => { const e = $$('#g-etapes .g-etape')[+b.dataset.v]; e.scrollIntoView({block:'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'}); $('[name=nom]', e).focus({preventScroll:true}); };
document.addEventListener('input', e => { if (e.target.closest('#g-form-pipeline')) { if (e.target.name === 'type') $('.niveau-t', e.target.closest('.g-etape')).hidden = e.target.value !== 'tester'; apercu(); } });
// Le pipeline dans le dépôt : comparé à la version validée, jamais joué sans relecture.
async function lireFichier(distant) {
  const pg = page, cle = R.a; if (distant) poser('#g-fichier', '<div class="carte vide">Lecture du dépôt…</div>');
  const x = await sf(`projets/${encodeURIComponent(cle)}/pipeline/fichier${distant ? '?distant=1' : ''}`).catch(e => ({etat:'invalide', erreur:e.message, texte:'', ecarts:[]})); if (pg !== page || !ici(cle) || onglet() !== 'pipeline') return;
  pg.fichier = x; const rw = peut('responsable'), nom = `<code>${h(x.nom || '.saqrflow.toml')}</code>`, b = h(x.branche || '');
  const copier = x.texte ? '<button type="button" class="act" data-a="g-f-copier">Copier</button><button type="button" class="act" data-a="g-f-prendre">Télécharger</button>' : '', diff = `<pre class="ecarts">${x.ecarts.map(l => `<span class="${l.startsWith('@@') ? 'doux' : l[0] === '+' ? 'ok' : l[0] === '-' ? 'ko' : ''}">${h(l)}\n</span>`).join('')}</pre>`;
  const lu = {absent: ['neutral', x.suivi ? 'Le fichier a disparu du dépôt' : 'Garder ce pipeline avec le code', x.suivi ? `${nom} n’est plus sur « ${b} ». Le pipeline validé continue à servir.` : `Dépose ${nom} à la racine du projet et commite-le : chaque changement du pipeline se relit alors comme du code.`, copier],
    a_chercher: ['neutral', 'Garder ce pipeline avec le code', `Le code est sur un dépôt distant : SaqrFlow peut y chercher ${nom}.`, `<button type="button" class="act" data-a="g-f-chercher">Chercher dans le dépôt</button>${copier}`],
    identique: ['success', x.suivi ? 'Pipeline suivi dans le dépôt' : 'Le dépôt contient le même pipeline', x.suivi ? `${nom} sur « ${b} » correspond à la version validée. S’il change, tu seras prévenu et rien de nouveau ne se jouera avant ta relecture.` : 'Suis ce fichier pour être prévenu quand il change.', x.suivi || !rw ? '' : `<button type="button" class="act fort" data-a="g-f-valider">Suivre ce fichier</button>`],
    different: ['action_required', page.d.pipeline.etapes.length ? 'Le pipeline du dépôt est différent' : 'Le dépôt décrit un pipeline', `Voici ce que ${nom} changerait. La version validée sert tant que tu n’as pas accepté.`, `${rw ? `<button type="button" class="act fort" data-a="g-f-valider">Valider la version du dépôt</button>` : ''}${copier ? `<button type="button" class="act" data-a="g-f-copier">Copier la version d’ici</button>` : ''}`],
    invalide: ['failure', 'Pipeline du dépôt illisible', h(x.erreur), copier]}[x.etat];
  if (x.etat === 'absent' && !x.suivi && !x.texte) return poser('#g-fichier', '');
  poser('#g-fichier', `<section class="carte fichier-p"><div class="tete"><div>${etat(lu[0], lu[1])}<p class="doux">${lu[2]}</p></div><span class="actions">${lu[3]}</span></div>${x.ecarts.length ? diff : x.texte && ['absent', 'a_chercher'].includes(x.etat) ? `<details><summary>Voir le fichier</summary><pre class="ecarts">${h(x.texte)}</pre></details>` : ''}</section>`);
}
Object.assign(A, {
  'g-f-chercher': () => lireFichier(true),
  'g-f-copier': () => navigator.clipboard.writeText(page.fichier.texte).then(() => avis.ok(`Copié. Colle-le dans ${page.fichier.nom}, à la racine du projet.`), () => avis.ko('Copie refusée par le navigateur.')),
  'g-f-prendre': () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([page.fichier.texte], {type:'application/toml'})); a.download = 'saqrflow.toml'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); avis.ok(`Téléchargé. Renomme-le ${page.fichier.nom} et place-le à la racine du projet.`); },
  'g-f-valider': async () => { const x = page.fichier; if (x.etat === 'different' && !await demander('Valider le pipeline du dépôt ?', {texte:'Ses commandes remplaceront celles d’ici et se joueront aux prochains lancements.', oui:'Valider'})) return; if (await tenter(() => envoyer(`projets/${encodeURIComponent(R.a)}/pipeline/fichier`, {empreinte: x.empreinte}), 'Validé : le fichier du dépôt est suivi.')) await recharger(); },
});
const OPTIONS_E = [['parallele', 'En même temps que la précédente', 'Gagne du temps quand deux étapes ne dépendent pas l’une de l’autre.'], ['approbation', 'Attendre l’accord d’un responsable', 'Le pipeline se met en pause ; toi ou un autre responsable accepte ou refuse.'],
  ['facultative', 'Facultative', 'Son échec est signalé, mais n’arrête pas le pipeline.'], ['toujours', 'Même après un échec', 'Pour ranger ou prévenir. Pas jouée si tu arrêtes l’exécution.'],
  ['tests_exiges', 'Exiger des tests réussis', 'L’étape échoue si un rapport contient un échec ou si aucun test n’a été joué, même quand la commande se termine bien.']];
const NIVEAUX_T = {unitaires:'Unitaires', integration:'Intégration', fonctionnels:'Fonctionnels', e2e:'De bout en bout'};
const DECLENCHEURS_E = {manuel:'À la demande', commit:'À chaque commit', planifie:'Horaire'};
const resumeOptions = e => [e.branches?.length && `seulement sur ${h(e.branches.join(', '))}`, e.declencheurs?.length && e.declencheurs.map(d => DECLENCHEURS_E[d].toLowerCase()).join(', '), e.parallele && 'en même temps que la précédente', e.approbation && 'attend un accord', e.facultative && 'facultative', e.toujours && 'même après un échec', e.essais > 1 && `${e.essais} essais`, e.delai_min && `${e.delai_min} min au plus`, NIVEAUX_T[e.niveau] && `tests : ${NIVEAUX_T[e.niveau].toLowerCase()}`, e.tests_exiges && 'tests exigés', e.couverture_min ? `couverture d’au moins ${e.couverture_min} %` : e.couverture && 'mesure la couverture', e.preuves && 'garde des preuves', e.image && `image ${h(e.image)}`].filter(Boolean).join(' · ') || 'aucune';
const etapeHtml = e => `<fieldset class="g-etape carte"><legend class="cache">Étape</legend><div class="cote">
  <label>Type<select name="type">${opts(Object.entries(TYPES_E), e.type)}</select></label><label class="large">Nom<input name="nom" value="${h(e.nom)}" required maxlength="120"></label>
  <label>Dossier<input name="dossier" value="${h(e.dossier || '')}" placeholder="racine"></label><label>Environnements<input name="environnements" value="${h((e.environnements || []).join(' '))}" placeholder="tous"></label>
  <label class="case"><input type="checkbox" name="actif"${e.actif !== false ? ' checked' : ''}> Active</label></div>
  <label>Commande<textarea name="commande" rows="2" required maxlength="4000" spellcheck="false">${h(e.commande)}</textarea></label>
  <div class="boutons"><button type="button" class="act" data-a="g-monter" aria-label="Monter">↑</button><button type="button" class="act" data-a="g-descendre" aria-label="Descendre">↓</button><button type="button" class="act danger" data-a="g-retirer-etape">Retirer</button></div>
  <details class="g-options"><summary>Options<span class="doux petit">${resumeOptions(e)}</span></summary><div class="choix-e">${OPTIONS_E.map(([k, nom, aide]) => `<label class="case"><input type="checkbox" name="${k}"${e[k] ? ' checked' : ''}><span>${nom}<span class="aide">${aide}</span></span></label>`).join('')}
    <label>Nombre d’essais<input name="essais" type="number" min="1" max="5" value="${e.essais || 1}"><span class="aide">Au-delà de 1, recommence après un échec.</span></label><label>Délai, en minutes<input name="delai_min" type="number" min="1" max="1440" value="${e.delai_min || ''}" placeholder="celui de SaqrFlow"><span class="aide">Passé ce temps, l’étape est arrêtée.</span></label>
    <label class="niveau-t"${e.type === 'tester' ? '' : ' hidden'}>Niveau de tests<select name="niveau"><option value="">Non précisé</option>${opts(Object.entries(NIVEAUX_T), e.niveau)}</select><span class="aide">Pour lire les résultats séparément.</span></label>
    <label>Rapports de tests<input name="rapports" value="${h(e.rapports || '')}" maxlength="500" placeholder="reports/*.xml" spellcheck="false"><span class="aide">Fichiers JUnit, depuis le dossier de l’étape. Vide : SaqrFlow cherche les noms habituels.</span></label>
    <label>Preuves à garder en cas d’échec<input name="preuves" value="${h(e.preuves || '')}" maxlength="500" placeholder="test-results/**" spellcheck="false"><span class="aide">Captures, traces… Les secrets n’y sont pas masqués : seuls les contributeurs peuvent les ouvrir.</span></label>
    <label>Rapport de couverture<input name="couverture" value="${h(e.couverture || '')}" maxlength="500" placeholder="coverage/lcov.info" spellcheck="false"><span class="aide">LCOV (.info), Cobertura ou JaCoCo (.xml), depuis le dossier de l’étape.</span></label>
    <label>Couverture minimale, en %<input name="couverture_min" type="number" min="1" max="100" value="${e.couverture_min || ''}" placeholder="aucune"><span class="aide">En dessous, ou sans rapport, l’étape échoue.</span></label>
    <label>Image Docker de l’étape<input name="image" value="${h(e.image || '')}" maxlength="200" placeholder="celle du pipeline" spellcheck="false"><span class="aide">Pour un agent Docker seulement. Les fichiers restent partagés entre les étapes.</span></label>
    <label>Seulement sur ces branches<input name="branches" value="${h((e.branches || []).join(' '))}" placeholder="toutes" spellcheck="false"><span class="aide">Séparées par des espaces, par exemple main release/*.</span></label>
    <fieldset class="dec-e"><legend>Seulement pour ces lancements</legend>${Object.entries(DECLENCHEURS_E).map(([k, nom]) => `<label class="case"><input type="checkbox" name="declencheur" value="${k}"${!e.declencheurs?.length || e.declencheurs.includes(k) ? ' checked' : ''}><span>${nom}</span></label>`).join('')}</fieldset></div></details></fieldset>`;
Object.assign(A, {
  'g-ajouter-etape': () => { $('#g-etapes').insertAdjacentHTML('beforeend', etapeHtml({type:'autre', nom:'', commande:'', actif:true})); apercu(); $('#g-etapes .g-etape:last-child input[name=nom]').focus(); },
  'g-retirer-etape': b => { b.closest('.g-etape').remove(); apercu(); },
  'g-monter': b => { const e = b.closest('.g-etape'); e.previousElementSibling?.before(e); apercu(); },
  'g-descendre': b => { const e = b.closest('.g-etape'); e.nextElementSibling?.after(e); apercu(); },
  'g-detecter': async () => {
    poser('#g-detection', '<div class="carte vide">Lecture du dépôt…</div>');
    const r = await tenter(() => sf(`projets/${R.a}/detecter`)); if (!r) return poser('#g-detection', '');
    page.cat = r.catalogue; page.err_t = r.erreurs; page.comp = r.composants.length ? r.composants : [{modele:'personnalise', dossier:'', raison:'aucune technologie reconnue'}];
    dessinerDetection();
  },
  'g-ajouter-comp': () => { retenirDetection(); page.comp.push({modele:'personnalise', dossier:'', raison:'ajouté à la main'}); dessinerDetection(); },
  'g-retirer-comp': b => { retenirDetection(); page.comp.splice(+b.dataset.v, 1); dessinerDetection(); },
});
// Les tests reconnus dans une partie : on garde, on écarte, et on choisit si un échec conserve ses captures.
const testsDetectes = (c, i) => !c.tests?.length ? '' : `<fieldset class="tests-d"><legend>Tests reconnus${c.dossier ? ` dans ${h(c.dossier)}` : ''}</legend>${c.tests.map(t => `<div><label class="case"><input type="checkbox" name="t${i}" value="${h(t.id)}"${t.garde === false ? '' : ' checked'}><span><b>${h(t.nom)}</b>${NIVEAUX_T[t.niveau] ? ` · ${NIVEAUX_T[t.niveau]}` : ''}<span class="aide">${h(t.raison)}${t.actif ? '' : ' · proposée inactive'}</span>${t.note ? `<span class="aide">${h(t.note)}</span>` : ''}</span></label>
  ${t.preuves ? `<label class="case"><input type="checkbox" name="p${i}" value="${h(t.id)}"${t.garde_p ? ' checked' : ''}><span>Garder les captures et traces d’un échec<span class="aide">Les secrets n’y sont pas masqués.</span></span></label>` : ''}</div>`).join('')}</fieldset>`;
const cochesT = (f, nom) => $$(`input[name="${nom}"]`, f).filter(x => x.checked).map(x => x.value);
function retenirDetection() { // avant de redessiner : ce qui a été choisi reste choisi
  const f = $('[data-f=g-proposer]'); if (!f) return;
  page.comp.forEach((c, i) => {
    const m = $(`[name=modele${i}]`, f).value, d = $(`[name=dossier${i}]`, f).value.trim(), g = cochesT(f, 't' + i), p = cochesT(f, 'p' + i);
    c.tests?.forEach(t => { t.garde = g.includes(t.id); t.garde_p = p.includes(t.id); });
    if (m !== c.modele || d !== c.dossier) Object.assign(c, {modele: m, dossier: d, tests: null, raison: 'choisi à la main'}); // autre outil ou autre dossier : ses tests seront cherchés au moment de proposer
  });
}
function dessinerDetection() {
  poser('#g-detection', `<form class="carte formulaire" data-f="g-proposer"><h2>Stack détectée</h2><p class="doux">Corrige le modèle ou le dossier de chaque partie si besoin. Les projets mixtes (backend et frontend…) ont une ligne par partie.</p>
    ${page.comp.map((c, i) => `<div class="cote comp"><label class="large">Modèle<select name="modele${i}">${opts(page.cat.map(x => [x.id, x.nom]), c.modele)}</select></label><label>Dossier<input name="dossier${i}" value="${h(c.dossier)}" placeholder="racine"></label>
      <span class="doux petit">${h(c.raison || '')}</span><button type="button" class="act" data-a="g-retirer-comp" data-v="${i}">Retirer</button></div>${testsDetectes(c, i)}`).join('')}
    ${page.err_t?.length ? `<div class="bandeau att tests-err"><b>Outils de tests ignorés</b>${page.err_t.map(x => x.split(' : ')).map(([f, ...m]) => `<div class="petit"><code>${h(f)}</code> <span>${h(m.join(' : '))}</span></div>`).join('')}</div>` : ''}
    <div class="boutons"><button type="button" class="act" data-a="g-ajouter-comp">Ajouter une partie</button><button class="act fort">Proposer ce pipeline</button></div></form>`);
}
document.addEventListener('change', e => { if (/^(modele|dossier)\d/.test(e.target.name) && e.target.closest('[data-f=g-proposer]')) { retenirDetection(); dessinerDetection(); } });
F['g-proposer'] = async (f, d) => {
  retenirDetection();
  const composants = page.comp.map(c => ({modele: c.modele, dossier: c.dossier, ...(c.tests ? {tests: c.tests.filter(t => t.garde).map(t => t.id), preuves: c.tests.filter(t => t.garde_p).map(t => t.id)} : {})}));
  if (await tenter(() => envoyer(`projets/${R.a}/pipeline/proposer`, {composants}), 'Pipeline proposé : relis-le puis valide-le.')) await recharger();
};
F['g-pipeline'] = async (f, d) => {
  const etapes = lireEtapes(f);
  const outils = Object.fromEntries(d.outils.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const [k, v = ''] = l.split('='); return [k.trim(), v.trim()]; }));
  if (await tenter(() => envoyer(`projets/${R.a}/pipeline`, {etapes, outils, artefacts: d.artefacts, image: d.image, valide: true}), 'Pipeline enregistré et validé.')) await recharger();
};

// Lancer : l'application tourne dans son vrai dossier, sur la machine de SaqrFlow.
async function dessinerLocal() {
  if (page.l) return; // déjà affiché : suivreLocal() met à jour l'état sans toucher à la saisie
  const cle = R.a; poser('#g-corps', '<div class="vide">Lecture du projet…</div>');
  const l = await tenter(() => sf(`projets/${encodeURIComponent(cle)}/local`)); if (!l || !ici(cle) || onglet() !== 'local') return;
  page.l = l; page.lj = {n:-1, octets:0};
  if (!l.dossier_projet) return poser('#g-corps', `<div class="carte vide">Ce projet n’a pas de dossier sur la machine de SaqrFlow. <a href="#projet/${h(cle)}/parametres">Indique-le dans Paramètres</a> pour pouvoir le lancer ici.</div>`);
  const rw = l.permis && peut('contributeur'), p1 = l.commande ? l : l.propositions[0] || {commande:'', dossier:''};
  poser('#g-corps', `<div class="zone-local"><div class="carte local"><div class="tete"><div id="g-l-etat" aria-live="polite"></div><span class="actions" id="g-l-boutons"></span></div>
      <p class="doux petit">Tourne dans <b>${h(l.dossier_projet)}</b>${l.branche ? `, sur la branche <b>${h(l.branche)}</b>` : ''}, avec tes fichiers tels qu’ils sont. Reçoit les variables et secrets de l’environnement « development ».</p>
      ${rw ? `<form class="formulaire" id="g-l-form" data-f="g-demarrer">
        ${l.propositions.length ? `<div><div class="doux petit">Proposé d’après les fichiers du projet :</div><div class="puces">${l.propositions.map((x, i) => `<button type="button" class="puce" data-a="g-l-choisir" data-v="${i}">${h(x.nom)}</button>`).join('')}</div></div>`
        : '<p class="att petit">Aucune commande trouvée dans les fichiers du projet. Les applications Android se lancent sur un téléphone ou un émulateur, pas ici. Sinon, écris la commande que tu utilises dans un terminal.</p>'}
        <label>Commande<textarea name="commande" rows="2" required maxlength="4000" spellcheck="false" placeholder="npm run dev">${h(p1.commande)}</textarea></label>
        <label>Dossier<input name="dossier" value="${h(p1.dossier)}" placeholder="racine du projet" autocomplete="off"></label></form>`
      : `<p class="doux">${l.permis ? 'Les observateurs voient l’état, sans pouvoir lancer.' : 'Le projet tournerait sur la machine de SaqrFlow : seul un administrateur peut le lancer.'}</p>`}</div>
    <section class="cadre lecteur" id="g-l-lecteur" hidden></section></div>`);
  page.lj.lecteur = lecteurJournal($('#g-l-lecteur'), {nom: cle, id: 'g-l-journal', etiquette: 'Journal de l’application'}); $('.j-actions', $('#g-l-lecteur')).insertAdjacentHTML('beforeend', `<a class="act" href="#journaux/local/${h(encodeURIComponent(cle))}">Lancements précédents</a>`);
  etatLocal(); void suivreLocal();
}
function etatLocal() {
  const l = page.l, e = l.etat, marche = e.statut === 'marche', rw = l.permis && peut('contributeur');
  if (!$('#g-l-etat')) return;
  poser('#g-l-etat', marche ? `${etat('in_progress', 'En marche')} <span class="doux petit">depuis ${quand(e.debut)}, lancé par ${h(e.par)}</span>` : e.statut === 'termine' ? etat(e.code ? 'failure' : 'success', e.code ? `Arrêté sur une erreur (code ${e.code})` : 'Terminé') : etat('neutral', 'À l’arrêt'));
  poser('#g-l-boutons', `${marche && e.adresse ? `<a class="act${rw ? '' : ' fort'}" href="${h(e.adresse)}" target="_blank" rel="noopener">Ouvrir l’application</a>` : ''}${!rw ? '' : marche ? '<button class="act danger" data-a="g-l-arreter">Arrêter</button>' : '<button class="act fort" form="g-l-form">▶ Démarrer</button>'}`);
  $$('#g-l-form textarea, #g-l-form input, #g-l-form .puce').forEach(x => x.disabled = marche);
}
async function suivreLocal() {
  const pg = page, l = pg.l, cle = R.a; if (!l || pg.l_lit || !$('#g-l-journal')) return;
  pg.l_lit = true;
  try {
    const e = (await sf(`projets/${encodeURIComponent(cle)}/local`)).etat; if (pg !== page) return;
    const change = JSON.stringify(e) !== JSON.stringify(l.etat), lj = pg.lj, jo = $('#g-l-journal'); l.etat = e; if (change) etatLocal();
    if (!e.n || !jo) return;
    if (lj.n !== e.n) { lj.n = e.n; lj.octets = 0; lj.fini = false; lj.lecteur.vider(); } // nouveau lancement : nouveau journal
    if (lj.fini) return;
    const r = await fetch(`/api/sf/projets/${encodeURIComponent(cle)}/local/journal?depuis=${lj.octets}`), t = r.ok ? await r.text() : ''; if (pg !== page || lj.n !== e.n) return;
    if (t) { lj.octets += new TextEncoder().encode(t).length; $('#g-l-lecteur').hidden = false; lj.lecteur.ajouter(t); }
    else if (e.statut !== 'marche' && e.fin) lj.fini = true;
  } catch { /* nouvelle tentative au prochain rafraîchissement */ } finally { pg.l_lit = false; }
}
A['g-l-choisir'] = b => { const x = page.l.propositions[+b.dataset.v], f = $('#g-l-form').elements; f.commande.value = x.commande; f.dossier.value = x.dossier; };
F['g-demarrer'] = async (f, d) => {
  if (page.l.envoi) return;
  const pg = page, cle = R.a; pg.l.envoi = true;
  const e = await tenter(() => envoyer(`projets/${encodeURIComponent(cle)}/local/demarrer`, d), 'Lancé.');
  pg.l.envoi = false; if (e && pg === page) { pg.l.etat = e; etatLocal(); await suivreLocal(); }
};
A['g-l-arreter'] = async b => {
  const pg = page; b.disabled = true; b.textContent = 'Arrêt…';
  const e = await tenter(() => envoyer(`projets/${encodeURIComponent(R.a)}/local/arreter`), 'Arrêté.');
  if (pg === page) { if (e) pg.l.etat = e; etatLocal(); await suivreLocal(); }
};

// Environnements : agent, branche, variables, secrets, cible, prérequis.
async function dessinerEnvironnements() {
  const d = page.d, rw = peut('responsable');
  const pg = page; pg.agents ??= await sf('agents').catch(() => []); if (pg !== page) return;
  const ag = page.agents.map(a => [a.id, `${a.nom} (${a.type})`]);
  void branches(); // affichées dès que la page est dessinée
  poser('#g-corps', `<p class="doux">Le même pipeline sert à chaque environnement ; seuls l’agent, la branche, les variables, les secrets et la cible changent. Les étapes reçoivent SAQRFLOW_ENV, SAQRFLOW_CIBLE, SAQRFLOW_REVISION et SAQRFLOW_BRANCHE.</p>
    <datalist id="g-branches"></datalist><div class="envs">${d.environnements.map(e => `<section class="carte env"><form class="formulaire" data-f="g-env" data-env="${h(e.nom)}"><input type="hidden" name="nom" value="${h(e.nom)}">
      <div class="tete"><h2>${h(e.nom)}${e.protege ? ' <span class="badge att">protégé</span>' : ''}</h2>${peut('contributeur') ? `<button type="button" class="act fort" data-a="g-lancer" data-v="${h(e.nom)}"${e.obstacle ? ' disabled' : ''}>▶ Lancer</button>` : ''}</div>${e.obstacle && peut('contributeur') ? `<p class="doux petit">Lancement impossible pour l’instant. ${h(e.obstacle)}</p>` : ''}
      <div class="cote"><label class="large">Agent<select name="agent">${opts(ag, e.agent)}</select></label><label>Branche<input name="branche" list="g-branches" value="${h(e.branche)}" placeholder="${h(d.projet.branche)}"></label></div>
      <label>Cible de déploiement<input name="cible" value="${h(e.cible)}" placeholder="serveur:/srv/app, URL, nom de cluster…"></label>
      <label>Variables<textarea name="variables" rows="4" spellcheck="false" placeholder="MODE=recette&#10;URL_API=https://…">${h(Object.entries(e.variables).map(([k, v]) => `${k}=${v}`).join('\n'))}</textarea></label><div data-attendues="${h(e.nom)}"></div>
      <label class="case"><input type="checkbox" name="protege"${e.protege ? ' checked' : ''}> Protégé : seuls les responsables lancent le pipeline ici</label>
      ${rw ? `<div class="boutons"><button type="button" class="act danger" data-a="g-suppr-env" data-v="${h(e.nom)}">Supprimer</button><button class="act">Enregistrer</button></div>` : ''}</form>
      ${e.protege ? '' : `<h3>Lancement automatique</h3><h4>À chaque commit</h4><p class="doux petit">${e.auto ? `Chaque nouveau commit sur « ${h(e.branche || d.projet.branche)} » lance le pipeline.` : `Coupé. Une fois activé, chaque nouveau commit sur « ${h(e.branche || d.projet.branche)} » lancera le pipeline.`}</p>${e.auto_erreur ? `<p class="ko petit">${h(e.auto_erreur)}</p>` : ''}
        ${peut('contributeur') ? `<button type="button" class="act" data-a="g-auto" data-v="${h(e.nom)}"${e.auto ? '' : ' data-actif="1"'}>${e.auto ? 'Couper' : 'Activer'}</button>` : ''}
        <h4>À heure fixe</h4>${e.planif_erreur ? `<p class="ko petit">${h(e.planif_erreur)}</p>` : ''}${peut('contributeur') ? `<form class="cote" data-f="g-planif" data-env="${h(e.nom)}"><label>Jours<select name="jours">${opts(joursDe(e.planif), e.planif.split(' ')[0])}</select></label><label>Heure<input type="time" name="heure" required value="${h(e.planif.split(' ')[1] || '02:30')}"></label><button class="act">${e.planif ? 'Changer' : 'Planifier'}</button>${e.planif ? `<button type="button" class="act" data-a="g-planif-couper" data-v="${h(e.nom)}">Couper</button>` : ''}</form><p class="doux petit">${e.planif ? 'Planifié, à l’heure de la machine de SaqrFlow.' : 'Coupé. Utile pour un contrôle chaque nuit.'}</p>` : `<p class="doux petit">${e.planif ? `Planifié à ${h(e.planif.split(' ')[1])}.` : 'Coupé.'}</p>`}`}
      <h3>Secrets</h3><p class="doux petit">Masqués dans les journaux, jamais affichés. « hote:NOM » lit la variable NOM de la machine de SaqrFlow.</p>
      <ul class="secrets">${e.secrets.map(s => `<li><code>${h(s)}</code>${rw ? `<button class="act" data-a="g-suppr-secret" data-v="${h(e.nom)}" data-n="${h(s)}">Retirer</button>` : ''}</li>`).join('') || '<li class="doux">Aucun secret.</li>'}</ul>
      ${rw ? `<form class="cote" data-f="g-secret" data-env="${h(e.nom)}"><input type="hidden" name="env" value="${h(e.nom)}"><input name="nom" placeholder="NOM_DU_SECRET" pattern="[A-Za-z_][A-Za-z0-9_]*" data-regle="Nom du secret : lettres sans accent, chiffres et « _ », sans espace. Par exemple CLE_API." required aria-label="Nom du secret"><input name="valeur" type="password" required placeholder="valeur" autocomplete="off" aria-label="Valeur du secret"><button class="act">Ajouter</button></form>` : ''}
      <h3>Prérequis sur l’agent</h3><div id="g-prerequis-${h(e.nom)}"><button class="act" data-a="g-prerequis" data-v="${h(e.nom)}">Vérifier</button></div></section>`).join('')}
    ${rw ? `<form class="carte formulaire" data-f="g-env"><h2>Nouvel environnement</h2><div class="cote"><label class="large">Nom<input name="nom" id="g-env-neuf" list="g-noms-env" required pattern="[a-z0-9][a-z0-9_\\-]*" data-regle="En minuscules, sans espace ni accent. Par exemple recette." placeholder="recette, production…" autocomplete="off"><datalist id="g-noms-env">${['recette', 'preproduction', 'production'].filter(n => !d.environnements.some(e => e.nom === n)).map(n => `<option value="${n}"></option>`).join('')}</datalist></label><label>Branche<input name="branche" list="g-branches" placeholder="${h(d.projet.branche)}"></label><label class="large">Agent<select name="agent">${opts(ag, '')}</select></label></div>
      <label class="case"><input type="checkbox" name="protege"> Protégé</label><div class="boutons"><button class="act fort">Ajouter</button></div></form>` : ''}</div>`);
  if (!rw) $$('#g-corps form[data-f=g-env] input, #g-corps form[data-f=g-env] select, #g-corps form[data-f=g-env] textarea').forEach(x => x.disabled = true);
  else void attendues();
}
const JOURS = [['1234567', 'Tous les jours'], ['12345', 'Du lundi au vendredi'], ['67', 'Samedi et dimanche'], ...['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'].map((j, i) => [String(i + 1), 'Le ' + j])];
const joursDe = p => { const j = p.split(' ')[0]; return !j || JOURS.some(([k]) => k === j) ? JOURS : [...JOURS, [j, 'Jours choisis']]; };
const planifier = async (env, planif, dit) => { if (await tenter(() => envoyer(`projets/${encodeURIComponent(R.a)}/environnements/${encodeURIComponent(env)}/planif`, {planif}), dit)) await recharger(); };
F['g-planif'] = (f, d) => planifier(f.dataset.env, `${d.jours} ${d.heure}`, `Planifié à ${d.heure}.`);
A['g-planif-couper'] = b => planifier(b.dataset.v, '', 'Planification coupée.');
// Variables du fichier d'exemple du projet qui manquent à l'environnement : les noms viennent du projet, jamais la valeur d'un secret.
async function attendues() {
  const pg = page; pg.attendues ??= await sf(`projets/${encodeURIComponent(R.a)}/variables-attendues`).catch(() => []); await null; if (pg !== page || onglet() !== 'environnements') return;
  for (const z of $$('[data-attendues]')) {
    const e = pg.d.environnements.find(x => x.nom === z.dataset.attendues), v = pg.attendues.filter(x => !(x.nom in e.variables) && !e.secrets.includes(x.nom)), libres = v.filter(x => !x.sensible), secretes = v.filter(x => x.sensible);
    poser(z, v.length ? `<div class="carte attendues"><b>${pluriel(v.length, 'variable attendue', 'variables attendues')}</b> <span class="doux petit">d’après ${h([...new Set(v.map(x => x.fichier))].join(', '))}</span>
      ${libres.length ? `<p>${libres.map(x => `<code>${h(x.nom)}</code>`).join(' ')} <button type="button" class="act" data-a="g-reprendre" data-v="${h(e.nom)}">Reprendre avec leur valeur d’exemple</button></p>` : ''}
      ${secretes.length ? `<p class="doux petit">À saisir en secret :</p><div class="puces">${secretes.map(x => `<button type="button" class="puce" data-a="g-vers-secret" data-v="${h(e.nom)}" data-n="${h(x.nom)}">${h(x.nom)}</button>`).join('')}</div>` : ''}</div>` : '');
  }
}
const formulaireDe = (f, env) => $(`form[data-f=${f}][data-env="${CSS.escape(env)}"]`);
A['g-reprendre'] = b => {
  const t = formulaireDe('g-env', b.dataset.v).elements.variables, deja = new Set(t.value.split('\n').map(l => l.split('=')[0].trim())), neuves = page.attendues.filter(x => !x.sensible && !deja.has(x.nom));
  t.value = [t.value.trim(), ...neuves.map(x => `${x.nom}=${x.exemple}`)].filter(Boolean).join('\n'); t.rows = Math.min(16, t.value.split('\n').length + 1); t.focus(); avis('Relis les valeurs, puis « Enregistrer ».');
};
A['g-vers-secret'] = b => { const f = formulaireDe('g-secret', b.dataset.v); f.elements.nom.value = b.dataset.n; f.scrollIntoView({block:'center'}); f.elements.valeur.focus(); };
document.addEventListener('input', e => { // « production » : protégé d'office, sur une branche du même nom si elle existe
  if (e.target.id !== 'g-env-neuf') return;
  const f = e.target.form.elements, n = e.target.value, b = (page.branches || []).find(x => x === n || (n === 'production' && x === 'prod') || (n === 'recette' && x === 'staging'));
  if (n === 'production') f.protege.checked = true; if (b && !f.branche.value) f.branche.value = b;
});
F['g-env'] = async (f, d) => {
  const variables = Object.fromEntries((d.variables || '').split('\n').map(l => l.trim()).filter(l => l && !l.startsWith('#')).map(l => { const i = l.indexOf('='); return i < 0 ? [l, ''] : [l.slice(0, i).trim(), l.slice(i + 1)]; }));
  const corps = {nom: d.nom, agent: d.agent ? +d.agent : null, branche: d.branche || '', cible: d.cible || '', protege: !!d.protege, variables};
  if (await tenter(() => envoyer(`projets/${R.a}/environnements`, corps), `Environnement « ${d.nom} » enregistré.`)) await recharger();
};
F['g-secret'] = async (f, d) => { if (await tenter(() => envoyer(`projets/${R.a}/environnements/${encodeURIComponent(d.env)}/secrets`, {nom: d.nom, valeur: d.valeur}), 'Secret enregistré.')) await recharger(); };
Object.assign(A, {
  'g-suppr-secret': async b => { if (await demander(`Retirer le secret ${b.dataset.n} ?`, {oui:'Retirer', danger:true}) && await tenter(() => envoyer(`projets/${R.a}/environnements/${encodeURIComponent(b.dataset.v)}/secrets`, {nom: b.dataset.n, valeur: null}), 'Secret retiré.')) await recharger(); },
  'g-suppr-env': async b => { if (await demander(`Supprimer l’environnement « ${b.dataset.v} » ?`, {texte:'Ses secrets sont supprimés aussi.', oui:'Supprimer', danger:true}) && await tenter(() => envoyer(`projets/${R.a}/environnements/${encodeURIComponent(b.dataset.v)}/supprimer`), 'Environnement supprimé.')) await recharger(); },
  'g-prerequis': async b => {
    const zone = $('#g-prerequis-' + CSS.escape(b.dataset.v)); poser(zone, '<div class="doux">Vérification des outils de l’agent…</div>');
    const r = await tenter(() => sf(`projets/${R.a}/prerequis/${encodeURIComponent(b.dataset.v)}?frais=1`));
    if (!r) return poser(zone, `<button class="act" data-a="g-prerequis" data-v="${h(b.dataset.v)}">Réessayer</button>`);
    poser(zone, !r.joignable ? `<div class="ko">${h(r.erreur)}</div>` : (r.manquants.length ? `<ul class="manquants">${r.manquants.map(m => `<li class="ko">${h(m.message)}</li>`).join('')}</ul>` : `<div>${etat('success', `Tout est prêt sur ${r.agent}.`)}</div>`)
      + `<div class="puces">${Object.entries(r.presents).map(([k, v]) => `<span class="puce">${h(k)} ${h(v)}</span>`).join('')}</div>`);
  },
});

// Exécutions : liste, détail avec journal en direct et artefacts.
// Comme une salle de contrôle : le verdict, la tendance, puis chaque exécution étape par étape.
const CL_X = {reussi:'ok', echec:'ko', en_cours:'vif', en_attente:'neutre', annule:'neutre', annulee:'neutre', ignoree:'neutre', a_approuver:'att'};
const cl_e = e => e.toleree ? 'att' : CL_X[e.statut], etat_e = e => e.toleree ? 'action_required' : ETAT_X[e.statut]; // échec d'une étape facultative : signalé, sans être un échec du pipeline
const origine = x => x.auto === 1 ? 'nouveau commit' : x.auto === 2 ? 'planifiée' : x.demandeur || '';
const temps_x = x => x.debut ? Math.max(0, (x.fin || D.maintenant) - x.debut - (x.attente || 0)) : 0; // sans le temps passé à attendre un accord
const secondes = n => n >= 1 ? duree(n) : 'moins d’1 s';
async function dessinerExecutions() {
  if (R.c) return dessinerExecution();
  const pg = page;
  if (pg.x_de !== pg.d) { const l = await sf(`projets/${encodeURIComponent(R.a)}/executions`).catch(() => pg.d.executions); if (pg !== page || R.c || onglet() !== 'executions') return; pg.x_liste = l; pg.x_de = pg.d; pg.parcours = await sf(`projets/${encodeURIComponent(R.a)}/parcours`).catch(() => null); pg.x_histo = await sf(`projets/${encodeURIComponent(R.a)}/tests-historique`).catch(() => []); pg.x_suivis = l.some(x => x.tests?.echecs) ? await sf(`projets/${encodeURIComponent(R.a)}/tests-suivis`).catch(() => []) : []; if (pg !== page || R.c || onglet() !== 'executions') return; }
  const tous = page.x_liste; if (!tous.length) return poser('#g-corps', '<div class="carte vide avec-faucon">' + ERREURS.dessin('accueil', '0') + '<div>Aucune exécution. Valide le pipeline, puis lance-le avec ▶ en haut de la page : son résultat s’affichera ici, étape par étape.</div></div>');
  const envs = [...new Set(tous.map(x => x.environnement_nom).filter(Boolean))]; if (page.x_env && !envs.includes(page.x_env)) page.x_env = '';
  const histo = (page.x_histo || []).filter(x => !page.x_env || x.environnement === page.x_env);
  const l = tous.filter(x => !page.x_env || x.environnement_nom === page.x_env), juges = l.filter(x => ['reussi', 'echec'].includes(x.statut));
  poser('#g-corps', `${parcoursHtml(page.parcours)}${FANTAISIE.trophees(tous)}${envs.length > 1 ? `<div class="filtres" role="group" aria-label="Environnement">${bascule('g-x-env', '', 'Tous', tous.length, !page.x_env)}${envs.map(e => bascule('g-x-env', h(e), h(e), tous.filter(x => x.environnement_nom === e).length, page.x_env === e)).join('')}</div>` : ''}
    ${verdictX(l, juges)}${juges.length > 1 ? tendance(juges) : ''}${tendanceTests(histo, tous)}${tendanceCouverture(histo)}${suivisT(page.x_suivis || [])}${matrice(l)}`);
}
// Un test instable échoue puis réussit sur le même commit : le code n'y est pour rien, c'est le test (ou la machine) qu'il faut regarder.
function suivisT(l) {
  return l.length ? `<section class="carte suivis-t"><h3>Tests à surveiller</h3><p class="doux petit">« Instable » : il a échoué puis réussi sur le même commit. La cause est souvent dans le test, pas dans ton code.</p><ul>${l.slice(0, 8).map(t => `<li><span>${t.instable ? etat('action_required', 'Instable') : t.en_echec ? etat('failure', 'En échec') : etat('neutral', 'Corrigé')}</span><div><b>${h(t.nom)}</b>${t.message ? `<div class="doux petit">${h(t.message)}</div>` : ''}</div><a class="petit" href="#projet/${h(R.a)}/executions/${t.dernier}">${pluriel(t.echecs, 'échec', 'échecs')}, dernier au n°${t.dernier}</a></li>`).join('')}</ul></section>` : '';
}
A['g-x-env'] = b => { page.x_env = b.dataset.v; void dessinerExecutions(); };
// Quatre chiffres colorés selon la décision à prendre ; sans mesure, aucune couleur rassurante.
function verdictX(l, juges) {
  const c = (n, v, sous, cl = '') => `<div class="carte verdict ${cl}"><div class="nom">${n}</div><div class="val">${v}</div><div class="sous">${sous}</div></div>`;
  const recents = juges.slice(0, 20), ok = recents.filter(x => x.statut === 'reussi').length, taux = recents.length ? ok / recents.length : 0, d = juges[0];
  let serie = 0; while (serie < juges.length && juges[serie].statut === d.statut) serie++;
  const t = juges.filter(x => x.statut === 'reussi').map(temps_x), habituelle = mediane(t), derniers = mediane(t.slice(0, 3)), avant = t.length > 5 ? mediane(t.slice(3, 13)) : null, ecart = avant ? derniers / avant - 1 : 0;
  const ts = l.filter(x => x.tests), a = ts[0]?.tests, b = ts[1]?.tests, plus = a && b ? a.total - b.total : 0;
  return `<div class="grille verdicts">${d ? c('Dernier verdict', d.statut === 'reussi' ? 'Réussi' : 'Échec', serie > 1 ? `${serie} de suite` : `n°${d.id}, ${depuis(d.fin)}`, CL_X[d.statut]) : c('Dernier verdict', '–', 'Aucune exécution terminée')}
    ${recents.length ? c('Fiabilité', `${Math.round(100 * taux)} %`, `${pluriel(ok, 'réussite', 'réussites')} sur ${recents.length}`, taux === 1 ? 'ok' : taux >= .8 ? 'att' : 'ko') : c('Fiabilité', '–', 'Pas encore mesurée')}
    ${habituelle === null ? c('Durée habituelle', '–', 'Pas encore mesurée') : c('Durée habituelle', duree(habituelle), ecart > .25 ? `${Math.round(ecart * 100)} % plus lent récemment` : ecart < -.25 ? `${Math.round(-ecart * 100)} % plus rapide récemment` : 'stable', ecart > .25 ? 'att' : '')}
    ${a ? c('Tests', `${a.reussis}/${a.total}`, [a.echecs ? pluriel(a.echecs, 'échec', 'échecs') : 'aucun échec', a.ignores && pluriel(a.ignores, 'ignoré', 'ignorés'), plus && `${plus > 0 ? '+' : ''}${plus} depuis la précédente`].filter(Boolean).join(' · '), a.echecs ? 'ko' : 'ok') : c('Tests', '–', 'Aucun rapport JUnit trouvé')}</div>`;
}
// Durée des dernières exécutions terminées, de la plus ancienne à la plus récente.
function tendance(juges) {
  const l = juges.slice(0, 40).reverse(), max = Math.max(1, ...l.map(temps_x));
  return `<section class="carte durees-x"><h3>Durée des exécutions</h3><div class="t-zone"><span class="t-max doux petit">${secondes(max)}</span><div class="t-barres">${l.map(x => `<a class="t-b" href="#projet/${h(R.a)}/executions/${x.id}" aria-label="n°${x.id}, ${NOM_X[x.statut]}, ${secondes(temps_x(x))}" data-b="n°${x.id} · ${h(x.environnement_nom || '')} · ${NOM_X[x.statut]} · ${secondes(temps_x(x))} · ${quand(x.debut)}"><i class="${CL_X[x.statut]}" data-h="${Math.max(6, 100 * temps_x(x) / max)}"></i></a>`).join('')}</div></div>
    <div class="t-legende doux petit"><span class="t-cle ok"></span>Réussie <span class="t-cle ko"></span>Échec <span class="t-sens">plus récente →</span></div></section>`;
}
// Nombre de tests joués à chaque exécution ; une exécution effacée garde sa barre, sans lien.
// La couverture de chaque étape, d'une exécution à l'autre : la hauteur est le pourcentage, pour comparer les étapes entre elles.
function tendanceCouverture(lignes) {
  const par = new Map(); for (const x of lignes) if (Number.isInteger(x.couverture)) par.set(x.etape, [...(par.get(x.etape) || []), x]);
  const l = [...par].filter(([, v]) => v.length > 1).slice(0, 4);
  return !l.length ? '' : `<section class="carte durees-x"><h3>Couverture dans le temps</h3>${l.map(([nom, v]) => `<div class="t-zone"><span class="t-max doux petit">${h(nom)} · ${v[0].couverture} %</span><div class="t-barres">${v.slice(0, 60).reverse().map(x => { const dit = `n°${x.execution} · ${h(x.environnement)} · ${x.couverture} % · ${quand(x.quand)}`; return `<span class="t-b" role="img" aria-label="${dit}" data-b="${dit}"><i class="ok" data-h="${Math.max(2, x.couverture)}"></i></span>`; }).join('')}</div></div>`).join('')}
    <div class="t-legende doux petit"><span class="t-sens">plus récente →</span></div></section>`;
}
function tendanceTests(toutes, gardees) {
  const lignes = toutes.filter(x => x.total); // une étape peut mesurer la couverture sans rapport de tests
  const par = new Map(); for (const x of lignes) { const s = par.get(x.execution) || {...x, total:0, echecs:0, etapes:[]}; s.total += x.total; s.echecs += x.echecs; s.etapes.push(x); par.set(x.execution, s); }
  const l = [...par.values()].slice(0, 60).reverse(), max = Math.max(1, ...l.map(x => x.total)), la = new Set(gardees.map(x => x.id)); if (l.length < 2) return '';
  return `<section class="carte durees-x"><h3>Tests dans le temps</h3><div class="t-zone"><span class="t-max doux petit">${pluriel(max, 'test', 'tests')}</span><div class="t-barres">${l.map(x => { const dit = `n°${x.execution} · ${h(x.environnement)} · ${pluriel(x.total, 'test', 'tests')} · ${x.echecs ? pluriel(x.echecs, 'échec', 'échecs') : 'aucun échec'} · ${quand(x.quand)}`, barre = `<i class="${x.echecs ? 'ko' : 'ok'}" data-h="${Math.max(6, 100 * x.total / max)}"></i>`;
    return la.has(x.execution) ? `<a class="t-b" href="#projet/${h(R.a)}/executions/${x.execution}" aria-label="${dit}" data-b="${dit}">${barre}</a>` : `<span class="t-b" role="img" aria-label="${dit}" data-b="${dit}">${barre}</span>`; }).join('')}</div></div>
    <div class="t-legende doux petit"><span class="t-cle ok"></span>Sans échec <span class="t-cle ko"></span>Avec échec <span class="t-sens">plus récente →</span></div></section>`;
}
// Une ligne par exécution, une colonne par étape : on voit d'un coup d'œil laquelle casse, et laquelle ralentit.
function matrice(l) {
  const noms = []; for (const x of l.slice(0, 15)) x.etapes.forEach((e, i) => { if (!noms.includes(e.nom)) { const k = noms.indexOf(x.etapes[i - 1]?.nom); noms.splice(k + 1 || (i ? noms.length : 0), 0, e.nom); } });
  const med = n => mediane(l.flatMap(x => x.etapes.filter(e => e.nom === n && e.statut === 'reussi').map(e => e.fin - e.debut)));
  const cellule = e => { if (!e) return '<td class="m-vide"></td>'; const c = cl_e(e), t = e.debut ? (e.fin || D.maintenant) - e.debut : null; return `<td class="m-c ${e.statut === 'ignoree' || e.statut === 'en_attente' ? 'm-non' : c}">${etat(etat_e(e), t === null ? NOM_X[e.statut] : secondes(t))}</td>`; };
  return `<div class="cadre matrice"><table><thead><tr><th class="m-tete">Exécution</th>${noms.map(n => `<th>${h(n)}<div class="doux petit">${med(n) ? 'habituel ' + duree(med(n)) : ''}</div></th>`).join('')}<th>Tests</th><th class="n">Total</th></tr></thead><tbody>
    ${l.map(x => `<tr><td class="m-tete bord-${CL_X[x.statut]}"><a href="#projet/${h(R.a)}/executions/${x.id}"><b>n°${x.id}</b> ${ex(x.statut)}</a><div class="doux petit">${h(x.environnement_nom || '–')} · ${depuis(x.cree)}${origine(x) ? ' · ' + h(origine(x)) : ''}</div><div class="doux petit">${h(x.branche)} ${h((x.revision || '').slice(0, 7))}</div></td>${noms.map(n => cellule(x.etapes.find(e => e.nom === n))).join('')}
      <td class="fixe">${x.tests ? `<span class="${x.tests.echecs ? 'ko' : 'ok'}">${x.tests.reussis}/${x.tests.total}</span>` : '<span class="doux">–</span>'}</td><td class="n">${x.debut ? secondes(temps_x(x)) : '–'}</td></tr>`).join('')}</tbody></table></div>`;
}

// Le parcours de livraison : quelle version a réussi dans chaque environnement, et ce qu'il reste à y amener.
function parcoursHtml(l) {
  if (!l || l.length < 2 || !l.some(x => x.bonne)) return '';
  const lien = i => `#projet/${h(R.a)}/executions/${i}`, libre = n => peut('contributeur') && !page.d.environnements.find(e => e.nom === n)?.obstacle;
  return `<section class="carte livraison" aria-label="Parcours de livraison"><h2>Parcours de livraison</h2><ol>${l.map((x, i) => { const y = x.a_livrer, c = !x.bonne ? 'neutre' : x.derniere?.statut === 'echec' ? 'ko' : y ? 'att' : 'ok', cours = ['en_attente', 'en_cours'].includes(x.derniere?.statut);
    return `${i ? `<li class="passage${y ? ' att' : ''}"><span aria-hidden="true">→</span><span>${y ? (y.commits ? pluriel(y.commits, 'commit à livrer', 'commits à livrer') : 'version à livrer') : x.bonne ? 'rien à livrer' : ''}</span>${y && !cours && libre(x.nom) ? `<button type="button" class="act" data-a="g-livrer" data-v="${h(x.nom)}" title="Jouer le pipeline sur ${h(x.nom)} avec le commit déjà vérifié sur ${h(y.de)}">Livrer</button>` : ''}</li>` : ''}
      <li class="arret bord-${cours ? 'vif' : c}"><b>${h(x.nom)}${x.protege ? ' <span class="badge">protégé</span>' : ''}</b>${x.bonne ? `<a href="${lien(x.bonne.id)}"><code>${h(x.bonne.revision.slice(0, 7))}</code></a><span class="titre-v">${h(x.titre)}</span><span class="doux petit">réussi ${depuis(x.bonne.fin)}</span>` : '<span class="doux">Aucune réussite</span>'}
        ${cours ? `<a class="vif petit" href="${lien(x.derniere.id)}">En cours : n°${x.derniere.id}</a>` : x.derniere?.statut === 'echec' ? `<a class="ko petit" href="${lien(x.derniere.id)}">Dernier essai en échec : n°${x.derniere.id}</a>` : ''}${x.retard ? `<span class="doux petit">${pluriel(x.retard, 'commit', 'commits')} de plus sur ${h(x.branche)}</span>` : ''}</li>`; }).join('')}</ol></section>`;
}
// --- Une exécution : verdict, étapes reliées, tests, journal. Le cadre reste en place ; seules ses parties changent.
async function dessinerExecution() {
  const cle = R.a, i = R.c, pg = page, x = await tenter(() => sf(`projets/${encodeURIComponent(cle)}/executions/${encodeURIComponent(i)}`)); if (!x || pg !== page) return;
  if (!$('#g-x-tete')) {
    poser('#g-corps', '<div id="g-x-tete"></div><div id="g-x-flux"></div><div id="g-x-corps"><div id="g-x-cote"></div><section class="cadre lecteur" id="g-x-journal"></section></div>');
    pg.jo = {id: i, octets: 0, lecteur: lecteurJournal($('#g-x-journal'), {nom: `${cle}-${i}`, id: 'g-journal', etiquette: `Journal de l’exécution ${i}`})};
  }
  pg.x = x; dessinerX(); await journalExecution(true);
}
const actif_x = x => ['en_attente', 'en_cours'].includes(x?.statut);
function dessinerX() {
  const x = page.x, cours = actif_x(x), t = temps_x(x), prevu = x.prevu?.total, part = prevu ? Math.min(97, 100 * t / prevu) : 0, env = page.d.environnements.find(e => e.nom === x.environnement_nom);
  const ratees = x.etapes.filter(e => e.toleree).length;
  const texte = x.a_approuver ? `« ${x.a_approuver} » attend l’accord d’un responsable` : cours ? (x.statut === 'en_attente' ? 'En attente d’une place libre' : !prevu ? `En cours depuis ${secondes(t)}` : t > prevu * 1.25 + 5 ? `Plus long que d’habitude : ${duree(t)}, contre ${secondes(prevu)}` : `Encore environ ${secondes(Math.max(1, prevu - t))}`)
    : x.statut === 'reussi' ? (x.tests?.echecs ? `Réussi, mais ${pluriel(x.tests.echecs, 'test a échoué', 'tests ont échoué')}` : ratees ? `Réussi en ${secondes(t)}, mais ${pluriel(ratees, 'étape facultative a échoué', 'étapes facultatives ont échoué')}` : `Réussi en ${secondes(t)}`) : x.erreur || NOM_X[x.statut];
  const c = x.a_approuver ? 'att' : cours ? (prevu && t > prevu * 1.25 + 5 ? 'att' : 'vif') : x.statut === 'reussi' && (x.tests?.echecs || ratees) ? 'att' : CL_X[x.statut];
  const humeur = cours ? null : {ok:['content', 'OK'], att:['grimace', 'Hum'], ko:['sonne', 'Aïe']}[c]; // le verdict reste écrit et coloré : le faucon s'y ajoute
  poser('#g-x-tete', `<section class="bandeau-x ${c}"><div class="grand">${etat({ok:'success', ko:'failure', att:'action_required', vif:'in_progress', neutre:'cancelled'}[c], '')}${humeur ? ERREURS.dessin(...humeur) : ''}</div><div class="bx-texte"><h2>Exécution n°${x.id} · ${h(x.environnement_nom || '')}</h2><b aria-live="polite">${h(texte)}</b>${FANTAISIE.mot(x, t)}
      <div class="doux petit">branche ${h(x.branche)} ${h((x.revision || '').slice(0, 12))} · agent ${h(x.agent)} · ${x.auto ? h(origine(x)) : `demandée par ${h(x.demandeur || '?')}`} le ${quand(x.cree)}</div>${x.rejoue ? `<div class="doux petit">Reprend le commit de <a href="#projet/${h(R.a)}/executions/${x.rejoue}">l’exécution n°${x.rejoue}</a></div>` : ''}${Object.keys(x.variables).length ? `<div class="doux petit">Pour cette fois : ${Object.entries(x.variables).map(([k, v]) => `<code>${h(k)}=${h(v)}</code>`).join(' ')}</div>` : ''}</div>
    <span class="actions"><a class="act" href="#projet/${h(R.a)}/executions">Toutes</a>${CLAIR.decouvre() ? '' : '<button class="act" data-a="g-clair">En clair</button>'}${x.a_approuver && peut('responsable') ? `<button class="act" data-a="g-accord" data-v="${x.id}">Refuser</button><button class="act fort" data-a="g-accord" data-v="${x.id}" data-oui="1">Accepter</button>` : ''}${!cours && x.revision && peut('contributeur') ? '<button class="act" data-a="g-rejouer">Rejouer ce commit…</button>' : ''}${cours ? (peut('contributeur') ? `<button class="act danger" data-a="g-arreter" data-v="${x.id}">Arrêter</button>` : '') : env && !env.obstacle && peut('contributeur') ? `<button class="act${x.statut === 'echec' ? ' fort' : ''}" data-a="g-relancer" title="Sur le dernier commit de ${h(x.branche)}">Relancer</button>` : ''}</span>
    ${cours && prevu && !x.a_approuver ? `<div class="bx-piste" role="progressbar" aria-label="Avancement estimé" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(part)}"><i data-l="${part.toFixed(1)}"></i></div>` : ''}</section>`);
  const vagues = []; for (const e of x.etapes) { if (e.vague !== undefined && vagues.at(-1)?.[0].vague === e.vague) vagues.at(-1).push(e); else vagues.push([e]); }
  const carteE = e => { const d = e.debut ? (e.fin || D.maintenant) - e.debut : null, p = x.prevu?.etapes[e.nom]; return `<button type="button" class="${e.statut === 'ignoree' || e.statut === 'en_attente' ? 'm-non' : cl_e(e)}" data-a="g-x-aller" data-v="${h(e.nom)}"${d === null ? ' disabled' : ''}>${etat(etat_e(e), e.toleree ? 'Échec toléré' : NOM_X[e.statut])}<b>${h(e.nom)}</b><span class="doux petit">${[d === null ? (p ? `habituel ${secondes(p)}` : '–') : secondes(d), e.essai && `essai n°${e.essai}`, e.accord && `accepté par ${h(e.accord)}`, e.tests && pluriel(e.tests.total, 'test', 'tests'), e.tests?.echecs && pluriel(e.tests.echecs, 'échec', 'échecs'), e.couverture && !e.raison && `${e.couverture.taux} % couverts`, !e.tests?.echecs && h(e.raison || '')].filter(Boolean).join(' · ')}</span></button>`; };
  poser('#g-x-flux', `<ol class="flux-x" aria-label="Étapes">${vagues.map(v => `<li class="${v.every(e => e.statut === 'reussi' || e.toleree) ? 'ok' : ''}${v.length > 1 ? ' ensemble' : ''}">${v.length > 1 ? `<div role="group" aria-label="En même temps">${v.map(carteE).join('')}</div>` : carteE(v[0])}</li>`).join('')}</ol>`);
  const ts = x.tests, cv = x.etapes.filter(e => e.couverture); void lireChangements();
  poser('#g-x-cote', `${CLAIR.decouvre() ? clairHtml(racontee()) : ''}${x.pistes.length ? `<section class="carte pistes"><h3>Pistes</h3>${x.pistes.map(y => `<div><b>${h(y.titre)}</b><div>${h(y.conseil)}</div><code>${h(y.ligne)}</code></div>`).join('')}</section>` : ''}
    ${ts ? `<section class="carte tests-x"><h3>Tests</h3><div class="part" role="img" aria-label="${ts.reussis} réussis, ${ts.echecs} en échec, ${ts.ignores} ignorés">${[['ok', ts.reussis], ['ko', ts.echecs], ['neutre', ts.ignores]].filter(([, n]) => n).map(([k, n]) => `<i class="${k}" data-l="${Math.max(2, 100 * n / ts.total)}"></i>`).join('')}</div>
      <p><span class="ok">${pluriel(ts.reussis, 'réussi', 'réussis')}</span> · <span class="${ts.echecs ? 'ko' : 'doux'}">${ts.echecs} en échec</span> · <span class="doux">${pluriel(ts.ignores, 'ignoré', 'ignorés')} · ${secondes(ts.duree)}</span></p>
      ${ts.etapes?.length > 1 ? `<ul class="tests-e">${ts.etapes.map(y => `<li><span>${h(y.nom || 'Étapes simultanées')}${NIVEAUX_T[y.niveau] ? `<span class="doux petit"> · ${NIVEAUX_T[y.niveau]}</span>` : ''}</span><span class="${y.echecs ? 'ko' : 'ok'}">${y.reussis}/${y.total}</span><span class="doux">${secondes(y.duree)}</span></li>`).join('')}</ul>` : ''}
      ${ts.liste.map(y => `<details><summary class="ko">${h(y.nom)}</summary><pre>${h(y.message || 'Sans message')}</pre></details>`).join('')}${ts.echecs > ts.liste.length ? `<p class="doux petit">et ${ts.echecs - ts.liste.length} de plus, dans la liste complète.</p>` : ''}${ts.etapes ? '<div class="boutons gauche"><button type="button" class="act" data-a="g-tests">Voir tous les tests</button></div>' : ''}</section>` : ''}
    ${cv.length ? `<section class="carte tests-x"><h3>Couverture</h3>${cv.map(({nom, statut, couverture: c}) => `<p>${h(nom)}<br><b>${c.taux} %</b> <span class="doux petit">${c.couvertes} lignes sur ${c.lignes}</span></p><div class="part" role="img" aria-label="${c.taux} % de lignes couvertes"><i class="${statut === 'echec' ? 'ko' : 'ok'}" data-l="${c.taux}"></i></div>`).join('')}</section>` : ''}
    ${x.preuves?.length ? `<section class="carte"><h3>Preuves de l’échec</h3><p class="doux petit">${peut('contributeur') ? 'Captures et traces. Les secrets n’y sont pas masqués : relis avant de partager.' : 'Réservées aux contributeurs du projet.'}</p>${peut('contributeur') ? x.preuves.map(a => `<a class="ligne" href="/api/sf/projets/${encodeURIComponent(R.a)}/executions/${x.id}/artefacts/${a.split('/').map(encodeURIComponent).join('/')}" download>${h(a.split('/').slice(2).join('/'))}</a>`).join('') : ''}</section>` : ''}
    ${changementsHtml(page.chg)}
    ${x.artefacts.length ? `<section class="carte"><h3>Artefacts</h3>${x.artefacts.map(a => `<a class="ligne" href="/api/sf/projets/${encodeURIComponent(R.a)}/executions/${x.id}/artefacts/${a.split('/').map(encodeURIComponent).join('/')}" download>${h(a)}</a>`).join('')}</section>` : ''}`);
}
// La liste complète des tests : lue à la demande, filtrée ici, et jamais plus de 300 lignes à l'écran.
const CL_T = {reussi:['success', 'Réussi'], echec:['failure', 'Échec'], ignore:['skipped', 'Ignoré']};
A['g-tests'] = async () => {
  const x = page.x, r = await tenter(() => sf(`projets/${encodeURIComponent(R.a)}/executions/${x.id}/tests`)); if (!r) return;
  const l = r.etapes.flatMap(e => e.tests.map(([nom, statut, t, message]) => ({etape: e.nom, nom, statut, t, message})));
  const d = dialogue(`<div class="formulaire tous-t"><div class="tete"><h2>Tests de l’exécution n°${x.id}</h2><button type="button" class="act" data-a="g-fermer">Fermer</button></div>
    <div class="cote"><label>Rechercher<input id="g-t-mot" autocomplete="off" spellcheck="false"></label><label>Résultat<select id="g-t-statut"><option value="">Tous</option>${opts(Object.entries(CL_T).map(([k, v]) => [k, v[1]]), '')}</select></label><label>Ordre<select id="g-t-ordre"><option value="">Échecs d’abord</option><option value="t">Les plus lents d’abord</option></select></label></div>
    <p class="doux petit" id="g-t-n" aria-live="polite"></p><div class="cadre"><table><thead><tr><th>Résultat</th><th>Test</th><th class="n">Durée</th></tr></thead><tbody id="g-t-l"></tbody></table></div></div>`, 'fenetre');
  const montrerT = () => {
    const mot = $('#g-t-mot', d).value.toLowerCase(), s = $('#g-t-statut', d).value, v = l.filter(t => (!s || t.statut === s) && (!mot || `${t.nom} ${t.etape}`.toLowerCase().includes(mot)));
    if ($('#g-t-ordre', d).value) v.sort((a, b) => b.t - a.t);
    $('#g-t-n', d).textContent = `${pluriel(v.length, 'test', 'tests')}${v.length > 300 ? ', les 300 premiers sont affichés' : ''}${r.complet ? '' : '. Liste incomplète : trop de tests ou de rapports.'}`;
    poser($('#g-t-l', d), v.slice(0, 300).map(t => `<tr><td class="fixe">${etat(...CL_T[t.statut])}</td><td>${h(t.nom || 'Sans nom')}<div class="doux petit">${h(t.etape)}</div>${t.message ? `<div class="ko petit">${h(t.message)}</div>` : ''}</td><td class="n">${t.t < 1 ? `${Math.round(t.t * 1000)} ms` : secondes(t.t)}</td></tr>`).join(''));
  };
  d.addEventListener('input', montrerT); montrerT();
};
// La même exécution, racontée à quelqu'un qui ne développe pas.
const racontee = () => CLAIR.raconter(page.x, page.d.projet.nom, page.d.pipeline.etapes);
const clairHtml = l => `<section class="carte clair-x"><h3>En clair</h3>${l.map(t => `<p>${h(t)}</p>`).join('')}<div class="boutons gauche"><button type="button" class="act" data-a="g-clair-copier">Copier ce résumé</button></div></section>`;
A['g-clair'] = () => dialogue(`<div class="formulaire"><div class="demande-t">${CLAIR.faucon({reussi:'content', echec:'sonne'}[page.x.statut] || 'surveille')}<h2>Exécution n°${page.x.id}, en clair</h2></div>${racontee().map(t => `<p>${h(t)}</p>`).join('')}<div class="boutons"><button type="button" class="act" data-a="g-clair-copier">Copier ce résumé</button><button type="button" class="act fort" data-a="fermer-fenetre">Fermer</button></div></div>`, 'demande');
A['g-clair-copier'] = () => navigator.clipboard.writeText([...racontee().filter(t => !t.startsWith('À faire')), `Exécution n°${page.x.id}, ${quand(page.x.cree)} : ${location.href}`].join('\n')).then(() => avis.ok('Résumé copié. Colle-le dans un message.'), () => avis.ko('Copie refusée par le navigateur.'));
// Ce qui a changé depuis la dernière réussite : la première chose à regarder après un échec.
async function lireChangements() {
  const pg = page, x = pg.x, k = `${x.id} ${x.revision}`; if (!x.revision || pg.chg_de === k) return; pg.chg_de = k;
  pg.chg = await sf(`projets/${encodeURIComponent(R.a)}/executions/${x.id}/changements`).catch(() => null); if (pg === page && pg.x?.id === x.id && R.c) dessinerX();
}
function changementsHtml(c) {
  if (!c) return '';
  const avant = `<a href="#projet/${h(R.a)}/executions/${c.depuis}">n°${c.depuis}</a>`;
  return `<section class="carte chg-x"><h3>Depuis la dernière réussite</h3><p class="doux petit">${c.total ? `${pluriel(c.total, 'nouveau commit', 'nouveaux commits')} depuis ${avant}` : c.retires ? `Version plus ancienne que ${avant} : ${pluriel(c.retires, 'commit', 'commits')} en moins` : `Même commit que ${avant}. Un résultat différent vient du pipeline s’il a été modifié, de la machine, d’une variable ou d’un test instable.`}</p>
    ${c.commits.length ? `<ul>${c.commits.map(y => `<li><code>${h(y.commit)}</code><div>${h(y.titre)}<div class="doux petit">${h(y.auteur)}</div></div></li>`).join('')}</ul>${c.total > c.commits.length ? `<p class="doux petit">et ${c.total - c.commits.length} de plus</p>` : ''}` : ''}</section>`;
}
A['g-relancer'] = async () => {
  const cle = R.a, x = page.x, e = page.d.environnements.find(y => y.nom === x.environnement_nom), autre = x.branche !== (e.branche || page.d.projet.branche);
  if (e.protege && !await demander(`Lancer le pipeline sur « ${e.nom} » ?`, {texte:'Cet environnement est protégé.', oui:'Lancer', danger:true})) return;
  const n = await tenter(() => envoyer(`projets/${encodeURIComponent(cle)}/lancer/${encodeURIComponent(e.nom)}`, {branche: autre ? x.branche : '', variables: x.variables}), `Pipeline lancé sur ${e.nom}.`);
  if (n && ici(cle)) location.hash = `#projet/${cle}/executions/${n.id}`;
};
A['g-accord'] = async b => {
  const oui = !!b.dataset.oui, n = page.x.a_approuver;
  if (!await demander(oui ? `Accepter « ${n} » ?` : `Refuser « ${n} » ?`, {texte: oui ? 'Le pipeline reprend tout de suite avec cette étape.' : 'L’exécution est annulée ; seules les étapes prévues même après un échec se jouent encore.', oui: oui ? 'Accepter' : 'Refuser', danger: !oui})) return;
  if (await tenter(() => envoyer(`projets/${encodeURIComponent(R.a)}/executions/${b.dataset.v}/accord`, {accord: oui}), oui ? 'Accepté : le pipeline reprend.' : 'Refusé.')) { await journalExecution(); await recharger(); }
};
A['g-x-aller'] = b => page.jo?.lecteur.aller(b.dataset.v);
async function journalExecution(force) {
  const pg = page, jo = pg.jo, url = `projets/${encodeURIComponent(R.a)}/executions/${encodeURIComponent(jo?.id)}`; if (!jo || pg.jo_lit || (!force && !actif_x(pg.x))) return;
  pg.jo_lit = true;
  try {
    if (!force) { const x = await sf(url); if (pg !== page) return; const finie = actif_x(pg.x) && !actif_x(x); pg.x = x; dessinerX(); if (finie) { const r = FANTAISIE.active() && FANTAISIE.raison(x, pg.d.executions); if (r) { avis.ok(r); FANTAISIE.feter(); } } } // l'état d'abord : s'il est final, la lecture qui suit prend la fin du journal
    for (let t = ' ', n = 0; t && n < 40; n++) { // un gros journal arrive en plusieurs morceaux
      const r = await fetch(`/api/sf/${url}/journal?depuis=${jo.octets}`); t = r.ok ? await r.text() : ''; if (pg !== page) return;
      if (t) { jo.lecteur.ajouter(t, actif_x(pg.x) || !force); jo.octets += new TextEncoder().encode(t).length; }
    }
  } catch { /* nouvelle tentative au prochain rafraîchissement */ } finally { pg.jo_lit = false; }
}
A['g-arreter'] = async b => { if (await demander('Arrêter cette exécution ?', {oui:'Arrêter', danger:true}) && await tenter(() => envoyer(`projets/${R.a}/executions/${b.dataset.v}/arreter`), 'Arrêt demandé.')) void journalExecution(); };

// Membres et paramètres.
async function dessinerMembres() {
  const d = page.d, rw = peut('responsable');
  const pg = page; pg.comptes ??= rw ? await sf('utilisateurs').catch(() => []) : []; if (pg !== page) return;
  poser('#g-membres', `<h2 id="membres">Membres</h2><div class="duo"><div><div class="cadre"><table><thead><tr><th>Nom</th><th>Identifiant</th><th>Rôle dans le projet</th><th></th></tr></thead><tbody>${d.membres.map(m => `<tr><td>${h(m.nom)}</td><td class="doux">${h(m.identifiant)}</td>
    <td>${rw ? `<select data-g-role="${h(m.identifiant)}" aria-label="Rôle de ${h(m.nom)}">${opts(Object.entries(ROLES_P), m.role)}</select>` : h(ROLES_P[m.role])}</td><td>${rw ? `<button class="act" data-a="g-retirer-membre" data-v="${m.id}">Retirer</button>` : ''}</td></tr>`).join('')}</tbody></table></div>
    <p class="doux petit">Responsable : réglages, pipeline, environnements protégés et membres. Contributeur : tâches et lancement. Observateur : lecture.</p></div>
    ${rw ? `<form class="carte cote" data-f="g-membre"><label class="large">Compte<input name="identifiant" list="g-comptes" required placeholder="identifiant"><datalist id="g-comptes">${page.comptes.map(c => `<option value="${h(c.identifiant)}">${h(c.nom)}</option>`).join('')}</datalist></label>
      <label>Rôle<select name="role">${opts(Object.entries(ROLES_P), 'contributeur')}</select></label><button class="act fort">Ajouter au projet</button></form>` : ''}</div>`);
}
F['g-membre'] = async (f, d) => { if (await tenter(() => envoyer(`projets/${R.a}/membres`, d), 'Membre ajouté.')) await recharger(); };
A['g-retirer-membre'] = async b => { if (await demander('Retirer ce membre du projet ?', {texte:'Ses tâches ouvertes n’auront plus personne.', oui:'Retirer', danger:true}) && await tenter(() => envoyer(`projets/${R.a}/membres/${b.dataset.v}/retirer`), 'Membre retiré.')) await recharger(); };
document.addEventListener('change', async e => {
  const i = e.target.dataset?.gRole; if (!i) return;
  await tenter(() => envoyer(`projets/${R.a}/membres`, {identifiant: i, role: e.target.value}), 'Rôle changé.');
  await recharger(); // aussi après un refus : la liste revient au rôle enregistré
});
// Branches du dossier local, proposées à la saisie ; sans dossier, la branche s'écrit à la main.
async function branches() {
  const cle = R.a, pg = page; pg.branches ??= await sf(`projets/${encodeURIComponent(cle)}/branches`).catch(() => []);
  await null; // laisse la page se dessiner si la liste est déjà connue
  if (pg === page && $('#g-branches')) poser('#g-branches', listeBranches(pg.branches));
}
function dessinerParametres() {
  const p = page.d.projet, rw = peut('responsable');
  poser('#g-corps', `<form class="carte formulaire colonnes" data-f="g-parametres"><label>Nom<input name="nom" value="${h(p.nom)}" required maxlength="120"></label>
    <label>Dépôt Git<input name="depot" value="${h(p.depot)}"></label><label>Branche principale<input name="branche" list="g-branches" value="${h(p.branche)}" required></label><label>Dossier sur la machine de SaqrFlow<input name="dossier" value="${h(p.dossier)}"><span class="aide">S’il est accessible, le code est pris ici (fichiers suivis par Git). Sinon, il est récupéré du dépôt Git.</span></label><datalist id="g-branches"></datalist><label>Description<textarea name="description" rows="3">${h(p.description)}</textarea></label>
    ${page.d.github.possible ? `<label class="case"><input type="checkbox" name="github_taches"${p.github_taches ? ' checked' : ''}${moiRole() === 'admin' || p.github_taches ? '' : ' disabled'}> Reprendre les tickets GitHub dans les tâches</label>` : ''}
    ${rw ? `<div class="boutons"><button type="button" class="act danger" data-a="g-archiver">Archiver le projet</button><button class="act fort">Enregistrer</button></div>` : ''}</form><div id="g-membres"></div>`);
  if (!rw) $$('#g-corps input, #g-corps textarea').forEach(x => x.disabled = true);
  void branches(); void dessinerMembres();
}
F['g-parametres'] = async (f, d) => { const c = f.elements.github_taches; if (c && !c.disabled) d.github_taches = c.checked; if (await tenter(() => envoyer(`projets/${R.a}`, d), 'Projet enregistré.')) await recharger(); };
A['g-archiver'] = async () => { if (await demander('Archiver ce projet ?', {texte:'Il disparaît des listes. Ses données sont gardées et il se restaure depuis la page Projets.', oui:'Archiver', danger:true}) && await tenter(() => envoyer(`projets/${R.a}/archiver`), 'Projet archivé.')) location.hash = '#projets'; };

// --- Agents ---------------------------------------------------------------------------------
// --- Journaux : toutes les applications qui tournent, au même endroit et dans le même lecteur
let sources_j = null; // gardé d'une source à l'autre : la liste ne clignote pas
V.journaux = {base: () => `<div><div class="tete"><div><h1>Journaux</h1><div class="doux">Ce que disent tes applications, tes conteneurs et tes pipelines.</div></div><span id="g-j-bilan" class="bilan" aria-live="polite"></span></div>
    <div class="zone-j${R.a ? ' lit' : ''}"><nav id="g-j-liste" class="cadre" aria-label="Sources"><div class="vide">Lecture…</div></nav><div id="g-j-lu"></div></div></div>`,
  async init() {
    const pg = page; if (sources_j) dessinerSources(); lireSource();
    const tour = async () => { await lireSources(); if (pg === page) pg.t = setTimeout(tour, 10000); }; await tour();
  },
  vif() { chemin(...(R.a ? [['Journaux', '#journaux'], [page.src_nom || '…']] : [['Journaux']])); }};
async function lireSources() {
  const pg = page, adm = permise('docker'), [l, x, d] = await Promise.allSettled([sf('journaux'), sf('executions-recentes'), adm ? json('/api/docker/journaux') : []]); if (pg !== page) return;
  sources_j = {local:l.value || [], execs:x.value || [], docker:d.value || [], panne:d.reason?.message || ''}; dessinerSources();
}
// Une source : où elle se lit, et ce qu'il faut en penser.
function sourcesJ() {
  const n = (o, quoi) => o.erreurs == null ? ['neutral', quoi] : o.erreurs ? ['failure', pluriel(o.erreurs, 'erreur', 'erreurs')] : o.alertes ? ['action_required', pluriel(o.alertes, 'avertissement', 'avertissements')] : ['', quoi];
  const S = sources_j;
  return [['Applications lancées ici', [...S.local].sort((a, b) => (b.etat.statut === 'marche') - (a.etat.statut === 'marche') || b.lancements[0].id - a.lancements[0].id).map(y => { const marche = y.etat.statut === 'marche', [e, dit] = n(y.lancements[0], marche ? 'rien à signaler' : 'dernier lancement sans erreur'); return {l:`local/${y.cle}`, nom:y.nom, etat:e || (marche ? 'in_progress' : 'neutral'), dit, sous:marche ? 'en marche' : `lancée ${depuis(y.lancements[0].id)}`}; })],
    ...[['Conteneurs Docker', true], ['Conteneurs arrêtés', false]].map(([titre, marche]) => [titre, S.docker.filter(y => (y.etat === 'running') === marche).sort((a, b) => (b.erreurs || 0) - (a.erreurs || 0) || a.nom.localeCompare(b.nom)).map(y => { const [e, dit] = n(y, y.etat === 'running' ? 'rien à signaler depuis 1 h' : 'arrêté'); return {l:`docker/${y.id}`, nom:y.nom, etat:e || 'success', dit:e && y.erreurs != null ? dit + ' depuis 1 h' : dit, sous:y.projet}; })]),
    ['Derniers pipelines', S.execs.map(y => ({l:`execution/${y.cle}/${y.id}`, nom:y.projet, etat:ETAT_X[y.statut], dit:NOM_X[y.statut], sous:`${y.environnement || '–'} · n°${y.id} · ${depuis(y.cree)}`}))]].filter(([, l]) => l.length);
}
const versJ = y => '#journaux/' + y.l.split('/').map(encodeURIComponent).join('/');
// Avant de choisir une source : qui demande un regard, pourquoi, et si c'est grave.
function resumeJ(tout) {
  const ko = tout.filter(y => y.etat === 'failure'), att = tout.filter(y => y.etat === 'action_required');
  if (!ko.length && !att.length) return `<div class="carte avec-faucon">${CLAIR.faucon('content')}<div><b>Rien à signaler</b><div class="doux">Aucune erreur ni avertissement relevé. Choisis une source pour lire son journal.</div></div></div>`;
  const un = y => `<li>${etat(y.etat, '')}<div><b>${h(y.nom)}</b><div class="doux petit">${h(y.dit)}</div></div><a class="act" href="${versJ(y)}">Lire</a></li>`;
  return `<div class="carte resume-j"><div class="avec-faucon">${CLAIR.faucon(ko.length ? 'sonne' : 'surveille')}<div><b>${ko.length ? 'Commence par ce qui est en rouge' : 'Rien de cassé, un coup d’œil suffit'}</b><div class="doux">${ko.length ? 'Une erreur veut dire que quelque chose a échoué.' : 'Un avertissement n’est pas une panne : l’application continue, mais elle a noté quelque chose d’inhabituel.'}</div></div></div><ul>${[...ko, ...att].slice(0, 8).map(un).join('')}</ul>${ko.length + att.length > 8 ? `<p class="doux petit">et ${ko.length + att.length - 8} de plus dans la liste.</p>` : ''}</div>`;
}
function dessinerSources() {
  const G = sourcesJ(), ici = `${R.a}/${R.b}${R.a === 'execution' ? '/' + R.c : ''}`, tout = G.flatMap(([, l]) => l), nb = e => tout.filter(y => y.etat === e).length, q = page.j_q;
  poser('#g-j-bilan', [['failure', 'ko', 'à regarder'], ['action_required', 'att', 'à surveiller']].filter(([e]) => nb(e)).map(([e, c, t]) => { const l = tout.filter(y => y.etat === e); // un seul : son nom et son journal ; plusieurs : la liste réduite à eux
    return l.length === 1 ? `<a class="${c}" href="${versJ(l[0])}">${etat(e, `1 ${t} : ${l[0].nom}`)}</a>` : `<button type="button" class="lien ${c}" data-a="g-j-filtre" data-v="${q === e ? '' : e}" aria-pressed="${q === e}">${etat(e, `${l.length} ${t}`)}</button>`; }).join(''));
  const vus = G.map(([t, l]) => [t, l.filter(y => !q || q === y.etat)]).filter(([, l]) => l.length);
  poser('#g-j-liste', `${nb('failure') || nb('action_required') > 1 || q ? `<div class="filtres">${bascule('g-j-filtre', '', 'Toutes', tout.length, !q)}${bascule('g-j-filtre', 'failure', 'À regarder', nb('failure'), q === 'failure')}${nb('action_required') ? bascule('g-j-filtre', 'action_required', 'À surveiller', nb('action_required'), q === 'action_required') : ''}</div>` : ''}${vus.map(([t, l]) => { const plie = t === 'Conteneurs arrêtés', liens = l.map(y => `<a class="source" href="${versJ(y)}"${y.l === ici ? ' aria-current="page"' : ''}><b>${h(y.nom)}</b><span class="petit">${etat(y.etat, y.dit)}</span><span class="doux petit">${h(y.sous)}</span></a>`).join(''); return plie ? `<details id="g-j-arretes"${page.j_arretes || l.some(y => y.l === ici) ? ' open' : ''}><summary>${t} <span class="doux">${l.length}</span></summary>${liens}</details>` : `<h2>${t}</h2>${liens}`; }).join('')
    || `<div class="vide">${q ? 'Rien à regarder.' : 'Aucun journal pour l’instant. Lance un projet, ici ou avec son pipeline, et tu le liras à cet endroit.'}</div>`}${sources_j.panne ? `<p class="doux petit">Docker : ${h(sources_j.panne)}</p>` : ''}`);
  enteteSource(); if (!R.a) poser('#g-j-lu', tout.length ? resumeJ(tout) : '');
}
document.addEventListener('toggle', e => { if (e.target.id === 'g-j-arretes') page.j_arretes = e.target.open; }, true); // reste comme on l'a laissé
A['g-j-filtre'] = b => { page.j_q = b.dataset.v; dessinerSources(); };
// Titre du journal lu : d'où il vient, et les autres lancements gardés.
function enteteSource() {
  if (!R.a || !$('#g-j-tete')) return;
  const S = sources_j, y = R.a === 'local' ? S.local.find(x => x.cle === R.b) : R.a === 'docker' ? S.docker.find(x => x.id === R.b) : S.execs.find(x => x.cle === R.b && String(x.id) === R.c); page.src = y;
  page.src_nom = R.a === 'execution' ? `${y?.projet || R.b} n°${R.c}` : y?.nom || R.b; V.journaux.vif();
  const vers = R.a === 'local' ? [`projet/${h(R.b)}/local`, 'Ouvrir le projet'] : R.a === 'docker' ? ['docker/conteneurs', 'Voir les conteneurs'] : [`projet/${h(R.b)}/executions/${h(R.c)}`, 'Voir l’exécution'];
  poser('#g-j-tete', `<h2>${h(page.src_nom)}</h2>${R.a === 'local' && y?.lancements.length > 1 ? `<label class="petit">Lancement <select data-c="g-j-lancement">${y.lancements.map((x, i) => `<option value="${x.id}"${String(x.id) === (R.c || String(y.lancements[0].id)) ? ' selected' : ''}>${quand(x.id)}${i ? '' : ' (dernier)'}${x.erreurs ? ` · ${pluriel(x.erreurs, 'erreur', 'erreurs')}` : ''}</option>`).join('')}</select></label>` : ''}
    <span class="actions"><a class="act retour-j" href="#journaux">Toutes les sources</a><a class="act" href="#${vers[0]}">${vers[1]}</a></span>`);
}
function lireSource() {
  if (!R.a) return;
  if (!['local', 'docker', 'execution'].includes(R.a) || !R.b) { poser('#g-j-lu', '<div class="carte vide">Journal inconnu.</div>'); return; }
  poser('#g-j-lu', '<div id="g-j-tete" class="titre-projet"></div><section class="cadre lecteur" id="g-j-lecteur"></section>');
  const pg = page, b = encodeURIComponent(R.b), c = encodeURIComponent(R.c || ''), lecteur = lecteurJournal($('#g-j-lecteur'), {nom: `${R.b}${R.c ? '-' + R.c : ''}`, id: 'g-j-journal', etiquette: `Journal de ${R.b}`});
  const docker = R.a === 'docker'; let octets = 0, dernier = '', lu = '', pannes = 0;
  const url = id => docker ? `/api/docker/journal/${b}?depuis=${dernier}` : R.a === 'local' ? `/api/sf/projets/${b}/local/journal?lancement=${id}&depuis=${octets}` : `/api/sf/projets/${b}/executions/${c}/journal?depuis=${octets}`;
  // Renvoie l'attente avant la lecture suivante, en millisecondes.
  const lire = async () => {
    const id = R.a === 'local' ? R.c || pg.src?.lancements[0].id : 'x'; // sans lancement choisi : toujours le dernier
    if (!id) return 300;
    if (lu && lu !== id) { lecteur.vider(); octets = 0; }
    lu = id;
    const r = await fetch(url(id)), t = await r.text(); if (pg !== page) return 0;
    if (!r.ok) throw new Error(JSON.parse(t).erreur);
    pannes = 0; if (!t) return document.hidden ? 10000 : 2000;
    lecteur.ajouter(t.endsWith('\n') || !docker ? t : t + '\n'); octets += new TextEncoder().encode(t).length;
    if (docker) dernier = t.trimEnd().split('\n').at(-1).split(' ')[0];
    return docker ? 2000 : 50; // un gros journal arrive en plusieurs morceaux
  };
  const tour = async () => {
    const ms = await lire().catch(e => { if (++pannes === 2 && pg === page) avis.ko(e.message || 'Journal illisible pour l’instant'); return 5000; });
    if (pg === page) setTimeout(() => pg === page && tour(), ms);
  };
  void tour();
}
document.addEventListener('change', e => { if (e.target.dataset.c === 'g-j-lancement') location.hash = `#journaux/local/${encodeURIComponent(R.b)}/${e.target.value}`; });
V.agents = {base: () => `<div><div class="tete"><div><h1>Agents</h1><div class="doux">Un agent est une machine qui exécute tes pipelines.</div></div></div><div class="duo">
    <div id="g-agents" class="grille agents"><div class="carte vide">Lecture…</div></div><div><div id="g-agents-aide"></div><div id="g-agent-form"></div></div></div></div>`,
  async init() { const a = await sf('agents'); if (R.vue !== 'agents') return; page.ag = a; this.dessiner(); },
  vif() { chemin(['Agents']); },
  dessiner() {
    const adm = moiRole() === 'admin', type = {local:'Cette machine', ssh:'SSH', docker:'Docker'};
    const local = page.ag.find(a => a.type === 'local' && a.actif), seul = local && page.ag.filter(a => a.actif).length === 1;
    poser('#g-agents-aide', seul ? `<div class="carte bandeau ok"><b>Tu n’as rien à faire ici pour commencer.</b> L’agent « ${h(local.nom)} », c’est la machine de SaqrFlow : il exécute déjà les pipelines de tes projets.
      <p class="doux">Ajoute une autre machine seulement si tu veux :</p><ul><li>lancer les pipelines sur un autre ordinateur ou un serveur, par <b>SSH</b> ;</li><li>partir d’un environnement neuf à chaque fois, avec <b>Docker</b> ;</li><li>laisser des membres lancer des pipelines sans leur ouvrir cette machine.</li></ul></div>`
      : page.ag.some(a => a.actif) ? '' : `<div class="carte bandeau att"><b>Aucun agent n’est actif : les pipelines ne peuvent pas démarrer.</b> ${adm ? 'Touche « Activer » sur l’agent à utiliser.' : 'Demande à un administrateur d’en activer un.'}</div>`);
    poser('#g-agents', page.ag.map(a => `<section class="carte agent${a.actif ? '' : ' inactif'}"><div class="tete"><h2>${h(a.nom)}</h2><span class="badge">${type[a.type]}</span></div>
      <div class="doux">${h(a.description || '')}</div><dl>${a.adresse ? `<dt>Adresse</dt><dd>${h(a.adresse)}</dd>` : ''}${a.image ? `<dt>Image</dt><dd>${h(a.image)}</dd>` : ''}${a.dossier ? `<dt>Dossier</dt><dd>${h(a.dossier)}</dd>` : ''}
      <dt>Vérifié</dt><dd>${a.verifie ? depuis(a.verifie) : 'jamais'}</dd></dl><div class="puces">${Object.entries(a.outils).map(([k, v]) => `<span class="puce">${h(k)} ${h(v)}</span>`).join('') || '<span class="doux petit">Outils inconnus : lance une vérification.</span>'}</div>
      <div class="boutons gauche">${ecrit() ? `<button class="act" data-a="g-verifier-agent" data-v="${a.id}">Vérifier les outils</button>` : ''}${adm ? `<button class="act" data-a="g-basculer-agent" data-v="${a.id}">${a.actif ? 'Désactiver' : 'Activer'}</button>${a.type !== 'local' ? `<button class="act danger" data-a="g-suppr-agent" data-v="${a.id}">Supprimer</button>` : ''}` : ''}</div></section>`).join(''));
    poser('#g-agent-form', adm ? `<details class="carte ajout-agent"><summary>Ajouter une autre machine</summary><form class="formulaire" data-f="g-agent"><div class="cote"><label class="large">Nom<input name="nom" required pattern="[A-Za-z0-9._\\-]+" data-regle="Lettres, chiffres, point ou tiret, sans espace ni accent." placeholder="serveur-recette"></label>
      <label>Type<select name="type"><option value="ssh">SSH : une autre machine</option><option value="docker">Docker : un conteneur neuf</option></select></label></div>
      <label>Adresse SSH<input name="adresse" placeholder="ci@192.0.2.10 ou un alias de ~/.ssh/config"><span class="aide">La clé SSH doit déjà être installée : SaqrFlow ne demande jamais de mot de passe.</span></label>
      <label>Image Docker<input name="image" placeholder="vide : l’image du pipeline (ex. maven:3-eclipse-temurin-21)"></label><label>Dossier de travail (SSH)<input name="dossier" placeholder="saqrflow-travail"></label>
      <label>Description<input name="description" maxlength="300"></label><div class="boutons"><button class="act fort">Ajouter</button></div></form></details>` : '');
  }};
F['g-agent'] = async (f, d) => { if (await tenter(() => envoyer('agents', d), 'Agent ajouté. Vérifie ses outils.')) V.agents.init(); };
Object.assign(A, {
  'g-verifier-agent': async b => { b.disabled = true; b.textContent = 'Vérification…'; await tenter(() => envoyer(`agents/${b.dataset.v}/verifier`), 'Outils vérifiés.'); V.agents.init(); },
  'g-basculer-agent': async b => { const a = page.ag.find(x => String(x.id) === b.dataset.v); if (await tenter(() => envoyer(`agents/${a.id}`, {actif: !a.actif}))) V.agents.init(); },
  'g-suppr-agent': async b => { if (await demander('Supprimer cet agent ?', {oui:'Supprimer', danger:true}) && await tenter(() => envoyer(`agents/${b.dataset.v}/supprimer`), 'Agent supprimé.')) V.agents.init(); },
});

// --- Mon compte ------------------------------------------------------------------------------
V.compte = {base: () => `<div><div class="tete"><div><h1>Mon compte</h1><div class="doux">Ce que les autres voient de toi, ta sécurité et l’affichage.</div></div></div><div id="g-compte" class="compte-page"><div class="vide">Lecture…</div></div></div>`,
  async init() { const pg = page, d = await sf('profil'); if (pg !== page) return; page.profil = d; this.dessiner(); },
  vif() { chemin(['Mon compte']); },
  dessiner() {
    const u = page.profil, n = u.sessions - 1;
    poser('#g-compte', `<form class="carte formulaire" data-f="g-profil"><h2>Profil</h2><label>Nom affiché<input name="nom" value="${h(u.nom)}" required maxlength="120" autocomplete="off"></label>
        <dl><dt>Identifiant</dt><dd>${h(u.identifiant)}</dd><dt>Rôle</dt><dd>${h(ROLES_G[u.role])}</dd></dl><div class="boutons"><button class="act fort">Enregistrer</button></div></form>
      <form class="carte formulaire" data-f="g-mdp"><h2>Mot de passe</h2><label>Mot de passe actuel<input name="actuel" type="password" required autocomplete="current-password"></label>
        <label>Nouveau mot de passe (10 caractères au moins)<input name="nouveau" type="password" required minlength="10" autocomplete="new-password"></label><label>Nouveau mot de passe, encore<input name="encore" type="password" required minlength="10" autocomplete="new-password"></label>
        <div class="boutons"><button class="act fort">Changer</button></div></form>
      <div><section class="carte"><h2>Apparence</h2><p class="doux">« Auto » suit le réglage de ton système.</p>${choixTheme()}<p class="doux">Langue de l’affichage</p>${choixLangue()}
        <p class="doux">Fantaisie : mots du faucon, volière, trophées, palmarès Docker et plumes.</p><button type="button" class="act" data-a="g-fantaisie" aria-pressed="${FANTAISIE.active()}">${FANTAISIE.active() ? 'Activée. Passer en mode sérieux' : 'Coupée. Ramener le faucon'}</button>
        <p class="doux">En clair : chaque page expliquée avec des mots de tous les jours.</p><div class="boutons gauche"><button type="button" class="act" data-a="clair-profil" data-v="${CLAIR.decouvre() ? 'dev' : 'decouvre'}" aria-pressed="${CLAIR.decouvre()}">${CLAIR.decouvre() ? 'Activé. Aller droit au but' : 'Coupé. M’expliquer les pages'}</button><button type="button" class="act" data-a="clair-pas-oui">Revoir les premiers pas</button></div></section>
      <section class="carte"><h2>Sessions</h2><p class="doux">${n > 0 ? `Tu es aussi connecté sur ${pluriel(n, 'autre navigateur', 'autres navigateurs')}.` : 'Tu es connecté sur ce navigateur seulement.'}</p>${n > 0 ? '<button type="button" class="act" data-a="g-autres-sessions">Fermer les autres sessions</button>' : ''}</section></div>`);
    marquerTheme();
  }};
F['g-profil'] = async (f, d) => { if (await tenter(() => envoyer('profil', d), 'Nom enregistré.')) { D.utilisateur.nom = d.nom.trim(); window.moi(); } };
A['g-fantaisie'] = () => { const oui = FANTAISIE.basculer(); V.compte.dessiner(); avis(oui ? 'Le faucon est de retour.' : 'Mode sérieux. Le faucon boude, mais il travaille.'); if (oui) FANTAISIE.feter(); };
A['g-autres-sessions'] = async () => { if (await tenter(() => envoyer('profil/autres-sessions'), 'Les autres sessions sont fermées.')) await V.compte.init(); };

// --- Administration : comptes et journal --------------------------------------------------------
V.admin = {base: () => `<div><div class="tete"><div><h1>Administration</h1><div class="doux">Comptes, rôles et journal des changements sensibles.</div></div></div>
    <div id="g-notif"></div><h2>Comptes</h2><div id="g-comptes" class="cadre"><div class="vide">Lecture…</div></div><div id="g-compte-form"></div>
    <h2>Journal</h2><div class="filtres"><input id="g-filtre" type="search" placeholder="Filtrer : connexion, rôle, projet…" aria-label="Filtrer le journal"></div><div id="g-journal-a" class="cadre"></div></div>`,
  async init() { const [c, j, n] = await Promise.all([sf('comptes'), sf('journal'), sf('notifications')]); if (R.vue !== 'admin') return; page.c = c; page.j = j; page.n = n; this.dessiner(); },
  vif() { chemin(['Administration']); },
  dessiner() {
    const moi = D.utilisateur.id, n = page.n;
    poser('#g-notif', `<section class="carte fichier-p"><div class="tete"><div>${etat(n.active ? 'success' : 'neutral', `Notifications sur le bureau : ${n.active ? 'activées' : n.possible ? 'coupées' : 'indisponibles'}`)}<p class="doux">${n.possible ? 'La machine de SaqrFlow te prévient quand un pipeline échoue, repasse au vert ou attend un accord. Rien ne sort de la machine.' : 'SaqrFlow ne voit aucun bureau ici : notify-send est absent, ou aucune session n’est ouverte.'}</p></div>
      ${n.possible ? `<span class="actions">${n.active ? '<button type="button" class="act" data-a="g-notif-essai">Tester</button>' : ''}<button type="button" class="act" data-a="g-notif">${n.active ? 'Couper' : 'Activer'}</button></span>` : ''}</div></section>`);
    poser('#g-comptes', `<table><thead><tr><th>Compte</th><th>Rôle</th><th>Statut</th><th>Dernière connexion</th><th></th></tr></thead><tbody>${page.c.map(u => `<tr><td><b>${h(u.nom)}</b><div class="doux petit">${h(u.identifiant)}</div></td>
      <td><select data-g-role-global="${u.id}" aria-label="Rôle de ${h(u.nom)}">${opts(Object.entries(ROLES_G), u.role)}</select></td><td>${u.statut === 'actif' ? etat('success', 'Actif') : etat('cancelled', 'Suspendu')}</td>
      <td class="doux">${u.derniere_connexion ? quand(u.derniere_connexion) : 'jamais'}</td><td class="boutons">${u.id !== moi ? `<button class="act" data-a="g-statut-compte" data-v="${u.id}">${u.statut === 'actif' ? 'Suspendre' : 'Réactiver'}</button>` : ''}<button class="act" data-a="g-reinit" data-v="${u.id}">Nouveau mot de passe</button></td></tr>`).join('')}</tbody></table>`);
    poser('#g-compte-form', `<form class="carte cote" data-f="g-compte"><label>Identifiant<input name="identifiant" required pattern="[A-Za-z0-9._@\\-]{2,64}" data-regle="Lettres, chiffres, point, tiret, @ ou « _ » : 2 à 64 caractères, sans espace ni accent."></label><label>Nom<input name="nom" required></label>
      <label>Mot de passe provisoire<input name="mot" type="password" required minlength="10" autocomplete="new-password"></label><label>Rôle<select name="role">${opts(Object.entries(ROLES_G), 'membre')}</select></label><button class="act fort">Créer le compte</button></form>`);
    this.journal();
  },
  journal() {
    const q = ($('#g-filtre')?.value || '').toLowerCase(), l = page.j.filter(x => !q || Object.values(x).join(' ').toLowerCase().includes(q));
    poser('#g-journal-a', `<table><thead><tr><th>Quand</th><th>Qui</th><th>Action</th><th>Cible</th><th>Détail</th></tr></thead><tbody>${l.slice(0, 300).map(x => `<tr><td class="fixe">${quand(x.quand)}</td><td>${h(x.identifiant)}</td><td>${h(x.action)}</td><td>${h(x.cible)}</td><td class="doux">${h(x.detail)} ${h(x.adresse)}</td></tr>`).join('')}</tbody></table>`);
  }};
A['g-notif'] = async () => { const n = await tenter(() => envoyer('notifications', {active: !page.n.active})); if (n && R.vue === 'admin') { page.n = n; V.admin.dessiner(); } };
A['g-notif-essai'] = () => tenter(() => envoyer('notifications/essayer'), 'Envoyée : regarde ton bureau.');
// --- En direct : le serveur signale un changement, la vue relit ce qu'elle montre. Une page cachée rend sa connexion ; sans signal, le rafraîchissement régulier suffit.
let flux = null, relance;
function ecouter() {
  clearTimeout(relance); if (document.hidden || window.deconnecte) { flux?.close(); flux = null; return; } if (flux) return;
  const f = flux = new EventSource('/api/sf/direct');
  f.onmessage = e => nouveau(e.data);
  f.onerror = () => { if (f.readyState === EventSource.CLOSED && flux === f) { flux = null; relance = setTimeout(ecouter, 60000); } }; // refusé : nouvel essai plus tard
}
function nouveau(genre) {
  if (!D || !page || page.panne) return;
  if (R.vue === 'projet' && page.d) { if (onglet() === 'executions' && R.c) void journalExecution(); if (genre === 'etat') { page.lu = 0; V.projet.vif(); } }
  else if (genre === 'etat' && ['', 'projets'].includes(R.vue)) { page.lu = 0; V[R.vue].vif(); }
}
document.addEventListener('visibilitychange', ecouter); addEventListener('DOMContentLoaded', () => setTimeout(ecouter, 1500));
F['g-compte'] = async (f, d) => { if (await tenter(() => envoyer('comptes', d), 'Compte créé. Transmets le mot de passe provisoire en main propre.')) V.admin.init(); };
Object.assign(A, {
  'g-statut-compte': async b => { const u = page.c.find(x => String(x.id) === b.dataset.v), s = u.statut === 'actif' ? 'suspendu' : 'actif';
    if ((s === 'actif' || await demander(`Suspendre ${u.nom} ?`, {texte:'Ses sessions sont fermées tout de suite.', oui:'Suspendre', danger:true})) && await tenter(() => envoyer(`comptes/${u.id}`, {statut: s}), s === 'actif' ? 'Compte réactivé.' : 'Compte suspendu.')) V.admin.init(); },
  'g-reinit': async b => { const m = await demander('Donner un nouveau mot de passe provisoire', {champ:{nom:'Mot de passe (10 caractères au moins)', mini:10}, oui:'Remplacer'}); if (m && await tenter(() => envoyer(`comptes/${b.dataset.v}/mot-de-passe`, {mot: m}), 'Mot de passe changé ; ses sessions sont fermées.')) V.admin.init(); },
});
document.addEventListener('change', async e => {
  const i = e.target.dataset?.gRoleGlobal; if (!i) return;
  await tenter(() => envoyer(`comptes/${i}`, {role: e.target.value}), 'Rôle changé.'); V.admin.init();
});
document.addEventListener('input', e => { if (e.target.id === 'g-filtre') V.admin.journal(); });
}
