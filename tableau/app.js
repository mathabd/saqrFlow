'use strict';
/* exported menu, choixTheme */ // utilisés par gestion.js
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const h = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let D = null, horsLigne = false, R = {vue:''}, page = {};

// --- États, icônes, formats
const P = {ok:'<circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M4.8 8.3l2.2 2.2 4.2-4.6" fill="none" stroke="var(--carte)" stroke-width="1.8"/>',
  ko:'<circle cx="8" cy="8" r="7" fill="currentColor"/><path d="M5.5 5.5l5 5m0-5l-5 5" stroke="var(--carte)" stroke-width="1.8"/>',
  att:'<path d="M8 1l7.2 13H.8z" fill="currentColor"/><path d="M8 6v4m0 1.4v1.2" stroke="var(--carte)" stroke-width="1.6"/>',
  vif:'<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="26 12"/>',
  neutre:'<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="2"/>'};
const E = {success:['ok','Réussi'],failure:['ko','Échec'],bloque:['att','Non lancé'],cancelled:['neutre','Annulé'],skipped:['neutre','Ignoré'],timed_out:['ko','Délai dépassé'],
  in_progress:['vif','En cours'],queued:['neutre','En attente'],pending:['neutre','En attente'],waiting:['neutre','En attente'],requested:['neutre','En attente'],startup_failure:['ko','Erreur de configuration'],action_required:['att','Accord requis'],neutral:['neutre','Neutre'],stale:['neutre','Périmé']};
const cl = e => (E[e] || ['neutre'])[0], nomE = e => (E[e] || ['', e])[1];
const etat = (e, texte) => `<span class="etat ${cl(e)}${cl(e) === 'vif' ? ' tourne' : ''}"><svg viewBox="0 0 16 16" aria-hidden="true">${P[cl(e)]}</svg><span>${h(texte ?? nomE(e))}</span></span>`;
const duree = s => !s ? '–' : s < 60 ? `${Math.round(s)} s` : s < 3600 ? `${Math.floor(s/60)} min ${String(Math.round(s%60)).padStart(2,'0')}` : `${Math.floor(s/3600)} h ${String(Math.floor(s%3600/60)).padStart(2,'0')}`;
const depuis = t => { if (!t) return '–'; const s = D.maintenant - t; return s < 60 ? 'à l’instant' : s < 3600 ? `il y a ${Math.floor(s/60)} min` : s < 86400 ? `il y a ${Math.floor(s/3600)} h` : s < 86400*45 ? `il y a ${Math.floor(s/86400)} j` : new Date(t*1000).toLocaleDateString(LOCALE); };
const taille = o => o < 1e6 ? Math.max(1, Math.round(o/1e3)) + ' ko' : (o/1e6).toLocaleString(LOCALE, {maximumFractionDigits:1}) + ' Mo';
const mediane = a => { const b = a.filter(x => x > 0).sort((x,y) => x-y); return b[b.length>>1] ?? null; };
// Onglets plus larges que l'écran : l'onglet ouvert reste visible.
const montrerOnglet = n => { const a = $('[aria-current]', n); if (a) n.scrollLeft = a.offsetLeft - n.offsetLeft - (n.clientWidth - a.offsetWidth) / 2; };
const poser = (e, html) => { if (typeof e === 'string') e = $(e); if (!e || e._h === html) return; e.innerHTML = html; e._h = html; $$('[data-l]', e).forEach(i => i.style.width = i.dataset.l + '%'); $$('[data-h]', e).forEach(i => i.style.height = i.dataset.h + '%'); bulles(e); if (!bulle.ancre?.isConnected) cacher(); };
// Une page qui n'a pas pu s'ouvrir : le faucon dit ce qui s'est passé. Sans code HTTP, c'est la page elle-même qui a un défaut.
function panne(e) {
  const c = e instanceof TypeError && /fetch|network|load failed/i.test(e.message) ? 'horsligne' : e.code || 'oups';
  clearTimeout(page.t); page = {panne:c}; const m = $('#page'); m._h = null; if (!e.code && c === 'oups') console.error(e);
  ERREURS.poser(m, c, e.message, `${c === 404 ? '' : '<button class="act" data-a="reessayer">Réessayer</button>'}<a class="act fort" href="#">Aller à l’accueil</a>`);
}
const json = async u => { const r = await fetch(u); const d = await r.json().catch(() => ({})); if (r.status === 401) window.connexion?.(); if (!r.ok) throw Object.assign(Error(d.erreur || 'Lecture impossible'), {code: r.status}); return d; };
async function agir(u, corps, bon) {
  const r = await fetch(u, {method:'POST', headers:{'X-Tableau':'1', 'Content-Type':'application/json'}, body: corps ? JSON.stringify(corps) : undefined});
  if (r.status === 401) { window.connexion?.(); return false; }
  if (!r.ok) { avis.ko((await r.json().catch(() => ({}))).erreur || 'Action refusée'); return false; }
  avis.ok(bon); setTimeout(lire, 1500); return true;
}


