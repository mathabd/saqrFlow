// Docker de ce PC : carte des liens, chemins d'un conteneur, suppressions demandées à la main. Le serveur revérifie chaque suppression.
'use strict';
/* exported carteDocker, barreDisque, choixD, supprD, nettoyageD */ // utilisés par app.js
const GENRES = {conteneur: ['conteneur', 'conteneurs'], image: ['image', 'images']};
const barreDisque = d => {
  const x = d.disque; if (!x) return '<div class="carte doux">Mesure de la place occupée… (une minute environ)</div>';
  const l = [['Images', x.images, 'd1'], ['Cache de construction', x.cache, 'd2'], ['Volumes', Object.values(x.volumes).reduce((s, v) => s + Math.max(0, v), 0), 'd3']].filter(y => y[1] > 0), t = l.reduce((s, y) => s + y[1], 0) || 1;
  return `<section class="carte disque-d"><div class="tete"><h3>Place occupée par Docker</h3><b>${oct(t)}</b></div><div class="part" role="img" aria-label="${l.map(y => `${y[0]} ${oct(y[1])}`).join(', ')}">${l.map(y => `<i class="${y[2]}" data-l="${Math.max(1, 100 * y[1] / t)}"></i>`).join('')}</div>
    <div class="cles-d">${l.map(y => `<span><i class="${y[2]}"></i>${y[0]} <b>${oct(y[1])}</b></span>`).join('')}</div></section>`;
};

