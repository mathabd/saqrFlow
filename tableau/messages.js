// Ce que l'application dit à la personne : messages, confirmations, champs à corriger, explications au survol.
// Rien ici ne vient du navigateur : ni fenêtre, ni bulle d'erreur de formulaire, ni infobulle grise.
'use strict';
/* exported avis, dialogue, demander, fautif */ // utilisés par toutes les pages
const avis = (() => {
  const GENRES_A = {ok: ['success', '', 'content', 5000], ko: ['failure', 'Ça n’a pas marché', 'grimace', 12000], att: ['action_required', 'À savoir', 'refuse', 9000], cours: ['in_progress', '', 'surveille', 60000], info: ['', '', 'accueil', 6000]}, MAX = 4;
  const fermer = m => { m.minuterie?.cancel(); m.remove(); const z = $('#avis'); if (!z.children.length && z.matches(':popover-open')) z.hidePopover(); };
  function dire(genre, texte, cle = '') {
    const [e, titre, mimique, temps] = GENRES_A[genre], z = $('#avis'), jumeau = [...z.children].find(m => cle ? m.dataset.cle === cle : m.texte === texte && m.genre === genre), n = jumeau && !cle ? jumeau.fois + 1 : 1;
    const m = document.createElement('div'); Object.assign(m, {texte, genre, fois: n}); m.className = 'avis ' + genre; if (cle) m.dataset.cle = cle; if (genre === 'ko') m.setAttribute('role', 'alert');
    m.innerHTML = `${FANTAISIE.active() ? ERREURS.dessin(mimique, '') : e ? etat(e, '') : ''}<div class="avis-t">${titre ? `<b>${titre}</b>` : ''}<span>${h(texte)}</span>${n > 1 ? ` <span class="badge">${n} fois</span>` : ''}</div><button type="button" class="avis-x" aria-label="Fermer ce message">×</button><i class="avis-temps" aria-hidden="true"></i>`;
    $('button', m).onclick = () => fermer(m);
    jumeau ? jumeau.replaceWith(m) : z.append(m); jumeau?.minuterie?.cancel(); while (z.children.length > MAX) fermer(z.firstElementChild);
    // Une fenêtre ouverte rend le reste de la page inerte : le message s'installe dedans pour rester visible et refermable.
    const hote = $$('dialog[open]').at(-1) || document.body; if (z.parentNode !== hote) hote.append(z);
    if (z.matches(':popover-open')) z.hidePopover(); z.showPopover();
    // La barre est la minuterie : survoler ou sélectionner le message suspend les deux.
    const t = m.minuterie = $('.avis-temps', m).animate([{transform: 'scaleX(1)'}, {transform: 'scaleX(0)'}], {duration: temps + 35 * String(texte).length, fill: 'forwards'});
    t.onfinish = () => fermer(m); m.onpointerenter = m.onfocusin = () => t.pause(); m.onpointerleave = m.onfocusout = () => t.play();
  }
  return Object.assign((t, cle) => dire('info', t, cle), Object.fromEntries(Object.keys(GENRES_A).map(g => [g, (t, cle) => dire(g, t, cle)])));
})();

