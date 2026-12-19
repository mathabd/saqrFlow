// Lecteur de journal : étapes repliables, niveaux en couleur, recherche, suivi en direct, téléchargement.
// Le texte vient du serveur, déjà privé des secrets ; il n'est jamais interprété comme du HTML.
'use strict';
/* exported lecteurJournal */ // utilisé par gestion.js
const J_MAX = 4000; // lignes affichées au plus : au-delà, la page deviendrait lente
const J_ESC = String.fromCharCode(27), J_BIP = String.fromCharCode(7); // couleurs et titres de terminal, retirés du texte
const J_ANSI = new RegExp(String.raw`${J_ESC}(?:\[[0-?]*[ -/]*[@-~]|\][^${J_BIP}]*${J_BIP}|[@-Z\\-_])`, 'g');
const J_ERREUR = /\b(?:error|erreur|fatal|panic|exception|traceback|critical|severe|failed|failure)\b|échec|^npm ERR!|\bERR_[A-Z]/i;
const J_COMPTES = '(?:errors?|erreurs?|failures?|failed|échecs?|warnings?|avertissements?)';
const J_SANS = new RegExp(String.raw`\b(?:0|no|aucune?|sans) ${J_COMPTES}|\b${J_COMPTES}\s?[:=]\s?0\b`, 'gi'); // « 0 errors » n'est pas une erreur
const J_ALERTE = /\b(?:warn|warnings?|avertissements?|deprecated|attention)\b/i;
const J_NOTE = /^\(node:\d+\) (?:\[DEP\d+\] )?DeprecationWarning:|^\(Use `[^`]*--trace-(?:deprecation|warnings)\b/; // notes de Node.js à ses développeurs : rien à surveiller
const J_DIT = /\blevel"?\s?[=:]\s?"?([a-z]+)/i, J_CALME = /\b(?:INFO|DEBUG|TRACE|NOTICE|LOG)\b/; // niveau écrit par l'application : il l'emporte
const J_HEURE = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,3})\d*)?Z ?/;
const J_BILAN = /^(?:Résultat|Tests) : /; // conclusions de SaqrFlow : elles répètent l'erreur, sans en être une de plus
const J_NIVEAUX = {ko: ['erreur', 'erreurs'], att: ['avertissement', 'avertissements']};
// Mêmes règles que saqrflow/journaux.py : les comptes de la liste et du lecteur concordent.
function niveauDe(t) {
  const dit = J_DIT.exec(t)?.[1].toLowerCase();
  if (dit) return ['error', 'err', 'fatal', 'panic', 'critical'].includes(dit) ? 'ko' : ['warn', 'warning'].includes(dit) ? 'att' : '';
  if (J_CALME.test(t.slice(0, 60)) || J_NOTE.test(t)) return '';
  const reel = t.replace(J_SANS, '');
  return J_ERREUR.test(reel) ? 'ko' : J_ALERTE.test(reel) ? 'att' : '';
}
const heureDe = (ms, secondes = true) => new Date(ms).toLocaleTimeString(LOCALE, {hour: '2-digit', minute: '2-digit', ...(secondes && {second: '2-digit'})});

