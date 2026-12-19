// La volière : la file d'attente est un fil où les oiseaux se posent, chaque exécuteur un coin de ciel.
// Mêmes données que l'affichage simple (mode sérieux) ; tout est aussi écrit, le dessin n'est jamais seul à le dire.
'use strict';
/* exported VOLIERE */ // utilisé par app.js
const VOLIERE = (() => {
  const VUS = 7;
  // Un projet garde sa couleur : deux oiseaux pareils attendent pour la même application.
  const plumage = n => 'p' + [...n].reduce((s, c) => (s * 31 + c.charCodeAt(0)) % 997, 7) % 5;
  const oiseau = '<svg viewBox="0 0 40 40" aria-hidden="true"><path class="v-plume sombre" d="M5 27l11-7 4 8z"/><ellipse class="v-plume" cx="20" cy="23" rx="10" ry="9"/><circle class="v-plume" cx="27" cy="13" r="7"/><path class="v-plume sombre v-ailette" d="M24 21Q17 17 9 23q5 7 15 2z"/><path class="v-bec" d="M33 11l6 3-6 2z"/><circle class="v-oeil" cx="29" cy="12" r="1.7"/><path class="v-patte" d="M18 31v6m5-6v6"/></svg>';
  const faucon = '<svg viewBox="0 0 72 48" aria-hidden="true"><path class="v-fauve sombre" d="M3 22l17 3-4 8L4 31l5-4z"/><g class="v-aile loin"><path class="v-fauve sombre" d="M33 23Q30 8 17 3q3 12 9 22z"/></g><ellipse class="v-fauve" cx="34" cy="27" rx="18" ry="8.500"/><path class="v-ventre" d="M22 31q14 8 27-1-12 2-27 1z"/><circle class="v-fauve" cx="53" cy="21" r="8"/><path class="v-bec" d="M60 19q8 1 6 8-2-3-7-3z"/><circle class="v-oeil" cx="55" cy="20" r="1.800"/><path class="v-fez" d="M46 14l2-10h9l2 9q-7-2-13 1z"/><path class="v-pompon" d="M49 5q-6 1-6 8"/><g class="v-aile"><path class="v-fauve clair" d="M41 25Q36 5 18 1q4 15 12 25z"/></g></svg>';
  const rang = i => i ? `${i + 1}e arrivé` : '1er arrivé';
  let posees = []; // la file telle qu'elle est dessinée
  // La fiche du projet, à la couleur de l'oiseau : ce qui attend, pourquoi, et comment il va d'habitude.
  function fiche(i) {
    const x = posees[i]; if (!x) return;
    const meme = posees.filter(y => y.t === x.t), passes = (D.passes?.[x.cle] || []).slice(0, 12), bons = passes.filter(r => r.statut === 'reussi').length;
    const pris = [...new Set(vols().filter(y => y.statut === 'en_cours').map(y => y.t))];
    const raison = pris.includes(x.t) ? 'Une autre exécution de ce projet est déjà en vol.' : pris.length ? `En ce moment, SaqrFlow s’occupe de ${pris.join(', ')}.` : 'Il devrait bientôt s’envoler.';
    const d = dialogue(`<div class="formulaire"><div class="demande-t"><span class="v-portrait">${oiseau}</span><div><h2>${h(x.t)}</h2><span class="doux">${rang(i)} sur ${posees.length}${meme.length > 1 ? ` · ${meme.length} oiseaux de cette couleur` : ''}</span></div></div>
      <dl><dt>Il attend pour</dt><dd>${h(x.d)}</dd>${x.branche ? `<dt>Branche</dt><dd>${h(x.branche)}</dd>` : ''}<dt>Sur le fil depuis</dt><dd>${duree(D.maintenant - x.depuis)}</dd></dl>
      ${passes.length > 1 ? `<div><div class="v-vols" role="img" aria-label="${bons} réussis sur les ${passes.length} derniers">${[...passes].reverse().map(r => `<i class="${r.statut === 'reussi' ? 'ok' : r.statut === 'echec' ? 'ko' : 'neutre'}" data-b="${depuis(r.fin)}"></i>`).join('')}</div><span class="doux petit">${bons} atterrissage${bons > 1 ? 's' : ''} réussi${bons > 1 ? 's' : ''} sur les ${passes.length} derniers</span></div>` : ''}
      <p class="doux">${h(raison)}</p><div class="boutons"><button type="button" class="act" data-a="fermer-fenetre">Fermer</button><a class="act" href="#projet/${encodeURIComponent(x.cle)}">Voir le projet</a><a class="act fort" href="${h(x.l)}">Voir cette exécution</a></div></div>`, 'demande fiche-v ' + plumage(x.t));
    d.setAttribute('aria-label', x.t);
  }
  return {
    fiche,
    // l : [{t: application, d: environnement et numéro, l: adresse, depuis, branche}], du premier arrivé au dernier.
    fil(z, l) {
      posees = l;
      const ouvert = $('details', z)?.open, ligne = x => `<a class="ligne" href="${h(x.l)}"><b><span class="v-point ${plumage(x.t)}" aria-hidden="true"></span>${h(x.t)}</b><span class="doux">${h(x.d)}</span></a>`;
      poser(z, `<div class="fil${l.length ? '' : ' vide-f'}"><svg class="v-cable" viewBox="0 0 200 30" preserveAspectRatio="none" aria-hidden="true"><path d="M0 8Q100 ${l.length ? 15 : 12} 200 8"/></svg><div class="v-rang">${l.slice(0, VUS).map((x, i) => `<button type="button" class="${plumage(x.t)}" data-a="v-oiseau" data-v="${i}" aria-haspopup="dialog" aria-label="${rang(i)} : ${h(x.t)}, ${h(x.d)}" data-b="${rang(i)} : ${h(x.t)}, ${h(x.d)}">${oiseau}</button>`).join('')}${l.length > VUS ? `<span class="v-plus">+${l.length - VUS}</span>` : ''}</div></div>
        ${l.length ? ligne(l[0]) + (l.length > 1 ? `<details${ouvert ? ' open' : ''}><summary>${l.length === 2 ? 'Voir l’autre' : `Voir les ${l.length - 1} autres`}</summary>${l.slice(1, 13).map(ligne).join('')}${l.length > 13 ? `<div class="ligne doux">et ${l.length - 13} de plus</div>` : ''}</details>` : '') : '<div class="ligne doux">Le fil est libre, personne n’attend.</div>'}`);
    },
    // x : exécutions en cours [{t, d, l, depuis, p: part des étapes faites, ou null}] ; n : nombre de places.
    ciel(z, x, n) {
      poser(z, Array.from({length: n}, (_, i) => x[i] ? `<a class="nid vol${x[i].p == null ? ' plane' : ''}" href="${h(x[i].l)}"><span class="v-ciel" aria-hidden="true"><i class="v-nuage"></i><i class="v-nuage deux"></i><i class="v-trace"></i><span class="v-faucon">${faucon}</span><i class="v-arrivee">🏁</i></span><b>${i + 1}. ${h(x[i].t)}</b><span class="doux v-etape"></span><span class="doux v-temps"></span></a>`
        : `<div class="nid repos"><span class="v-ciel" aria-hidden="true"><i class="v-lune"></i>${ERREURS.dessin('dort', '')}<i class="v-perchoir"></i></span><b>${i + 1}. Libre</b><span class="doux">Le faucon se repose.</span></div>`).join(''));
      // Seules les valeurs changent à chaque lecture : le vol continue au lieu de repartir du début.
      $$('.nid', z).forEach((e, i) => { const c = x[i]; if (!c) return;
        const part = c.p == null ? 50 : Math.min(100, c.p); e.style.setProperty('--part', part / 100);
        for (const [q, t] of [['.v-etape', c.d], ['.v-temps', `${duree(D.maintenant - c.depuis)}${c.p == null ? '' : ` · ${Math.round(part)} % des étapes`}`]]) { const s = $(q, e); if (s.textContent !== t) s.textContent = t; } });
    },
  };
})();
A['v-oiseau'] = b => VOLIERE.fiche(+b.dataset.v);