// --- Cadre commun
const I = {journaux:'<path d="M3 2h7l3 3v9H3zM5.5 7h5M5.500 9.500h5M5.500 12h3"/>', agents:'<rect x="2" y="2.5" width="12" height="4.5" rx="1"/><rect x="2" y="9" width="12" height="4.5" rx="1"/><path d="M4.5 4.75h.01M4.5 11.25h.01"/>', admin:'<circle cx="6" cy="5.5" r="2.5"/><path d="M1.5 13.5c.5-2.5 2.2-3.8 4.5-3.8s4 1.3 4.5 3.8M11 3.5a2.3 2.3 0 0 1 0 4.5M12.5 9.9c1.2.5 1.9 1.6 2.1 3.6"/>', aide:'<circle cx="8" cy="8" r="6.5"/><path d="M6.2 6.2a1.9 1.9 0 1 1 2.600 1.800c-.5.200-.8.600-.8 1.100v.4M8 11.600v.2"/>', projets:'<path d="M1.5 4.5v8.5h13V5.500H7.500L6 3.500H2z"/>', docker:'<path d="M1.5 8.500h13c-.5 3.200-3 5-6.500 5S2 11.700 1.500 8.500zM3 6h2.200v2.500H3zM5.900 6h2.200v2.500H5.900zM8.800 6H11v2.500H8.800zM5.900 3.300h2.200V6H5.900z"/>', '':'<path d="M2 2h5v6H2zM9 2h5v3H9zM9 7h5v7H9zM2 10h5v4H2z"/>'};
// Pages permises et utiles ici : Docker n'apparaît que si son moteur est là, et pour un administrateur.
// Compte, administration et aide sont dans l'en-tête.
const MENU = [['', [['', 'Accueil'], ['projets', 'Projets'], ['journaux', 'Journaux']]], ['Machines', [['agents', 'Agents'], ['docker', 'Docker']]]];
const COMPTE = [['compte', 'Mon compte'], ['admin', 'Comptes et journal']];
const PARENT = {projet:'projets'};
function permise(v) {
  const adm = D?.utilisateur?.role === 'admin';
  return v === 'docker' ? !!D?.integrations?.docker && adm : v === 'admin' ? adm : true;
}
// Onglets communs aux pages du compte, posés au-dessus de chacune.
const barre = v => { const f = COMPTE.some(([k]) => k === v) ? COMPTE.filter(([k]) => permise(k)) : []; return f.length > 1 ? `<nav class="onglets famille" aria-label="Réglages">${f.map(([k, t]) => `<a href="#${k}"${k === v ? ' aria-current="page"' : ''}>${t}</a>`).join('')}</nav>` : ''; };
// Toutes les pages, pour la recherche : [adresse, nom].
const menu = () => [...MENU.flatMap(([, e]) => e), ['compte', 'Mon compte'], ['admin', 'Administration'], ['aide', 'Aide']].filter(([k]) => permise(k));
// Exécutions en attente et en cours, de la plus ancienne à la plus récente.
const vols = () => (D.vols || []).map(x => ({t:x.projet, d:`${x.environnement || '–'} · n°${x.id}`, l:`#projet/${encodeURIComponent(x.cle)}/executions/${x.id}`, depuis:x.debut || x.cree, cle:x.cle, branche:x.branche, statut:x.statut, p:x.etapes ? 100 * x.faites / x.etapes : null}));
function cadre() {
  const l = vols(), f = l.filter(x => x.statut === 'en_attente'), x = l.filter(y => y.statut === 'en_cours');
  // Le faucon de l'en-tête suit ce qui se passe : il dort sans serveur, surveille une exécution en cours, sinon il cligne de l'œil.
  poser('#humeur', ERREURS.dessin(horsLigne ? 'dort' : l.length ? 'surveille' : 'accueil', ''));
  poser('#sante', horsLigne ? etat('failure','SaqrFlow arrêté') : '');
  window.moi?.();
  const actuelle = PARENT[R.vue] || R.vue;
  poser('#menu', MENU.map(([t, e]) => [t, e.filter(([k]) => permise(k))]).filter(([, e]) => e.length).map(([t, e]) =>
    `${t ? `<h2>${t}</h2>` : ''}${e.map(([k, n]) => `<a href="#${k}"${k === actuelle ? ' aria-current="page"' : ''}><svg viewBox="0 0 16 16" aria-hidden="true">${I[k] || I.projets}</svg>${n}</a>`).join('')}`).join(''));
  $('#aide-lien').hidden = !D.utilisateur;
  $('.cherche').hidden = !D.utilisateur;
  poser('#n-file', f.length ? `(${f.length})` : '');
  const n = Math.max(D.places || 1, x.length);
  if (FANTAISIE.active()) { VOLIERE.fil($('#file'), f); VOLIERE.ciel($('#executeurs'), x, n); return; }
  poser('#file', f.length ? f.slice(0, 12).map(y => `<a class="ligne" href="${h(y.l)}"><b>${h(y.t)}</b><span class="doux">${h(y.d)}</span></a>`).join('') + (f.length > 12 ? `<div class="ligne doux">et ${f.length-12} autres</div>` : '') : '<div class="ligne doux">Aucune exécution en attente</div>');
  poser('#executeurs', Array.from({length:n}, (_,i) => x[i] ? `<a class="ligne" href="${h(x[i].l)}"><b>${i+1}. ${h(x[i].t)}</b><span class="doux">${h(x[i].d)}</span><span class="doux">${duree(D.maintenant - x[i].depuis)}</span>${x[i].p != null ? `<div class="piste"><i data-l="${x[i].p.toFixed(0)}"></i></div>` : ''}</a>` : `<div class="ligne"><b>${i+1}. Libre</b></div>`).join(''));
}
const chemin = (...l) => poser('#chemin', l.map((x,i) => i === l.length-1 ? `<b>${h(x[0])}</b>` : `<a href="${h(x[1])}">${h(x[0])}</a><span>/</span>`).join(''));

