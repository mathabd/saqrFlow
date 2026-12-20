"""API de SaqrFlow sous /api/sf/. Toute permission est vérifiée ici ou dans les modules métier, jamais par la page seule."""
import json
import os
import time
import urllib.parse

from . import VERSION, decouverte, importer, modeles
from . import agents as ag
from .automatique import Automatique, variables_attendues
from .base import Base
from .comptes import Comptes, NonConnecte, Refus, exiger_projet, exiger_role, role_projet
from .demarrage import Demarrages
from .direct import Direct
from .notifications import Notifications
from .pipelines import Pipelines
from .projets import Projets
from .suivi_github import SuiviGitHub

COOKIE = "saqrflow"
DEPOT = decouverte.DEPOT


class Reponse:
    def __init__(self, code=200, corps=None, type_="application/json; charset=utf-8", entetes=None):
        self.code, self.corps, self.type, self.entetes = code, corps, type_, entetes or {}


class App:
    def __init__(self, reglages, reprise=True):
        self.r = reglages
        os.makedirs(reglages["donnees"], exist_ok=True)
        self.base = Base(os.path.join(reglages["donnees"], "saqrflow.db"))
        self.direct = Direct()
        self.base.signaler = self.direct.signaler
        self.comptes = Comptes(self.base, int(reglages["serveur"]["session_heures"]))
        self.projets = Projets(self.base, self.comptes, reglages)
        self.pipelines = Pipelines(self.base, self.comptes, self.projets, reglages, reprise)
        self.notifications = Notifications(self.base, self.comptes, reglages)
        self.pipelines.prevenir, self.pipelines.nouvelles_lignes = self.notifications.prevenir, lambda: self.direct.signaler("journal")
        self.local = Demarrages(self.base, self.comptes, self.projets, self.pipelines, reglages)
        self.github = SuiviGitHub(self.base, self.comptes, reglages)
        self.projets.valider_dossier = self.valider_dossier
        self.auto = Automatique(self)

    # --- Utilitaires -------------------------------------------------------------
    def utilisateur(self, jeton):
        return self.comptes.session(jeton)

    def cookie(self, jeton, duree):
        plus = "; Secure" if self.r["serveur"]["https"] else ""
        return f"{COOKIE}={jeton}; Path=/; HttpOnly; SameSite=Strict; Max-Age={duree}{plus}"

    def dossier_permis(self, u, d):
        """Un dossier local du serveur : administrateur, ou membre dans l'espace de projets configuré."""
        chemin = os.path.realpath(os.path.expanduser(d))
        espace = self.r["projets"]["espace"]
        if u["role"] != "admin":
            if not espace:
                raise Refus("Seul un administrateur peut choisir un dossier de la machine (aucun espace de projets n'est configuré).")
            base = os.path.realpath(os.path.expanduser(espace))
            if chemin != base and not chemin.startswith(base + os.sep):
                raise Refus(f"Le dossier doit être dans l'espace de projets ({espace}).")
        if not os.path.isdir(chemin):
            raise ValueError("Ce dossier n'existe pas sur la machine de SaqrFlow.")
        return chemin

    def valider_dossier(self, u, d):
        """Le dossier d'un projet : permis, et qui n'en contient pas d'autres."""
        if not d:
            return ""
        chemin = self.dossier_permis(u, d)
        if not decouverte.dans_un_depot(chemin):
            depots = [p["chemin"] for p in decouverte.chercher(chemin)[0] if p["git"]]
            if depots:
                raise ValueError(f"Ce dossier contient plusieurs projets : utilise « Un dossier de projets », ou choisis-en un seul, par exemple {depots[0]}")
        return chemin

    def analyser_dossier(self, u, d):
        exiger_role(u, "membre")
        if not d.strip():
            raise ValueError("Indique un dossier.")
        return decouverte.analyser(self.dossier_permis(u, d.strip()), importer.connus(self))

    def valider_depot(self, u, depot):
        if not depot:
            return ""
        if DEPOT.match(depot):
            return depot
        if u["role"] == "admin":
            return depot  # chemin ou file:// : réservé à un administrateur
        raise Refus("Adresse de dépôt attendue : https://…, ssh://… ou git@… .")

    def dossiers_locaux(self, u):
        exiger_role(u, "membre")
        e = self.r["projets"]["espace"]
        if not e:
            return {"espace": "", "dossiers": []}
        base = os.path.expanduser(e)
        noms = [n for n in decouverte.sous_dossiers(base) if decouverte.est_depot(os.path.join(base, n))]
        deja = {os.path.realpath(p["dossier"]) for p in self.base.tous("SELECT dossier FROM projets WHERE dossier != '' AND archive = 0")}
        return {"espace": e, "dossiers": [{"nom": n, "chemin": os.path.join(base, n), "importe": os.path.realpath(os.path.join(base, n)) in deja} for n in noms]}

    def vols(self, u):
        """Exécutions en attente et en cours visibles par la personne, et leurs derniers résultats par projet : la volière du menu."""
        l = self.base.tous("""SELECT x.id, x.statut, x.cree, x.debut, x.branche, x.etapes, p.id AS n, p.cle, p.nom AS projet, e.nom AS environnement
            FROM executions x JOIN projets p ON p.id = x.projet LEFT JOIN environnements e ON e.id = x.environnement
            WHERE x.statut IN ('en_attente', 'en_cours') ORDER BY x.id""")
        l = [x for x in l if role_projet(self.base, u, x["n"])]
        passes = {x["cle"]: self.base.tous("SELECT statut, debut, fin FROM executions WHERE projet = ? AND fin IS NOT NULL ORDER BY id DESC LIMIT 12", x["n"]) for x in l}
        for x in l:
            etapes = json.loads(x.pop("etapes") or "[]")
            x.update(etapes=len(etapes), faites=sum(1 for e in etapes if e.get("fin")))
            x.pop("n")
        return {"vols": l, "passes": passes}

    # --- Routage -----------------------------------------------------------------------
    def traiter(self, methode, chemin, jeton, corps_brut, adresse, local):
        """Point d'entrée HTTP. corps_brut : octets (POST) ou None. Renvoie une Reponse."""
        try:
            morceaux = [urllib.parse.unquote(x) for x in chemin.split("?")[0].split("/") if x][2:]  # après /api/sf
            requete = urllib.parse.parse_qs(chemin.split("?", 1)[1]) if "?" in chemin else {}
            corps = json.loads(corps_brut) if corps_brut else {}
            if not isinstance(corps, dict):
                raise ValueError("corps JSON attendu")
            return self._router(methode, morceaux, requete, corps, jeton, adresse, local)
        except NonConnecte as e:
            return Reponse(401, {"erreur": str(e), "connexion": True})
        except Refus as e:
            return Reponse(403, {"erreur": str(e)})
        except KeyError as e:
            return Reponse(404, {"erreur": f"{e.args[0] if e.args else 'élément'} introuvable"})
        except (ValueError, TypeError) as e:
            return Reponse(400, {"erreur": str(e)})
        except RuntimeError as e:
            return Reponse(502, {"erreur": str(e)[:300]})

    def _router(self, m, c, q, d, jeton, adresse, local):
        # Sans session
        if c == ["session"] and m == "GET":
            try:
                u = self.utilisateur(jeton)
            except NonConnecte:
                u = None
            return Reponse(200, {"utilisateur": u, "premier": self.comptes.vide(), "version": VERSION, "premier_permis": local})
        if c == ["premier-compte"] and m == "POST":
            if not self.comptes.vide():
                raise Refus("Le premier compte existe déjà.")
            if not local:
                raise Refus("Le premier compte se crée depuis la machine de SaqrFlow (http://127.0.0.1), ou avec « python -m saqrflow premier-compte ».")
            self.comptes.creer(d.get("identifiant", ""), d.get("nom", ""), d.get("mot", ""), "admin")
            return self._connexion(d, adresse)
        if c == ["connexion"] and m == "POST":
            return self._connexion(d, adresse)
        if c == ["deconnexion"] and m == "POST":
            self.comptes.deconnecter(jeton)
            return Reponse(200, {"ok": True}, entetes={"Set-Cookie": self.cookie("", 0)})

        u = self.utilisateur(jeton)
        if c == ["mot-de-passe"] and m == "POST":
            from .comptes import verifier_mot
            stocke = self.base.un("SELECT mot_de_passe FROM utilisateurs WHERE id = ?", u["id"])["mot_de_passe"]
            if not verifier_mot(d.get("actuel", ""), stocke):
                raise Refus("Mot de passe actuel incorrect.")
            self.comptes.changer_mot(u["id"], d.get("nouveau", ""), u)
            jeton2, _ = self.comptes.connecter(u["identifiant"], d.get("nouveau", ""), adresse)
            return Reponse(200, {"ok": True}, entetes={"Set-Cookie": self.cookie(jeton2, self.comptes.duree)})

        if c == ["profil"] and m == "GET":
            return Reponse(200, {**u, "sessions": self.comptes.sessions(u["id"])})
        if c == ["profil"] and m == "POST":
            nom = str(d.get("nom", "")).strip()
            if not nom:
                raise ValueError("Le nom ne peut pas être vide.")
            return Reponse(200, self.comptes.modifier(u["id"], u, nom=nom))
        if c == ["profil", "autres-sessions"] and m == "POST":
            self.comptes.fermer_autres(u, jeton)
            return Reponse(200, {"ok": True})

        # Administration
        if c[:1] == ["comptes"]:
            exiger_role(u, "admin")
            if c == ["comptes"] and m == "GET":
                return Reponse(200, self.comptes.liste())
            if c == ["comptes"] and m == "POST":
                i = self.comptes.creer(d.get("identifiant", ""), d.get("nom", ""), d.get("mot", ""), d.get("role", "membre"), u)
                return Reponse(200, self.comptes.un(i))
            if len(c) == 2 and m == "POST":
                return Reponse(200, self.comptes.modifier(int(c[1]), u, d.get("role"), d.get("statut"), d.get("nom")))
            if len(c) == 3 and c[2] == "mot-de-passe" and m == "POST":
                self.comptes.changer_mot(int(c[1]), d.get("mot", ""), u)
                return Reponse(200, {"ok": True})
        if c == ["journal"] and m == "GET":
            exiger_role(u, "admin")
            return Reponse(200, self.comptes.journal(int(q.get("limite", ["300"])[0])))
        if c == ["notifications"]:
            exiger_role(u, "admin")
            if m == "POST":
                if not isinstance(d.get("active"), bool):
                    raise ValueError("Réponse attendue : active, vrai ou faux.")
                return Reponse(200, self.notifications.regler(u, d["active"]))
            return Reponse(200, self.notifications.etat())
        if c == ["notifications", "essayer"] and m == "POST":
            self.notifications.essayer(u)
            return Reponse(200, {"ok": True})
        if c == ["utilisateurs"] and m == "GET":
            exiger_role(u, "membre")
            return Reponse(200, [{"id": x["id"], "identifiant": x["identifiant"], "nom": x["nom"]} for x in self.comptes.liste() if x["statut"] == "actif"])

        # Agents et modèles
        if c == ["agents"] and m == "GET":
            return Reponse(200, self.pipelines.agents())
        if c == ["agents"] and m == "POST":
            return Reponse(200, self.pipelines.creer_agent(u, d))
        if len(c) == 2 and c[0] == "agents" and m == "POST":
            return Reponse(200, self.pipelines.modifier_agent(u, int(c[1]), d))
        if len(c) == 3 and c[0] == "agents" and c[2] == "supprimer" and m == "POST":
            self.pipelines.supprimer_agent(u, int(c[1]))
            return Reponse(200, {"ok": True})
        if len(c) == 3 and c[0] == "agents" and c[2] == "verifier" and m == "POST":
            return Reponse(200, self.pipelines.verifier_agent(u, int(c[1]), str(d.get("image", ""))))
        if c == ["modeles"] and m == "GET":
            return Reponse(200, modeles.catalogue())
        if c == ["dossiers-locaux"] and m == "GET":
            return Reponse(200, self.dossiers_locaux(u))

        # Projets
        if c == ["alertes"] and m == "GET":
            return Reponse(200, self.projets.alertes(u))
        if c == ["projets"] and m == "GET":
            return Reponse(200, self.projets.visibles(u))
        if c == ["mes-taches"] and m == "GET":
            return Reponse(200, self.projets.mes_taches(u))
        if c == ["executions-recentes"] and m == "GET":
            ids = [p["id"] for p in self.projets.visibles(u)]
            return Reponse(200, self.base.tous(f"""SELECT x.id, x.statut, x.cree, x.debut, x.fin, x.branche, x.agent, p.cle, p.nom AS projet, e.nom AS environnement
                FROM executions x JOIN projets p ON p.id = x.projet LEFT JOIN environnements e ON e.id = x.environnement
                WHERE x.projet IN ({','.join('?' * len(ids)) or 'NULL'}) ORDER BY x.id DESC LIMIT 12""", *ids))  # noqa: S608 - marqueurs seulement
        if c == ["journaux"] and m == "GET":
            return Reponse(200, self.local.sources(self.projets.visibles(u)))
        if c == ["en-marche"] and m == "GET":
            return Reponse(200, self.local.en_marche(u))
        if c == ["dossiers", "analyser"] and m == "GET":
            return Reponse(200, self.analyser_dossier(u, (q.get("chemin") or [""])[0]))
        if c == ["dossiers", "importer"] and m == "POST":
            exiger_role(u, "membre")
            if not str(d.get("dossier") or "").strip():
                raise ValueError("Indique un dossier.")
            return Reponse(200, importer.importer_un(self, u, str(d["dossier"]).strip()))
        if c == ["projets"] and m == "POST":
            p = self.creer_projet(u, d)
            return Reponse(200, {**p, "rempli": self.auto.preparer(u, p)})
        if c == ["pipelines-a-valider"] and m == "GET":
            return Reponse(200, self.pipelines.a_valider(u))
        if c == ["projets-archives"] and m == "GET":
            return Reponse(200, self.projets.archives(u))
        if len(c) == 3 and c[0] == "projets-archives" and c[2] == "restaurer" and m == "POST":
            return Reponse(200, self.projets.restaurer(u, c[1]))
        if c[:1] == ["projets"] and len(c) >= 2:
            return self._projet(m, c[1], c[2:], q, d, u)
        raise KeyError("route")

    def _connexion(self, d, adresse):
        jeton, u = self.comptes.connecter(str(d.get("identifiant", "")), str(d.get("mot", "")), adresse)
        return Reponse(200, {"utilisateur": u}, entetes={"Set-Cookie": self.cookie(jeton, self.comptes.duree)})

    def creer_projet(self, u, d):
        exiger_role(u, "membre")
        d = {**d, "dossier": self.valider_dossier(u, d.get("dossier", "")), "depot": self.valider_depot(u, str(d.get("depot", "")).strip())}
        if not str(d.get("branche") or "").strip():
            d["branche"] = decouverte.infos_git(d["dossier"])["branche"] or "main" if d["dossier"] and not d["depot"] else "main"
        p = self.projets.creer(u, d)
        self._environnements_defaut(u, p)
        self.github.reveil.set()  # ses tickets GitHub arrivent sans attendre le prochain passage
        return p

    def _environnements_defaut(self, u, p):
        """Un projet neuf a un environnement de développement sur l'agent par défaut ; les autres s'ajoutent ensuite."""
        a = self.base.un("SELECT id FROM agents WHERE nom = ?", self.r["pipelines"]["agent_defaut"])
        self.pipelines.definir_environnement(u, p["cle"], {"nom": "development", "agent": a and a["id"], "variables": {}})

    def _projet(self, m, cle, c, q, d, u):
        p = self.projets.par_cle(cle)
        pid = p["id"]
        if not c and m == "GET":
            role = exiger_projet(self.base, u, pid, "observateur")
            pl = self.pipelines.pipeline(pid)
            envs = [{**e, "obstacle": self.pipelines.obstacle(u, p, e, pl)} for e in self.pipelines.environnements(pid)]
            return Reponse(200, {"projet": p, "mon_role": role, "membres": self.projets.membres(pid), "taches": self.projets.taches(pid),
                                 "avancement": self.projets.avancement(pid), "environnements": envs,
                                 "pipeline": pl, "executions": self.pipelines.executions(pid, 10),
                                 "alertes": self.projets.alertes(u, p), "github": self.github.etat(p), "guide": self.auto.guide(p)})
        if not c and m == "POST":
            if "dossier" in d:
                d["dossier"] = self.valider_dossier(u, d["dossier"])
            if "depot" in d:
                d["depot"] = self.valider_depot(u, str(d["depot"]).strip())
            q = self.projets.modifier(u, cle, d)
            if any(q[k] != p[k] for k in ("dossier", "depot", "branche")):
                self.pipelines.couper_auto(u, q)
            return Reponse(200, q)
        if c == ["archiver"] and m == "POST":
            if self.local.etat(pid)["statut"] == "marche":
                raise ValueError("Ce projet tourne en local : arrête-le avant de l'archiver.")
            self.projets.archiver(u, cle)
            return Reponse(200, {"ok": True})
        if c == ["membres"] and m == "POST":
            self.projets.ajouter_membre(u, cle, d.get("identifiant", ""), d.get("role", "contributeur"))
            return Reponse(200, self.projets.membres(pid))
        if len(c) == 3 and c[0] == "membres" and c[2] == "retirer" and m == "POST":
            self.projets.retirer_membre(u, cle, int(c[1]))
            return Reponse(200, self.projets.membres(pid))
        if c == ["taches", "github"] and m == "POST":
            exiger_projet(self.base, u, pid, "contributeur")
            if not p["github_taches"]:
                raise ValueError("Le suivi des tickets GitHub est arrêté pour ce projet (onglet Paramètres).")
            return Reponse(200, self.github.synchroniser(p, u))
        if c == ["taches"] and m == "POST":
            return Reponse(200, self.projets.creer_tache(u, cle, d))
        if len(c) == 2 and c[0] == "taches" and m == "POST":
            return Reponse(200, self.projets.modifier_tache(u, cle, int(c[1]), d))
        if len(c) == 3 and c[0] == "taches" and c[2] == "supprimer" and m == "POST":
            self.projets.supprimer_tache(u, cle, int(c[1]))
            return Reponse(200, {"ok": True})
        if c == ["local"] and m == "GET":
            return Reponse(200, self.local.lire(u, cle))
        if c == ["local", "journal"] and m == "GET":
            return Reponse(200, self.local.journal(u, cle, int(q.get("depuis", ["0"])[0]), int(q.get("lancement", ["0"])[0])), "text/plain; charset=utf-8")
        if c == ["local", "demarrer"] and m == "POST":
            return Reponse(200, self.local.demarrer(u, cle, d))
        if c == ["local", "arreter"] and m == "POST":
            return Reponse(200, self.local.arreter(u, cle))
        if c == ["branches"] and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            return Reponse(200, decouverte.infos_git(p["dossier"])["branches"] if p["dossier"] else [])
        if c == ["code"] and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            code = decouverte.etat_code(p["dossier"]) if p["dossier"] else None
            return Reponse(200, decouverte.comparer_distant(code, p["depot"]) if code else {"branche": ""})
        if c == ["detecter"] and m == "GET":
            return Reponse(200, self.pipelines.detecter(u, cle))
        if c == ["pipeline", "proposer"] and m == "POST":
            return Reponse(200, self.pipelines.proposer(u, cle, d.get("composants", [])))
        if c == ["pipeline", "fichier"] and m == "GET":
            return Reponse(200, self.pipelines.etat_fichier(u, cle, q.get("distant") == ["1"]))
        if c == ["pipeline", "fichier"] and m == "POST":
            return Reponse(200, self.pipelines.reprendre_fichier(u, cle, str(d.get("empreinte", ""))))
        if c == ["parcours"] and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            return Reponse(200, self.pipelines.parcours(p))
        if c == ["pipeline", "valider"] and m == "POST":
            self.pipelines.valider(u, cle, d.get("modifie"))
            return Reponse(200, {"ok": True})
        if c == ["variables-attendues"] and m == "GET":
            exiger_projet(self.base, u, pid, "contributeur")
            s = self.pipelines.source_locale(p)
            return Reponse(200, variables_attendues(s) if s else [])
        if len(c) == 3 and c[0] == "environnements" and c[2] == "auto" and m == "POST":
            self.auto.regler(u, cle, c[1], bool(d.get("actif")))
            return Reponse(200, {"ok": True})
        if len(c) == 3 and c[0] == "environnements" and c[2] == "planif" and m == "POST":
            self.auto.planifier(u, cle, c[1], str(d.get("planif") or "").strip())
            return Reponse(200, {"ok": True})
        if c == ["pipeline"] and m == "POST":
            return Reponse(200, self.pipelines.enregistrer(u, cle, d))
        if c == ["environnements"] and m == "POST":
            if d.get("agent"):
                a = self.pipelines.agent(int(d["agent"]))
                if a["type"] == "local" and u["role"] != "admin" and not self.r["pipelines"].get("local_pour_tous"):
                    raise Refus("L'agent local exécute sur la machine de SaqrFlow : seul un administrateur peut l'attribuer.")
            return Reponse(200, self.pipelines.definir_environnement(u, cle, d))
        if len(c) == 3 and c[0] == "environnements" and c[2] == "supprimer" and m == "POST":
            self.pipelines.supprimer_environnement(u, cle, c[1])
            return Reponse(200, {"ok": True})
        if len(c) == 3 and c[0] == "environnements" and c[2] == "secrets" and m == "POST":
            self.pipelines.definir_secret(u, cle, c[1], str(d.get("nom", "")), d.get("valeur"))
            return Reponse(200, {"ok": True, "secrets": self.pipelines.secrets.noms(pid, self.pipelines.environnement(pid, c[1])["id"])})
        if len(c) == 2 and c[0] == "prerequis" and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            return Reponse(200, self.prerequis(u, p, c[1], q.get("frais") == ["1"]))
        if len(c) == 2 and c[0] == "lancer" and m == "POST":
            return Reponse(200, self.pipelines.lancer(u, cle, c[1], options=d))
        if c == ["executions"] and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            return Reponse(200, self.pipelines.executions(pid, 50))
        if c == ["tests-suivis"] and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            return Reponse(200, self.pipelines.tests_suivis(pid))
        if c == ["tests-historique"] and m == "GET":
            exiger_projet(self.base, u, pid, "observateur")
            return Reponse(200, self.pipelines.historique_tests(pid))
        if len(c) >= 2 and c[0] == "executions":
            role = exiger_projet(self.base, u, pid, "observateur")
            i = int(c[1])
            if len(c) == 2 and m == "GET":
                return Reponse(200, self.pipelines.execution(pid, i))
            if c[2:] == ["journal"] and m == "GET":
                return Reponse(200, self.pipelines.journal(pid, i, int(q.get("depuis", ["0"])[0])), "text/plain; charset=utf-8")
            if c[2:] == ["tests"] and m == "GET":
                return Reponse(200, self.pipelines.tests(pid, i))
            if c[2:] == ["changements"] and m == "GET":
                return Reponse(200, self.pipelines.changements(pid, i))
            if c[2:] == ["accord"] and m == "POST":
                if not isinstance(d.get("accord"), bool):
                    raise ValueError("Réponse attendue : accord vrai ou faux.")
                self.pipelines.repondre(u, cle, i, d["accord"])
                return Reponse(200, {"ok": True})
            if c[2:] == ["arreter"] and m == "POST":
                self.pipelines.arreter(u, cle, i)
                return Reponse(200, {"ok": True})
            if len(c) >= 4 and c[2] == "artefacts" and m == "GET":
                f = self.pipelines.chemin_artefact(pid, i, "/".join(c[3:]), preuves=role != "observateur" and u["role"] != "lecteur")
                with open(f, "rb") as h:
                    nom = os.path.basename(f).replace('"', "")
                    return Reponse(200, h.read(), "application/octet-stream", {"Content-Disposition": f'attachment; filename="{nom}"'})
        raise KeyError("route")

    def prerequis(self, u, p, nom_env, frais):
        """Outils du pipeline comparés à ceux de l'agent de l'environnement."""
        e = self.pipelines.environnement(p["id"], nom_env)
        a = self.pipelines.agent_de(e)
        pl = self.pipelines.pipeline(p["id"])
        if frais or not a["verifie"] or time.time() - a["verifie"] > 3600 or a["type"] == "docker":
            try:
                images = [s["image"] for s in pl["etapes"] if s["actif"] and s.get("image")]
                a = self.pipelines.verifier_agent(u, a["id"], pl.get("image", "") or next(iter(images), "")) if u["role"] != "lecteur" else ag.resume(a)
            except RuntimeError as x:
                return {"agent": a["nom"], "joignable": False, "erreur": str(x), "manquants": []}
        else:
            a = ag.resume(a)
        presents = a["outils"] if isinstance(a["outils"], dict) else json.loads(a["outils"] or "{}")
        requis = dict(pl["outils"])
        if any("git" in s["commande"] for s in pl["etapes"]):
            requis.setdefault("git", "")
        manquants = ag.comparer(requis, presents)
        if a["type"] == "docker" and u["role"] != "lecteur":
            for img in dict.fromkeys(s["image"] for s in pl["etapes"] if s["actif"] and s.get("image")):
                if not manquants:
                    break
                try:  # l'outil peut être dans l'image de l'étape qui s'en sert
                    trouves = ag.sonder({"type": "docker"}, img)
                except RuntimeError as x:
                    return {"agent": a["nom"], "joignable": False, "erreur": str(x), "manquants": []}
                encore = {m["outil"] for m in ag.comparer({m["outil"]: m["demande"] for m in manquants}, trouves)}
                presents = {**presents, **{m["outil"]: trouves[m["outil"]] for m in manquants if m["outil"] not in encore}}
                manquants = [m for m in manquants if m["outil"] in encore]
        return {"agent": a["nom"], "type": a["type"], "joignable": True, "presents": presents, "requis": requis, "manquants": manquants,
                "verifie": a.get("verifie")}
