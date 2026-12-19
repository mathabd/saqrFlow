"""Ce que SaqrFlow remplit seul, et l'étape suivante à proposer.

Trois règles : il ne remplace jamais ce que quelqu'un a écrit ; il n'exécute aucun code d'un projet tant qu'un responsable
n'a pas validé son pipeline ; il ne lit que les noms des variables attendues, jamais la valeur d'un secret.
"""
import contextlib
import datetime
import os
import re
import subprocess
import threading
import time

from . import agents as ag
from . import decouverte
from .comptes import Refus

BRANCHES_ENV = (("recette", ("recette", "staging", "preprod", "qa", "test")), ("production", ("production", "prod")))
BRANCHES_DEV = ("develop", "development", "dev")
PRINCIPALES = ("main", "master")
EXEMPLES = {".env.example", ".env.sample", ".env.template", ".env.dist", "env.example"}
NOM_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
SENSIBLE = re.compile(r"secret|passw|pwd|token|key|cle\b|credential|private|auth|salt|dsn|jwt|signature|certif", re.I)
PLANIF = re.compile(r"[1-7]{1,7} (?:[01]\d|2[0-3]):[0-5]\d")
RETARD_MAX = 3600  # un lancement planifié manqué depuis plus longtemps n'est pas rattrapé
PAUSE, PAUSE_DISTANT = 30, 300  # secondes entre deux lectures des branches : dossier local, dépôt distant


def echeance(planif, maintenant):
    """Dernier instant prévu aujourd'hui par « 12345 02:30 » (heure de la machine), ou 0 s'il n'y en a pas encore eu."""
    jours, heure = planif.split(" ")
    d = datetime.datetime.fromtimestamp(maintenant)
    prevu = d.replace(hour=int(heure[:2]), minute=int(heure[3:]), second=0, microsecond=0)
    return int(prevu.timestamp()) if str(d.isoweekday()) in jours and prevu <= d else 0


def lire_variable(ligne):
    """« export NOM='valeur' # note » → (NOM, valeur), ou None si la ligne ne définit rien."""
    nom, egal, valeur = ligne.strip().removeprefix("export ").partition("=")
    if not egal or not NOM_VARIABLE.fullmatch(nom.strip()):
        return None
    return nom.strip(), valeur.partition(" #")[0].strip().strip("'\"")


def est_sensible(nom, valeur):
    """Nom qui annonce un secret, ou adresse qui contient un compte (postgres://moi:secret@hote)."""
    return bool(SENSIBLE.search(nom)) or "@" in valeur.partition("://")[2].partition("/")[0]


def variables_attendues(dossier):
    """Variables des fichiers d'exemple suivis par Git (.env.example…) : [{nom, sensible, exemple, fichier}]. L'exemple d'un nom sensible n'est pas repris."""
    git = decouverte.lecteur_git(os.path.abspath(os.path.expanduser(dossier)))
    vues = {}
    for f in [x for x in git("ls-files", "-z").split("\0") if os.path.basename(x) in EXEMPLES and x.count("/") <= 2][:10]:
        for nom, valeur in filter(None, map(lire_variable, git("show", f"HEAD:./{f}")[:100_000].splitlines())):
            if nom not in vues and len(vues) < 200:
                sensible = est_sensible(nom, valeur)
                vues[nom] = {"nom": nom, "sensible": sensible, "exemple": "" if sensible else valeur[:500], "fichier": f}
    return list(vues.values())


def environnements_de(branches, principale):
    """Environnements que les branches du dépôt laissent deviner : [(nom, branche, protégé)], et la branche de développement."""
    presentes = {b.lower(): b for b in branches}
    dev = next((presentes[b] for b in BRANCHES_DEV if b in presentes), "")
    trouves = []
    for nom, candidates in BRANCHES_ENV:
        b = next((presentes[x] for x in candidates if x in presentes), "")
        if not b and nom == "production" and dev:  # une branche de développement à part : la principale est celle qu'on livre
            b = next((presentes[x] for x in (*PRINCIPALES, principale.lower()) if x in presentes and presentes[x] != dev), "")
        if b:
            trouves.append((nom, b, nom == "production"))
    return trouves, dev


