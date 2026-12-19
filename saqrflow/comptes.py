"""Comptes, sessions, rôles et journal des changements sensibles.

Mots de passe : scrypt (hashlib), sel aléatoire, comparaison à temps constant.
Sessions : jeton aléatoire envoyé dans un cookie HttpOnly ; seule son empreinte est gardée en base.
"""
import hashlib
import hmac
import re
import secrets
import time

ROLES = ("admin", "membre", "lecteur")
ROLES_PROJET = ("responsable", "contributeur", "observateur")
IDENTIFIANT = re.compile(r"^[A-Za-z0-9._@-]{2,64}$")
N, R, P = 2 ** 14, 8, 1  # coût scrypt : environ 50 ms, 16 Mo


class Refus(Exception):
    """Action interdite pour cet utilisateur (HTTP 403)."""


class NonConnecte(Exception):
    """Session absente ou expirée (HTTP 401)."""


def hacher(mot):
    sel = secrets.token_bytes(16)
    h = hashlib.scrypt(mot.encode(), salt=sel, n=N, r=R, p=P, dklen=32)
    return f"scrypt${N}${R}${P}${sel.hex()}${h.hex()}"


def verifier_mot(mot, stocke):
    try:
        _, n, r, p, sel, h = stocke.split("$")
        calcule = hashlib.scrypt(mot.encode(), salt=bytes.fromhex(sel), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calcule.hex(), h)
    except (ValueError, TypeError):
        return False


def valider_mot(mot):
    if len(mot) < 10:
        raise ValueError("Mot de passe trop court : 10 caractères au moins.")
    if len(mot) > 200:
        raise ValueError("Mot de passe trop long.")


def empreinte(jeton):
    return hashlib.sha256(jeton.encode()).hexdigest()


