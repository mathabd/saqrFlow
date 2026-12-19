"""Pages en direct : le serveur prévient qu'il y a du nouveau, la page relit ce qu'elle affiche.

Le signal ne contient aucune donnée : la lecture qui suit passe par les mêmes contrôles d'accès que d'habitude.
Si la connexion manque, la page continue à se rafraîchir à intervalle régulier.
"""
import threading
import time

GENRES = ("etat", "journal")  # un changement enregistré ; de nouvelles lignes dans le journal d'une exécution
PAUSE = 0.4  # secondes entre deux signaux : une rafale de changements n'en fait qu'un
CALME = 15  # un message vide de temps en temps : une connexion coupée se remarque
DUREE = 600  # puis la page se reconnecte
MAX = 60  # connexions ouvertes en même temps


class Direct:
    def __init__(self):
        self.cond, self.nombres, self.ouverts = threading.Condition(), dict.fromkeys(GENRES, 0), 0

    def signaler(self, genre="etat"):
        with self.cond:
            self.nombres[genre] += 1
            self.cond.notify_all()

    def ouvrir(self):
        """Prend une place ; faux s'il n'y en a plus."""
        with self.cond:
            if self.ouverts >= MAX:
                return False
            self.ouverts += 1
            return True

    def fermer(self):
        with self.cond:
            self.ouverts -= 1

    def flux(self, valide):
        """Messages au format « Server-Sent Events », tant que valide() est vrai."""
        with self.cond:
            vus = dict(self.nombres)
        yield "retry: 2000\ndata: etat\n\n"  # ce qui a changé pendant une coupure est relu
        fin = time.monotonic() + DUREE
        while time.monotonic() < fin:
            with self.cond:
                self.cond.wait_for(lambda: self.nombres != vus, CALME)  # noqa: B023 - appelé tout de suite
                nombres = dict(self.nombres)
            if not valide():
                return
            yield "".join(f"data: {g}\n\n" for g in GENRES if nombres[g] != vus[g]) or ": calme\n\n"
            vus = nombres
            time.sleep(PAUSE)