// --- Fenêtres de l'application : jamais celles du navigateur (alert, confirm, prompt)
function dialogue(html, classe = '') {
  const d = document.createElement('dialog'); d.className = 'carte dialogue ' + classe; d.innerHTML = html; document.body.append(d);
  d.addEventListener('close', () => { const z = $('#avis', d); if (z) { document.body.append(z); if (z.children.length) z.showPopover(); } d.remove(); }); d.showModal(); return d;
}
// Demande une confirmation, ou une valeur si « champ » est donné. Renvoie true ou la valeur ; null si la personne renonce.
const demander = (titre, {texte = '', oui = 'Confirmer', danger = false, champ = null} = {}) => new Promise(fin => {
  const faucon = FANTAISIE.active() ? ERREURS.dessin(...danger ? ['refuse', 'Stop'] : champ ? ['cherche', '?'] : ['accueil', '']) : '';
  const d = dialogue(`<form class="formulaire" data-f="demande"><div class="demande-t">${faucon}<h2>${h(titre)}</h2></div>${texte ? `<p class="doux lignes">${h(texte)}</p>` : ''}${champ ? `<label>${h(champ.nom)}<input name="valeur" required autocomplete="off" maxlength="500" minlength="${champ.mini || 1}"></label>` : ''}
    <div class="boutons"><button type="button" class="act" data-a="fermer-fenetre"${champ ? '' : ' autofocus'}>Annuler</button><button class="act ${danger ? 'danger plein' : 'fort'}">${h(oui)}</button></div></form>`, 'demande' + (danger ? ' risque' : ''));
  d.setAttribute('role', 'alertdialog'); d.setAttribute('aria-label', titre); d.addEventListener('close', () => fin(d.reponse ?? null)); $('input', d)?.focus();
  if (!champ) d.addEventListener('click', e => { if (e.target === d) { const r = d.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) d.close(); } }); // toucher à côté : renoncer
});

// --- Champs : le message du navigateur est remplacé par une phrase, sous le champ
function raisonChamp(c) {
  const v = c.validity, reste = c.minLength - c.value.length;
  if (v.valueMissing) return c.matches('select') ? 'Choisis une réponse dans la liste.' : c.type === 'checkbox' ? 'Coche cette case pour continuer.' : 'Il manque une réponse ici.';
  if (v.tooShort) return `Encore ${reste} caractère${reste > 1 ? 's' : ''} : il en faut au moins ${c.minLength}.`;
  if (v.tooLong) return `Trop long : ${c.maxLength} caractères au plus.`;
  if (v.badInput || v.stepMismatch) return 'Écris un nombre entier, par exemple 3.';
  if (v.rangeUnderflow) return `Au moins ${c.min}.`; if (v.rangeOverflow) return `Au plus ${c.max}.`;
  return c.dataset.regle || 'Cette réponse n’a pas la forme attendue.';
}
const juste = c => { if (!c.hasAttribute('aria-invalid')) return; c.removeAttribute('aria-invalid'); c.removeAttribute('aria-describedby'); c.faute?.remove(); };
function fautif(c, texte) {
  juste(c); const s = document.createElement('span'); s.className = 'faute'; s.id = 'faute-' + (fautif.n = (fautif.n || 0) + 1); s.textContent = texte;
  c.setAttribute('aria-invalid', 'true'); c.setAttribute('aria-describedby', s.id); c.faute = s; c.closest('label') ? c.after(s) : c.form.after(s);
  for (let d = c.closest('details:not([open])'); d; d = d.parentElement.closest('details:not([open])')) d.open = true;
}
document.addEventListener('invalid', e => {
  const c = e.target; e.preventDefault(); fautif(c, raisonChamp(c));
  if ([...c.form.elements].find(x => x.willValidate && !x.validity.valid) === c) { c.focus(); c.scrollIntoView({block: 'center'}); } // le premier à corriger
}, true);
for (const t of ['input', 'change']) document.addEventListener(t, e => { if (e.target.validity?.valid) juste(e.target); else if (e.target.hasAttribute?.('aria-invalid') && e.target.faute) e.target.faute.textContent = raisonChamp(e.target); }, true);

// --- Infobulles : « title » devient la bulle de l'application, lisible aussi au doigt et au clavier
const adopter = e => {
  const x = e.target.closest?.('[title]'); if (!x) return;
  if (x.title) { x.dataset.b = x.title; x.setAttribute(x.hasAttribute('aria-label') || x.textContent.trim() ? 'aria-description' : 'aria-label', x.title); }
  x.removeAttribute('title');
};
for (const t of ['pointerover', 'pointerdown', 'focusin']) document.addEventListener(t, adopter, true);