function lecteurJournal(racine, {nom = 'journal', id = '', etiquette = 'Journal'} = {}) {
  const lignes = [], compte = {ko: 0, att: 0}, filtre = {q: '', niv: '', de: 0, a: 0};
  let reste = '', section = null, suivre = true, montrees = 0, direct = false, ouvertes = new Set();
  racine.innerHTML = `<div class="j-outils"><input type="search" class="j-q" data-filtre placeholder="Chercher dans le journal  ( / )" aria-label="Chercher dans le journal"><span class="j-niveaux" role="group" aria-label="Niveaux"></span><span class="j-info doux petit" role="status"></span>
    <span class="j-actions"><button type="button" class="act j-suivre" aria-pressed="true" title="Reste sur la dernière ligne">Suivre</button><button type="button" class="act j-plier" hidden>Tout déplier</button><button type="button" class="act j-telecharger">Télécharger</button></span></div>
    <div class="j-temps" role="group" aria-label="Lignes au fil du temps" hidden></div><div class="j-corps" tabindex="0"></div>`;
  const corps = $('.j-corps', racine), niveaux = $('.j-niveaux', racine), info = $('.j-info', racine), temps = $('.j-temps', racine), bSuivre = $('.j-suivre', racine), bPlier = $('.j-plier', racine);
  if (id) corps.id = id;
  corps.setAttribute('role', 'log'); corps.setAttribute('aria-live', 'off'); corps.setAttribute('aria-label', etiquette);
  const filtree = () => !!(filtre.q || filtre.niv || filtre.a);
  const garde = l => !l.repere && (!filtre.niv || l.niv === filtre.niv) && (!filtre.q || l.bas.includes(filtre.q)) && (!filtre.a || (l.ms >= filtre.de && l.ms < filtre.a));

  // --- Lecture : une ligne de texte devient une ligne classée, rattachée à son étape
  function analyser(brut) {
    const propre = brut.replace(J_ANSI, '').replace(/\r$/, ''), quand = J_HEURE.exec(propre), t = propre.slice(quand ? quand[0].length : 0).split('\r').pop();
    const ms = quand ? Date.parse(`${quand[1]}.${(quand[2] || '0').padEnd(3, '0')}Z`) : lignes.at(-1)?.ms;
    const debut = /^▶ (.+)$/.exec(t), fin = section && /^◀ .+ : (réussi|code \S+) en (\d+) s$/.exec(t);
    if (debut) section = {nom: debut[1].replace(/ \(dossier [^)]*\)$/, ''), erreurs: 0};
    const dit = I18N.journal(t), l = {t: dit, bas: dit.toLowerCase(), n: lignes.length + 1, s: section, ms, heure: !!quand, repere: !!(debut || fin), niv: debut || fin || t.startsWith('$ ') || (!section && J_BILAN.test(t)) ? '' : niveauDe(t)};
    if (l.niv) compte[l.niv]++;
    if (l.niv === 'ko' && section) section.erreurs++;
    if (fin) {
      section.etat = fin[1] === 'réussi' ? 'ok' : 'ko'; l.ferme = true;
      section.duree = `${section.etat === 'ok' ? '' : fin[1] + ' · '}${+fin[2] ? duree(+fin[2]) : 'moins d’1 s'}`; section = null;
    }
    lignes.push(l);
    return l;
  }

  // --- Dessin
  function titre(s) {
    s.tete.className = s.etat || 'vif';
    s.tete.innerHTML = `${etat({ok: 'success', ko: 'failure'}[s.etat] || 'in_progress', s.nom)}<span class="doux petit">${h(s.duree || 'en cours')}${s.erreurs ? ` · <span class="ko">${s.erreurs} ${J_NIVEAUX.ko[+(s.erreurs > 1)]}</span>` : ''}</span>`;
  }
  function bloc(s) {
    if (!s) return corps;
    if (!s.el) {
      s.el = document.createElement('details'); s.el.className = 'j-etape'; s.el.dataset.etape = s.nom;
      s.tete = document.createElement('summary'); s.el.append(s.tete); corps.append(s.el); titre(s);
      s.el.open = filtree() || ouvertes.has(s) || s.etat !== 'ok'; // ce qui a réussi reste plié : l'œil va à ce qui tourne ou a échoué
      s.tete.addEventListener('click', () => setTimeout(() => { if (s.el.open) ouvertes.add(s); else ouvertes.delete(s); resumer(); }));
    }
    return s.el;
  }
  function element(l) {
    const d = document.createElement('div'); d.className = `j-l ${l.niv}`; d.dataset.n = l.n;
    if (l.heure) { const x = document.createElement('time'); x.dateTime = new Date(l.ms).toISOString(); x.textContent = heureDe(l.ms); x.title = new Date(l.ms).toLocaleString(LOCALE); d.append(x); }
    const q = filtre.q, exact = q && l.bas.length === l.t.length; let i = 0, j = exact ? l.bas.indexOf(q) : -1;
    while (j >= 0) {
      const m = document.createElement('mark'); m.textContent = l.t.slice(j, j + q.length);
      d.append(l.t.slice(i, j), m); i = j + q.length; j = l.bas.indexOf(q, i);
    }
    d.append(l.t.slice(i));
    return d;
  }
  function poserLigne(l) {
    if (l.repere) {
      bloc(l.s); titre(l.s);
      if (l.ferme && direct && l.s.etat === 'ok' && !ouvertes.has(l.s)) l.s.el.open = false;
    } else if (l.t || l.s) { bloc(l.s).append(element(l)); montrees++; }
  }
  function resumer() {
    niveaux.innerHTML = Object.entries(J_NIVEAUX).filter(([k]) => compte[k]).map(([k, n]) => `<button type="button" class="filtre ${k}" data-niv="${k}" aria-pressed="${filtre.niv === k}">${compte[k]} ${n[+(compte[k] > 1)]}</button>`).join('');
    const total = filtree() ? lignes.filter(garde).length : lignes.length, blocs = $$('.j-etape', corps);
    info.textContent = lignes.length ? `${total.toLocaleString(LOCALE)} ligne${total > 1 ? 's' : ''}${total > J_MAX ? `, les ${J_MAX.toLocaleString(LOCALE)} dernières affichées` : ''}` : 'Rien pour l’instant';
    bPlier.hidden = !blocs.length; bPlier.textContent = blocs.every(x => x.open) ? 'Tout replier' : 'Tout déplier';
  }
  // Répartition dans le temps : on voit quand les erreurs ont commencé, et une barre touchée ne montre que sa période.
  function dessinerTemps() {
    const avec = lignes.filter(l => l.ms), de = avec[0]?.ms, fin = avec.at(-1)?.ms, vide = !avec.length || fin - de < 2000;
    temps.hidden = vide; if (vide) return;
    const pas = Math.max(1000, Math.ceil((fin - de + 1) / 60000) * 1000), cases = Array.from({length: Math.floor((fin - de) / pas) + 1}, () => ({n: 0, ko: 0, att: 0}));
    for (const l of avec) { const c = cases[Math.min(cases.length - 1, Math.max(0, Math.floor((l.ms - de) / pas)))]; c.n++; if (l.niv) c[l.niv]++; }
    const max = Math.max(...cases.map(c => c.n)), longue = fin - de > 86400000, quand = ms => longue ? new Date(ms).toLocaleString(LOCALE, {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'}) : heureDe(ms, pas < 60000);
    const part = (c, k, n) => n ? `<i class="${k}" data-h="${Math.max(6, 100 * n / max)}"></i>` : '';
    poser(temps, `<div class="j-barres">${cases.map((c, i) => { const a = de + i * pas, dit = `${quand(a)} : ${c.n} ligne${c.n > 1 ? 's' : ''}${c.ko ? `, ${c.ko} ${J_NIVEAUX.ko[+(c.ko > 1)]}` : ''}${c.att ? `, ${c.att} ${J_NIVEAUX.att[+(c.att > 1)]}` : ''}`;
      return `<button type="button" data-de="${a}" data-a-ms="${a + pas}" aria-pressed="${filtre.de === a && filtre.a === a + pas}" aria-label="${dit}" data-b="${dit}"${c.n ? '' : ' disabled'}>${part(c, 'ko', c.ko)}${part(c, 'att', c.att)}${part(c, 'neutre', c.n - c.ko - c.att)}</button>`; }).join('')}</div>
      <div class="j-axe"><span>${quand(de)}</span><span>${filtre.a ? `${quand(filtre.de)} à ${quand(filtre.a)} · <button type="button" class="lien j-tout">Tout revoir</button>` : 'Touche une barre pour ne voir que ce moment'}</span><span>${quand(fin)}</span></div>`);
  }
  const bas = () => { if (suivre) corps.scrollTop = corps.scrollHeight; };
  const marquerSuivre = v => { suivre = v; bSuivre.setAttribute('aria-pressed', String(v)); };
  function redessiner() {
    corps.textContent = ''; montrees = 0;
    for (const l of lignes) if (l.s) l.s.el = null;
    lignes.filter(l => filtree() ? garde(l) : true).slice(-J_MAX).forEach(poserLigne);
    resumer(); dessinerTemps(); bas();
  }

  // --- Gestes
  temps.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    const de = +(b.dataset.de || 0), a = +(b.dataset.aMs || 0), meme = filtre.de === de && filtre.a === a;
    filtre.de = meme ? 0 : de; filtre.a = meme ? 0 : a; redessiner(); $(`[data-de="${de}"]`, temps)?.focus();
  });
  corps.addEventListener('scroll', () => { const enBas = corps.scrollTop + corps.clientHeight >= corps.scrollHeight - 30; if (enBas !== suivre) marquerSuivre(enBas); }, {passive: true});
  let attente;
  $('.j-q', racine).addEventListener('input', e => { clearTimeout(attente); attente = setTimeout(() => { filtre.q = e.target.value.trim().toLowerCase(); redessiner(); }, 120); });
  niveaux.addEventListener('click', e => {
    const k = e.target.closest('[data-niv]')?.dataset.niv; if (!k) return;
    filtre.niv = filtre.niv === k ? '' : k; redessiner(); $(`[data-niv=${k}]`, niveaux)?.focus();
  });
  bSuivre.addEventListener('click', () => { marquerSuivre(!suivre); bas(); });
  bPlier.addEventListener('click', () => {
    const l = $$('.j-etape', corps), ouvrir = !l.every(x => x.open); marquerSuivre(false);
    l.forEach(x => { x.open = ouvrir; }); ouvertes = new Set(ouvrir ? lignes.map(x => x.s).filter(Boolean) : []); resumer();
  });
  $('.j-telecharger', racine).addEventListener('click', () => {
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([lignes.map(l => (l.heure ? new Date(l.ms).toISOString() + ' ' : '') + l.t).join('\n') + '\n'], {type: 'text/plain'}));
    a.download = nom + '.log'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  resumer();

  return {
    // « enDirect » : une étape qui vient de réussir se replie ; à l'ouverture d'un ancien journal, elle l'est déjà.
    ajouter(t, enDirect = true) {
      const morceaux = (reste + t).split('\n'); reste = morceaux.pop(); direct = enDirect;
      if (!morceaux.length) return;
      const neuves = morceaux.map(analyser);
      if (filtree() || montrees + neuves.length > J_MAX) { redessiner(); return; }
      neuves.forEach(poserLigne);
      for (const s of new Set(neuves.map(l => l.s))) if (s) titre(s);
      resumer(); dessinerTemps(); bas();
    },
    vider() { lignes.length = 0; compte.ko = compte.att = 0; reste = ''; section = null; filtre.de = filtre.a = 0; ouvertes.clear(); redessiner(); },
    aller(nomEtape) {
      const x = $$('.j-etape', corps).find(y => y.dataset.etape === nomEtape); if (!x) return;
      marquerSuivre(false); x.open = true; corps.scrollTop = x.offsetTop - corps.offsetTop; corps.scrollIntoView({block: 'nearest', behavior: 'smooth'}); resumer();
    },
  };
}
