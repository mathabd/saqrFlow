"""Pipelines par projet, environnements (développement, recette, production…), secrets et exécutions.

Le même pipeline sert à tous les environnements : seuls l'agent, la branche, les variables, les secrets
et la cible changent. Les secrets restent dans secrets.json (droits 600) du dossier de données,
ne sont jamais renvoyés au navigateur et sont masqués dans les journaux.
"""
import contextlib
import json
import os
import pathlib
import queue
import re
import shlex
import shutil
import signal
import statistics
import subprocess
import tempfile
import threading
import time

from . import agents as ag
from . import bilans, cadres, couverture, decouverte, diagnostic, fichier, modeles, moteur, resultats
from .comptes import Refus, exiger_projet, exiger_role

VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
RESERVEES = {"SAQRFLOW_ENV", "SAQRFLOW_CIBLE", "SAQRFLOW_REVISION", "SAQRFLOW_PROJET", "SAQRFLOW_BRANCHE", "SAQRFLOW_EXECUTION", "PATH", "HOME"}
MASQUE = "••••"
PREUVES = "_preuves"  # sous-dossier des artefacts : captures et traces d'une étape en échec
RESULTATS = {"reussi": "réussi", "echec": "échec", "annule": "annulé"}  # dernière ligne des journaux


class Secrets:
    """Coffre simple : un fichier JSON lisible par le seul compte qui fait tourner SaqrFlow.

    Une valeur « hote:NOM » est lue au moment de l'exécution dans la variable NOM de l'environnement de l'hôte :
    rien n'est alors écrit sur le disque par SaqrFlow.
    """

    def __init__(self, dossier):
        self.chemin = os.path.join(dossier, "secrets.json")
        self.verrou = threading.Lock()

    def _lire(self):
        try:
            with open(self.chemin, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _ecrire(self, d):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.chemin), prefix=".secrets-")
        try:
            os.chmod(tmp, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.replace(tmp, self.chemin)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def noms(self, projet, env):
        return sorted(self._lire().get(str(projet), {}).get(str(env), {}))

    def definir(self, projet, env, nom, valeur):
        with self.verrou:
            d = self._lire()
            e = d.setdefault(str(projet), {}).setdefault(str(env), {})
            if valeur is None:
                e.pop(nom, None)
            else:
                e[nom] = valeur
            self._ecrire(d)

    def absentes(self, projet, env):
        """Variables de l'hôte attendues par un secret « hote:NOM » et non définies."""
        return sorted(v[5:] for v in self._lire().get(str(projet), {}).get(str(env), {}).values() if v.startswith("hote:") and v[5:] not in os.environ)

    def valeurs(self, projet, env):
        r = {}
        for k, v in self._lire().get(str(projet), {}).get(str(env), {}).items():
            r[k] = os.environ.get(v[5:], "") if v.startswith("hote:") else v
        return r


def masquer(texte, secrets):
    """Le journal s'écrit ligne par ligne : un secret de plusieurs lignes (clé privée) est aussi cherché ligne par ligne."""
    lignes = {y.strip() for x in secrets if "\n" in x for y in x.splitlines()}
    for v in sorted({x for x in secrets if len(x) >= 4} | {y for y in lignes if len(y) >= 8}, key=len, reverse=True):
        texte = texte.replace(v, MASQUE)
    return texte


class Pipelines:
    def __init__(self, base, comptes, projets, reglages, reprise=True):
        self.b, self.c, self.p, self.r = base, comptes, projets, reglages
        d = reglages["donnees"]
        self.dossier_exec = os.path.join(d, "executions")
        self.dossier_art = os.path.join(d, "artefacts")
        self.dossier_travail = os.path.join(d, "travail")
        for x in (self.dossier_exec, self.dossier_art, self.dossier_travail):
            os.makedirs(x, exist_ok=True)
        self.secrets = Secrets(d)
        self.places = threading.Semaphore(int(reglages["pipelines"]["paralleles"]))
        self.arrets, self.accords = {}, {}
        self.prevenir, self.nouvelles_lignes = lambda *a, **k: None, lambda: None  # remplacés par l'application : bureau, pages en direct
        self._agent_local()
        if reprise:  # faux pour une commande lancée à côté du serveur : elle ne touche pas à ses exécutions
            self._reprendre()

    # --- Agents ---------------------------------------------------------------
    def _agent_local(self):
        if not self.b.un("SELECT id FROM agents WHERE type = 'local'"):
            self.b.ecrire("INSERT INTO agents (nom, type, description) VALUES ('local', 'local', 'La machine qui héberge SaqrFlow')")

    def agents(self):
        return [ag.resume(a) for a in self.b.tous("SELECT * FROM agents ORDER BY type != 'local', nom")]

    def agent(self, i):
        a = self.b.un("SELECT * FROM agents WHERE id = ?", i)
        if not a:
            raise KeyError("agent")
        return a

    def creer_agent(self, u, d):
        exiger_role(u, "admin")
        a = ag.valider(d)
        if self.b.un("SELECT 1 FROM agents WHERE nom = ?", a["nom"]):
            raise ValueError("Un agent porte déjà ce nom.")
        i = self.b.ecrire("INSERT INTO agents (nom, type, adresse, image, dossier, description) VALUES (?,?,?,?,?,?)",
                          a["nom"], a["type"], a["adresse"], a["image"], a["dossier"], a["description"])
        self.c.noter(u, "agent créé", a["nom"], f"{a['type']} {a['adresse'] or a['image']}")
        return ag.resume(self.agent(i))

    def modifier_agent(self, u, i, d):
        exiger_role(u, "admin")
        actuel = self.agent(i)
        a = ag.valider({**actuel, **d})
        if (a["type"] == "local") != (actuel["type"] == "local"):
            raise ValueError("L'agent local est la machine de SaqrFlow : son type ne change pas. Crée un autre agent.")
        if self.b.un("SELECT 1 FROM agents WHERE nom = ? AND id != ?", a["nom"], i):
            raise ValueError("Un agent porte déjà ce nom.")
        self.b.ecrire("UPDATE agents SET nom = ?, type = ?, adresse = ?, image = ?, dossier = ?, description = ?, actif = ? WHERE id = ?",
                      a["nom"], a["type"], a["adresse"], a["image"], a["dossier"], a["description"], 1 if d.get("actif", actuel["actif"]) else 0, i)
        self.c.noter(u, "agent modifié", a["nom"])
        return ag.resume(self.agent(i))

    def supprimer_agent(self, u, i):
        exiger_role(u, "admin")
        a = self.agent(i)
        if a["type"] == "local":
            raise ValueError("L'agent local ne se supprime pas ; désactive-le si besoin.")
        # Sans lui, ses environnements passeraient en silence sur la machine de SaqrFlow, production comprise.
        usages = self.b.tous("SELECT p.nom AS projet, e.nom FROM environnements e JOIN projets p ON p.id = e.projet WHERE e.agent = ? ORDER BY p.nom, e.ordre", i)
        if usages:
            suite = f" et {len(usages) - 5} autre(s)" if len(usages) > 5 else ""
            raise ValueError(f"Cet agent sert encore : {', '.join(x['projet'] + ' (' + x['nom'] + ')' for x in usages[:5])}{suite}. Choisis-y d'abord un autre agent, ou désactive celui-ci.")
        self.b.ecrire("DELETE FROM agents WHERE id = ?", i)
        self.c.noter(u, "agent supprimé", a["nom"])

    def verifier_agent(self, u, i, image=""):
        exiger_role(u, "membre")
        a = self.agent(i)
        outils = ag.sonder(a, image)
        self.b.ecrire("UPDATE agents SET outils = ?, verifie = ? WHERE id = ?", json.dumps(outils), int(time.time()), i)
        return ag.resume(self.agent(i))

    # --- Pipeline d'un projet ---------------------------------------------------
    def pipeline(self, pid):
        pl = self.b.un("SELECT * FROM pipelines WHERE projet = ?", pid)
        if not pl:
            return {"modeles": [], "etapes": [], "outils": {}, "artefacts": "", "image": "", "valide": 0, "fichier": "", "fichier_vu": ""}
        for k in ("modeles", "etapes", "outils"):
            pl[k] = json.loads(pl[k])
        return pl

    def source_locale(self, p):
        d = os.path.expanduser(p["dossier"]) if p["dossier"] else ""
        return d if d and os.path.isdir(d) else ""

    def detecter(self, u, cle):
        """Composants détectés et pipeline proposé ; rien n'est enregistré."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "observateur")
        with self._copie(p, p["branche"], None) as (src, _rev):
            outils, erreurs = self.outils_tests()
            comp = modeles.detecter(src, outils=outils)
            prop = modeles.construire(src, [self._choisi(c) for c in comp] or [{"modele": "personnalise", "dossier": ""}], outils)
        visibles = ("id", "nom", "niveau", "raison", "note", "actif", "preuves")
        comp = [{**c, "tests": [{k: t[k] for k in visibles} for t in c["tests"]]} for c in comp]
        return {"composants": comp, "proposition": prop, "catalogue": modeles.catalogue(), "erreurs": erreurs}

    def outils_tests(self):
        """Relus à chaque détection : un fichier ajouté sert tout de suite, sans redémarrage."""
        return cadres.charger(os.path.join(self.r["donnees"], "outils"))

    @staticmethod
    def _choisi(c):
        """Composant reçu de la page ou de la détection. Sans « tests », tous ceux qui sont reconnus."""
        r = {"modele": str(c["modele"]), "dossier": _dossier(c.get("dossier", ""))}
        for k in ("tests", "preuves"):
            if isinstance(c.get(k), list):
                r[k] = [str(t["id"] if isinstance(t, dict) else t)[:200] for t in c[k]][:40]
        return r

    def proposer(self, u, cle, composants):
        """Construit le pipeline à partir des composants choisis (correction manuelle permise) et l'enregistre « à valider »."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        comp = [self._choisi(c) for c in composants][:8]
        if not comp:
            raise ValueError("Choisis au moins un modèle.")
        with self._copie(p, p["branche"], None, optionnel=True) as (src, _rev):
            prop = modeles.construire(src, comp, self.outils_tests()[0])
        self._enregistrer(u, p, comp, prop, valide=False)
        self.c.noter(u, "pipeline proposé", cle, ", ".join(c["modele"] + (f" ({c['dossier']})" if c["dossier"] else "") for c in comp))
        return self.pipeline(p["id"])

    def enregistrer(self, u, cle, d):
        """Pipeline modifié à la main puis validé par un responsable."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        prop, actuel = self._verifier(d), self.pipeline(p["id"])
        # Une modification faite ici détache du fichier du dépôt ; un enregistrement sans changement garde le lien.
        suivi = actuel["fichier"] if actuel["fichier"] and fichier.empreinte(prop) == actuel["fichier"] else ""
        self._enregistrer(u, p, d.get("modeles") or actuel["modeles"], prop, valide=bool(d.get("valide", True)), suivi=suivi, vu=actuel["fichier_vu"] if suivi else "")
        self.c.noter(u, "pipeline validé" if d.get("valide", True) else "pipeline modifié", cle, f"{len(prop['etapes'])} étape(s)")
        return self.pipeline(p["id"])

    @staticmethod
    def _verifier(d):
        """Pipeline saisi ou lu dans un fichier, vérifié et normalisé. ValueError sinon."""
        etapes = []
        for i, e in enumerate(d.get("etapes", [])[:40]):
            if e.get("type") not in modeles.TYPES:
                raise ValueError(f"Type d'étape inconnu : {e.get('type')}")
            nom, cmd = str(e.get("nom", "")).strip(), str(e.get("commande", "")).strip()
            if not nom or not cmd or len(cmd) > 4000 or len(nom) > 120:
                raise ValueError(f"Étape {i + 1} : nom et commande obligatoires (commande de 4000 caractères au plus).")
            envs = [str(x) for x in e.get("environnements", [])][:20]
            etapes.append({"id": f"e{i + 1}", "type": e["type"], "nom": nom, "commande": cmd, "dossier": _dossier(e.get("dossier", "")),
                           "actif": bool(e.get("actif", True)), "environnements": envs, **moteur.options(e, i)})
        moteur.verifier_vagues(etapes)
        if not etapes:
            raise ValueError("Le pipeline doit avoir au moins une étape.")
        outils = {str(k): str(v)[:20] for k, v in (d.get("outils") or {}).items() if k in ag.SONDES}
        image = str(d.get("image", "")).strip()
        if image and not ag.IMAGE.match(image):
            raise ValueError("Image Docker invalide.")
        artefacts = str(d.get("artefacts", ""))[:500]
        hors = [m for m in artefacts.split() if not ag.chemins_surs([m])]
        if hors:
            raise ValueError(f"Artefacts : « {hors[0]} » sort du dossier du projet. Indique un chemin relatif, par exemple dist/**.")
        return {"etapes": etapes, "outils": outils, "artefacts": artefacts, "image": image}

    # --- Pipeline suivi dans le dépôt (.saqrflow.toml) --------------------------------
    def _lire_fichier(self, p, distant=True):
        """Pipeline décrit dans la branche principale, ou None sans fichier. Sans dossier local, il faut copier le dépôt : seulement si « distant »."""
        locale = self.source_locale(p)
        if locale and decouverte.dans_un_depot(locale):  # lecture directe, sans copie
            git, objet = decouverte.lecteur_git(locale), f"refs/heads/{p['branche']}:./{fichier.NOM}"
            taille = git("cat-file", "-s", objet)
            if taille and int(taille) > fichier.TAILLE_MAX:
                raise ValueError(f"{fichier.NOM} : fichier trop gros.")
            texte = git("show", objet) if taille else None
        elif locale:
            texte = fichier.charger(locale)
        elif distant:
            with self._copie(p, p["branche"], None) as (src, _rev):
                texte = fichier.charger(src)
        else:
            return None
        return None if texte is None else self._verifier(fichier.lire(texte))

    def etat_fichier(self, u, cle, distant=False):
        """{etat: absent | identique | different | invalide | a_chercher, suivi, texte, empreinte, ecarts, erreur}. « texte » : le pipeline actuel, prêt à être copié dans le dépôt."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "observateur")
        pl = self.pipeline(p["id"])
        r = {"etat": "absent", "suivi": bool(pl["fichier"]), "nom": fichier.NOM, "branche": p["branche"], "texte": fichier.ecrire(pl) if pl["etapes"] else "", "empreinte": "", "ecarts": [], "erreur": ""}
        if not distant and not self.source_locale(p):
            return {**r, "etat": "a_chercher" if p["depot"] else "absent"}
        try:
            lu = self._lire_fichier(p, distant)
        except ValueError as x:
            return {**r, "etat": "invalide", "erreur": str(x)}
        if lu:
            r["empreinte"] = fichier.empreinte(lu)
            r["etat"] = "identique" if pl["etapes"] and r["empreinte"] == fichier.empreinte(pl) else "different"
            r["ecarts"] = fichier.ecarts(pl, lu) if r["etat"] == "different" else []
        return r

    def reprendre_fichier(self, u, cle, empreinte):
        """Valide le pipeline du dépôt et le suit. « empreinte » est celle de la version relue : une autre n'est jamais validée sans relecture."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        lu = self._lire_fichier(p)
        if not lu:
            raise ValueError(f"{fichier.NOM} est absent de la branche « {p['branche']} ».")
        if fichier.empreinte(lu) != empreinte:
            raise ValueError("Le fichier a changé depuis que tu l'as lu : relis-le.")
        self._enregistrer(u, p, self.pipeline(p["id"])["modeles"], lu, valide=True, suivi=empreinte)
        self.c.noter(u, "pipeline validé", cle, f"{len(lu['etapes'])} étape(s), depuis {fichier.NOM}")
        return self.pipeline(p["id"])

    def proposer_fichier(self, u, p):
        """Projet neuf dont le dépôt décrit déjà son pipeline : repris « à valider ». Faux s'il n'y a rien à reprendre."""
        lu = self._lire_fichier(p)
        if lu:
            self._enregistrer(u, p, [], lu, valide=False, suivi=fichier.empreinte(lu))
        return bool(lu)

    def _comparer_fichier(self, p, pl, src, branche, ecrire):
        """Le fichier du code copié est-il encore celui qui a été validé ? Le pipeline validé se joue dans tous les cas."""
        try:
            texte = fichier.charger(src)
            vu, dit = ("absent", "n'est plus dans le dépôt") if texte is None else (fichier.empreinte(self._verifier(fichier.lire(texte))), "a changé")
        except ValueError as x:
            vu, dit = "invalide", f"est illisible ({x})"
        if vu != pl["fichier"]:
            ecrire(f"{fichier.NOM} {dit} depuis sa validation : cette exécution garde le pipeline validé\n")
        if branche == p["branche"]:  # une autre branche peut essayer autre chose sans déranger personne
            vu = "" if vu == pl["fichier"] else vu
            self.b.ecrire("UPDATE pipelines SET fichier_vu = ? WHERE projet = ? AND fichier = ? AND fichier_vu != ?", vu, p["id"], pl["fichier"], vu)

    def _enregistrer(self, u, p, comp, prop, valide, suivi="", vu=""):
        self.b.ecrire("""INSERT INTO pipelines (projet, modeles, etapes, outils, artefacts, image, valide, modifie, modifie_par, fichier, fichier_vu) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                         ON CONFLICT (projet) DO UPDATE SET modeles = excluded.modeles, etapes = excluded.etapes, outils = excluded.outils,
                         artefacts = excluded.artefacts, image = excluded.image, valide = excluded.valide, modifie = excluded.modifie, modifie_par = excluded.modifie_par, fichier = excluded.fichier, fichier_vu = excluded.fichier_vu""",
                      p["id"], json.dumps(comp), json.dumps(prop["etapes"]), json.dumps(prop["outils"]), prop["artefacts"], prop.get("image", ""),
                      1 if valide else 0, int(time.time()), u["id"], suivi, vu)
        self.couper_auto(u, p)

    def couper_auto(self, u, p):
        """Ce qui s'exécute vient de changer. Le lancement automatique utilise les droits de qui l'a activé : si l'auteur du
        changement ne peut pas lancer lui-même cet environnement, l'activation est coupée et doit être redonnée."""
        for e in self.b.tous("SELECT * FROM environnements WHERE projet = ? AND (auto = 1 OR planif != '')", p["id"]):
            try:
                self.verifier_droit(u, p, e)
            except Refus:
                self.b.ecrire("UPDATE environnements SET auto = 0, planif = '', auto_erreur = ? WHERE id = ?",
                              f"Coupé : {u['nom']} a changé ce qui s'exécute sans avoir le droit de lancer cet environnement. Relis, puis réactive.", e["id"])
                self.c.noter(u, "lancement automatique coupé", f"{p['cle']}/{e['nom']}", "changement par un compte sans droit de lancement")

    # --- Environnements ---------------------------------------------------------
    def environnements(self, pid):
        liste = self.b.tous("SELECT e.*, a.nom AS agent_nom, a.type AS agent_type FROM environnements e LEFT JOIN agents a ON a.id = e.agent WHERE e.projet = ? ORDER BY e.ordre, e.id", pid)
        for e in liste:
            e["variables"] = json.loads(e["variables"])
            e["secrets"] = self.secrets.noms(pid, e["id"])
        return liste

    def environnement(self, pid, nom):
        e = self.b.un("SELECT * FROM environnements WHERE projet = ? AND nom = ?", pid, nom)
        if not e:
            raise KeyError("environnement")
        e["variables"] = json.loads(e["variables"])
        return e

    def definir_environnement(self, u, cle, d):
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        nom = str(d.get("nom", "")).strip().lower()
        if not re.match(r"^[a-z0-9][a-z0-9_-]{0,39}$", nom):
            raise ValueError("Nom d'environnement : lettres minuscules, chiffres, tiret (ex. development, recette, production).")
        variables = d.get("variables") or {}
        for k, v in variables.items():
            if not VARIABLE.match(k) or k in RESERVEES:
                raise ValueError(f"Variable « {k} » : nom invalide ou réservé.")
            if len(str(v)) > 2000:
                raise ValueError(f"Variable « {k} » trop longue.")
        agent = d.get("agent")
        if agent is not None:
            self.agent(int(agent))
        branche, cible = str(d.get("branche", "")).strip()[:200], str(d.get("cible", "")).strip()[:500]
        protege = 1 if d.get("protege") else 0
        existe = self.b.un("SELECT id, agent, branche FROM environnements WHERE projet = ? AND nom = ?", p["id"], nom)
        agent = int(agent) if agent is not None else None
        self.couper_auto(u, p)
        if existe:
            coupe = protege or agent != existe["agent"] or branche != existe["branche"]  # ce qui a été accepté a changé : à réactiver
            self.b.ecrire("UPDATE environnements SET agent = ?, branche = ?, variables = ?, cible = ?, protege = ?, auto = CASE WHEN ? THEN 0 ELSE auto END, planif = CASE WHEN ? THEN '' ELSE planif END WHERE id = ?",
                          agent, branche, json.dumps({k: str(v) for k, v in variables.items()}), cible, protege, int(bool(coupe)), int(bool(coupe)), existe["id"])
        else:
            ordre = self.b.un("SELECT COALESCE(MAX(ordre), 0) + 1 n FROM environnements WHERE projet = ?", p["id"])["n"]
            self.b.ecrire("INSERT INTO environnements (projet, nom, agent, branche, variables, cible, protege, ordre) VALUES (?,?,?,?,?,?,?,?)",
                          p["id"], nom, agent, branche, json.dumps({k: str(v) for k, v in variables.items()}), cible, protege, ordre)
        self.c.noter(u, "environnement modifié" if existe else "environnement créé", f"{cle}/{nom}", f"agent {agent}, protégé {bool(protege)}")
        return self.environnement(p["id"], nom)

    def supprimer_environnement(self, u, cle, nom):
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        e = self.environnement(p["id"], nom)
        for s in self.secrets.noms(p["id"], e["id"]):
            self.secrets.definir(p["id"], e["id"], s, None)
        self.b.ecrire("DELETE FROM environnements WHERE id = ?", e["id"])
        self.c.noter(u, "environnement supprimé", f"{cle}/{nom}")

    def definir_secret(self, u, cle, nom_env, nom, valeur):
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        e = self.environnement(p["id"], nom_env)
        if not VARIABLE.match(nom or "") or nom in RESERVEES:
            raise ValueError("Nom de secret invalide ou réservé.")
        if valeur is not None and (not str(valeur) or len(str(valeur)) > 8000):
            raise ValueError("Valeur de secret vide ou trop longue.")
        if str(valeur).startswith("hote:"):
            exiger_role(u, "admin")  # sinon un membre lirait l'environnement de la machine de SaqrFlow
        self.secrets.definir(p["id"], e["id"], nom, None if valeur is None else str(valeur))
        self.couper_auto(u, p)
        self.c.noter(u, "secret retiré" if valeur is None else "secret défini", f"{cle}/{nom_env}", nom)

    # --- Exécutions --------------------------------------------------------------
    def executions(self, pid, limite=30):
        return [self._lisible(x) for x in self.b.tous("""SELECT x.*, e.nom AS environnement_nom, u.nom AS demandeur FROM executions x
            LEFT JOIN environnements e ON e.id = x.environnement LEFT JOIN utilisateurs u ON u.id = x.demande_par
            WHERE x.projet = ? ORDER BY x.id DESC LIMIT ?""", pid, limite)]

    def execution(self, pid, i):
        x = self.b.un("""SELECT x.*, e.nom AS environnement_nom, u.nom AS demandeur FROM executions x LEFT JOIN environnements e ON e.id = x.environnement
                         LEFT JOIN utilisateurs u ON u.id = x.demande_par WHERE x.projet = ? AND x.id = ?""", pid, i)
        if not x:
            raise KeyError("exécution")
        x = self._lisible(x)
        dossier = os.path.join(self.dossier_art, str(i))
        x["artefacts"] = sorted(os.path.relpath(os.path.join(r, f), dossier).replace(os.sep, "/") for r, _, fs in os.walk(dossier) for f in fs) if os.path.isdir(dossier) else []
        x["preuves"] = [a for a in x["artefacts"] if a.startswith(PREUVES + "/")]
        x["artefacts"] = [a for a in x["artefacts"] if not a.startswith(PREUVES + "/")]
        x["prevu"] = self._prevu(x) if x["statut"] in ("en_attente", "en_cours") else None
        x["pistes"] = diagnostic.pistes(self._fin_journal(i)) if x["statut"] == "echec" else []
        return x

    def _prevu(self, x):
        """Durée habituelle, d'après les dernières réussites sur le même environnement : {total, etapes: {nom: secondes}} ou None."""
        passees = self.b.tous("SELECT debut, fin, attente, etapes FROM executions WHERE environnement = ? AND statut = 'reussi' ORDER BY id DESC LIMIT 10", x["environnement"])
        if not passees:
            return None
        durees = {}
        for e in (e for p in passees for e in json.loads(p["etapes"]) if e.get("fin")):
            durees.setdefault(e["nom"], []).append(e["fin"] - e["debut"])
        return {"total": statistics.median(p["fin"] - p["debut"] - p["attente"] for p in passees), "etapes": {k: statistics.median(v) for k, v in durees.items()}}

    def _fin_journal(self, i, taille=100_000):
        try:
            with open(os.path.join(self.dossier_exec, f"{i}.log"), "rb") as f:
                f.seek(max(0, os.fstat(f.fileno()).st_size - taille))
                return f.read().decode("utf-8", "replace")
        except FileNotFoundError:
            return ""

    def journal(self, pid, i, depuis=0):
        self.execution(pid, i)
        return self.lire_journal(os.path.join(self.dossier_exec, f"{i}.log"), depuis)

    @staticmethod
    def lire_journal(chemin, depuis):
        try:
            with open(chemin, "rb") as f:
                f.seek(max(0, depuis))
                data = f.read(2_000_000)
        except FileNotFoundError:
            return ""
        # Ne coupe pas un caractère : la page compte les octets reçus pour la lecture suivante.
        for k in range(4):
            try:
                return data[:len(data) - k].decode("utf-8")
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", "replace")

    def chemin_artefact(self, pid, i, rel, preuves=True):
        """« preuves » faux : une capture ou une trace peut montrer un secret, elle n'est pas pour un simple observateur."""
        self.execution(pid, i)
        base = os.path.realpath(os.path.join(self.dossier_art, str(i)))
        f = os.path.realpath(os.path.join(base, *rel.split("/")))
        if not f.startswith(base + os.sep) or not os.path.isfile(f):
            raise KeyError("artefact")
        if not preuves and os.path.relpath(f, base).split(os.sep)[0] == PREUVES:
            raise Refus("Les captures et traces d'un échec sont réservées aux contributeurs du projet : elles peuvent montrer un secret.")
        return f

    def tests(self, pid, i):
        """Tous les tests d'une exécution, étape par étape."""
        self.execution(pid, i)
        return bilans.lire_detail(self._detail_tests(i))

    def _detail_tests(self, i):
        return os.path.join(self.dossier_exec, f"{i}.tests.json.gz")

    def historique_tests(self, pid, limite=400):
        """Résultats par étape, du plus récent au plus ancien, y compris pour des exécutions déjà effacées."""
        return self.b.tous("SELECT execution, quand, environnement, etape, niveau, total, reussis, echecs, ignores, duree, couverture FROM bilans_tests WHERE projet = ? ORDER BY execution DESC, rowid LIMIT ?", pid, limite)

    @staticmethod
    def _lisible(x):
        x["etapes"] = json.loads(x["etapes"])
        x["tests"] = json.loads(x["tests"]) if x["tests"] else None
        x["variables"] = json.loads(x["variables"])
        x["a_approuver"] = next((e["nom"] for e in x["etapes"] if e["statut"] == "a_approuver"), "") if x["statut"] == "en_cours" else ""
        return x

    def agent_de(self, e):
        return self.agent(e["agent"]) if e["agent"] else self.b.un("SELECT * FROM agents WHERE nom = ?", self.r["pipelines"]["agent_defaut"]) or self.b.un("SELECT * FROM agents WHERE type = 'local'")

    def verifier_droit(self, u, p, e, executer=True):
        """L'utilisateur peut-il lancer cet environnement ? Renvoie l'agent qui exécutera."""
        role = exiger_projet(self.b, u, p["id"], "contributeur")
        if e["protege"] and role != "responsable":
            raise Refus(f"L'environnement « {e['nom']} » est protégé : seul un responsable du projet peut le lancer.")
        agent = self.agent_de(e)
        if executer and agent["type"] == "local" and u["role"] != "admin" and not self.r["pipelines"].get("local_pour_tous"):
            raise Refus("L'agent local exécute sur la machine de SaqrFlow : réservé aux administrateurs. Choisis un agent ssh ou docker pour cet environnement.")
        return agent

    def valider(self, u, cle, modifie):
        """Valide le pipeline proposé tel quel. « modifie » est la date de la version lue : une autre version n'est jamais validée sans relecture."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        pl = self.pipeline(p["id"])
        if not pl["etapes"]:
            raise ValueError("Ce projet n'a pas encore de pipeline.")
        if pl["modifie"] != modifie:
            raise ValueError("Le pipeline a changé depuis que tu l'as lu : relis-le.")
        self.b.ecrire("UPDATE pipelines SET valide = 1, modifie_par = ? WHERE projet = ?", u["id"], p["id"])
        self.couper_auto(u, p)
        self.c.noter(u, "pipeline validé", cle, f"{len(pl['etapes'])} étape(s), telles que proposées")

    def a_valider(self, u):
        """Pipelines proposés des projets dont l'utilisateur est responsable, avec leurs commandes."""
        return [{"cle": p["cle"], "nom": p["nom"], "modifie": pl["modifie"], "etapes": [{k: e[k] for k in ("nom", "commande", "dossier")} for e in pl["etapes"] if e["actif"]]}
                for p in self.p.visibles(u) if p["a_valider"] and p["mon_role"] == "responsable" and (pl := self.pipeline(p["id"]))]

    @staticmethod
    def _etapes_de(pl, nom_env, auto=0, branche=None):
        return [s for s in pl["etapes"] if moteur.concernee(s, nom_env, auto, branche)]

    def obstacle(self, u, p, e, pl):
        """Pourquoi cet utilisateur ne peut pas lancer cet environnement maintenant, ou chaîne vide : la page l'annonce avant le clic."""
        try:
            self._verifier_lancement(u, p, e, pl)
        except (ValueError, Refus) as x:
            return str(x)
        return ""

    def _verifier_lancement(self, u, p, e, pl, auto=0):
        """Tout ce qui empêche un lancement, sauf une exécution déjà en cours. Renvoie l'agent."""
        agent = self.verifier_droit(u, p, e)
        if not pl["etapes"]:
            raise ValueError("Ce projet n'a pas encore de pipeline : choisis un modèle dans l'onglet Pipeline.")
        if not pl["valide"]:
            raise ValueError("Le pipeline proposé n'est pas encore validé par un responsable.")
        if not agent["actif"]:
            raise ValueError(f"L'agent « {agent['nom']} » est désactivé.")
        if not p["depot"] and not self.source_locale(p):
            raise ValueError("Le projet n'a ni dépôt Git ni dossier local accessible.")
        if not self._etapes_de(pl, e["nom"], auto):
            raise ValueError(f"Aucune étape active pour « {e['nom']} ».")
        absentes = self.secrets.absentes(p["id"], e["id"])
        if absentes:
            raise ValueError(f"Variable(s) absente(s) de la machine de SaqrFlow, demandée(s) par un secret « hote: » : {', '.join(absentes)}.")
        return agent

    def _choix(self, p, e, options):
        """Ce qui change pour ce seul lancement : {branche, revision, variables, rejoue}."""
        branche, revision, rejoue = moteur.branche(options.get("branche")) or e["branche"] or p["branche"], "", None
        variables = options.get("variables") or {}
        if options.get("rejouer"):
            x = self.execution(p["id"], int(options["rejouer"]))
            if not x["revision"]:
                raise ValueError(f"L'exécution n°{x['id']} n'a pas noté de commit : elle ne peut pas être rejouée à l'identique.")
            branche, revision, rejoue = x["branche"], x["revision"], x["id"]
            if x["environnement"] == e["id"]:
                variables = {**{k: v for k, v in x["variables"].items() if k in e["variables"]}, **variables}
        if not isinstance(variables, dict):
            raise ValueError("Variables attendues : un nom et une valeur.")
        for k, v in variables.items():
            # Seuls les noms prévus par un responsable : une variable inventée (NODE_OPTIONS, BASH_ENV…) ferait exécuter autre chose.
            if k not in e["variables"]:
                raise ValueError(f"« {k} » n'est pas une variable de « {e['nom']} » : un responsable doit d'abord l'y ajouter.")
            if len(str(v)) > 2000:
                raise ValueError(f"Variable « {k} » trop longue.")
        return {"branche": branche, "revision": revision, "rejoue": rejoue, "variables": {k: str(v) for k, v in variables.items() if str(v) != e["variables"][k]}}

    def lancer(self, u, cle, nom_env, auto=0, options=None):
        """auto : 0 à la demande, 1 nouveau commit, 2 planifié. options : branche, variables, ou rejouer (n° d'une exécution dont le commit est repris)."""
        p = self.p.par_cle(cle)
        e = self.environnement(p["id"], nom_env)
        pl = self.pipeline(p["id"])
        agent = self._verifier_lancement(u, p, e, pl, auto)
        choix = self._choix(p, e, options or {})
        branche = choix["branche"]
        jouees = self._etapes_de(pl, nom_env, auto, branche)
        if not jouees:
            raise ValueError(f"Aucune étape à jouer sur « {nom_env} » pour la branche « {branche} ».")
        rang = {s["id"]: n for n, v in enumerate(moteur.vagues(pl["etapes"])) for s in v}  # même rang : jouées en même temps
        etapes = [{"id": s["id"], "nom": s["nom"], "type": s["type"], "statut": "en_attente", "vague": rang[s["id"]]} for s in jouees]
        with self.b.transaction() as t:  # deux déploiements en même temps sur une même cible se marcheraient dessus
            x = t.execute("SELECT id FROM executions WHERE environnement = ? AND statut IN ('en_attente','en_cours')", (e["id"],)).fetchone()
            if x:
                raise ValueError(f"L'exécution n°{x['id']} est déjà en cours sur « {nom_env} » : attends sa fin ou arrête-la.")
            i = t.execute("INSERT INTO executions (projet, environnement, agent, statut, etapes, branche, demande_par, cree, auto, variables, rejoue) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (p["id"], e["id"], agent["nom"], "en_attente", json.dumps(etapes), branche, u["id"], int(time.time()), int(auto), json.dumps(choix["variables"]), choix["rejoue"])).lastrowid
        self.c.noter(u, "pipeline lancé" + ("", " (nouveau commit)", " (planifié)")[int(auto)], f"{cle}/{nom_env}", f"exécution {i} sur {agent['nom']}, branche {branche}" + (f", commit de l'exécution {choix['rejoue']}" if choix["rejoue"] else ""))
        self.arrets[i] = threading.Event()
        threading.Thread(target=self._executer, args=(i, p, e, agent, pl, choix), daemon=True, name=f"execution-{i}").start()
        return self.execution(p["id"], i)

    def arreter(self, u, cle, i):
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "contributeur")
        x = self.execution(p["id"], i)
        if x["statut"] not in ("en_attente", "en_cours"):
            raise ValueError("Cette exécution est déjà terminée.")
        self.arrets.setdefault(i, threading.Event()).set()
        self.c.noter(u, "exécution arrêtée", f"{cle}#{i}")

    def repondre(self, u, cle, i, accord):
        """Accord ou refus d'un responsable pour l'étape qui l'attend."""
        p = self.p.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        x = self.execution(p["id"], i)
        boite = self.accords.get(i)
        if not boite or not x["a_approuver"]:
            raise ValueError("Cette exécution n'attend pas d'accord.")
        try:
            boite.put_nowait((bool(accord), u["nom"]))
        except queue.Full:
            raise ValueError("Une réponse a déjà été donnée.") from None
        self.c.noter(u, "étape acceptée" if accord else "étape refusée", f"{cle}#{i}", x["a_approuver"])

    def changements(self, pid, i):
        """Commits arrivés depuis la dernière réussite sur le même environnement, lus dans le dossier local ; None si on ne peut pas le savoir."""
        x = self.execution(pid, i)
        avant = self.b.un("SELECT id, revision FROM executions WHERE environnement = ? AND id < ? AND statut = 'reussi' AND revision != '' ORDER BY id DESC LIMIT 1", x["environnement"], i)
        dossier = self.source_locale(self.b.un("SELECT * FROM projets WHERE id = ?", pid))
        if not avant or not x["revision"] or not dossier:
            return None
        git, entre = decouverte.lecteur_git(dossier), f"{avant['revision']}...{x['revision']}"
        compte = git("rev-list", "--left-right", "--count", entre).split()
        if len(compte) != 2:
            return None  # commit absent du dossier : branche supprimée, historique réécrit…
        lignes = git("log", "--format=%h%x1f%an%x1f%s", "-n", "20", f"{avant['revision']}..{x['revision']}").splitlines()
        return {"depuis": avant["id"], "retires": int(compte[0]), "total": int(compte[1]),
                "commits": [dict(zip(("commit", "auteur", "titre"), y.split("\x1f", 2), strict=True)) for y in lignes]}

    def parcours(self, p):
        """Où en est chaque version : les environnements dans l'ordre, le commit de leur dernière réussite, et ce qui les sépare de leur branche et du précédent."""
        dossier = self.source_locale(p)
        git = decouverte.lecteur_git(dossier) if dossier else lambda *_: ""

        def manquants(ici, la):
            """Commits de « la » absents de « ici » ; None si on ne peut pas le savoir."""
            n = git("rev-list", "--count", f"{ici}..{la}") if ici and la else ""
            return int(n) if n.isdecimal() else None
        sortie, avant = [], None
        for e in self.environnements(p["id"]):
            branche = e["branche"] or p["branche"]
            derniere = self.b.un("SELECT id, statut, cree FROM executions WHERE environnement = ? ORDER BY id DESC LIMIT 1", e["id"])
            bonne = self.b.un("SELECT id, revision, branche, fin FROM executions WHERE environnement = ? AND statut = 'reussi' AND revision != '' ORDER BY id DESC LIMIT 1", e["id"])
            rev = bonne["revision"] if bonne else ""
            x = {"nom": e["nom"], "branche": branche, "protege": bool(e["protege"]), "auto": bool(e["auto"]), "planif": e["planif"], "derniere": derniere, "bonne": bonne,
                 "titre": git("log", "-1", "--format=%s", rev)[:200] if rev else "", "retard": manquants(rev, git("rev-parse", "--verify", "--quiet", f"refs/heads/{branche}^{{commit}}")), "a_livrer": None}
            if avant and avant["bonne"]["revision"] != rev:
                n = manquants(rev, avant["bonne"]["revision"])
                if n != 0:  # zéro : cet environnement est déjà plus récent que le précédent
                    x["a_livrer"] = {"de": avant["nom"], "execution": avant["bonne"]["id"], "revision": avant["bonne"]["revision"], "commits": n}
            sortie.append(x)
            avant = x if bonne else avant
        return sortie

    def tests_suivis(self, pid):
        return moteur.tests_suivis(self.executions(pid, 50))

    def _reprendre(self):
        """Au démarrage, une exécution restée « en cours » a été coupée par l'arrêt de SaqrFlow."""
        for x in self.b.tous("SELECT id, etapes FROM executions WHERE statut IN ('en_attente','en_cours')"):
            etats, t = json.loads(x["etapes"]), int(time.time())
            _clore(etats, t)
            self.b.ecrire("UPDATE executions SET statut = 'annule', fin = ?, erreur = 'Interrompue par un arrêt de SaqrFlow.', etapes = ? WHERE id = ?", t, json.dumps(etats), x["id"])

    def _copie(self, p, branche, dossier, optionnel=False, revision=""):
        return _Copie(p, branche, dossier or tempfile.mkdtemp(prefix="saqrflow-", dir=self.dossier_travail), self.source_locale(p), optionnel, revision)

    def _executer(self, i, p, e, agent, pl, choix):
        arret, branche = self.arrets[i], choix["branche"]
        log_chemin = os.path.join(self.dossier_exec, f"{i}.log")
        secrets = self.secrets.valeurs(p["id"], e["id"])
        valeurs_secretes = list(secrets.values())
        etats = json.loads(self.b.un("SELECT etapes FROM executions WHERE id = ?", i)["etapes"])
        par_id, verrou = {et["id"]: et for et in etats}, threading.RLock()  # des étapes simultanées écrivent le même état
        travail = os.path.join(self.dossier_travail, str(i))
        with open(log_chemin, "a", encoding="utf-8") as log:
            def ecrire(t):
                with verrou:
                    log.write(masquer(t, valeurs_secretes))
                    log.flush()
                self.nouvelles_lignes()

            def maj(**k):
                with verrou:
                    k.setdefault("etapes", json.dumps(etats))
                    self.b.ecrire(f"UPDATE executions SET {', '.join(x + ' = ?' for x in k)} WHERE id = ?", *k.values(), i)  # noqa: S608 - colonnes fixes

            def changer(et, **k):
                with verrou:
                    et.update(k)
                    maj()

            ecrire(f"Exécution n°{i} : projet {p['nom']}, environnement {e['nom']}, agent {agent['nom']} ({agent['type']}), branche {branche}\n")
            if choix["rejoue"]:
                ecrire(f"Reprend le commit de l'exécution n°{choix['rejoue']}, avec le pipeline actuel\n")
            if choix["variables"]:
                ecrire(f"Variables changées pour ce lancement : {', '.join(f'{k}={v}' for k, v in choix['variables'].items())}\n")
            ecartees = [s["nom"] for s in pl["etapes"] if s["id"] not in par_id and s["actif"] and (not s["environnements"] or e["nom"] in s["environnements"])]
            if ecartees:
                ecrire(f"Étapes non jouées pour cette branche ou ce déclencheur : {', '.join(ecartees)}\n")
            session, place, statut, erreur = None, False, "reussi", ""
            try:
                place = self._attendre_place(arret, ecrire)
                maj(statut="en_cours", debut=int(time.time()))
                with self._copie(p, branche, travail, revision=choix["revision"]) as (src, revision):
                    maj(revision=revision)
                    ecrire(f"Révision {revision[:12] or 'inconnue'}\n")
                    if pl["fichier"] and not choix["rejoue"]:
                        self._comparer_fichier(p, pl, src, branche, ecrire)
                    images = [s["image"] for s in pl["etapes"] if s.get("image") and s["id"] in par_id]
                    if images and agent["type"] != "docker":
                        ecrire("Images Docker des étapes ignorées : cet agent n'est pas de type Docker\n")
                    session = ag.Session(agent, src, f"{p['cle']}-{i}", pl.get("image", ""), images=images)
                    session.preparer(ecrire)
                    session.marquer()
                    env = {**e["variables"], **choix["variables"], **secrets, "SAQRFLOW_ENV": e["nom"], "SAQRFLOW_CIBLE": e["cible"], "SAQRFLOW_REVISION": revision,
                           "SAQRFLOW_PROJET": p["cle"], "SAQRFLOW_BRANCHE": branche, "SAQRFLOW_EXECUTION": str(i)}
                    course = _Course(i, session, env, ecrire, changer, arret, lambda t: masquer(t, valeurs_secretes))
                    collecte = bilans.Collecte(session, pl["etapes"], course.masquer, ecrire)
                    for vague in moteur.vagues(pl["etapes"]):
                        vague = [(s, par_id[s["id"]]) for s in vague if s["id"] in par_id]
                        # Après un échec, seules les étapes « toujours » se jouent encore ; après un arrêt demandé, plus aucune.
                        jouees = vague if statut == "reussi" else [] if arret.is_set() else [(s, et) for s, et in vague if s.get("toujours")]
                        for _s, et in vague:
                            if not any(et is y for _, y in jouees):
                                et["statut"] = "ignoree"
                        if not jouees:
                            continue
                        if arret.is_set():  # arrêt demandé pendant la copie ou entre deux étapes : jamais une réussite
                            raise _Arretee
                        if jouees[0][0].get("approbation"):
                            self.places.release()  # la place sert à d'autres pendant l'attente
                            place = False
                            debut_attente = time.time()
                            self.prevenir(f"Accord attendu : {p['nom']}", f"« {jouees[0][0]['nom']} » sur {e['nom']} attend ta réponse.", f"#projet/{p['cle']}/executions/{i}")
                            refus = self._attendre_accord(course, *jouees[0])
                            course.attente += time.time() - debut_attente
                            maj(attente=int(course.attente))
                            if refus:
                                statut, erreur = "annule", refus
                                for _s, et in jouees:
                                    et["statut"] = "ignoree"
                                continue
                            place = self._attendre_place(arret, ecrire)
                        course.journaux.clear()
                        causes = [f"Étape « {s['nom']} » : code {code}" for s, code in self._vague(course, jouees)] + self._controler_tests(course, collecte, jouees)
                        if causes and statut == "reussi":
                            statut = "annule" if arret.is_set() else "echec"
                            erreur = "Arrêtée à la demande." if arret.is_set() else " ; ".join(causes)
                    tests = collecte.resume()
                    if tests:
                        collecte.ecrire_detail(self._detail_tests(i))
                        maj(tests=json.dumps(tests))
                        ecrire(f"\nTests : {tests['total']} joué(s), {tests['echecs']} en échec, {tests['ignores']} ignoré(s)\n")
                    self._garder_bilan(i, p, e, pl, (tests or {}).get("etapes", []), collecte.couverts)
                    if statut == "reussi" and pl.get("artefacts"):
                        trouves = session.recuperer(pl["artefacts"], os.path.join(self.dossier_art, str(i)), ecrire)
                        ecrire(f"\nArtefacts : {len(trouves)} fichier(s)\n")
            except _Arretee:
                statut, erreur = "annule", "Arrêtée à la demande."
            except Exception as x:  # noqa: BLE001 - une exécution ne doit jamais tuer le serveur
                statut, erreur = "echec", masquer(str(x), valeurs_secretes)[:500]
                ecrire(f"\nErreur : {erreur}\n")
            finally:
                if session:
                    session.nettoyer()
                shutil.rmtree(travail, ignore_errors=True)
                if place:
                    self.places.release()
                _clore(etats, int(time.time()))
                maj(statut=statut, fin=int(time.time()), erreur=erreur)
                ecrire(f"\nRésultat : {RESULTATS.get(statut, statut)}\n")
                self._annoncer(i, p, e, statut, erreur)
                self.arrets.pop(i, None)
                self._elaguer(p["id"])
                self.b.fermer()

    def _annoncer(self, i, p, e, statut, erreur):
        """Un échec, ou la première réussite après un échec. Une suite de réussites ne dérange personne."""
        avant = self.b.un("SELECT statut FROM executions WHERE environnement = ? AND id < ? AND statut IN ('reussi','echec') ORDER BY id DESC LIMIT 1", e["id"], i)
        if statut == "echec":
            self.prevenir(f"Échec : {p['nom']}", f"{e['nom']}, exécution n°{i}. {erreur}", f"#projet/{p['cle']}/executions/{i}", urgent=True)
        elif statut == "reussi" and avant and avant["statut"] == "echec":
            self.prevenir(f"De nouveau au vert : {p['nom']}", f"{e['nom']}, exécution n°{i}.", f"#projet/{p['cle']}/executions/{i}")

    def _attendre_place(self, arret, ecrire):
        if not self.places.acquire(timeout=1):
            ecrire("En attente d'une place libre…\n")
            while not self.places.acquire(timeout=1):
                if arret.is_set():
                    raise _Arretee
        return True

    def _attendre_accord(self, course, s, et):
        """Attend la réponse d'un responsable. Renvoie la raison de ne pas continuer, ou une chaîne vide."""
        boite = self.accords[course.i] = queue.Queue(1)
        try:
            course.changer(et, statut="a_approuver", demande=int(time.time()))
            course.ecrire(f"\nEn attente de l'accord d'un responsable pour « {s['nom']} »\n")
            limite = time.monotonic() + moteur.ACCORD_HEURES * 3600
            while True:
                try:
                    accord, qui = boite.get(timeout=0.5)
                    break
                except queue.Empty:
                    if course.arret.is_set():
                        raise _Arretee from None
                    if time.monotonic() > limite:
                        course.ecrire("Aucune réponse : exécution annulée\n")
                        return f"« {s['nom']} » : aucun accord après {moteur.ACCORD_HEURES} h."
        finally:
            self.accords.pop(course.i, None)
        course.ecrire(f"{'Accord donné' if accord else 'Refus'} par {qui}\n")
        course.changer(et, statut="en_attente", accord=qui if accord else "")
        return "" if accord else f"« {s['nom']} » refusée par {qui}."

    def _vague(self, course, jouees):
        """Joue les étapes d'une vague, en même temps s'il y en a plusieurs. Renvoie les échecs qui comptent : [(étape, code)]."""
        sorties, codes, erreurs = moteur.Sorties(len(jouees), course.ecrire, self.dossier_travail, course.masquer), [0] * len(jouees), []

        def jouer(k):
            s, et = jouees[k]
            try:
                codes[k] = self._jouer(course, s, et, lambda t: sorties.ecrire(k, t))
            except Exception as x:  # noqa: BLE001 - remontée au fil de l'exécution, une fois les autres étapes finies
                erreurs.append(x)
            finally:
                sorties.finir(k)
        try:
            if len(jouees) == 1:
                jouer(0)
            else:
                course.ecrire(f"\n{len(jouees)} étapes en même temps ; leurs journaux se suivent\n")

                def a_part(k):
                    try:
                        jouer(k)
                    finally:
                        self.b.fermer()  # connexion propre à ce fil
                fils = [threading.Thread(target=a_part, args=(k,), daemon=True, name=f"execution-{course.i}-{k}") for k in range(len(jouees))]
                for f in fils:
                    f.start()
                for f in fils:
                    f.join()
        finally:
            sorties.fermer()
        if erreurs:
            raise erreurs[0]
        return [(s, code) for (s, _et), code in zip(jouees, codes, strict=True) if code and (course.arret.is_set() or not s.get("facultative"))]

    def _controler_tests(self, course, collecte, jouees):
        """Rattache les résultats aux étapes de la vague, applique « tests exigés » et la couverture minimale, et garde les preuves des échecs. Renvoie les échecs ajoutés."""
        resumes, causes = collecte.relever([s for s, _et in jouees], course.journaux), []
        couverts = collecte.couvrir([s for s, _et in jouees])
        for s, et in jouees:
            r, c = resumes.get(s["id"]), couverts.get(s["id"])
            if c:
                course.changer(et, couverture=c)
                course.ecrire(f"\nCouverture de « {s['nom']} » : {c['taux']} % ({c['couvertes']} lignes sur {c['lignes']})\n")
            if r:
                course.changer(et, tests={k: r[k] for k in bilans.COMPTES})
            refus, exige = "", "des tests réussis"
            if et["statut"] == "reussi" and not course.arret.is_set():
                refus = bilans.refus(s, r)
                if not refus:
                    refus, exige = couverture.refus(s, c), "une couverture suffisante"
            if refus:
                course.changer(et, statut="echec", raison=refus, **({"toleree": True} if s.get("facultative") else {}))
                course.ecrire(f"\n« {s['nom']} » exige {exige} : {refus}\n")
                if not s.get("facultative"):
                    causes.append(f"Étape « {s['nom']} » : {refus}")
            if et["statut"] == "echec" and s.get("preuves"):
                n = collecte.session.preuves(resultats.expressions(s["preuves"], s["dossier"]), os.path.join(self.dossier_art, str(course.i), PREUVES, s["id"]))
                course.ecrire(f"\nPreuves de « {s['nom']} » : {n} fichier(s) gardé(s). Les secrets n'y sont pas masqués\n")
        return causes

    def _garder_bilan(self, i, p, e, pl, par_etape, couverts):
        maintenant, vide = int(time.time()), dict.fromkeys(bilans.COMPTES, 0)
        testees = {b["id"] for b in par_etape}
        for b in par_etape + [{**vide, "id": s["id"], "nom": s["nom"], "niveau": s.get("niveau", "")} for s in pl["etapes"] if s["id"] in couverts and s["id"] not in testees]:
            self.b.ecrire("INSERT INTO bilans_tests (projet, execution, quand, environnement, etape, niveau, total, reussis, echecs, ignores, duree, couverture) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          p["id"], i, maintenant, e["nom"], b["nom"], b["niveau"], *(b[k] for k in bilans.COMPTES), couverts.get(b["id"], {}).get("taux"))
        self.b.ecrire("DELETE FROM bilans_tests WHERE projet = ? AND quand < ?", p["id"], maintenant - int(self.r["pipelines"]["tests_jours"]) * 86400)

    def _jouer(self, course, s, et, ecrire):
        """Une étape et ses nouveaux essais. Renvoie le dernier code de sortie."""
        essais, delai = s.get("essais", 1), int(s.get("delai_min") or self.r["pipelines"]["delai_etape_min"]) * 60
        course.changer(et, statut="en_cours", debut=int(time.time()))
        ecrire(f"\n▶ {s['nom']}{' (dossier ' + s['dossier'] + ')' if s['dossier'] else ''}\n$ {s['commande']}\n")
        suivre = resultats.CARGO_TEST.search(s["commande"])
        for n in range(1, essais + 1):
            lignes = course.journaux[s["id"]] = []

            def dire(t, lignes=lignes):
                ecrire(t)
                if suivre and len(lignes) < bilans.DETAIL and t.startswith("test "):
                    lignes.append(t)
            if n > 1:
                ecrire(f"\nNouvel essai dans {moteur.PAUSE_ESSAI} s ({n} sur {essais}) : le précédent a fini avec le code {code}\n")
                if course.arret.wait(moteur.PAUSE_ESSAI):
                    break
                course.changer(et, essai=n)
            code = self._etape(course.session, s, course.env, dire, course.arret, delai)
            if code == 0 or course.arret.is_set():
                break
        fin, arretee = int(time.time()), course.arret.is_set()
        course.changer(et, fin=fin, code=code, statut="reussi" if code == 0 else "annulee" if arretee else "echec", **({"toleree": True} if code and not arretee and s.get("facultative") else {}))
        ecrire(f"◀ {s['nom']} : {'réussi' if code == 0 else 'code ' + str(code)} en {fin - et['debut']} s\n")
        return code

    def _etape(self, session, s, env, ecrire, arret, delai):
        argv, entree, environ, cwd = session.commande(s["commande"], s["dossier"], env, s.get("image", ""))
        try:
            proc = subprocess.Popen(argv, cwd=cwd, env=environ, stdin=subprocess.PIPE if entree else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1,
                                    start_new_session=os.name != "nt")
        except OSError as x:
            ecrire(f"Impossible de lancer la commande : {x}\n")
            return 127
        if entree:
            proc.stdin.write(entree)
            proc.stdin.close()
        debut, coupee = time.time(), False
        fin_lecture = threading.Event()

        def lire():
            with proc.stdout:  # le fil de lecture possède la sortie et la ferme
                for ligne in proc.stdout:
                    ecrire(ligne)
            fin_lecture.set()
        threading.Thread(target=lire, daemon=True).start()
        while proc.poll() is None:
            if arret.is_set() or time.time() - debut > delai:
                if not arret.is_set():
                    ecrire(f"\nDélai de {delai // 60} min dépassé : étape arrêtée.\n")
                if session.a["type"] == "ssh":
                    ecrire("La connexion SSH est coupée ; une commande déjà lancée sur la machine distante peut continuer.\n")
                _tuer(proc)
                coupee = True
                break
            time.sleep(0.3)
        proc.wait()
        fin_lecture.wait(5)
        # Une commande coupée peut sortir avec le code 0 si elle gère l'arrêt proprement : ce n'est pas une réussite.
        return proc.returncode or (124 if coupee else 0)

    def _elaguer(self, pid):
        garder = int(self.r["pipelines"]["executions_gardees"])
        for x in self.b.tous("SELECT id FROM executions WHERE projet = ? AND statut NOT IN ('en_attente','en_cours') ORDER BY id DESC LIMIT -1 OFFSET ?", pid, garder):
            shutil.rmtree(os.path.join(self.dossier_art, str(x["id"])), ignore_errors=True)
            for f in (os.path.join(self.dossier_exec, f"{x['id']}.log"), self._detail_tests(x["id"])):
                with contextlib.suppress(FileNotFoundError):
                    os.remove(f)
            self.b.ecrire("DELETE FROM executions WHERE id = ?", x["id"])


class _Course:
    """Ce que partagent les étapes d'une exécution."""

    def __init__(self, i, session, env, ecrire, changer, arret, masquer):
        self.i, self.session, self.env, self.ecrire, self.changer, self.arret, self.masquer = i, session, env, ecrire, changer, arret, masquer
        self.journaux = {}  # id d'étape : lignes de résultats lues dans la sortie, pour un outil sans rapport
        self.attente = 0.0  # secondes passées à attendre des accords


def _clore(etats, t):
    """Une exécution finie n'a plus d'étape en cours ou en attente."""
    for et in etats:
        if et["statut"] == "en_cours":
            et.update(statut="annulee", fin=t)
        elif et["statut"] in ("en_attente", "a_approuver"):
            et["statut"] = "ignoree"


class _Arretee(Exception):
    """Exécution arrêtée à la demande avant ou entre deux étapes."""


def _tuer(proc, delai=10):
    """Arrête l'étape et tous ses processus enfants (groupe de processus, ou arbre sous Windows)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(10)
        return
    with contextlib.suppress(OSError):
        os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(delai)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(5)


def _dossier(d):
    d = str(d or "").strip().strip("/").replace("\\", "/")
    if d and (".." in d.split("/") or not re.match(r"^[A-Za-z0-9._/ -]{1,200}$", d)):
        raise ValueError("Dossier d'étape invalide.")
    return d


class _Copie:
    """Copie de travail à la branche voulue : clone du dossier local s'il est accessible (fichiers suivis par Git), sinon du dépôt distant."""

    def __init__(self, p, branche, dossier, locale, optionnel, revision=""):
        self.p, self.branche, self.dossier, self.locale, self.optionnel, self.revision = p, branche, dossier, locale, optionnel, revision

    def __enter__(self):
        # Si la copie échoue, __exit__ n'est pas appelé : on range le dossier de travail ici.
        try:
            return self._preparer()
        except BaseException:
            shutil.rmtree(self.dossier, ignore_errors=True)
            raise

    def _preparer(self):
        src = os.path.join(self.dossier, "src")
        origine = self.locale or self.p["depot"]  # dossier local d'abord : ni réseau ni accès distant nécessaires
        if not origine:
            if self.optionnel:
                return "", ""
            raise ValueError("Le projet n'a ni dépôt Git ni dossier local accessible.")
        sous = ""
        if self.locale:  # un sous-dossier ou une copie de travail (worktree) appartient aussi à un dépôt : mêmes règles
            locale = os.path.realpath(self.locale)
            origine = decouverte.racine_depot(locale)
            sous = os.path.relpath(locale, origine) if origine and locale != origine else ""
        if not origine:
            shutil.copytree(self.locale, src, ignore=shutil.ignore_patterns(".git", "node_modules", "target", ".venv", "dist", "build"))
            return src, ""
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        confiance = []
        if os.path.isdir(origine):
            # Dossier choisi et validé par un administrateur : Git l'accepte même s'il appartient à un autre utilisateur
            # du système (volume Docker, dossier partagé). L'exception vaut pour ce dossier et cette commande seulement ;
            # elle est donnée à upload-pack, car Git ne transmet pas les options -c au processus qui lit la source.
            chemin = os.path.abspath(origine)
            options = " ".join(f"-c {shlex.quote('safe.directory=' + x)}" for x in (chemin, os.path.join(chemin, ".git")))
            if self.revision:  # un commit précis, même s'il n'est plus en tête d'une branche
                options += " -c uploadpack.allowAnySHA1InWant=true"
            confiance = ["--upload-pack", f"git {options} upload-pack"]
            origine = pathlib.Path(chemin).as_uri()  # en file:// pour que --depth s'applique
        if self.revision:
            self._commit_precis(src, origine, confiance, env)
            return self._resultat(src, sous)
        r = subprocess.run(["git", "clone", *confiance, "--quiet", "--depth", "1", "--branch", self.branche, "--", origine, src],
                           check=False, capture_output=True, text=True, timeout=1800, env=env)
        if r.returncode:
            if self.optionnel:
                return "", ""
            lignes = [x for x in r.stderr.splitlines() if x.startswith(("fatal:", "error:"))] or r.stderr.strip().splitlines()[-3:]
            raise RuntimeError(f"git clone de la branche « {self.branche} » impossible : {' '.join(lignes)[:300]}")
        return self._resultat(src, sous)

    def _commit_precis(self, src, origine, confiance, env):
        for cmd in (["git", "init", "--quiet", src], ["git", "-C", src, "fetch", *confiance, "--quiet", "--depth", "1", "--", origine, self.revision],
                    ["git", "-C", src, "checkout", "--quiet", "--detach", "FETCH_HEAD"]):
            r = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=1800, env=env)
            if r.returncode:
                raise RuntimeError(f"Commit {self.revision[:12]} introuvable dans le code du projet : {(r.stderr.strip().splitlines() or ['sans détail'])[-1][:300]}")

    def _resultat(self, src, sous):
        if not os.path.isdir(os.path.join(src, sous)):
            raise RuntimeError(f"Le dossier « {sous} » n'est pas suivi par Git sur la branche « {self.branche} ».")
        rev = subprocess.run(["git", "-C", src, "rev-parse", "HEAD"], check=False, capture_output=True, text=True, timeout=60).stdout.strip()
        return os.path.join(src, sous) if sous else src, rev

    def __exit__(self, *_):
        shutil.rmtree(self.dossier, ignore_errors=True)