// --- Pages : base() dessine une fois, vif() rafraîchit
const V = {};

// --- Docker de ce PC : lecture par le serveur du tableau ; la page ne touche jamais le socket
const oct = o => o == null ? '–' : o >= 1e9 ? (o/1e9).toLocaleString(LOCALE, {maximumFractionDigits:1}) + ' Go' : taille(o);
const quand = s => { const t = Date.parse(s); return t > 0 ? depuis(t/1000) : '–'; };
function etatC(c) {
  if (c.etat === 'running') return c.sante === 'unhealthy' ? ['failure','En mauvaise santé'] : c.sante === 'starting' ? ['in_progress','Démarre'] : ['success', c.sante === 'healthy' ? 'En marche, sain' : 'En marche'];
  if (c.etat === 'restarting') return ['action_required','Redémarre en boucle'];
  if (c.etat === 'paused') return ['neutral','En pause'];
  if (c.etat === 'created') return ['neutral','Créé, jamais lancé'];
  if (c.etat === 'dead') return ['failure','Hors service'];
  // 143 et 137 : arrêt demandé (docker stop) ; le reste est une sortie en erreur.
  return [0, 143, 137].includes(c.code) ? ['cancelled','Arrêté'] : ['failure', `Arrêté en erreur (code ${c.code})`];
}
const aSurveiller = c => ['failure','action_required'].includes(etatC(c)[0]);
const DONGLETS = [['carte','Carte'],['conteneurs','Conteneurs'],['images','Images'],['volumes','Volumes'],['reseaux','Réseaux'],['nettoyage','Nettoyage']];
V.docker = {base: () => `<div><div class="tete"><div><h1>Docker de ce PC</h1><div class="doux" id="d-sous">Lecture du moteur Docker…</div></div><span class="actions" id="d-gestes"></span></div><div id="d-alertes"></div><div id="d-chiffres" class="grille"></div><div class="onglets" id="d-onglets"></div><div id="d-page"><div class="cadre vide">Lecture…</div></div></div>`,
  async init() {
    const moi = page; page.onglet = R.a && DONGLETS.some(x => x[0] === R.a) ? R.a : 'carte';
    try { const d = await json('/api/docker'); if (page !== moi) return; moi.d = d; moi.err = null; } catch (e) { if (page !== moi) return; if (!moi.d) return panne(e); moi.err = e.message; }
    trace(); clearTimeout(moi.t); moi.t = setTimeout(() => page === moi && V.docker.init(), 15000);
  },
  vif() {
    chemin(['Docker']); const d = page.d;
    poser('#d-gestes', `${D.utilisateur?.role === 'admin' ? '<button class="act" data-a="d-rapport" title="Tout ce que cette page sait, dans un fichier à lire ou à donner à un agent">Télécharger un rapport</button>' : ''}<button class="act" data-a="dlire">Actualiser</button>`);
    poser('#d-onglets', DONGLETS.map(([v,t]) => `<a href="#docker/${v}" data-a="donglet" data-v="${v}"${page.onglet === v ? ' aria-current="page"' : ''}>${t}${d && v === 'conteneurs' && d.conteneurs.some(aSurveiller) ? ` <span class="ko">(${d.conteneurs.filter(aSurveiller).length})</span>` : ''}</a>`).join(''));
    if (page.err) { poser('#d-page', `<div class="cadre vide">${h(page.err)}</div>`); poser('#d-sous', 'Docker injoignable'); return; }
    if (!d) return;
    const C = d.conteneurs, marche = C.filter(c => c.etat === 'running'), net = d.nettoyage, gain = net.filter(x => x.cle !== 'volumes').reduce((s,x) => s + (x.octets || 0), 0);
    poser('#d-sous', `Docker ${h(d.version)}, ${d.processeurs} processeurs, ${oct(d.memoire)} de mémoire. Données dans <code>${h(d.racine)}</code>. Lu ${depuis(d.quand)}.`);
    const al = [];
    const ko = C.filter(aSurveiller); if (ko.length) al.push(['', `${ko.length} conteneur(s) à surveiller : ${ko.slice(0,6).map(c => h(c.nom)).join(', ')}${ko.length > 6 ? '…' : ''}.`]);
    const ex = C.filter(c => c.expose.length && c.etat === 'running'); if (ex.length) al.push(['', `Ports ouverts à tout le réseau local (pas seulement à ce PC) : ${ex.map(c => `${h(c.nom)} (${c.expose.join(', ')})`).join(' ; ')}. Le pare-feu de ta box les protège d’Internet, pas des autres appareils du réseau.`]);
    poser('#d-alertes', al.map(([c,t]) => `<div class="${c}">${t}</div>`).join(''));
    const c = (n,v,s) => `<div class="carte"><div class="nom">${n}</div><div class="val">${v}</div><div class="sous">${s}</div></div>`;
    poser('#d-chiffres', c('Conteneurs en marche', `${marche.length} / ${C.length}`, ko.length ? `<span class="ko">${ko.length} à surveiller</span>` : 'aucun en difficulté') + c('Images', d.images.length, d.disque?.images != null ? oct(d.disque.images) + ' au total' : 'taille en cours de mesure') +
      c('Volumes', d.volumes.length, `${d.volumes.filter(v => !v.conteneurs.length).length} attachés à aucun conteneur`) + c('Réseaux', d.reseaux.length, `${d.reseaux.filter(n => n.classe === 'orphelin').length} sans conteneur`) +
      c('Place récupérable', d.disque ? oct(gain) : '…', d.disque ? 'au moins, hors volumes' : 'mesure en cours (quelques minutes)'));
    const f = page.onglet;
    if (f === 'carte') poser('#d-page', carteDocker(d));
    else if (f === 'conteneurs') {
      if (!$('#d-q')) poser('#d-page', `<div class="filtres"><input id="d-q" type="search" placeholder="Nom, image ou projet" aria-label="Chercher"><select id="d-e" aria-label="État"><option value="">Tous</option><option value="marche">En marche</option><option value="arrete">Arrêtés</option><option value="ko">À surveiller</option></select><span id="d-n"></span></div><div id="d-lot"></div><div id="d-liste" class="cadre"></div>`);
      const q = ($('#d-q').value || '').toLowerCase(), e = $('#d-e').value;
      const L = C.filter(c => (!q || `${c.nom} ${c.image} ${c.projet || ''}`.toLowerCase().includes(q)) && (!e || (e === 'marche' ? c.etat === 'running' : e === 'arrete' ? c.etat !== 'running' : aSurveiller(c))))
        .sort((a,b) => aSurveiller(b) - aSurveiller(a) || (b.etat === 'running') - (a.etat === 'running') || (a.projet || '~').localeCompare(b.projet || '~') || a.nom.localeCompare(b.nom));
      poser('#d-n', `${L.length} sur ${C.length}`); poser('#d-lot', supprD('conteneur', C.filter(c => c.supprimable)));
      poser('#d-liste', L.length ? `<table><thead><tr><th></th><th>État</th><th>Conteneur et image</th><th>Ports</th><th class="n">Charge</th><th></th></tr></thead><tbody>${L.map(c => { const [s,t] = etatC(c), m = c.mesure, run = c.etat === 'running';
        return `<tr><td>${choixD('conteneur', c.id, c.nom, c.supprimable)}</td><td>${etat(s,t)}<div class="doux petit nowrap">${quand(run ? c.demarre : c.fini)}</div>${c.redemarrages ? `<div class="doux petit">${c.redemarrages} redémarrage(s)</div>` : ''}</td><td><button class="lien nowrap" data-a="d-detail" data-v="${h(c.id)}" title="Chemins et détails"><b>${h(c.nom)}</b></button><div class="doux petit">${c.projet ? `Compose ${h(c.projet)}${c.service ? ' / ' + h(c.service) : ''}` : 'hors Compose'}${c.privilegie ? ' · <span class="att">privilégié</span>' : ''}</div><div class="doux petit coupe" title="${h(c.image)}">${h(c.image)}</div></td>
          <td>${c.ports.filter(p => p.public).map(p => `<span class="${['0.0.0.0','::'].includes(p.ip) ? 'att' : ''}" title="${['0.0.0.0','::'].includes(p.ip) ? 'Ouvert au réseau local' : 'Réservé à ce PC'}">${p.public}→${p.interne}</span>`).filter((x,i,a) => a.indexOf(x) === i).join(' ') || '<span class="doux">–</span>'}</td>
          <td class="n nowrap">${run && m ? `<span title="Processeur">${m.cpu != null ? m.cpu.toLocaleString(LOCALE) + ' %' : '–'}</span><div class="doux petit" title="Mémoire">${oct(m.memoire)}${c.memoire_max ? ` sur ${oct(c.memoire_max)}` : ''}</div>` : '–'}</td>
          <td class="n nowrap gestes-d"><a class="act" href="#journaux/docker/${h(c.id)}">Journal</a>${run ? `<button class="act" data-a="dagir" data-v="redemarrer/${h(c.id)}" data-n="${h(c.nom)}">Redémarrer</button><button class="act" data-a="dagir" data-v="arreter/${h(c.id)}" data-n="${h(c.nom)}">Arrêter</button>` : `<button class="act" data-a="dagir" data-v="demarrer/${h(c.id)}" data-n="${h(c.nom)}">Démarrer</button>`}</td></tr>`; }).join('')}</tbody></table>` : '<div class="vide">Aucun conteneur ne correspond.</div>');
    } else if (f === 'images') {
      poser('#d-page', `${supprD('image', d.images.filter(i => !i.conteneurs.length))}<div class="cadre"><table><thead><tr><th></th><th>Image</th><th class="n">Taille</th><th>Créée</th><th>Utilisée par</th><th>Lancée en administrateur</th><th></th></tr></thead><tbody>${[...d.images].sort((a,b) => b.conteneurs.length - a.conteneurs.length || b.taille - a.taille).map(i => `<tr><td>${choixD('image', i.id, i.tags[0] || i.id, !i.conteneurs.length)}</td><td>${i.tags.length ? i.tags.map(t => `<b>${h(t)}</b>`).join('<br>') : `<span class="doux">sans nom</span> <code>${h(i.id)}</code>`}</td><td class="n">${oct(i.taille)}</td><td class="doux">${depuis(i.cree)}</td><td>${i.conteneurs.length ? h(i.conteneurs.slice(0,3).join(', ')) + (i.conteneurs.length > 3 ? ` et ${i.conteneurs.length-3} autres` : '') : '<span class="doux">aucun conteneur</span>'}</td><td>${i.racine == null ? '<span class="doux">–</span>' : i.racine ? '<span class="att">oui</span>' : 'non'}</td><td class="n">${i.conteneurs.length ? '' : `<button class="act danger" data-a="d-suppr-image" data-v="${h(i.id)}">Supprimer</button>`}</td></tr>`).join('')}</tbody></table></div><p class="doux petit">« Lancée en administrateur » : l’image ne déclare aucun utilisateur, ses programmes tournent en root dans le conteneur. Vérifié seulement pour les images utilisées. Les tailles comptent les couches partagées plusieurs fois.</p>`);
    } else if (f === 'volumes') {
      poser('#d-page', `<div class="cadre"><table><thead><tr><th>Volume</th><th>Projet</th><th class="n">Taille</th><th>Attaché à</th><th>Créé</th><th></th></tr></thead><tbody>${[...d.volumes].sort((a,b) => (b.taille||0) - (a.taille||0)).map(v => `<tr><td>${v.anonyme ? `<span class="doux">anonyme</span> <code>${h(v.nom.slice(0,12))}</code>` : `<b>${h(v.nom)}</b>`}<button class="chemin-d" data-a="copier-chemin" data-v="${h(v.chemin)}" title="Copier le chemin"><code>${h(v.chemin)}</code></button></td><td>${h(v.projet || '–')}</td><td class="n">${d.disque ? oct(v.taille) : '…'}</td><td>${v.conteneurs.length ? h(v.conteneurs.join(', ')) : '<span class="doux">aucun conteneur</span>'}</td><td class="doux">${quand(v.cree)}</td><td class="n">${v.conteneurs.length ? '' : `<button class="act danger" data-a="d-suppr-volume" data-v="${h(v.nom)}">Supprimer</button>`}</td></tr>`).join('')}</tbody></table></div><p class="doux petit">Un volume garde des données (bases, fichiers envoyés…) même quand son conteneur est supprimé. Le supprimer les efface pour toujours : il faut recopier son nom.</p>`);
    } else if (f === 'reseaux') {
      const K = {actif:['success','Actif'], dormant:['neutral','Conteneurs arrêtés'], orphelin:['action_required','Aucun conteneur'], systeme:['neutral','Docker']};
      poser('#d-page', `<div class="cadre" id="d-liste"><table><thead><tr><th>Réseau</th><th>État</th><th>Adresses</th><th>Projet</th><th>Conteneurs</th><th></th></tr></thead><tbody>${d.reseaux.map(n => `<tr><td><b class="nowrap">${h(n.nom)}</b></td><td>${etat(...K[n.classe])}</td><td class="nowrap"><code>${h(n.sous_reseaux.join(' ') || '–')}</code></td><td>${h(n.projet || '–')}</td><td class="petit">${n.conteneurs.length ? h(n.conteneurs.join(', ')) : ''}${n.arretes.length ? `<div class="doux">arrêtés : ${h(n.arretes.slice(0,4).join(', '))}${n.arretes.length > 4 ? '…' : ''}</div>` : ''}${!n.conteneurs.length && !n.arretes.length ? '<span class="doux">aucun</span>' : ''}</td><td class="n">${n.classe === 'orphelin' ? `<button class="act danger" data-a="d-suppr-reseau" data-v="${h(n.nom)}">Supprimer</button>` : ''}</td></tr>`).join('')}</tbody></table></div><p class="doux petit">Seuls les réseaux sans aucun conteneur, même arrêté, se suppriment. Docker Compose les recrée au besoin.</p>`);
    } else {
      poser('#d-page', nettoyageD(net));
    }
  }};