// --- Carte : un cadre par application, ses adresses à gauche, ses données à droite.
const groupesD = C => { const g = new Map(); for (const c of C) { const k = c.projet || ''; g.set(k, [...g.get(k) || [], c]); } return [...g].sort((a, b) => b[1].some(c => c.etat === 'running') - a[1].some(c => c.etat === 'running') || !a[0] - !b[0] || a[0].localeCompare(b[0])); };
const ordreD = l => { // ce dont les autres dépendent d'abord
  const vus = new Set(), fin = [], aller = c => { if (vus.has(c)) return; vus.add(c); for (const n of c.depend) for (const y of l) if (y.service === n) aller(y); fin.push(c); }; l.forEach(aller); return fin;
};
const court = (t, n) => t.length > n ? t.slice(0, n - 1) + '…' : t;
function dessinD(l) {
  const X = {p: 0, c: 190, v: 500}, W = {p: 130, c: 240, v: 260}, H = 30, pas = 38; let y = 4, s = '', liens = ''; const ou = new Map(), vol = new Map();
  for (const c of l) {
    const ports = [...new Map(c.ports.filter(p => p.public).map(p => [p.public, p])).values()], vs = c.volumes, neufs = vs.filter(v => !vol.has(v.nom)), n = Math.max(1, ports.length, neufs.length), haut = n * pas, cy = y + haut / 2 - 4, [st] = etatC(c);
    const cl = {success: 'ok', failure: 'ko', action_required: 'att', in_progress: 'vif'}[st] || 'neutre';
    ou.set(c.service || c.nom, cy);
    ports.forEach((p, i) => { const py = y + (haut - ports.length * pas) / 2 + i * pas, on = c.etat === 'running' && p.type === 'tcp', dehors = ['0.0.0.0', '::'].includes(p.ip);
      const b = `<rect x="${X.p + 1}" y="${py}" width="${W.p}" height="${H}" rx="15" class="${dehors ? 'att' : ''}"/><text x="${X.p + W.p / 2 + 1}" y="${py + 19}" text-anchor="middle">localhost:${p.public}</text><title>${dehors ? 'Ouvert au réseau local' : 'Réservé à ce PC'}</title>`;
      s += on ? `<a href="http://localhost:${p.public}" target="_blank" rel="noreferrer" class="nd port">${b}</a>` : `<g class="nd port eteint">${b}</g>`;
      liens += `<path d="M${X.p + W.p + 1} ${py + H / 2}C${X.c - 25} ${py + H / 2} ${X.p + W.p + 25} ${cy} ${X.c} ${cy}"/>`; });
    s += `<g class="nd ct ${cl}" data-a="d-detail" data-v="${h(c.id)}" tabindex="0" role="button" aria-label="${h(c.nom)}, ${h(etatC(c)[1])}"><rect x="${X.c}" y="${cy - 17}" width="${W.c}" height="34" rx="7"/><circle cx="${X.c + 15}" cy="${cy}" r="5"/><text x="${X.c + 29}" y="${cy + 5}">${h(court(c.service || c.nom, 27))}</text><title>${h(c.nom)} · ${h(etatC(c)[1])}</title></g>`;
    neufs.forEach((v, i) => vol.set(v.nom, y + (haut - neufs.length * pas) / 2 + i * pas + H / 2));
    for (const v of neufs) { const vy = vol.get(v.nom); s += `<g class="nd vol"><rect x="${X.v}" y="${vy - H / 2}" width="${W.v}" height="${H}" rx="5"/><text x="${X.v + 10}" y="${vy + 4}">${v.type === 'volume' ? '▤' : '▸'} ${h(court(/^[0-9a-f]{64}$/.test(v.nom) ? 'anonyme ' + v.nom.slice(0, 8) : v.type === 'bind' ? '…/' + v.nom.split('/').slice(-2).join('/') : v.nom || v.vers, 31))}</text><title>${h(v.nom || '')} → ${h(v.vers)}</title></g>`; }
    for (const v of vs) { const vy = vol.get(v.nom); liens += `<path d="M${X.c + W.c} ${cy}C${X.v - 25} ${cy} ${X.c + W.c + 25} ${vy} ${X.v} ${vy}"${v.ecriture ? '' : ' class="lecture"'}/>`; }
    y += haut + 8;
  }
  for (const c of l) for (const d of c.depend) if (ou.has(d)) { const a = ou.get(c.service), b = ou.get(d), bas = b < a ? -17 : 17; liens += `<path class="dep" d="M${X.c + 170} ${a + bas}L${X.c + 170} ${b - bas}"/><path class="pointe" d="M${X.c + 165} ${b - bas * 1.5}L${X.c + 170} ${b - bas}L${X.c + 175} ${b - bas * 1.5}"/>`; }
  return `<div class="plan-d"><svg viewBox="0 0 762 ${y}" width="762" height="${y}" role="group" aria-label="Schéma : adresses, conteneurs et données">${liens}${s}</svg></div>`;
}
function carteDocker(d) {
  const tous = groupesD(d.conteneurs), vus = page.d_arretes ? tous : tous.filter(([, l]) => l.some(c => c.etat === 'running')), reste = tous.length - tous.filter(([, l]) => l.some(c => c.etat === 'running')).length;
  return `${barreDisque(d)}${FANTAISIE.palmares(d)}<div class="filtres"><span class="doux petit">Adresses → conteneurs → données. Touche un conteneur pour ses chemins, une adresse pour l’ouvrir. Trait pointillé : dépend de.</span>${reste ? `<button class="act" data-a="d-arretes" aria-pressed="${!!page.d_arretes}">${page.d_arretes ? 'Masquer' : 'Montrer'} ${reste} application${reste > 1 ? 's' : ''} à l’arrêt</button>` : ''}</div>
    <div class="cartes-d">${vus.map(([n, l]) => { const on = l.filter(c => c.etat === 'running'), off = l.length - on.length, dossier = l.find(c => c.dossier)?.dossier, R = d.reseaux.filter(r => !r.systeme && l.some(c => c.reseaux.includes(r.nom)));
      return `<section class="carte app-d"><div class="tete"><div><h3>${n ? h(n) : 'Hors Compose'}</h3><div class="doux petit">${on.length} en marche sur ${l.length}${R.length ? ` · réseau ${R.map(r => `${h(r.nom)}${r.conteneurs.length > on.length ? ' (partagé)' : ''}`).join(', ')}` : ''}</div>${dossier ? `<button class="chemin-d" data-a="copier-chemin" data-v="${h(dossier)}" title="Copier le chemin"><code>${h(dossier)}</code></button>` : ''}</div>
        ${n ? `<span class="actions">${off ? `<button class="act" data-a="d-groupe" data-v="demarrer" data-n="${h(n)}">Démarrer tout</button>` : ''}${on.length ? `<button class="act" data-a="d-groupe" data-v="arreter" data-n="${h(n)}">Arrêter tout</button>` : ''}</span>` : ''}</div>${dessinD(ordreD(l))}</section>`; }).join('') || '<div class="carte vide">Aucun conteneur en marche.</div>'}</div>`;
}

