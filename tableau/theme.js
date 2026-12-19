'use strict';
// Thème choisi sur cette page (clair, sombre) ; sans choix, celui du système. Chargé avant l'affichage pour éviter un éclair.
try { const t = localStorage.getItem('theme'); if (t === 'clair' || t === 'sombre') document.documentElement.dataset.theme = t; } catch {}
