// Un peu de fantaisie : le faucon commente, des plumes tombent, des trophées se gagnent. Toujours d'après de vraies données,
// jamais à la place d'une information, et tout se coupe dans Mon compte, Apparence.
'use strict';
/* exported FANTAISIE */ // utilisé par docker.js et gestion.js
const FANTAISIE = (() => {
  let coupee = false; try { coupee = localStorage.getItem('fantaisie') === 'non'; } catch { /* stockage refusé : elle reste active */ }
  const calme = () => matchMedia('(prefers-reduced-motion: reduce)').matches, jours = t => Math.floor((Date.now() / 1000 - t) / 86400), un = (l, n) => l[n % l.length];
  const MOTS = {
    cours: ['Le faucon garde un œil dessus. Tu peux cligner des yeux.', 'Ça construit. Pause thé autorisée.', 'Vol en cours, merci de garder ta ceinture attachée.', 'Le faucon tourne en cercles. C’est bon signe.'],
    accord: ['Le faucon attend ton feu vert, une patte en l’air.', 'Rien ne décolle sans toi.'],
    reussi: ['Atterrissage parfait.', 'Le faucon fait semblant de ne pas être impressionné.', 'Propre. Presque suspect.', 'Tu peux fermer cet onglet la tête haute.'],
    vite: ['Plus rapide que ton café.', 'Cligne des yeux et c’est raté.'],
    nuit: ['Réussi en pleine nuit. Le faucon dort d’un œil, toi aussi tu devrais.'],
    echec: ['Même les faucons ratent un piqué. La réponse est dans le journal.', 'Ce n’est pas toi, c’est le point-virgule. Enfin, peut-être.', 'Le bug est coincé, il ne reste qu’à le plumer.', 'Respire. Lis la première erreur, pas la dernière.'],
    annule: ['Vol annulé. Les bagages restent au sol.'],
  };
  const nuit = t => new Date(t * 1000).getHours() < 5;
  // Les exécutions arrivent de la plus récente à la plus ancienne.
  const serie = l => { const j = l.filter(x => ['reussi', 'echec'].includes(x.statut)), i = j.findIndex(x => x.statut !== 'reussi'); return i < 0 ? j.length : i; };
  const TROPHEES = [
    ['🐣', 'Premier vol', 'Une première exécution réussie', l => l.some(x => x.statut === 'reussi')],
    ['🔥', 'En feu', 'Cinq réussites de suite', l => serie(l) >= 5],
    ['🐦‍🔥', 'Phénix', 'Une réussite juste après un échec, sur le même environnement', l => l.some((x, i) => x.statut === 'reussi' && l.slice(i + 1).find(y => y.environnement_nom === x.environnement_nom && ['reussi', 'echec'].includes(y.statut))?.statut === 'echec')],
    ['⚡', 'Éclair', 'Une exécution réussie en moins de 10 secondes', l => l.some(x => x.statut === 'reussi' && x.debut && x.fin - x.debut - (x.attente || 0) < 10)],
    ['🦉', 'Oiseau de nuit', 'Une réussite entre minuit et 5 heures', l => l.some(x => x.statut === 'reussi' && nuit(x.fin))],
    ['🚀', 'Grand départ', 'Une réussite en production', l => l.some(x => x.statut === 'reussi' && x.environnement_nom === 'production')],
    ['🧪', 'Laborantin', 'Cent tests passés en une fois, sans échec', l => l.some(x => x.tests && !x.tests.echecs && x.tests.reussis >= 100)],
  ];
  return {
    active: () => !coupee,
    basculer() { coupee = !coupee; try { coupee ? localStorage.setItem('fantaisie', 'non') : localStorage.removeItem('fantaisie'); } catch { /* vaut alors pour cette visite */ } return !coupee; },
    // Une phrase par exécution, toujours la même pour un même numéro : elle ne clignote pas à chaque lecture.
    mot(x, secondes) {
      if (coupee) return '';
      const s = x.a_approuver ? 'accord' : ['en_cours', 'en_attente'].includes(x.statut) ? 'cours' : x.statut === 'reussi' ? (nuit(x.fin) ? 'nuit' : secondes < 10 ? 'vite' : 'reussi') : x.statut === 'echec' ? 'echec' : 'annule';
      return `<div class="mot-f doux petit">« ${un(MOTS[s], x.id)} »</div>`;
    },
    trophees(l) {
      if (coupee || !l.length) return '';
      const faits = TROPHEES.filter(t => t[3](l));
      return `<section class="trophees" aria-label="Trophées"><span class="doux petit">Trophées ${faits.length}/${TROPHEES.length}</span>${TROPHEES.map(t => { const ok = faits.includes(t); return `<span class="trophee${ok ? '' : ' a-gagner'}" title="${t[2]}${ok ? '' : ' (à gagner)'}"><span aria-hidden="true">${ok ? t[0] : '🔒'}</span> ${t[1]}<span class="cache"> : ${t[2]}${ok ? '' : ', à gagner'}</span></span>`; }).join('')}</section>`;
    },
    // Faut-il fêter cette réussite ? Les autres restent sobres : une fête à chaque fois n'en est plus une.
    raison(x, passees) {
      const avant = passees.filter(y => y.id < x.id && y.environnement_nom === x.environnement_nom && ['reussi', 'echec'].includes(y.statut));
      if (x.statut !== 'reussi') return '';
      if (!avant.some(y => y.statut === 'reussi') && avant.length < 5 && !avant.some(y => y.statut === 'echec')) return 'Premier vol réussi !';
      if (avant[0]?.statut === 'echec') return 'Le phénix renaît : pipeline de nouveau au vert !';
      const n = serie([x, ...avant]); return n && n % 5 === 0 ? `${n} réussites de suite !` : '';
    },
    feter() {
      if (coupee || calme() || document.hidden) return;
      const z = document.createElement('div'); z.className = 'fete'; z.setAttribute('aria-hidden', 'true'); document.body.append(z);
      const l = innerWidth, haut = innerHeight, vols = [];
      for (let i = 0; i < 26; i++) {
        const p = document.createElement('span'); p.textContent = un(['🪶', '✨', '🪶', '🎉'], i); z.append(p); const x = Math.random() * l, d = (Math.random() - .5) * 160;
        vols.push(p.animate([{transform: `translate(${x}px,-40px) rotate(0)`, opacity: 1}, {transform: `translate(${x + d}px,${haut * .5}px) rotate(${d}deg)`, opacity: 1}, {transform: `translate(${x - d}px,${haut + 40}px) rotate(${-2 * d}deg)`, opacity: 0}], {duration: 1900 + Math.random() * 1500, delay: Math.random() * 500, easing: 'ease-in', fill: 'both'}).finished);
      }
      const f = document.createElement('img'); f.src = '/faucon/logo-128.webp'; f.alt = ''; f.width = f.height = 96; z.append(f);
      vols.push(f.animate([{transform: `translate(-120px,${haut * .55}px) rotate(-14deg)`}, {transform: `translate(${l * .45}px,${haut * .22}px) rotate(4deg)`, offset: .5}, {transform: `translate(${l + 120}px,${haut * .5}px) rotate(16deg)`}], {duration: 2400, easing: 'ease-in-out', fill: 'both'}).finished);
      void Promise.allSettled(vols).then(() => z.remove());
    },
    // Palmarès Docker : amusant à lire, et souvent le premier endroit où faire de la place.
    palmares(d) {
      if (coupee) return '';
      const max = (l, f) => l.reduce((a, x) => (f(x) || 0) > (a ? f(a) : 0) ? x : a, null), fin = c => c.fini && !c.fini.startsWith('0001') ? Date.parse(c.fini) / 1000 : 0;
      const dort = d.conteneurs.filter(c => c.etat === 'exited' && fin(c) && jours(fin(c)) > 0).sort((a, b) => fin(a) - fin(b))[0], gros = max(d.images, i => i.taille), gourmand = max(d.conteneurs, c => c.mesure?.memoire), veilleur = d.conteneurs.filter(c => c.etat === 'running' && c.demarre).sort((a, b) => Date.parse(a.demarre) - Date.parse(b.demarre))[0], coffre = max(d.volumes, v => v.taille);
      const l = [dort && ['😴', 'La marmotte', dort.nom, `dort depuis ${jours(fin(dort))} jour${jours(fin(dort)) > 1 ? 's' : ''}`, 'conteneurs'], gros && ['🐘', 'L’éléphant', gros.tags[0] || gros.id, `image de ${oct(gros.taille)}${gros.conteneurs.length ? '' : ', utilisée par personne'}`, 'images'],
        gourmand && ['🍔', 'Le gourmand', gourmand.nom, `avale ${oct(gourmand.mesure.memoire)} de mémoire`, 'conteneurs'], veilleur && ['🦉', 'Le veilleur', veilleur.nom, `debout depuis ${Math.max(1, Math.round((Date.now() - Date.parse(veilleur.demarre)) / 36e5))} h`, 'conteneurs'], coffre && ['🐿️', 'L’écureuil', coffre.anonyme ? coffre.nom.slice(0, 12) : coffre.nom, `garde ${oct(coffre.taille)} de données`, 'volumes']].filter(Boolean);
      return l.length ? `<section class="palmares" aria-label="Palmarès">${l.map(([e, t, n, s, o]) => `<a class="carte" href="#docker/${o}" data-a="donglet" data-v="${o}"><span class="emo" aria-hidden="true">${e}</span><span><span class="doux petit">${t}</span><b title="${h(n)}">${h(n)}</b><span class="doux petit">${s}</span></span></a>`).join('')}</section>` : '';
    },
  };
})();