// --- Sélection et suppression
const choisis = g => (page.d_choix ??= {conteneur: new Set(), image: new Set()})[g];
const choixD = (g, id, nom, possible) => possible ? `<input type="checkbox" data-choix="${g}" value="${h(id)}" aria-label="Choisir ${h(nom)}"${choisis(g).has(id) ? ' checked' : ''}>` : '';
const supprD = (g, l) => { // ce qui a disparu entre-temps quitte la sélection
  const s = choisis(g), ids = new Set(l.map(x => x.id)); for (const id of s) if (!ids.has(id)) s.delete(id);
  return l.length ? `<div class="lot-d"><button class="act" data-a="d-tous" data-v="${g}">${s.size === l.length ? 'Ne rien choisir' : `Choisir les ${l.length} ${g === 'image' ? 'inutilisées' : 'arrêtés'}`}</button>${s.size ? `<button class="act danger" data-a="d-suppr-lot" data-v="${g}">Supprimer ${s.size} ${GENRES[g][+(s.size > 1)]}</button>` : ''}</div>` : '';
};
const supprimables = g => g === 'conteneur' ? page.d.conteneurs.filter(c => c.supprimable) : page.d.images.filter(i => !i.conteneurs.length);
async function enlever(genre, corps) {
  const r = await fetch('/api/docker/supprimer/' + genre, {method: 'POST', headers: {'X-Tableau': '1', 'Content-Type': 'application/json'}, body: JSON.stringify(corps)}), o = await r.json().catch(() => ({}));
  if (r.status === 401) window.connexion?.(); if (!r.ok) throw Error(o.erreur || 'Refusé'); return o;
}
const PERTE = {conteneur: 'Les fichiers écrits dans un conteneur hors d’un volume sont perdus. Les volumes et les images restent.', image: 'Elles seront retéléchargées ou reconstruites au prochain usage. Une image construite ici ne revient qu’en la reconstruisant.'};
async function supprimerLot(g, l) {
  if (!l.length || !await demander(`Supprimer ${l.length} ${GENRES[g][+(l.length > 1)]} ?`, {texte: `${l.map(x => x.nom || x.tags?.join(', ') || x.id).join('\n')}\n\n${PERTE[g]}`, oui: 'Supprimer', danger: true})) return;
  const moi = page, rates = []; let n = 0;
  for (const x of l) { avis.cours(`Suppression ${n + rates.length + 1} sur ${l.length}…`, 'docker'); try { await enlever(g, {id: x.plein || x.id}); n++; choisis(g).delete(x.id); } catch (e) { rates.push(`${x.nom || x.tags?.[0] || x.id} : ${e.message}`); } }
  avis[rates.length ? 'att' : 'ok'](rates.length ? `${n} supprimé(s), ${rates.length} refusé(s). ${rates.slice(0, 2).join(' ; ')}` : `${n} ${GENRES[g][+(n > 1)]} supprimé${g === 'image' ? 'e' : ''}${n > 1 ? 's' : ''}.`, 'docker');
  if (page === moi) await V.docker.init();
}
function nettoyageD(net) {
  const geste = {conteneurs: ['conteneurs', 'Choisir dans la liste'], sans_nom: ['images', 'Choisir dans la liste'], images: ['images', 'Choisir dans la liste'], reseaux: ['reseaux', 'Voir un par un'], volumes: ['volumes', 'Voir un par un']};
  return `<div class="carte dit">Rien ne part sans ta confirmation. Docker refuse de supprimer ce qui sert encore, et les volumes se suppriment un par un.</div>${net.map(x => `<div class="carte phase"><div class="tete"><div><h3>${x.titre}</h3><div class="doux">${x.nombre != null ? `${x.nombre} élément${x.nombre > 1 ? 's' : ''}` : ''}${x.nombre != null && x.octets != null ? ', ' : ''}${x.octets != null ? (x.minimum ? 'au moins ' : '') + oct(x.octets) : x.minimum || x.cle === 'cache' ? (x.nombre != null ? ', ' : '') + 'taille en cours de mesure' : ''}</div></div>
    <span class="actions">${x.cle === 'cache' ? `<button class="act danger" data-a="d-cache"${x.octets ? '' : ' disabled'}>Vider le cache inutilisé</button>` : geste[x.cle] && x.nombre ? `<button class="act" data-a="donglet" data-v="${geste[x.cle][0]}">${geste[x.cle][1]}</button>` : ''}</span></div><p>${h(x.risque)}</p>${x.commande ? `<p class="doux petit">Dans un terminal : <code>${h(x.commande)}</code> <button class="act" data-a="copier-texte" data-v="${h(x.commande)}">Copier</button></p>` : ''}${x.liste.length ? `<details><summary>Voir la liste</summary><code class="lignes">${h(x.liste.join('\n'))}</code></details>` : ''}</div>`).join('')}`;
}

