"""Notifications du bureau de la machine de SaqrFlow : un pipeline échoue, repasse au vert ou attend un accord.

Rien ne sort de la machine : « notify-send » parle au bureau de la session ouverte. Sans lui (serveur, Docker), tout reste muet.
"""
import html
import os
import shutil
import subprocess
import threading

from . import config, langue
from .comptes import exiger_role

ATTENTE = 600  # secondes pendant lesquelles le bouton « Ouvrir » répond
MAX = 5  # notifications en attente d'un clic ; au-delà, elles s'affichent sans bouton
ICONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tableau", "faucon", "android-192.png")


def bureau():
    """Une session de bureau est-elle joignable depuis ce processus ?"""
    bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or os.path.exists(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/inexistant", "bus"))
    return bool(shutil.which("notify-send") and bus)


class Notifications:
    def __init__(self, base, comptes, reglages):
        self.b, self.c = base, comptes
        self.possible = config.actif(reglages["integrations"]["notifications"], bureau()) and bureau()
        s = reglages["serveur"]
        self.adresse = f"{'https' if s['https'] else 'http'}://127.0.0.1:{s['port']}/"
        self.langue = langue.choisie(s["langue"])
        self.places = threading.Semaphore(MAX)

    def active(self):
        x = self.b.un("SELECT valeur FROM preferences WHERE cle = 'notifications'")
        return self.possible and (not x or x["valeur"] == "1")

    def etat(self):
        return {"possible": self.possible, "active": self.active()}

    def regler(self, u, active):
        exiger_role(u, "admin")
        self.b.ecrire("INSERT INTO preferences (cle, valeur) VALUES ('notifications', ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur", "1" if active else "0")
        self.c.noter(u, "notifications " + ("activées" if active else "coupées"))
        return self.etat()

    def essayer(self, u):
        exiger_role(u, "admin")
        if not self.possible:
            raise ValueError("Aucun bureau joignable depuis SaqrFlow : notify-send est absent, ou aucune session n'est ouverte.")
        r = subprocess.run(self._commande("SaqrFlow te préviendra ici", "Un échec, un retour au vert, un accord à donner."), check=False, capture_output=True, text=True, timeout=10)
        if r.returncode:
            raise RuntimeError(f"Le bureau a refusé la notification : {r.stderr.strip()[:200]}")

    def _commande(self, titre, texte, urgent=False, bouton=False):
        return ["notify-send", "--app-name=SaqrFlow", *([f"--icon={os.path.realpath(ICONE)}"] if os.path.exists(ICONE) else []), f"--urgency={'critical' if urgent else 'normal'}",
                *([f"--action=ouvrir={langue.tr('Ouvrir', self.langue)}"] if bouton else []), "--", langue.tr(titre, self.langue)[:150], html.escape(langue.tr(texte, self.langue)[:400], quote=False)]

    def prevenir(self, titre, texte, lien, urgent=False):
        """Sans attendre, et sans jamais gêner l'exécution qui prévient."""
        try:
            if self.active():
                threading.Thread(target=self._montrer, args=(titre, texte, lien, urgent), daemon=True, name="notification").start()
        except Exception as x:  # noqa: BLE001 - une notification ne fait pas échouer un pipeline
            print(f"Notification : {type(x).__name__} {x}", flush=True)
        finally:
            self.b.fermer()

    def _montrer(self, titre, texte, lien, urgent):
        bouton = self.places.acquire(blocking=False)
        try:
            r = subprocess.run(self._commande(titre, texte, urgent, bouton), check=False, capture_output=True, text=True, timeout=ATTENTE)
            if bouton and r.returncode:  # bureau sans bouton : la notification passe quand même
                subprocess.run(self._commande(titre, texte, urgent), check=False, capture_output=True, timeout=10)
            elif r.stdout.strip() == "ouvrir":
                subprocess.run(["xdg-open", self.adresse + lien], check=False, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass  # personne n'a cliqué, ou le bureau s'est fermé
        finally:
            if bouton:
                self.places.release()
