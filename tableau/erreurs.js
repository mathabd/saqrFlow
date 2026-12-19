// Pages d'erreur et petits faucons : le faucon de SaqrFlow change de mimique selon ce qui s'est passé.
// Le dessin de base est le logo, sans regard, sourire ni icônes ; tout le reste est dessiné par-dessus, en vecteurs.
'use strict';
const ERREURS = (() => {
  const oeil = (pupille, plus = '') => `<circle class="f-blanc" cx="271" cy="181" r="32"/><g class="${pupille}"><circle class="f-encre" cx="274" cy="184" r="15"/><circle class="f-blanc-nu" cx="268" cy="177" r="5"/></g>${plus}`;
  const sourcil = d => `<path class="f-sourcil" d="${d}"/>`, bouche = d => `<path class="f-trait" d="${d}"/>`;
  const panneau = (t, icone = '') => `<text class="f-code ${TAILLES[t] || ''}" x="${icone ? 236 : 268}" y="448">${t}</text>${icone}`;
  const MIMIQUES = {
    // Il cherche partout, loupe à l'œil.
    cherche: c => `${sourcil('M226 133Q256 108 306 128')}${bouche('M272 232q12-9 24 2')}
      <g class="f-loupe"><path class="f-manche" d="M238 226 202 286"/><circle class="f-verre" cx="271" cy="181" r="49"/><g class="f-regarde"><circle class="f-encre" cx="274" cy="184" r="23"/><circle class="f-blanc-nu" cx="265" cy="174" r="8"/></g><circle class="f-cercle" cx="271" cy="181" r="49"/><path class="f-reflet" d="M239 160q10-17 28-20"/></g>
      <text class="f-signe f-flotte" x="392" y="128">?</text><text class="f-signe petit f-flotte deux" x="440" y="178">?</text>${panneau(c)}`,
    // Il barre la route et fait non.
    refuse: c => `${sourcil('M228 138Q264 134 318 170')}${bouche('M262 238q20-18 42-2')}
      <g class="f-stop"><path class="f-manche" d="M428 372V268"/><path class="f-octogone" d="M404 178h48l34 34v48l-34 34h-48l-34-34v-48z"/><path class="f-barre" d="M396 236h64"/></g>${panneau(c, '<g class="f-cadenas"><rect x="338" y="412" width="52" height="40" rx="7"/><path d="M348 412v-12a16 16 0 0 1 32 0v12"/><circle cx="364" cy="430" r="5"/></g>')}`,
    // Sonné : l'œil tourne, des étoiles au-dessus du tarbouche.
    sonne: c => `${sourcil('M226 142Q250 118 276 132M284 136Q306 140 318 158')}<circle class="f-blanc" cx="271" cy="181" r="32"/><path class="f-spirale" d="M271 181c0-5 8-5 8 1s-14 9-15-2 22-17 24 2-30 25-33-1 34-31 39 2"/>
      ${bouche('M256 234l10-9 9 11 10-10 9 11 10-9')}
      <g class="f-etoiles">${[[206, 58, 1], [300, 14, .8], [372, 74, 1.1]].map(([x, y, k]) => `<path transform="translate(${x} ${y}) scale(${k})" d="M0-17 5-5 18-5 8 4 12 17 0 9-12 17-8 4-18-5-5-5z"/>`).join('')}</g>
      <path class="f-goutte" d="M338 132q14 20 0 27q-14-7 0-27z"/>${panneau(c, '<path class="f-eclair" d="M372 384 338 428h22l-10 36 40-48h-24z"/>')}`,
    // Il dort : le service ne répond pas.
    dort: c => `${sourcil('M230 142Q262 126 312 146')}<circle class="f-paupiere-pleine" cx="271" cy="181" r="32"/><path class="f-trait" d="M242 188q28 22 58 2"/><path class="f-trait fin" d="M250 197l-5 8M271 203v9M292 198l5 8"/>
      ${bouche('M268 236q10 8 20 0')}<circle class="f-bulle" cx="338" cy="196" r="17"/>
      <g class="f-zzz"><text class="f-signe petit" x="372" y="150">Z</text><text class="f-signe petit" x="404" y="108">Z</text><text class="f-signe" x="440" y="66">Z</text></g>${panneau(c, '<g class="f-prise"><path d="M326 420h26M352 402h22q16 0 16 18t-16 18h-22zM390 412h16M390 428h16"/></g>')}`,
    // Content : tout s'est bien passé.
    content: c => `${sourcil('M230 140Q262 112 312 136')}<circle class="f-paupiere-pleine" cx="271" cy="181" r="32"/><path class="f-trait epais" d="M249 188q22-26 46 0"/>${bouche('M258 222q20 30 52 22')}
      <g class="f-etoiles">${[[392, 96, 1], [436, 150, .7], [60, 150, .8]].map(([x, y, k]) => `<path transform="translate(${x} ${y}) scale(${k})" d="M0-17 5-5 18-5 8 4 12 17 0 9-12 17-8 4-18-5-5-5z"/>`).join('')}</g>${panneau(c)}`,
    // À l'accueil : il cligne de l'œil, et le ferme pendant la saisie du mot de passe.
    accueil: c => `${sourcil('M228 138Q262 112 312 140')}<g class="f-ouvert">${oeil('f-pupille')}</g><g class="f-ferme"><circle class="f-paupiere-pleine" cx="271" cy="181" r="32"/><path class="f-trait epais" d="M247 186q24 18 48 0"/></g>${bouche('M260 224q18 26 46 20')}${panneau(c)}`,
    // Il suit des yeux ce qui tourne.
    surveille: c => `${sourcil('M228 130Q262 108 310 132')}${oeil('f-regarde')}${bouche('M264 230q14 8 30 2')}${panneau(c)}`,
    // Il grimace et transpire : un imprévu.
    grimace: c => `${sourcil('M228 150Q258 126 316 134')}<circle class="f-paupiere-pleine" cx="271" cy="181" r="32"/><path class="f-trait epais" d="M248 164l40 17-40 17"/>
      <g class="f-dents"><path d="M252 226q30-8 54 4l-4 20q-26 6-50-4z"/><path d="M266 224l-1 25M280 224l-1 28M294 226l-2 26M252 237q26 3 52 2"/></g>
      <path class="f-goutte" d="M226 120q15 21 0 29q-15-8 0-29z"/><path class="f-goutte deux" d="M352 138q12 17 0 23q-12-6 0-23z"/>${panneau(c)}`,
  };
  // Les trois étapes du logo (préparer, vérifier, livrer), pour l'en-tête.
  const CHAINE = '<g class="f-chaine"><path d="M100 396l36-18 36 18v40l-36 18-36-18z"/><path class="f-lien" d="M182 418h28M312 418h28"/><circle cx="260" cy="418" r="40"/><path class="f-coche" d="M242 419l13 13 24-27"/><path class="f-fusee" d="M350 452q0-52 58-70 12-4 18 2 4 6 0 18-18 56-70 56-8 0-6-6z"/></g>';
  const TAILLES = {SaqrFlow: 'long'};
  // code : [mimique, panneau, titre, explication]
  const CAS = {
    400: ['grimace', '400', 'Cette demande n’a pas été comprise', 'L’adresse ou les informations envoyées ne sont pas valables.'],
    401: ['refuse', '401', 'Il faut d’abord se connecter', 'Ouvre SaqrFlow et connecte-toi, puis reviens à cette adresse.'],
    403: ['refuse', '403', 'Tu n’as pas accès à cette page', 'Ton rôle ne le permet pas. Un responsable du projet ou un administrateur peut te donner l’accès.'],
    404: ['cherche', '404', 'Le faucon a cherché partout', 'Cette page n’existe pas, ou ce qu’elle montrait a été supprimé ou renommé.'],
    500: ['sonne', '500', 'SaqrFlow a reçu un choc', 'Une erreur interne a empêché d’afficher la page. Tes données ne sont pas touchées.'],
    502: ['sonne', '502', 'Un service a mal répondu', 'SaqrFlow fonctionne, mais un service dont dépend cette page a répondu de travers.'],
    503: ['dort', '503', 'Ce service dort encore', 'SaqrFlow fonctionne, mais le service dont dépend cette page ne répond pas.'],
    horsligne: ['dort', 'Off', 'SaqrFlow ne répond plus', 'Le serveur est arrêté ou redémarre. La page revient toute seule dès qu’il répond.'],
    oups: ['grimace', 'Oups', 'Imprévu dans la page', 'Cette page a rencontré un problème d’affichage. Recharge-la ; si cela continue, garde le détail ci-dessous.'],
  };
  const image = new Image(); image.alt = ''; image.width = image.height = 512; image.src = '/faucon/mimiques.webp'; // gardée : elle doit s'afficher même si le serveur ne répond plus
  const txt = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  return {
    CAS,
    // Le cas qui convient à un code HTTP inconnu de la liste.
    cas: c => CAS[c] ? c : c >= 500 ? 500 : c >= 400 ? 400 : 'oups',
    // Petit faucon d'une page vide, d'un résultat ou de la connexion. Décoratif : le texte à côté dit tout.
    dessin: (mimique, sigle, classe = '') => `<div class="faucon m-${mimique} ${classe}" aria-hidden="true"><img src="/faucon/mimiques.webp" alt="" width="512" height="512"><svg viewBox="0 0 512 512">${MIMIQUES[mimique](sigle)}${sigle ? '' : CHAINE}</svg></div>`,
    poser(hote, code, detail = '', actions = '') {
      const [mimique, sigle, titre, texte] = CAS[this.cas(code)];
      hote.innerHTML = `<section class="erreur" role="alert"><div class="faucon m-${mimique}"><svg viewBox="0 0 512 512" aria-hidden="true">${MIMIQUES[mimique](txt(CAS[code] ? sigle : code || sigle))}</svg></div>
        <div class="dit-erreur"><h1>${titre}</h1><p>${texte}</p>${detail ? `<details><summary>Détail</summary><code>${txt(detail)}</code></details>` : ''}<div class="boutons">${actions}</div></div></section>`;
      hote.querySelector('.faucon').prepend(image);
    },
  };
})();
// Page d'erreur servie seule par le serveur (adresse inconnue, téléchargement impossible…).
if (document.body.dataset.erreur) ERREURS.poser(document.body.querySelector('main'), +document.body.dataset.erreur, document.body.dataset.detail, '<a class="act fort" href="/">Aller à l’accueil</a>');
