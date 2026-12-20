'use strict';
/* exported I18N, LOCALE, choixLangue */ // utilisés par les autres scripts
// Langues de la page. Le français est la langue du code : chaque phrase y sert de clé dans langues/<langue>.json.
// La traduction se fait sur la page elle-même, juste avant l'affichage : les autres scripts n'ont pas à s'en soucier.
//   « {} tâche(s) »   dans une clé : {} est une valeur, (s) ou [s] une fin facultative ;
//   « {0|# task;# tasks} »  dans une traduction : le pluriel. Anglais : un, plusieurs. Arabe : un, deux, 3 à 10, 11 et plus.
const I18N = (() => {
  const NOMS = {fr: 'Français', en: 'English', ar: 'العربية'}, LOCALES = {fr: 'fr-FR', en: 'en-GB', ar: 'ar-MA-u-nu-latn'};
  const voulue = () => {
    let l = null; try { l = localStorage.getItem('langue'); } catch { /* stockage coupé : la langue du navigateur suffit */ }
    return NOMS[l] ? l : (navigator.languages || [navigator.language]).map(x => String(x).slice(0, 2)).find(x => NOMS[x]) || 'en';
  };
  let langue = voulue(), mots = null;
  if (langue !== 'fr') try { // sans attendre la suite : rien ne s'affiche dans une autre langue, même un instant
    const x = new XMLHttpRequest(); x.open('GET', `/langues/${langue}.json`, false); x.send(); mots = JSON.parse(x.responseText);
  } catch { langue = 'fr'; }
  const racine = document.documentElement; racine.lang = langue; racine.dir = langue === 'ar' ? 'rtl' : 'ltr';

  const norme = s => s.replace(/[\s\u00a0\u202f]+/g, ' ').replace(/'/g, '’').trim();
  const NOMBRE = /^[+–-]?\d[\d .,:/]*$/, LETTRES = /\p{L}{2}/u;
  const echapper = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const exacts = new Map(), modeles = [], vus = new Map(), manques = new Set(), morceaux = new Set();
  for (const [k, v] of Object.entries(mots || {})) {
    exacts.set(k, v);
    const bouts = k.split(/(\{\}|\([a-zà-ü]{1,3}\)|\[[a-zà-ü]{1,3}\])/);
    if (bouts.length === 1) continue;
    const litteraux = bouts.filter((_, i) => !(i % 2)), poids = litteraux.join('').replace(/[^\p{L}]/gu, '').length;
    modeles.push({bouts, v, poids, repere: litteraux.reduce((a, b) => b.length > a.length ? b : a, '')});
  }
  modeles.sort((a, b) => b.poids - a.poids || b.bouts.join('').length - a.bouts.join('').length);
  const motif = m => m.re ||= new RegExp(`^${m.bouts.map((b, i) => !(i % 2) ? echapper(b) : b === '{}' ? '(.*?)' : `(?:${echapper(b)}|${b.slice(1, -1)})?`).join('')}$`, 's');

  // Un nom ou un chemin en lettres latines dans une phrase arabe : isolé, sinon sa ponctuation part du mauvais côté.
  const isoler = langue === 'ar' ? a => /[A-Za-z]/.test(a) && !/[\u0600-\u06ff\u2068]/.test(a) ? a.replace(/\S(?:.*\S)?/s, x => `\u2068${x}\u2069`) : a : a => a;
  const pluriel = (n, formes) => {
    const x = Math.abs(parseFloat(String(n).replace(/[\s\u00a0\u202f]/g, '').replace(',', '.'))), r = x % 100;
    const i = langue === 'ar' ? (x === 1 ? 0 : x === 2 ? 1 : r >= 3 && r <= 10 ? 2 : 3) : x === 1 ? 0 : 1;
    return (formes[i] ?? formes.at(-1)).replace(/#/g, n);
  };
  const remplir = (v, args) => { let i = 0; return v.replace(/\{(?:(\d+)(?:\|([^{}]*))?)?\}/g, (_, k, formes) => formes ? pluriel(args[k], formes.split(';')) : args[k ?? i++] ?? ''); };

  // Traduit une phrase, ou rend null si rien n'y est connu. « large » : accepte une valeur libre dans un modèle très court (« Copier {} »).
  function chercher(s, large, niveau = 0) {
    if (exacts.has(s)) { const v = exacts.get(s); return /\{\d+\|/.test(v) ? null : v; }
    if (niveau > 6 || !LETTRES.test(s) && !/\d \p{L}|n°\d/u.test(s)) return null;
    const p = /^([^\p{L}\p{N}«({]+)(.+)$/su.exec(s); // « ▶ Lancer », « 🥕 Une ligne… »
    if (p && /[^\s:,;.…-]/.test(p[1])) { const t = chercher(p[2], large, niveau + 1); return t == null ? null : p[1] + t; }
    for (const m of modeles) {
      if (!s.includes(m.repere)) continue;
      const r = motif(m).exec(s); if (!r) continue;
      const args = r.slice(1).map(a => [a, a && chercher(norme(a), false, niveau + 1)]);
      if ((m.poids < 3 || m.poids < 9 && m.bouts[0] === '' && m.bouts[1] === '{}' && /^ \p{L}/u.test(m.bouts[2])) && !args.every(([a]) => NOMBRE.test(a.trim()))) continue;
      if (!large && m.poids < 9 && !args.every(([a, t]) => !a.trim() || t != null || /^[\d#«]/.test(a.trim()))) continue;
      args.forEach(([a, t]) => { if (t == null && /\p{L}{2}/u.test(a)) morceaux.add(a.trim()); }); // relu par les contrôles : une valeur restée en français
      return remplir(m.v, args.map(([a, t]) => t == null ? isoler(a) : a.replace(/\S(?:.*\S)?/s, () => t)));
    }
    if (p) { const t = chercher(p[2], large, niveau + 1); return t == null ? null : p[1] + t; }
    const n = /^(\d[\d .,/]*) (\D.*)$/s.exec(s); // « 3 projets »
    if (n) { const t = chercher(n[2], large, niveau + 1); if (t != null) return `${n[1]} ${t}`; }
    const phrases = s.split(/(?<=[.!?…]) /); // plusieurs phrases collées : la plus longue suite connue d'abord
    if (phrases.length > 1 && phrases.length < 12) {
      const sortie = []; let su = false;
      for (let i = 0; i < phrases.length;) {
        let j = phrases.length, t = null; if (!i) j--;
        for (; j > i; j--) if ((t = chercher(phrases.slice(i, j).join(' '), large, j - i > 1 ? 7 : niveau + 1)) != null) break;
        if (t != null) su = true; else { j = i + 1; t = phrases[i]; if (LETTRES.test(t)) morceaux.add(t); }
        sortie.push(t); i = j;
      }
      if (su) return sortie.join(' ');
    }
    for (const [sep, entre] of [[' · ', ' · '], [' ; ', langue === 'ar' ? '؛ ' : '; '], [' : ', ': '], [', ', langue === 'ar' ? '، ' : ', ']]) {
      const l = s.split(sep); if (l.length < 2) continue;
      const t = l.map(x => chercher(x, large, niveau + 1));
      if (t.some(x => x != null)) { t.forEach((x, i) => { if (x == null && LETTRES.test(l[i])) manques.add(l[i]); }); return t.map((x, i) => x ?? isoler(l[i])).join(entre); }
    }
    const f = /^(.+?)( ?[:;…]| \()$/s.exec(s); // « Réseaux : »
    if (f) { const t = chercher(f[1], large, niveau + 1); if (t != null) return t + f[2].replace(/^ (?=[:;])/, ''); }
    const g = /^([(“«] ?)(.+?)( ?[)”»])$/s.exec(s);
    if (g) { const t = chercher(g[2], large, niveau + 1); if (t != null) return langue === 'en' && g[1][0] === '«' ? `“${t}”` : g[1].trim() + t + g[3].trim(); }
    return null;
  }
  function tr(brut, large = true) {
    if (!mots || !brut) return brut;
    const cle = (large ? '+' : '-') + brut; let t = vus.get(cle);
    if (t === undefined) {
      const s = norme(brut), r = s && chercher(s, large);
      if (r == null && LETTRES.test(s)) manques.add(s);
      t = r == null ? brut : /^\s*/.exec(brut)[0] + r + (/\S(\s+)$/.exec(brut)?.[1] ?? '');
      if (vus.size > 20000) vus.clear(); // une page ouverte longtemps ne grossit pas sans fin
      vus.set(cle, t);
    }
    return t;
  }

  // Lignes que SaqrFlow écrit lui-même dans les journaux. Celles des outils et des applications ne sont jamais traduites.
  const JOURNAL = [/^(?:Exécution n°\d+ : projet|Reprend le commit de|Variables changées pour|Révision [0-9a-f]+$|Révision inconnue|Tests : \d+ joué|Étapes non jouées pour|Images Docker des étapes ignorées|Artefacts : \d+ fichier|Artefacts non récupérés|Erreur : |Résultat : |En attente d’une place|En attente de l’accord|Aucune réponse : exécution|Accord donné par|Refus par|\d+ étapes en même temps|Nouvel essai dans|Impossible de lancer la commande|Délai de \d+ min|La connexion SSH est coupée|Copie des fichiers vers|Conteneur \S+ à partir de|Journal trop long|Arrêté\.$|Terminé : code)/, /depuis sa validation : cette exécution garde/, /^« .+ » exige (?:des tests réussis|une couverture suffisante) : /, /^Couverture de « .+ » : \d+ %/, /^Preuves de « .+ » : \d+ fichier/, /^Rapports de (?:tests|couverture) trop nombreux/];
  const journal = t => { if (!mots) return t; const s = norme(t); return JOURNAL.some(r => r.test(s)) ? tr(t) : t; };

  // --- La page : textes et attributs, dès qu'ils arrivent
  const ATTRIBUTS = ['title', 'placeholder', 'aria-label', 'aria-description', 'alt', 'data-b', 'data-regle'], HORS = '.j-l,code,pre,kbd,textarea,script,style,[translate=no]', LARGE = 'button,summary,label,h1,h2,legend,dialog,#avis,.act';
  const faits = new WeakMap(), sources = new WeakMap(), jamais = new WeakMap();
  function texte(n) {
    if (faits.get(n) === n.data || !n.data.trim()) return;
    const e = n.parentElement; if (!e || e.closest(HORS)) return;
    let t = tr(n.data, !!e.closest(LARGE)); if (t === n.data && /^\s*[^\p{L}\p{N}\s]|[^\p{L}\p{N}\s]\s*$/u.test(t)) t = isoler(t); if (t === n.data) return;
    sources.set(n, n.data); faits.set(n, t); n.data = t;
  }
  function attribut(e, a) {
    const v = e.getAttribute(a); if (!v || e.closest('[translate=no]')) return;
    let f = jamais.get(e); if (!f) jamais.set(e, f = {}); if (f[a] === v) return;
    const t = tr(v); f[a] = t; if (t !== v) e.setAttribute(a, t);
  }
  function parcourir(n) {
    if (n.nodeType === 3) return texte(n);
    if (n.nodeType !== 1 && n.nodeType !== 9) return;
    const w = document.createTreeWalker(n, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT), tout = []; if (n.nodeType === 1) tout.push(n);
    while (w.nextNode()) tout.push(w.currentNode);
    for (const x of tout) if (x.nodeType === 3) texte(x); else for (const a of ATTRIBUTS) if (x.hasAttribute(a)) attribut(x, a);
  }
  if (mots) new MutationObserver(l => {
    for (const m of l) if (m.type === 'attributes') attribut(m.target, m.attributeName); else if (m.type === 'characterData') texte(m.target); else m.addedNodes.forEach(parcourir);
  }).observe(racine, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTS});

  return {langue, NOMS, locale: LOCALES[langue], tr, journal, manques, morceaux, source: n => faits.get(n) === n.data ? sources.get(n) : n.data,
    choisir(l) { if (!NOMS[l]) return; try { localStorage.setItem('langue', l); } catch { /* le choix ne tiendra pas après fermeture */ } location.reload(); }};
})();
const LOCALE = I18N.locale;
const choixLangue = () => `<div class="segments" role="group" aria-label="Langue" translate="no">${Object.entries(I18N.NOMS).map(([k, n]) => `<button type="button" data-a="langue" data-v="${k}" lang="${k}"${k === I18N.langue ? ' aria-pressed="true"' : ' aria-pressed="false"'}>${n}</button>`).join('')}</div>`;
