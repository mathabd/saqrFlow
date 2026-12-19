"""Projets, membres, tâches et alertes. Chaque alerte dit pourquoi elle apparaît et mène à l'élément concerné."""
import datetime
import json
import re
import time
import unicodedata

from .comptes import ROLES_PROJET, exiger_projet, exiger_role, role_projet

STATUTS = {"a_faire": "À faire", "en_cours": "En cours", "bloquee": "Bloquée", "terminee": "Terminée"}
PRIORITES = ("basse", "normale", "haute")
TENUS_GITHUB = ("titre", "description", "statut", "priorite", "echeance", "depend_de")  # GitHub fait référence (suivi_github.py)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def cle_de(nom):
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:48] or "projet"


def date_valide(d):
    if d in (None, ""):
        return None
    if not DATE.match(str(d)):
        raise ValueError("Échéance au format AAAA-MM-JJ.")
    datetime.date.fromisoformat(d)
    return d


def texte(v, maxi, champ, requis=False):
    v = ("" if v is None else str(v)).strip()
    if requis and not v:
        raise ValueError(f"{champ} obligatoire.")
    if len(v) > maxi:
        raise ValueError(f"{champ} : {maxi} caractères au plus.")
    return v


class Projets:
    def __init__(self, base, comptes, reglages):
        self.b, self.c, self.r = base, comptes, reglages

    # --- Projets -------------------------------------------------------------
    def visibles(self, u):
        if u["role"] == "admin":
            liste = self.b.tous("SELECT * FROM projets WHERE archive = 0 ORDER BY nom")
        else:
            liste = self.b.tous("SELECT p.* FROM projets p JOIN membres m ON m.projet = p.id WHERE m.utilisateur = ? AND p.archive = 0 ORDER BY p.nom", u["id"])
        for p in liste:
            p["mon_role"] = role_projet(self.b, u, p["id"])
            p["avancement"] = self.avancement(p["id"])
            pl = self.b.un("SELECT valide, etapes, modeles FROM pipelines WHERE projet = ?", p["id"])
            p["a_valider"] = bool(pl and not pl["valide"] and pl["etapes"] != "[]")
            p["modeles"] = list(dict.fromkeys(x["modele"] for x in json.loads(pl["modeles"]))) if pl else []
            p["suite"] = self.b.tous("SELECT id, statut, cree, debut, fin FROM executions WHERE projet = ? ORDER BY id DESC LIMIT 12", p["id"])
            p["derniere"] = p["suite"][0] if p["suite"] else None
            p["sante"] = self.sante(p)
        return liste

    def sante(self, p):
        """Une couleur pour décider : {niveau, raison}. ko : agir maintenant ; att : à surveiller ; ok : vérifié ; neutre : rien ne permet de juger."""
        echecs = [e["nom"] for e in self.b.tous("""SELECT e.nom, x.statut FROM environnements e JOIN executions x ON x.id =
            (SELECT MAX(id) FROM executions WHERE environnement = e.id AND statut IN ('reussi','echec')) WHERE e.projet = ?""", p["id"]) if e["statut"] == "echec"]
        if echecs:
            return {"niveau": "ko", "raison": f"Pipeline en échec sur {', '.join(echecs[:3])}"}
        retards = self.b.un("SELECT COUNT(*) n FROM taches WHERE projet = ? AND statut != 'terminee' AND echeance < ?", p["id"], datetime.date.today().isoformat())["n"]
        if retards:
            return {"niveau": "ko", "raison": f"{retards} tâche(s) en retard"}
        coupe = self.b.un("SELECT nom FROM environnements WHERE projet = ? AND (auto_erreur != '' OR planif_erreur != '') LIMIT 1", p["id"])
        if coupe:
            return {"niveau": "att", "raison": f"Lancement automatique à revoir sur {coupe['nom']}"}
        finie = self.b.un("SELECT statut, tests FROM executions WHERE projet = ? AND statut = 'reussi' ORDER BY id DESC LIMIT 1", p["id"])
        tests = json.loads(finie["tests"]) if finie and finie["tests"] else None
        if tests and tests["echecs"]:
            return {"niveau": "att", "raison": f"{tests['echecs']} test(s) en échec malgré un pipeline réussi"}
        if p["avancement"]["bloquee"]:
            return {"niveau": "att", "raison": f"{p['avancement']['bloquee']} tâche(s) bloquée(s)"}
        if finie:
            return {"niveau": "ok", "raison": "Dernier pipeline réussi"}
        return {"niveau": "neutre", "raison": "Pipeline à valider" if p["a_valider"] else "Aucun pipeline exécuté"}

    def par_cle(self, cle):
        p = self.b.un("SELECT * FROM projets WHERE cle = ? AND archive = 0", cle)
        if not p:
            raise KeyError("projet")
        return p

    def creer(self, u, d):
        exiger_role(u, "membre")
        nom = texte(d.get("nom"), 120, "Nom", True)
        cle = cle_de(d.get("cle") or nom)
        base, n = cle, 2
        while self.b.un("SELECT id FROM projets WHERE cle = ?", cle):
            cle, n = f"{base}-{n}", n + 1
        with self.b.transaction() as t:
            i = t.execute("INSERT INTO projets (cle, nom, description, depot, branche, dossier, cree, cree_par, github_taches) VALUES (?,?,?,?,?,?,?,?,?)",
                          (cle, nom, texte(d.get("description"), 2000, "Description"), texte(d.get("depot"), 500, "Dépôt"),
                           texte(d.get("branche") or "main", 200, "Branche"), texte(d.get("dossier"), 500, "Dossier"), int(time.time()), u["id"],
                           1 if u["role"] == "admin" else 0)).lastrowid  # la reprise lit GitHub avec le compte de la machine : choix d'un administrateur
            t.execute("INSERT INTO membres (projet, utilisateur, role) VALUES (?,?,'responsable')", (i, u["id"]))
        self.c.noter(u, "projet créé", cle)
        return self.par_cle(cle)

    def modifier(self, u, cle, d):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        suivi = p["github_taches"]
        if "github_taches" in d:
            suivi = 1 if d["github_taches"] else 0
            if suivi and not p["github_taches"]:
                exiger_role(u, "admin")
        if u["role"] != "admin" and d.get("depot", p["depot"]) != p["depot"]:
            suivi = 0  # sinon un membre lirait les tickets de n'importe quel dépôt avec le compte GitHub de la machine
        self.b.ecrire("UPDATE projets SET github_taches = ? WHERE id = ?", suivi, p["id"])
        champs = {"nom": (120, True), "description": (2000, False), "depot": (500, False), "branche": (200, True), "dossier": (500, False)}
        for k, (maxi, requis) in champs.items():
            if k in d:
                self.b.ecrire(f"UPDATE projets SET {k} = ? WHERE id = ?", texte(d[k], maxi, k.capitalize(), requis), p["id"])  # noqa: S608 - clé fixe
        self.c.noter(u, "projet modifié", cle, ", ".join(k for k in d if k in champs))
        return self.par_cle(cle)

    def archiver(self, u, cle):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        if self.b.un("SELECT 1 FROM executions WHERE projet = ? AND statut IN ('en_attente','en_cours')", p["id"]):
            raise ValueError("Un pipeline de ce projet est en cours : attends sa fin ou arrête-le avant d'archiver.")
        self.b.ecrire("UPDATE projets SET archive = 1 WHERE id = ?", p["id"])
        self.b.ecrire("UPDATE environnements SET auto = 0, planif = '' WHERE projet = ?", p["id"])  # rien ne repart tout seul après une restauration
        self.c.noter(u, "projet archivé", cle)

    def archives(self, u):
        """Projets archivés que l'utilisateur peut restaurer."""
        return [{"cle": p["cle"], "nom": p["nom"], "description": p["description"]} for p in self.b.tous("SELECT * FROM projets WHERE archive = 1 ORDER BY nom")
                if u["role"] != "lecteur" and role_projet(self.b, u, p["id"]) == "responsable"]

    def restaurer(self, u, cle):
        p = self.b.un("SELECT * FROM projets WHERE cle = ? AND archive = 1", cle)
        if not p:
            raise KeyError("projet archivé")
        exiger_projet(self.b, u, p["id"], "responsable")
        self.b.ecrire("UPDATE projets SET archive = 0 WHERE id = ?", p["id"])
        self.c.noter(u, "projet restauré", cle)
        return self.par_cle(cle)

    # --- Membres ---------------------------------------------------------------
    def membres(self, pid):
        return self.b.tous("""SELECT u.id, u.identifiant, u.nom, m.role FROM membres m JOIN utilisateurs u ON u.id = m.utilisateur
                              WHERE m.projet = ? ORDER BY u.nom""", pid)

    def ajouter_membre(self, u, cle, identifiant, role):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        if role not in ROLES_PROJET:
            raise ValueError("Rôle de projet inconnu.")
        v = self.b.un("SELECT id, statut FROM utilisateurs WHERE identifiant = ?", identifiant or "")
        if not v:
            raise ValueError("Aucun compte avec cet identifiant.")
        ancien = self.b.un("SELECT role FROM membres WHERE projet = ? AND utilisateur = ?", p["id"], v["id"])
        if ancien and ancien["role"] == "responsable" and role != "responsable" and self._responsables(p["id"]) <= 1:
            raise ValueError("Le projet doit garder au moins un responsable.")
        self.b.ecrire("INSERT INTO membres (projet, utilisateur, role) VALUES (?,?,?) ON CONFLICT (projet, utilisateur) DO UPDATE SET role = excluded.role",
                      p["id"], v["id"], role)
        self.c.noter(u, "membre ajouté" if not ancien else "rôle de projet changé", cle, f"{identifiant} : {role}")

    def retirer_membre(self, u, cle, uid):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        m = self.b.un("SELECT role FROM membres WHERE projet = ? AND utilisateur = ?", p["id"], uid)
        if not m:
            raise KeyError("membre")
        if m["role"] == "responsable" and self._responsables(p["id"]) <= 1:
            raise ValueError("Le projet doit garder au moins un responsable.")
        self.b.ecrire("DELETE FROM membres WHERE projet = ? AND utilisateur = ?", p["id"], uid)
        self.b.ecrire("UPDATE taches SET assignee = NULL WHERE projet = ? AND assignee = ? AND statut != 'terminee'", p["id"], uid)
        self.c.noter(u, "membre retiré", cle, str(uid))

    def _responsables(self, pid):
        return self.b.un("SELECT COUNT(*) n FROM membres WHERE projet = ? AND role = 'responsable'", pid)["n"]

    # --- Tâches ----------------------------------------------------------------
    def taches(self, pid):
        return self.b.tous("""SELECT t.*, u.nom AS assignee_nom, d.titre AS depend_titre, d.statut AS depend_statut FROM taches t
                              LEFT JOIN utilisateurs u ON u.id = t.assignee LEFT JOIN taches d ON d.id = t.depend_de
                              WHERE t.projet = ? ORDER BY t.statut = 'terminee', t.echeance IS NULL, t.echeance, t.id""", pid)

    def _verifier_tache(self, pid, d, actuelle=None):
        v = {}
        if "titre" in d or actuelle is None:
            v["titre"] = texte(d.get("titre"), 200, "Titre", True)
        if "description" in d:
            v["description"] = texte(d.get("description"), 5000, "Description")
        if "priorite" in d:
            if d["priorite"] not in PRIORITES:
                raise ValueError("Priorité inconnue.")
            v["priorite"] = d["priorite"]
        if "echeance" in d:
            v["echeance"] = date_valide(d["echeance"])
        if "assignee" in d:
            a = d["assignee"] or None
            if a is not None and not self.b.un("SELECT 1 FROM membres WHERE projet = ? AND utilisateur = ?", pid, int(a)):
                raise ValueError("La personne assignée doit être membre du projet.")
            v["assignee"] = int(a) if a is not None else None
        if "depend_de" in d:
            x = d["depend_de"] or None
            if x is not None:
                x = int(x)
                if actuelle and x == actuelle["id"]:
                    raise ValueError("Une tâche ne peut pas dépendre d'elle-même.")
                if not self.b.un("SELECT 1 FROM taches WHERE id = ? AND projet = ?", x, pid):
                    raise ValueError("Tâche de dépendance introuvable dans ce projet.")
                if actuelle and self._attend(x, actuelle["id"]):
                    raise ValueError("Ces tâches s'attendraient l'une l'autre : choisis une autre dépendance.")
            v["depend_de"] = x
        if "blocage" in d:
            v["blocage"] = texte(d.get("blocage"), 500, "Raison du blocage")
        if "statut" in d:
            if d["statut"] not in STATUTS:
                raise ValueError("Statut inconnu.")
            v["statut"] = d["statut"]
            raison = v.get("blocage", (actuelle or {}).get("blocage", ""))
            dep = v.get("depend_de", (actuelle or {}).get("depend_de"))
            if d["statut"] == "bloquee" and not raison and not dep:
                raise ValueError("Indique ce qui bloque, ou la tâche dont elle dépend.")
            if d["statut"] != "bloquee" and "blocage" not in d:
                v["blocage"] = ""
        return v

    def _attend(self, i, cible):
        """La tâche i dépend-elle, directement ou non, de la tâche cible ?"""
        vues = set()
        while i and i not in vues:
            if i == cible:
                return True
            vues.add(i)
            i = (self.b.un("SELECT depend_de FROM taches WHERE id = ?", i) or {}).get("depend_de")
        return False

    def creer_tache(self, u, cle, d):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "contributeur")
        v = self._verifier_tache(p["id"], d)
        t = int(time.time())
        v.update(projet=p["id"], cree=t, cree_par=u["id"], modifie=t, termine=t if v.get("statut") == "terminee" else None)
        i = self.b.ecrire(f"INSERT INTO taches ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", *v.values())  # noqa: S608 - colonnes contrôlées
        self.c.noter(u, "tâche créée", f"{cle}#{i}", v["titre"])
        return self.tache(i)

    def tache(self, i):
        t = self.b.un("""SELECT t.*, u.nom AS assignee_nom FROM taches t LEFT JOIN utilisateurs u ON u.id = t.assignee WHERE t.id = ?""", i)
        if not t:
            raise KeyError("tâche")
        return t

    def modifier_tache(self, u, cle, i, d):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "contributeur")
        a = self.b.un("SELECT * FROM taches WHERE id = ? AND projet = ?", i, p["id"])
        if not a:
            raise KeyError("tâche")
        tenus = [k for k in TENUS_GITHUB if k in d and (d[k] or None) != a[k]] if a["github_id"] and p["github_taches"] else []
        if tenus:
            raise ValueError("Cette tâche suit un ticket GitHub : change-la sur GitHub, SaqrFlow reprendra la modification.")
        v = self._verifier_tache(p["id"], d, a)
        if not v:
            return self.tache(i)
        v["modifie"] = int(time.time())
        if v.get("statut") == "terminee" and a["statut"] != "terminee":
            v["termine"] = v["modifie"]
        elif v.get("statut") and v["statut"] != "terminee":
            v["termine"] = None
        self.b.ecrire(f"UPDATE taches SET {', '.join(k + ' = ?' for k in v)} WHERE id = ?", *v.values(), i)  # noqa: S608 - colonnes contrôlées
        if "statut" in v and v["statut"] != a["statut"]:
            self.c.noter(u, "tâche : statut", f"{cle}#{i}", f"{STATUTS[a['statut']]} → {STATUTS[v['statut']]}")
        if "assignee" in v and v["assignee"] != a["assignee"]:
            self.c.noter(u, "tâche : assignée", f"{cle}#{i}", str(v["assignee"] or "personne"))
        return self.tache(i)

    def supprimer_tache(self, u, cle, i):
        p = self.par_cle(cle)
        exiger_projet(self.b, u, p["id"], "responsable")
        t = self.b.un("SELECT titre, github_id FROM taches WHERE id = ? AND projet = ?", i, p["id"])
        if not t:
            raise KeyError("tâche")
        if t["github_id"] and p["github_taches"]:
            raise ValueError("Cette tâche suit un ticket GitHub : elle reviendrait. Ferme le ticket sur GitHub.")
        self.b.ecrire("DELETE FROM taches WHERE id = ?", i)
        self.c.noter(u, "tâche supprimée", f"{cle}#{i}", t["titre"])

    def mes_taches(self, u):
        """Tâches ouvertes assignées à cet utilisateur, dans les projets dont il est membre."""
        return self.b.tous("""SELECT t.id, t.titre, t.statut, t.priorite, t.echeance, t.blocage, p.cle, p.nom AS projet FROM taches t
                              JOIN projets p ON p.id = t.projet JOIN membres m ON m.projet = p.id AND m.utilisateur = t.assignee
                              WHERE t.assignee = ? AND t.statut != 'terminee' AND p.archive = 0
                              ORDER BY t.echeance IS NULL, t.echeance, t.priorite = 'haute' DESC, t.id""", u["id"])

    def avancement(self, pid):
        comptes = self.b.tous("SELECT statut, COUNT(*) n FROM taches WHERE projet = ? GROUP BY statut", pid)
        n = {s: 0 for s in STATUTS} | {x["statut"]: x["n"] for x in comptes}
        total = sum(n.values())
        return {**n, "total": total, "pourcent": round(100 * n["terminee"] / total) if total else 0}

    # --- Alertes ---------------------------------------------------------------
    def alertes(self, u, projet=None, aujourd_hui=None):
        """Ce qui demande une action : pourquoi, et où agir. Triées du plus grave au moins grave."""
        jour = aujourd_hui or datetime.date.today()
        proche = int(self.r["projets"]["echeance_proche_jours"])
        projets = [projet] if projet else self.visibles(u)
        sortie = []
        for p in projets:
            lien = f"#projet/{p['cle']}"
            seules = []
            for t in self.b.tous("""SELECT t.*, u.nom AS assignee_nom, d.titre AS depend_titre, d.statut AS depend_statut FROM taches t
                                    LEFT JOIN utilisateurs u ON u.id = t.assignee LEFT JOIN taches d ON d.id = t.depend_de
                                    WHERE t.projet = ? AND t.statut != 'terminee'""", p["id"]):
                ici = f"{lien}/taches/{t['id']}"
                qui = f" Assignée à {t['assignee_nom']}." if t["assignee_nom"] else " Personne n'y est assigné."
                statut = f"statut « {t['github_statut']} » sur GitHub" if t["github_statut"] else f"statut « {STATUTS[t['statut']]} »"
                if t["echeance"]:
                    e = datetime.date.fromisoformat(t["echeance"])
                    ecart = (e - jour).days
                    if ecart < 0:
                        sortie.append(_alerte("grave", "echeance", p, f"« {t['titre']} » est en retard",
                                              f"Échéance au {e:%d/%m/%Y}, dépassée de {-ecart} jour(s) ; {statut}.{qui}", ici))
                    elif ecart <= proche:
                        sortie.append(_alerte("attention", "echeance", p, f"« {t['titre']} » arrive à échéance",
                                              f"Échéance {'aujourd’hui' if ecart == 0 else f'dans {ecart} jour(s)'} ({e:%d/%m/%Y}) ; {statut}.{qui}", ici))
                if t["statut"] == "bloquee" and t["depend_statut"] == "terminee" and not t["blocage"]:
                    sortie.append(_alerte("info", "blocage", p, f"« {t['titre']} » peut reprendre", f"La tâche attendue, « {t['depend_titre']} », est terminée.{qui}", ici))
                elif t["statut"] == "bloquee":
                    raison = (f"Raison : {t['blocage'].rstrip('.')}." if t["blocage"] else "") or (f"Attend la tâche « {t['depend_titre']} » ({STATUTS.get(t['depend_statut'], '?')})." if t["depend_titre"] else "Aucune raison indiquée.")
                    sortie.append(_alerte("attention", "blocage", p, f"« {t['titre']} » est bloquée", raison + qui, ici))
                elif t["depend_titre"] and t["depend_statut"] != "terminee" and t["statut"] == "en_cours":
                    sortie.append(_alerte("info", "blocage", p, f"« {t['titre']} » avance avant sa dépendance",
                                          f"Elle dépend de « {t['depend_titre']} », encore « {STATUTS[t['depend_statut']]} ».", ici))
                if t["priorite"] == "haute" and not t["assignee"]:
                    seules.append(_alerte("attention", "assignation", p, f"« {t['titre']} » n'a personne", "Tâche de priorité haute sans personne assignée.", ici))
            if len(seules) > 2:
                seules = [_alerte("info", "assignation", p, f"{len(seules)} tâches prioritaires n'ont personne", "Assigne au moins celles que tu commences.", f"{lien}/taches")]
            sortie += seules
            for e in self.b.tous("""SELECT e.id, e.nom, x.id AS execution, x.statut, x.fin, x.erreur, x.etapes FROM environnements e
                                    JOIN executions x ON x.id = (SELECT MAX(id) FROM executions WHERE environnement = e.id AND statut IN ('reussi','echec'))
                                    WHERE e.projet = ?""", p["id"]):
                if e["statut"] == "echec":
                    etape = _etape_en_echec(e["etapes"])
                    quand = datetime.datetime.fromtimestamp(e["fin"]).strftime("%d/%m %H:%M") if e["fin"] else "?"
                    sortie.append(_alerte("grave", "pipeline", p, f"Pipeline en échec sur « {e['nom']} »",
                                          f"Exécution n°{e['execution']} du {quand} : {('étape « ' + etape + ' » en échec') if etape else (e['erreur'] or 'échec')}. "
                                          "La dernière exécution terminée de cet environnement a échoué.", f"{lien}/executions/{e['execution']}"))
            for x in self.b.tous("SELECT id, etapes FROM executions WHERE projet = ? AND statut = 'en_cours'", p["id"]):
                etape = next((y["nom"] for y in json.loads(x["etapes"]) if y["statut"] == "a_approuver"), None)
                if etape:
                    sortie.append(_alerte("attention", "accord", p, f"« {etape} » attend un accord", f"L'exécution n°{x['id']} est en pause : un responsable du projet accepte ou refuse la suite.",
                                          f"{lien}/executions/{x['id']}"))
            pl = self.b.un("SELECT valide, etapes, fichier_vu FROM pipelines WHERE projet = ?", p["id"])
            if pl and not pl["valide"] and pl["etapes"] != "[]":
                sortie.append(_alerte("info", "pipeline", p, "Pipeline proposé, à valider",
                                      "Les étapes ont été déduites des fichiers du dépôt. Relis-les et valide-les avant la première exécution.", f"{lien}/pipeline"))
            if pl and pl["valide"] and pl["fichier_vu"]:
                sortie.append(_alerte("attention", "fichier", p, "Le pipeline du dépôt a changé",
                                      "Son fichier .saqrflow.toml ne correspond plus à la version validée, qui continue à servir. Relis la différence, puis valide-la.", f"{lien}/pipeline"))
        ordre = {"grave": 0, "attention": 1, "info": 2}
        return sorted(sortie, key=lambda a: (ordre[a["niveau"]], a["projet"], a["titre"]))


def _alerte(niveau, type_, p, titre, pourquoi, lien):
    return {"niveau": niveau, "type": type_, "projet": p["nom"], "cle": p["cle"], "titre": titre, "pourquoi": pourquoi, "lien": lien}


def _etape_en_echec(etapes):
    try:
        return next((e["nom"] for e in json.loads(etapes) if e.get("statut") == "echec" and not e.get("toleree")), None)
    except (ValueError, TypeError):
        return None