// --- Détail d'un conteneur : où sont ses fichiers sur ce PC
async function detailD(id) {
  let x; try { x = await json('/api/docker/detail/' + encodeURIComponent(id)); } catch (e) { return avis.ko(e.message); }
  const c = page.d?.conteneurs.find(y => y.id === id), run = x.etat === 'running', copie = v => `<button type="button" class="chemin-d" data-a="copier-chemin" data-v="${h(v)}" title="Copier"><code>${h(v)}</code></button>`;
  const d = dialogue(`<div class="edition"><div class="tete"><div><h2>${h(x.nom)}</h2><div class="doux petit">${h(x.image)}</div></div><button class="act" data-a="fermer-fenetre" aria-label="Fermer">✕</button></div>
    ${c ? `<p>${etat(...etatC(c))}</p>` : ''}
    <h3>Chemins sur ce PC</h3>${x.montages.length ? `<ul class="chemins-d">${x.montages.map(m => `<li><span class="doux petit">${m.type === 'volume' ? 'Volume' : 'Dossier'}${m.ecriture ? '' : ', lecture seule'} → <code>${h(m.vers)}</code></span>${copie(m.source)}</li>`).join('')}</ul>` : '<p class="doux">Aucun dossier ni volume : tout ce qu’il écrit disparaît avec lui.</p>'}
    ${x.compose.length ? `<h3>Fichier Compose</h3>${x.compose.map(copie).join('')}` : ''}<h3>Journal</h3>${copie(x.journal || '–')}<p class="doux petit">Les dossiers de Docker demandent souvent les droits administrateur (sudo).</p>
    <h3>Place</h3><p>${oct(x.ecrit)} écrits dans le conteneur, hors volumes.</p>
    ${x.reseaux.length ? `<h3>Réseaux</h3><p>${x.reseaux.map(r => `<code>${h(r.nom)}</code>${r.ip ? ` ${h(r.ip)}` : ''}`).join(' · ')}</p>` : ''}
    <h3>Commandes utiles</h3>${[...(run ? [`docker exec -it ${x.nom} sh`] : []), `docker logs -f --tail 100 ${x.nom}`].map(copie).join('')}
    <div class="boutons">${run ? '' : `<button type="button" class="act danger" data-a="d-suppr-un" data-v="${h(id)}">Supprimer</button>`}<a class="act" href="#journaux/docker/${h(id)}" data-a="d-journal">Journal</a></div></div>`, 'fenetre');
  d.setAttribute('aria-label', x.nom);
}
Object.assign(A, {
  'd-rapport': async b => {
    b.disabled = true; const nom = b.textContent; b.textContent = 'Préparation…';
    try {
      const r = await fetch(`/api/docker/rapport?langue=${I18N.langue}`); if (r.status === 401) return void window.connexion?.(); if (!r.ok) throw Error((await r.json().catch(() => ({}))).erreur || 'Rapport indisponible');
      const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = /filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') || '')?.[1] || 'rapport-docker.md'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      avis.att('Rapport téléchargé. Relis-le avant de l’envoyer hors de ta machine : il contient des noms et des chemins.');
    } finally { b.disabled = false; b.textContent = nom; }
  },
  'd-detail': b => detailD(b.dataset.v), 'd-journal': b => { b.closest('dialog').close(); location.hash = b.getAttribute('href'); },
  'copier-chemin': b => navigator.clipboard.writeText(b.dataset.v).then(() => avis.ok('Copié : ' + b.dataset.v), () => avis.ko('Copie refusée par le navigateur.')),
  'd-arretes': () => { page.d_arretes = !page.d_arretes; trace(); },
  'd-tous': b => { const g = b.dataset.v, l = supprimables(g), s = choisis(g), tous = s.size === l.length; s.clear(); if (!tous) l.forEach(x => s.add(x.id)); trace(); },
  'd-suppr-lot': b => supprimerLot(b.dataset.v, supprimables(b.dataset.v).filter(x => choisis(b.dataset.v).has(x.id))),
  'd-suppr-un': async b => { const c = page.d.conteneurs.find(x => x.id === b.dataset.v); b.closest('dialog')?.close(); if (c) await supprimerLot('conteneur', [c]); },
  'd-suppr-image': b => supprimerLot('image', page.d.images.filter(x => x.id === b.dataset.v)),
  'd-suppr-volume': async b => {
    const v = page.d.volumes.find(x => x.nom === b.dataset.v), mot = v.anonyme ? v.nom.slice(0, 12) : v.nom;
    const dit = await demander(`Supprimer le volume ${mot} ?`, {texte: `Ses données${v.taille > 0 ? ` (${oct(v.taille)})` : ''} sont effacées pour toujours : base, fichiers envoyés… Aucune copie n’est faite.${v.projet ? `\nApplication : ${v.projet}.` : ''}`, oui: 'Effacer les données', danger: true, champ: {nom: `Recopie « ${mot} » pour confirmer`}});
    if (dit == null) return; if (dit !== mot) return avis.ko('Le nom ne correspond pas : rien n’a été supprimé.');
    try { await enlever('volume', {id: v.nom, confirme: dit}); avis.ok('Volume supprimé.'); } catch (e) { avis.ko(e.message); } await V.docker.init();
  },
  'd-suppr-reseau': async b => { const n = b.dataset.v; if (!await demander(`Supprimer le réseau ${n} ?`, {texte: 'Aucun conteneur ne l’utilise, même arrêté. Compose le recrée au besoin.', oui: 'Supprimer', danger: true})) return; try { await enlever('reseau', {id: n}); avis.ok('Réseau supprimé.'); } catch (e) { avis.ko(e.message); } await V.docker.init(); },
  'd-cache': async b => {
    if (!await demander('Vider le cache de construction inutilisé ?', {texte: 'Les prochaines constructions d’images seront plus lentes, une fois. Aucune image, aucun conteneur ni aucune donnée n’est touché.', oui: 'Vider', danger: true})) return;
    b.disabled = true; b.textContent = 'Nettoyage…'; try { const o = await enlever('cache', {}); avis.ok(`${oct(o.libere)} libérés.`); } catch (e) { avis.ko(e.message); } await V.docker.init();
  },
  'd-groupe': async b => {
    const a = b.dataset.v, l = ordreD(page.d.conteneurs.filter(c => c.projet === b.dataset.n && (c.etat === 'running') === (a === 'arreter'))); if (a === 'arreter') l.reverse();
    if (!await demander(`${a === 'arreter' ? 'Arrêter' : 'Démarrer'} ${b.dataset.n} ?`, {texte: `${l.map(c => c.nom).join('\n')}\n\n${a === 'arreter' ? 'Ses services s’interrompent ; ses données restent.' : 'Dans l’ordre de leurs dépendances.'}`, oui: a === 'arreter' ? 'Arrêter' : 'Démarrer', danger: a === 'arreter'})) return;
    b.disabled = true; let n = 0; for (const c of l) { avis.cours(`${c.nom}…`, 'docker'); if (!await agir(`/api/docker/${a}/${c.id}`, null, `${c.nom} : ${a === 'arreter' ? 'arrêté' : 'démarré'}.`)) break; n++; }
    if (n === l.length) avis.ok(`${b.dataset.n} : ${n} conteneur(s) ${a === 'arreter' ? 'arrêté(s)' : 'démarré(s)'}.`, 'docker'); else avis.att(`${b.dataset.n} : ${n} conteneur(s) sur ${l.length}, le reste n’a pas suivi.`, 'docker'); await V.docker.init();
  },
});
document.addEventListener('change', e => { const g = e.target.dataset?.choix; if (!g) return; choisis(g)[e.target.checked ? 'add' : 'delete'](e.target.value); trace(); });
document.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('.ct')) { e.preventDefault(); void detailD(e.target.dataset.v); } });