// --- Aide : « ? » discrets à côté des titres connus ; la page Aide se charge à la demande
const BULLES = {
  'File d’attente': 'Exécutions demandées qui attendent une place libre. Elles démarrent seules. Un oiseau par exécution, une couleur par projet : touche-le pour sa fiche.',
  'Exécuteurs': 'Nombre de pipelines que SaqrFlow exécute en même temps. Le faucon avance avec les étapes.',
  'Conteneurs en marche': 'Applications Docker qui tournent en ce moment sur ce PC.',
  'Images': 'Modèles à partir desquels Docker crée les conteneurs.',
  'Volumes': 'Données gardées par Docker. Supprimer un volume efface ses données : jamais fait automatiquement.',
  'Place récupérable': 'Estimation par Docker de la place libérée par un nettoyage. Rien n’est supprimé sans ton accord.',
  'Artefacts': 'Fichiers produits par l’exécution (rapports, paquets), à télécharger.'
};
const cleBulle = t => t && Object.keys(BULLES).find(k => t === k || t.startsWith(k + ' '));
function bulles(e) {
  for (const x of $$('h1,h2,h3,.nom', e)) {
    const n = x.firstChild, k = n?.nodeType === 3 && !x.querySelector('.ib') && cleBulle(I18N.source(n).trim());
    if (!k) continue;
    const b = document.createElement('button'); b.type = 'button'; b.className = 'ib'; b.textContent = '?'; b.dataset.ib = k; b.setAttribute('aria-label', 'Explication : ' + BULLES[k]); n.after(b);
  }
}
const AVEC_BULLE = '.ib,[data-b]', bulle = $('#bulle'), cacher = () => { if (!bulle.hidden) { bulle.hidden = true; bulle.hidePopover(); } };
function montrer(b) {
  bulle.textContent = b.dataset.b ?? BULLES[b.dataset.ib]; bulle.hidden = false; bulle.ancre = b; if (bulle.matches(':popover-open')) bulle.hidePopover(); bulle.showPopover(); // au-dessus d'une fenêtre ouverte
  const r = b.getBoundingClientRect(), w = bulle.offsetWidth, hb = bulle.offsetHeight, y = r.bottom + 6 + hb > innerHeight - 8 ? r.top - hb - 6 : r.bottom + 6;
  bulle.style.left = Math.min(innerWidth - w - 8, Math.max(8, r.left + r.width/2 - w/2)) + 'px'; bulle.style.top = Math.max(8, y) + 'px';
}
document.addEventListener('pointerover', e => { const b = e.target.closest?.(AVEC_BULLE); if (b && e.pointerType === 'mouse') montrer(b); });
document.addEventListener('pointerout', e => { const b = e.target.closest?.(AVEC_BULLE); if (b && e.pointerType === 'mouse' && document.activeElement !== b) cacher(); });
document.addEventListener('focusin', e => { if (e.target.matches?.(AVEC_BULLE)) montrer(e.target); });
document.addEventListener('focusout', e => { if (e.target.matches?.(AVEC_BULLE)) cacher(); });
addEventListener('scroll', cacher, true); addEventListener('resize', cacher); bulles($('#cote'));
V.aide = {base: () => `<div class="aide">
    <section class="carte aide-une"><div class="aide-une-texte"><h1>Aide</h1><p>SaqrFlow suit tes projets, de la tâche au déploiement : un pipeline validé, joué sur l’environnement voulu. Touche une étape pour la comprendre : les chiffres sont ceux de ton installation, en direct.</p>
      <div class="actions"><button type="button" class="act fort" data-a="aide-visite">Visite guidée · 1 min</button><a class="act" href="#projets/nouveau">Créer un projet</a></div></div>
      <div id="aide-flux" class="cycle"></div><div id="aide-flux-texte" class="flux-texte" aria-live="polite"></div></section>
    <div class="aide-cherche"><input id="aide-q" type="search" placeholder="Chercher : tâche, pipeline, secret, agent…" aria-label="Chercher dans l’aide"><span id="aide-n" class="doux petit" role="status"></span></div>
    <nav class="onglets" aria-label="Sommaire">${[['faire','Je veux…'],['lire','Lire un résultat'],['dico','Le dico du faucon'],['mots','Mots utiles'],['faq','Problèmes fréquents'],['cmds','Commandes']].map(([v,t]) => `<a href="#aide/s-${v}" data-a="aide-aller" data-v="s-${v}">${t}</a>`).join('')}</nav>
    <section class="aide-bloc" id="aide-s-faire"><h2>Je veux…</h2><div id="aide-taches" class="taches"></div></section>
    <section class="aide-bloc" id="aide-s-lire"><h2>Lire un résultat</h2><div id="aide-etats" class="carte legendes"></div></section>
    <section class="aide-bloc" id="aide-s-dico"><h2>Le dico du faucon</h2><p class="doux">Les mots du métier, en images. Touche une carte pour lire le sens exact.</p><div id="aide-dico" class="dico"></div><div id="aide-quiz"></div></section>
    <section class="aide-bloc" id="aide-s-mots"><h2>Mots utiles</h2><div class="carte"><div id="aide-mots" class="puces"></div><div id="aide-mot" class="mot" aria-live="polite"></div></div></section>
    <section class="aide-bloc" id="aide-s-faq"><h2>Problèmes fréquents</h2><div id="aide-faq" class="carte"></div></section>
    <section class="aide-bloc" id="aide-s-cmds"><h2>Commandes</h2><div id="aide-cmds" class="carte"></div><p class="doux petit">Dans un terminal de la machine de SaqrFlow, depuis son dossier. Échap ferme une explication ou la visite ; les flèches avancent dans la visite.</p></section></div>`,
  async init() {
    if (!window.AIDE) await new Promise((ok, ko) => document.head.append(Object.assign(document.createElement('script'), {src:'aide.js', onload:ok, onerror:() => ko(new Error('Aide introuvable'))})));
    if (R.vue === 'aide') AIDE.init();
  },
  vif() { chemin(['Aide']); window.AIDE?.vif(); },
  filtrer: () => window.AIDE?.filtrer()
};