class Automatique:
    def __init__(self, app):
        self.app, self.b, self.c, self.r = app, app.base, app.comptes, app.r
        self.vus, self.reveil = {}, threading.Event()

    def _auteur(self, i):
        u = self.b.un("SELECT id, identifiant, nom, role, statut FROM utilisateurs WHERE id = ?", i) if i else None
        return u if u and u["statut"] == "actif" else None

    # --- Remplir ce qui manque -----------------------------------------------------
    def preparer(self, u, p):
        """Une fois par projet : description, dépôt, environnements d'après les branches, pipeline proposé. Renvoie ce qui a été rempli."""
        faits, dossier = [], self.app.pipelines.source_locale(p)
        pid, cle = p["id"], p["cle"]
        self.b.ecrire("UPDATE projets SET prepare = ? WHERE id = ?", int(time.time()), pid)  # ce que l'utilisateur retire ensuite ne revient pas
        if dossier:
            git = decouverte.infos_git(dossier)
            manque = {k: v for k, v in (("description", decouverte.resume(dossier)), ("depot", git["depot"])) if v and not p[k]}
            if manque:
                self.app.projets.modifier(u, cle, manque)
                faits += list(manque)
            lire = decouverte.lecteur_git(dossier)
            distantes = [x.split("/", 1)[1] for x in lire("for-each-ref", "--format=%(refname:short)", "refs/remotes/origin").splitlines() if "/" in x]
            faits += self._environnements(u, p, environnements_de(git["branches"] + distantes, p["branche"]))
        pl = self.app.pipelines.pipeline(pid)
        if not pl["valide"] and (dossier or p["depot"]):
            try:  # une proposition pas encore validée est refaite avec les modèles d'aujourd'hui
                if self._reprendre_fichier(u, p):
                    faits.append("pipeline du dépôt")
                elif comp := pl["modeles"] or self.app.pipelines.detecter(u, cle)["composants"]:
                    self.app.pipelines.proposer(u, cle, comp)
                    faits.append("pipeline")
            except (ValueError, RuntimeError, OSError, subprocess.SubprocessError):
                pass  # dépôt injoignable ou vide : la page propose la détection à la main
        if faits:
            self.c.noter(u, "projet rempli automatiquement", cle, ", ".join(faits))
        return faits

    def _reprendre_fichier(self, u, p):
        try:
            return self.app.pipelines.proposer_fichier(u, p)
        except ValueError:  # fichier illisible : la page Pipeline dit pourquoi, la détection prend le relais
            return False

    def _environnements(self, u, p, trouves):
        (envs, dev), faits = trouves, []
        actuels = {e["nom"]: e for e in self.app.pipelines.environnements(p["id"])}
        d = actuels.get("development")
        if dev and d and not d["branche"] and dev != p["branche"] and not self.b.un("SELECT 1 FROM executions WHERE environnement = ?", d["id"]):
            self.app.pipelines.definir_environnement(u, p["cle"], {**d, "branche": dev})
            faits.append(f"développement sur « {dev} »")
        for nom, branche, protege in envs:
            if nom not in actuels:
                self.app.pipelines.definir_environnement(u, p["cle"], {"nom": nom, "agent": d and d["agent"], "branche": branche, "protege": protege})
                faits.append(f"environnement {nom}")
        return faits

    # --- Guider : où en est le projet, que faire ensuite --------------------------------
    def guide(self, p):
        """Étapes dans l'ordre : [{cle, titre, pourquoi, fait, facultatif, action}]. La première non faite est « la prochaine »."""
        pid, lien = p["id"], f"#projet/{p['cle']}"
        pl, envs = self.app.pipelines.pipeline(pid), self.app.pipelines.environnements(pid)
        e = next((x for x in envs if x["nom"] == "development"), envs[0] if envs else None)
        dossier = self.app.pipelines.source_locale(p)
        etapes = []

        def etape(cle, titre, pourquoi, fait, action=None, facultatif=False):
            etapes.append({"cle": cle, "titre": titre, "pourquoi": pourquoi, "fait": bool(fait), "facultatif": facultatif, "action": action})

        etape("code", "Indiquer où est le code", "Sans dossier ni dépôt Git, SaqrFlow ne peut ni lancer ni construire ce projet.", dossier or p["depot"], {"nom": "Compléter", "lien": f"{lien}/parametres"})
        actives = [x["nom"] for x in pl["etapes"] if x["actif"]]
        etape("pipeline", "Valider le pipeline" if pl["etapes"] else "Choisir le pipeline",
              f"{len(actives)} étape(s) proposée(s) d'après tes fichiers : {', '.join(actives[:5])}{'…' if len(actives) > 5 else ''}. Relis les commandes : rien ne s'exécute avant ta validation."
              if pl["etapes"] else "SaqrFlow n'a pas reconnu la technologie : choisis un modèle ou écris tes étapes.", pl["valide"], {"nom": "Relire et valider", "lien": f"{lien}/pipeline"})
        if not e:
            etape("agent", "Ajouter un environnement", "Le pipeline s'exécute sur un environnement : développement, recette, production…", False, {"nom": "Ajouter", "lien": f"{lien}/environnements"})
        else:
            self._guide_environnement(p, pl, e, dossier, lien, etape)
        return etapes

    def _guide_environnement(self, p, pl, e, dossier, lien, etape):
        pid = p["id"]
        a = ag.resume(self.app.pipelines.agent_de(e))
        manque = [] if a["type"] == "docker" or not a["verifie"] else ag.comparer(pl["outils"], a["outils"])
        if not a["actif"]:
            etape("agent", f"Activer l'agent « {a['nom']} »", f"Cette machine exécute le pipeline de « {e['nom']} », mais elle est désactivée : rien ne peut démarrer.", False, {"nom": "Activer", "agent": a["id"]})
        elif manque:
            etape("agent", f"Installer ce qui manque sur « {a['nom']} »", " ".join(x["message"] for x in manque), False, {"nom": "Vérifier", "lien": f"{lien}/environnements"})
        else:
            etape("agent", f"Agent « {a['nom']} » prêt", "La machine qui exécute le pipeline a les outils demandés.", True)
        x = self.b.un("SELECT id, statut, etapes, erreur FROM executions WHERE projet = ? AND statut != 'annule' ORDER BY id DESC LIMIT 1", pid)
        reussi = self.b.un("SELECT 1 FROM executions WHERE projet = ? AND statut = 'reussi'", pid)
        if x and x["statut"] == "echec":
            etape("lancer", "Corriger le dernier échec", x["erreur"] or "La dernière exécution a échoué.", False, {"nom": "Voir pourquoi", "lien": f"{lien}/executions/{x['id']}"})
        elif x and x["statut"] in ("en_attente", "en_cours") and not reussi:
            etape("lancer", "Pipeline en cours", "La première exécution tourne.", False, {"nom": "Suivre", "lien": f"{lien}/executions/{x['id']}"})
        else:
            etape("lancer", f"Lancer le pipeline sur « {e['nom']} »", "Une première réussite confirme que le projet se construit et que ses tests passent.", reussi, {"nom": "Lancer", "lancer": e["nom"]})
        connues = set(e["variables"]) | set(e["secrets"])
        absentes = [v["nom"] for v in variables_attendues(dossier) if v["nom"] not in connues] if dossier else []
        if absentes or (dossier and connues):
            etape("variables", "Renseigner les variables attendues", f"Présentes dans le fichier d'exemple du projet, absentes de « {e['nom']} » : {', '.join(absentes[:6])}{'…' if len(absentes) > 6 else ''}.",
                  not absentes, {"nom": "Remplir", "lien": f"{lien}/environnements"}, True)
        if not e["protege"]:
            etape("auto", "Lancer à chaque nouveau commit", f"SaqrFlow surveille la branche « {e['branche'] or p['branche']} » et lance le pipeline tout seul.", e["auto"], {"nom": "Activer", "auto": e["nom"]}, True)

    # --- Lancer à chaque commit ----------------------------------------------------------
    def revision(self, p, branche, force=False):
        """Commit en tête de la branche, ou chaîne vide. Le dépôt distant est lu moins souvent que le dossier local."""
        dossier = self.app.pipelines.source_locale(p)
        if dossier:
            return decouverte.lecteur_git(dossier)("rev-parse", "--verify", "--quiet", f"refs/heads/{branche}^{{commit}}")
        cle, t = (p["id"], branche), time.time()
        if not p["depot"] or (not force and t - self.vus.get(cle, 0) < PAUSE_DISTANT):
            return ""
        self.vus[cle] = t
        try:
            r = subprocess.run(["git", "ls-remote", "--", p["depot"], f"refs/heads/{branche}"], check=False, capture_output=True, text=True, timeout=30,
                               env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        except (OSError, subprocess.SubprocessError):
            return ""
        return r.stdout.split("\t")[0].strip() if r.returncode == 0 else ""

    def regler(self, u, cle, nom_env, actif):
        """Active ou coupe le lancement automatique d'un environnement. Le commit actuel sert de départ : seul le suivant lance."""
        p = self.app.projets.par_cle(cle)
        e = self.app.pipelines.environnement(p["id"], nom_env)
        if actif:
            if e["protege"]:
                raise ValueError("Un environnement protégé se lance à la main : retire la protection avant d'activer le lancement automatique.")
            self.app.pipelines.verifier_droit(u, p, e)
            if not self.app.pipelines.pipeline(p["id"])["valide"]:
                raise ValueError("Valide d'abord le pipeline : il s'exécutera tout seul ensuite.")
            rev = self.revision(p, e["branche"] or p["branche"], force=True)
            if not rev:
                raise ValueError(f"La branche « {e['branche'] or p['branche']} » est introuvable dans le code du projet.")
            self.b.ecrire("UPDATE environnements SET auto = 1, auto_vu = ?, auto_par = ?, auto_erreur = '' WHERE id = ?", rev, u["id"], e["id"])
        else:
            self.app.pipelines.verifier_droit(u, p, e, executer=False)
            self.b.ecrire("UPDATE environnements SET auto = 0, auto_erreur = '' WHERE id = ?", e["id"])
        self.c.noter(u, "lancement automatique " + ("activé" if actif else "coupé"), f"{cle}/{nom_env}")

    def planifier(self, u, cle, nom_env, planif):
        """Lancement à heure fixe, avec les droits de qui le règle. Chaîne vide : coupé."""
        p = self.app.projets.par_cle(cle)
        e = self.app.pipelines.environnement(p["id"], nom_env)
        if planif:
            if not PLANIF.fullmatch(planif):
                raise ValueError("Horaire attendu : des jours de 1 (lundi) à 7 (dimanche), puis HH:MM.")
            if e["protege"]:
                raise ValueError("Un environnement protégé se lance à la main : retire la protection avant de planifier.")
            self.app.pipelines.verifier_droit(u, p, e)
            if not self.app.pipelines.pipeline(p["id"])["valide"]:
                raise ValueError("Valide d'abord le pipeline : il s'exécutera tout seul ensuite.")
        else:
            self.app.pipelines.verifier_droit(u, p, e, executer=False)
        self.b.ecrire("UPDATE environnements SET planif = ?, planif_vu = ?, planif_par = ?, planif_erreur = '' WHERE id = ?", planif, int(time.time()), u["id"], e["id"])
        self.c.noter(u, "lancement planifié " + ("réglé" if planif else "coupé"), f"{cle}/{nom_env}", planif)

    def horaires(self, maintenant=None):
        """Lance les environnements dont l'heure est venue. Un refus est retenté pendant une heure, puis signalé."""
        t = int(maintenant or time.time())
        for e in self.b.tous("SELECT e.*, p.cle FROM environnements e JOIN projets p ON p.id = e.projet WHERE e.planif != '' AND e.protege = 0 AND p.archive = 0 ORDER BY e.id"):
            prevu = echeance(e["planif"], t)
            if not prevu or prevu <= e["planif_vu"]:
                continue
            erreur, u = "", self._auteur(e["planif_par"])
            if t - prevu > RETARD_MAX:
                erreur = e["planif_erreur"] or f"Lancement de {e['planif'][-5:]} manqué : SaqrFlow était arrêté."
            else:
                try:
                    if not u:
                        raise Refus("Le compte qui a réglé cet horaire n'est plus actif : règle-le avec un autre compte.")
                    self.app.pipelines.lancer(u, e["cle"], e["nom"], auto=2)
                except (ValueError, Refus) as x:
                    self.b.ecrire("UPDATE environnements SET planif_erreur = ? WHERE id = ?", str(x), e["id"])
                    continue
            self.b.ecrire("UPDATE environnements SET planif_vu = ?, planif_erreur = ? WHERE id = ?", prevu, erreur, e["id"])

    def surveiller(self):
        """Lance les environnements dont la branche a un nouveau commit. Plusieurs commits pendant une exécution : un seul lancement après elle."""
        lances = 0
        for e in self.b.tous("SELECT e.* FROM environnements e JOIN projets p ON p.id = e.projet WHERE e.auto = 1 AND e.protege = 0 AND p.archive = 0 ORDER BY e.id"):
            p = self.b.un("SELECT * FROM projets WHERE id = ?", e["projet"])
            rev = self.revision(p, e["branche"] or p["branche"])
            if not rev or rev == e["auto_vu"] or self.b.un("SELECT 1 FROM executions WHERE environnement = ? AND statut IN ('en_attente','en_cours')", e["id"]):
                continue
            erreur, u = "", self._auteur(e["auto_par"])
            try:
                if not u:
                    raise Refus("Le compte qui a activé ce lancement n'est plus actif : réactive-le avec un autre compte.")
                self.app.pipelines.lancer(u, p["cle"], e["nom"], auto=1)
                lances += 1
            except (ValueError, Refus) as x:
                erreur = str(x)
            # Un refus garde l'ancien commit : le lancement part dès que la cause est réglée.
            self.b.ecrire("UPDATE environnements SET auto_vu = ?, auto_erreur = ? WHERE id = ?", e["auto_vu"] if erreur else rev, erreur, e["id"])
        return lances

    def tour(self):
        for p in self.b.tous("SELECT * FROM projets WHERE archive = 0 AND prepare IS NULL ORDER BY id"):
            u = self._auteur(p["cree_par"]) or self._auteur((self.b.un("SELECT id FROM utilisateurs WHERE role = 'admin' AND statut = 'actif' ORDER BY id LIMIT 1") or {}).get("id"))
            if u:
                with contextlib.suppress(Refus):  # son auteur n'est plus responsable : rien n'est rempli à sa place
                    self.preparer(u, p)
        self.surveiller()
        self.horaires()

    def boucle(self):
        while True:
            try:
                self.tour()
            except Exception as x:  # noqa: BLE001 - la surveillance continue
                print(f"Automatisation : {type(x).__name__} {x}", flush=True)
            self.reveil.wait(PAUSE)
            self.reveil.clear()

    def demarrer(self):
        threading.Thread(target=self.boucle, daemon=True, name="automatique").start()