class Comptes:
    def __init__(self, base, session_heures=12):
        self.b = base
        self.duree = session_heures * 3600
        self.essais = {}  # adresse -> [instants des échecs récents] : freine la recherche de mot de passe

    # --- Journal -----------------------------------------------------------
    def noter(self, qui, action, cible="", detail="", adresse=""):
        self.b.ecrire("INSERT INTO journal (quand, utilisateur, identifiant, action, cible, detail, adresse) VALUES (?,?,?,?,?,?,?)",
                      int(time.time()), qui and qui.get("id"), (qui or {}).get("identifiant", ""), action, str(cible)[:200], str(detail)[:500], adresse[:64])

    def journal(self, limite=200):
        return self.b.tous("SELECT quand, identifiant, action, cible, detail, adresse FROM journal ORDER BY id DESC LIMIT ?", limite)

    # --- Comptes -----------------------------------------------------------
    def vide(self):
        return self.b.un("SELECT COUNT(*) n FROM utilisateurs")["n"] == 0

    def creer(self, identifiant, nom, mot, role, par=None):
        if not IDENTIFIANT.match(identifiant or ""):
            raise ValueError("Identifiant : 2 à 64 lettres, chiffres, point, tiret, @.")
        if role not in ROLES:
            raise ValueError("Rôle inconnu.")
        valider_mot(mot)
        if self.b.un("SELECT id FROM utilisateurs WHERE identifiant = ?", identifiant):
            raise ValueError("Cet identifiant existe déjà.")
        i = self.b.ecrire("INSERT INTO utilisateurs (identifiant, nom, mot_de_passe, role, cree) VALUES (?,?,?,?,?)",
                          identifiant, (nom or identifiant).strip()[:120], hacher(mot), role, int(time.time()))
        self.noter(par, "compte créé", identifiant, f"rôle {role}")
        return i

    def liste(self):
        return self.b.tous("SELECT id, identifiant, nom, role, statut, cree, derniere_connexion FROM utilisateurs ORDER BY identifiant")

    def un(self, i):
        return self.b.un("SELECT id, identifiant, nom, role, statut, cree, derniere_connexion FROM utilisateurs WHERE id = ?", i)

    def admins_actifs(self):
        return self.b.un("SELECT COUNT(*) n FROM utilisateurs WHERE role = 'admin' AND statut = 'actif'")["n"]

    def modifier(self, i, par, role=None, statut=None, nom=None):
        u = self.un(i)
        if not u:
            raise KeyError("compte")
        if role is not None and role not in ROLES:
            raise ValueError("Rôle inconnu.")
        if statut is not None and statut not in ("actif", "suspendu"):
            raise ValueError("Statut inconnu.")
        perd_admin = u["role"] == "admin" and u["statut"] == "actif" and ((role and role != "admin") or statut == "suspendu")
        if perd_admin and self.admins_actifs() <= 1:
            raise ValueError("Il doit rester au moins un administrateur actif.")
        if role and role != u["role"]:
            self.b.ecrire("UPDATE utilisateurs SET role = ? WHERE id = ?", role, i)
            self.noter(par, "rôle changé", u["identifiant"], f"{u['role']} → {role}")
        if statut and statut != u["statut"]:
            self.b.ecrire("UPDATE utilisateurs SET statut = ? WHERE id = ?", statut, i)
            if statut == "suspendu":
                self.b.ecrire("DELETE FROM sessions WHERE utilisateur = ?", i)
            self.noter(par, "compte suspendu" if statut == "suspendu" else "compte réactivé", u["identifiant"])
        if nom is not None and nom.strip() and nom.strip() != u["nom"]:
            self.b.ecrire("UPDATE utilisateurs SET nom = ? WHERE id = ?", nom.strip()[:120], i)
        return self.un(i)

    def changer_mot(self, i, mot, par):
        valider_mot(mot)
        u = self.un(i)
        if not u:
            raise KeyError("compte")
        self.b.ecrire("UPDATE utilisateurs SET mot_de_passe = ? WHERE id = ?", hacher(mot), i)
        self.b.ecrire("DELETE FROM sessions WHERE utilisateur = ?", i)
        self.noter(par, "mot de passe changé", u["identifiant"], "par l'intéressé" if par and par["id"] == i else "par un administrateur")

    # --- Sessions ----------------------------------------------------------
    def connecter(self, identifiant, mot, adresse=""):
        """Renvoie (jeton, utilisateur). Même message pour un identifiant inconnu ou un mauvais mot de passe."""
        t = time.time()
        recents = [x for x in self.essais.get(adresse, []) if t - x < 900]
        if len(recents) >= 10:
            raise Refus("Trop d'essais. Réessaie dans quelques minutes.")
        u = self.b.un("SELECT * FROM utilisateurs WHERE identifiant = ?", identifiant or "")
        if not u or not verifier_mot(mot or "", u["mot_de_passe"]):
            if not u:
                verifier_mot(mot or "", hacher("leurre-de-temps"))  # même durée qu'un vrai compte
            self.essais[adresse] = recents + [t]
            self.noter({"identifiant": identifiant or "?"}, "connexion refusée", identifiant or "", "identifiant ou mot de passe faux", adresse)
            raise NonConnecte("Identifiant ou mot de passe incorrect.")
        if u["statut"] != "actif":
            self.noter(u, "connexion refusée", u["identifiant"], "compte suspendu", adresse)
            raise Refus("Ce compte est suspendu. Demande à un administrateur.")
        self.essais.pop(adresse, None)
        jeton = secrets.token_urlsafe(32)
        self.b.ecrire("DELETE FROM sessions WHERE expire < ?", int(t))
        self.b.ecrire("INSERT INTO sessions (jeton, utilisateur, cree, expire) VALUES (?,?,?,?)", empreinte(jeton), u["id"], int(t), int(t + self.duree))
        self.b.ecrire("UPDATE utilisateurs SET derniere_connexion = ? WHERE id = ?", int(t), u["id"])
        self.noter(u, "connexion", u["identifiant"], "", adresse)
        return jeton, self.un(u["id"])

    def session(self, jeton):
        if not jeton:
            raise NonConnecte("Connexion requise.")
        u = self.b.un("""SELECT u.id, u.identifiant, u.nom, u.role, u.statut FROM sessions s JOIN utilisateurs u ON u.id = s.utilisateur
                         WHERE s.jeton = ? AND s.expire > ?""", empreinte(jeton), int(time.time()))
        if not u or u["statut"] != "actif":
            raise NonConnecte("Session expirée. Reconnecte-toi.")
        return u

    def sessions(self, i):
        return self.b.un("SELECT COUNT(*) n FROM sessions WHERE utilisateur = ? AND expire > ?", i, int(time.time()))["n"]

    def fermer_autres(self, u, jeton):
        """Ferme les sessions de l'utilisateur, sauf celle qui le demande."""
        self.b.ecrire("DELETE FROM sessions WHERE utilisateur = ? AND jeton != ?", u["id"], empreinte(jeton))
        self.noter(u, "autres sessions fermées", u["identifiant"])

    def deconnecter(self, jeton):
        self.b.ecrire("DELETE FROM sessions WHERE jeton = ?", empreinte(jeton or ""))


# --- Permissions ---------------------------------------------------------
# Rôle global : admin > membre > lecteur. Rôle dans un projet : responsable > contributeur > observateur.
RANG = {"lecteur": 0, "membre": 1, "admin": 2, "observateur": 0, "contributeur": 1, "responsable": 2}
POUR = {"admin": "aux administrateurs", "membre": "aux membres (pas aux comptes en lecture seule)",
        "responsable": "aux responsables du projet", "contributeur": "aux contributeurs et responsables du projet"}


def exiger_role(u, minimum):
    if RANG[u["role"]] < RANG[minimum]:
        raise Refus(f"Action réservée {POUR[minimum]}.")


def role_projet(base, u, projet):
    """Rôle de l'utilisateur dans le projet ; un administrateur est responsable partout."""
    if u["role"] == "admin":
        return "responsable"
    m = base.un("SELECT role FROM membres WHERE projet = ? AND utilisateur = ?", projet, u["id"])
    return m["role"] if m else None


def exiger_projet(base, u, projet, minimum):
    r = role_projet(base, u, projet)
    if r is None:
        raise Refus("Tu n'es pas membre de ce projet.")
    if u["role"] == "lecteur" and minimum != "observateur":
        raise Refus("Ton compte est en lecture seule.")
    if RANG[r] < RANG[minimum]:
        raise Refus(f"Action réservée {POUR[minimum]}.")
    return r