// --- Moteur
function trace() { if (!D) return; cadre(); const v = V[R.vue]; if (v && !page.panne) try { v.vif(); } catch (e) { panne(e); } document.title = (vols().length ? '● ' : '') + 'SaqrFlow'; }
function aller() {
  let p; try { p = location.hash.slice(1).split('/').map(decodeURIComponent); } catch { p = ['?']; }
  const connue = !p[0] || Object.hasOwn(V, p[0]), vue = connue ? p[0] : ''; clearTimeout(page.t); R = {vue, a:p[1], b:p[2], c:p[3]}; page = {};
  $$('dialog[open]').forEach(d => d.close());
  if (!connue) { R.vue = '?'; if (D) { cadre(); chemin(['Page introuvable']); } return panne(Object.assign(Error('Adresse demandée : #' + p.join('/')), {code:404})); }
  const m = $('#page'); m._h = null; poser(m, barre(vue) + CLAIR.bandeau() + V[vue].base()); m.scrollTop = 0; $$('.famille', m).forEach(montrerOnglet); trace(); const pg = page; Promise.resolve(V[vue].init?.()).catch(e => { if (pg === page) panne(e); });
}
async function lire() {
  try { const r = await fetch('/api/etat'); if (r.status === 401) return window.connexion?.(); if (!r.ok) throw 0; D = await r.json(); horsLigne = false; } catch { horsLigne = true; if (!D && page.panne !== 'horsligne') panne(Object.assign(Error('Aucune réponse du serveur.'), {code:'horsligne'})); }
  if (D && !horsLigne && page.panne === 'horsligne') return aller(); // le serveur répond de nouveau
  trace();
}
const A = {
  'fermer-fenetre': b => b.closest('dialog').close(), reessayer: () => D ? aller() : location.reload(),
  'copier-texte': b => navigator.clipboard.writeText(b.dataset.v).then(() => avis.ok('Commande copiée.'), () => avis.ko('Copie refusée par le navigateur.')),
  dlire: () => V.docker.init(), 'aide-aller': b => { history.replaceState(null, '', '#aide/' + b.dataset.v); $('#aide-' + b.dataset.v)?.scrollIntoView({block:'start'}); },
  donglet: b => { page.onglet = R.a = b.dataset.v; /* la relecture garde cet onglet */ history.replaceState(null, '', '#docker/' + b.dataset.v); trace(); },
  dagir: async b => { const [a] = b.dataset.v.split('/'), n = b.dataset.n;
    const q = {arreter:['Arrêter', 'Le service qu’il rend s’interrompt ; ses données restent.'], redemarrer:['Redémarrer', 'Le service est coupé quelques secondes.'], demarrer:['Démarrer', '']}[a];
    if (await demander(`${q[0]} ${n} ?`, {texte:q[1], oui:q[0], danger:a === 'arreter'})) { b.disabled = true; agir('/api/docker/' + b.dataset.v, null, {arreter:'Conteneur arrêté.', redemarrer:'Conteneur redémarré.', demarrer:'Conteneur démarré.'}[a]).then(() => V.docker.init()).catch(e => avis.ko(e.message)); } }
};
// Menu repliable (tablette, téléphone) et thème
const panneau = ouvrir => { $('#cote').classList.toggle('ouvert', ouvrir); $('#voile').hidden = !ouvrir; $('#ouvrir-menu').setAttribute('aria-expanded', ouvrir); };
$('#ouvrir-menu').addEventListener('click', () => panneau(!$('#cote').classList.contains('ouvert')));
$('#voile').addEventListener('click', () => panneau(false));
addEventListener('keydown', e => { if (e.key === 'Escape' && !bulle.hidden) return cacher(); if (e.key === 'Escape' && $('#cote').classList.contains('ouvert')) { panneau(false); $('#ouvrir-menu').focus(); } });
const THEMES = [['', 'Auto'], ['clair', 'Clair'], ['sombre', 'Sombre']];
const choixTheme = () => `<div class="segments" role="group" aria-label="Thème">${THEMES.map(([v, t]) => `<button type="button" data-a="theme" data-v="${v}">${t}</button>`).join('')}</div>`;
const marquerTheme = () => $$('[data-a=theme]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === (document.documentElement.dataset.theme || ''))));
A.langue = b => I18N.choisir(b.dataset.v);
A.theme = b => {
  const t = b.dataset.v; if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  try { t ? localStorage.setItem('theme', t) : localStorage.removeItem('theme'); } catch {}
  marquerTheme();
};
document.addEventListener('click', e => { const ib = e.target.closest('.ib,.mot-c'); if (ib) return montrer(ib); cacher(); const b = e.target.closest('[data-a]'); if (!b) { const t = !e.target.closest('a,button,input,select,textarea,summary,label') && e.target.closest('[data-b]'); if (t) montrer(t); return; } if (b.matches('a')) e.preventDefault(); Promise.resolve(A[b.dataset.a](b)).catch(x => avis.ko(x.message || 'Action impossible')); });
const F = {demande: (f, d) => { const x = f.closest('dialog'); x.reponse = d.valeur ?? true; x.close(); }}; // formulaires ; gestion.js ajoute les siens
// Un défaut imprévu se dit, il ne reste pas caché dans la console.
addEventListener('error', e => e.message && avis.ko(`Imprévu dans la page : ${e.message}`)); addEventListener('unhandledrejection', e => avis.ko(`Imprévu dans la page : ${e.reason?.message || e.reason}`));
document.addEventListener('submit', async e => {
  e.preventDefault(); await F[e.target.dataset.f]?.(e.target, Object.fromEntries(new FormData(e.target)));
});
document.addEventListener('input', e => { if (e.target.id === 'aide-q') V.aide.filtrer(); else if (/^d-/.test(e.target.id || '')) trace(); });
document.addEventListener('toggle', e => { const k = e.target.dataset?.k; if (!k) return; page.ouverts ??= new Set(); page.ouverts[e.target.open ? 'add' : 'delete'](k); }, true);
addEventListener('hashchange', () => { panneau(false); cacher(); aller(); });
const boucle = () => setTimeout(() => window.deconnecte ? null : lire().finally(boucle), 3000);
// gestion.js complète les vues : rien ne démarre avant que tous les scripts soient lus.
addEventListener('DOMContentLoaded', () => lire().then(aller).catch(e => avis.ko(e.message)).finally(boucle));