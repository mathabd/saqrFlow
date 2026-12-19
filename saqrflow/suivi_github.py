"""Tâches des projets reprises des tickets GitHub, dans un seul sens : GitHub fait référence, SaqrFlow n'y écrit jamais.

Lecture avec « gh » et le compte de la machine : son jeton n'est ni lu ni gardé ici. Le statut et la priorité viennent du tableau
GitHub Projects du ticket s'il en a un, sinon de son état et de ses étiquettes.
"""
import datetime
import json
import re
import shutil
import subprocess
import threading
import time
import unicodedata

DEPOT = re.compile(r"^(?:https?://|ssh://git@|git@)github\.com[:/]([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$", re.I)
ECRITURE = ("ADMIN", "MAINTAIN", "WRITE", "TRIAGE")
REQUETE = """query($o:String!,$n:String!,$c:String){repository(owner:$o,name:$n){viewerPermission hasIssuesEnabled
 issues(first:50,after:$c,orderBy:{field:CREATED_AT,direction:ASC}){pageInfo{hasNextPage endCursor} nodes{
  id number title body state stateReason url createdAt updatedAt closedAt milestone{title dueOn}
  labels(first:20){nodes{name}} assignees(first:10){nodes{login}} blockedBy(first:10){nodes{id state}}
  projectItems(first:5,includeArchived:false){nodes{updatedAt project{closed fields(first:50){nodes{... on ProjectV2FieldCommon{name dataType}}}} fieldValues(first:30){nodes{__typename
   ... on ProjectV2ItemFieldSingleSelectValue{name field{... on ProjectV2FieldCommon{name}}}
   ... on ProjectV2ItemFieldDateValue{date field{... on ProjectV2FieldCommon{name}}}}}}}}}}}"""
STATUTS = (("bloquee", r"block|bloqu|on hold|en pause"), ("terminee", r"done|termine|fini|complete|closed|ferme|livre|shipped"),
           ("en_cours", r"progress|cours|doing|review|revue|test|validation|qualif|started|\bvalid(er|ate)\b"))
PRIORITES = (("haute", r"p[01]\b|high|haut|urgent|critical|critique"), ("basse", r"p[3-9]\b|low|basse|faible"), ("normale", r"p2\b|medium|normal|moyen"))


ECHEANCE = re.compile(r"echeance|\bdue\b|deadline|target date|date cible|date de fin|end date")


def depot_de(adresse):
    m = DEPOT.match(adresse or "")
    return (m.group(1), m.group(2)) if m else None


def graphql(requete, **variables):
    try:
        r = subprocess.run(["gh", "api", "graphql", "--input", "-"], input=json.dumps({"query": requete, "variables": variables}),
                           capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    except subprocess.TimeoutExpired as x:
        raise RuntimeError("GitHub ne répond pas.") from x
    except OSError as x:
        raise RuntimeError("La commande « gh » est absente de la machine de SaqrFlow.") from x
    try:
        d = json.loads(r.stdout or "{}")
    except ValueError:
        d = {}
    if r.returncode or d.get("errors"):
        raison = next((e.get("message", "") for e in d.get("errors") or []), "") or (r.stderr.strip().splitlines() or ["erreur inconnue"])[-1]
        raise RuntimeError(f"GitHub : {raison[:200]}")
    return d["data"]


def simple(t):
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def classer(texte, regles):
    return next((k for k, r in regles if re.search(r, simple(texte))), None)


def instant(t):
    return int(datetime.datetime.fromisoformat(t).timestamp()) if t else None


def couper(t, maxi):
    t = (t or "").replace("\r\n", "\n").strip()
    return t if len(t) <= maxi else t[:maxi - 1] + "…"


def traduire(x):
    """Ticket GitHub → champs d'une tâche."""
    tableaux = sorted((i for i in x["projectItems"]["nodes"] if i and not i["project"]["closed"]), key=lambda i: i["updatedAt"], reverse=True)
    champs = {}
    for i in tableaux:  # le tableau modifié en dernier l'emporte, les autres complètent
        for v in i["fieldValues"]["nodes"]:
            if v.get("field"):
                champs.setdefault(simple(v["field"]["name"]), v.get("name") or v.get("date"))
    etiquettes = [e["name"] for e in x["labels"]["nodes"]]
    colonne = champs.get("status") or champs.get("statut") or ""
    if x["state"] == "CLOSED":
        statut = "terminee"
    elif colonne:
        statut = classer(colonne, STATUTS) or "a_faire"
    else:
        statut = next((s for e in etiquettes if (s := classer(e, STATUTS[:1] + STATUTS[2:]))), "a_faire")
    priorite = classer(champs.get("priority") or champs.get("priorite") or "", PRIORITES)
    if not priorite:
        priorite = next((p for e in etiquettes if re.match(r"p\d$|prio", simple(e)) and (p := classer(e, PRIORITES))), "normale")
    echeance = next((v for k, v in champs.items() if ECHEANCE.search(k) and re.fullmatch(r"\d{4}-\d\d-\d\d", v or "")), None)
    # Un tableau qui a son champ d'échéance décide seul : laissé vide, le ticket n'a pas de date. Le jalon ne sert que sans ce champ.
    datee = any(f.get("dataType") == "DATE" and ECHEANCE.search(simple(f.get("name"))) for i in tableaux for f in i["project"]["fields"]["nodes"])
    jalon = {} if datee else x.get("milestone") or {}
    ferme = instant(x["closedAt"]) if x["state"] == "CLOSED" else None
    return {"titre": couper(x["title"], 200) or f"Ticket {x['number']}", "description": couper(x["body"], 5000), "statut": statut, "priorite": priorite,
            "echeance": echeance or (jalon.get("dueOn") or "")[:10] or None, "cree": instant(x["createdAt"]), "modifie": instant(x["updatedAt"]),
            "termine": ferme or (instant(x["updatedAt"]) if statut == "terminee" else None),
            "github_id": x["id"], "github_numero": x["number"], "github_url": x["url"] if x["url"].startswith("https://github.com/") else "",
            "github_statut": "Non retenu" if x.get("stateReason") in ("NOT_PLANNED", "DUPLICATE") and ferme else "Fermé" if ferme else colonne,
            "github_assignes": ", ".join(a["login"] for a in x["assignees"]["nodes"])}


class SuiviGitHub:
    def __init__(self, base, comptes, reglages):
        self.b, self.c, self.r = base, comptes, reglages
        self.verrous, self.verrou, self.reveil = {}, threading.Lock(), threading.Event()

    def present(self):
        return str(self.r["integrations"]["github"]).lower() not in ("non", "false", "0") and bool(shutil.which("gh"))

    def etat(self, p):
        """Pour la page : le projet peut-il être suivi, l'est-il, depuis quand, avec quelle erreur ?"""
        if not depot_de(p["depot"]):
            return {"possible": False}
        s = self.b.un("SELECT vu, erreur, nombre FROM synchros WHERE projet = ?", p["id"]) or {"vu": None, "erreur": "", "nombre": 0}
        return {"possible": self.present(), "actif": bool(p["github_taches"]), **s}

    def synchroniser(self, p, u=None):
        """Reprend tous les tickets du projet : {nombre, crees, modifies}. Une erreur est gardée pour la page, puis remontée."""
        with self.verrou:
            v = self.verrous.setdefault(p["id"], threading.Lock())
        with v:
            try:
                r = self._synchroniser(p)
                erreur = ""
                return r
            except (RuntimeError, ValueError) as x:
                erreur = str(x)
                raise
            finally:
                self.b.ecrire("""INSERT INTO synchros (projet, vu, erreur, nombre) VALUES (?,?,?,(SELECT COUNT(*) FROM taches WHERE projet = ? AND github_id IS NOT NULL))
                                 ON CONFLICT (projet) DO UPDATE SET vu = excluded.vu, erreur = excluded.erreur, nombre = excluded.nombre""",
                              p["id"], int(time.time()), erreur, p["id"])
                if u:
                    self.c.noter(u, "tâches synchronisées avec GitHub", p["cle"], erreur)

    def lire(self, proprietaire, nom):
        tickets, curseur = [], None
        while True:
            d = graphql(REQUETE, o=proprietaire, n=nom, c=curseur)["repository"]
            if not d:
                raise ValueError("Dépôt introuvable sur GitHub, ou inaccessible au compte de cette machine.")
            if d["viewerPermission"] not in ECRITURE:
                raise ValueError("Ce dépôt appartient à quelqu'un d'autre : ses tickets ne sont pas repris.")
            if not d["hasIssuesEnabled"]:
                return []
            tickets += d["issues"]["nodes"]
            if not d["issues"]["pageInfo"]["hasNextPage"]:
                return tickets
            curseur = d["issues"]["pageInfo"]["endCursor"]

    def _synchroniser(self, p):
        depot = depot_de(p["depot"])
        if not depot:
            raise ValueError("Le dépôt de ce projet n'est pas sur GitHub.")
        tickets = self.lire(*depot)
        membres = {m["identifiant"].lower(): m["id"] for m in self.b.tous("SELECT u.id, u.identifiant FROM membres m JOIN utilisateurs u ON u.id = m.utilisateur WHERE m.projet = ?", p["id"])}
        crees = modifies = 0
        with self.b.transaction() as t:
            actuelles = {a["github_id"]: dict(a) for a in t.execute("SELECT * FROM taches WHERE projet = ? AND github_id IS NOT NULL", (p["id"],))}
            ids = {k: a["id"] for k, a in actuelles.items()}
            for x in tickets:
                v, a = traduire(x), actuelles.get(x["id"])
                logins = [m["login"].lower() for m in x["assignees"]["nodes"]]
                if logins:  # sans personne sur GitHub, le choix fait dans SaqrFlow est gardé
                    v["assignee"] = next((membres[n] for n in logins if n in membres), None)
                v["blocage"] = ((a or {}).get("blocage") or f"Marquée « {v['github_statut'] or 'bloquée'} » sur GitHub") if v["statut"] == "bloquee" else ""
                v["modifie"] = max(v["modifie"], (a or {}).get("modifie") or 0)  # une retouche faite ici reste datée d'ici
                if not a:
                    ids[x["id"]] = t.execute(f"INSERT INTO taches (projet, {', '.join(v)}) VALUES (?{',?' * len(v)})", (p["id"], *v.values())).lastrowid  # noqa: S608 - colonnes fixes
                    crees += 1
                elif any(a[k] != y for k, y in v.items()):
                    t.execute(f"UPDATE taches SET {', '.join(k + ' = ?' for k in v)} WHERE id = ?", (*v.values(), a["id"]))  # noqa: S608 - colonnes fixes
                    modifies += 1
            for x in tickets:  # dépendances : le premier ticket encore ouvert qui bloque celui-ci
                d = next((ids[y["id"]] for y in x["blockedBy"]["nodes"] if y["state"] == "OPEN" and y["id"] in ids), None)
                t.execute("UPDATE taches SET depend_de = ? WHERE id = ? AND depend_de IS NOT ?", (d, ids[x["id"]], d))
            for k in actuelles.keys() - {x["id"] for x in tickets}:  # ticket supprimé, ou dépôt changé : la tâche reste, à gérer ici
                t.execute("UPDATE taches SET github_id = NULL, github_numero = NULL, github_url = '', github_statut = '', github_assignes = '' WHERE id = ?", (ids[k],))
        return {"nombre": len(tickets), "crees": crees, "modifies": modifies}

    def suivis(self):
        return [p for p in self.b.tous("SELECT * FROM projets WHERE archive = 0 AND github_taches = 1 ORDER BY id") if depot_de(p["depot"])]

    def boucle(self):
        """Tous les projets suivis, à intervalle régulier ou dès qu'un projet est ajouté."""
        while True:
            self.reveil.clear()
            for p in self.suivis():
                try:
                    self.synchroniser(p)
                except Exception as x:  # noqa: BLE001 - un projet en erreur n'empêche pas les autres
                    if not isinstance(x, (RuntimeError, ValueError)):
                        print(f"Suivi GitHub de {p['cle']} : {type(x).__name__} {x}", flush=True)
            self.reveil.wait(max(1, int(self.r["projets"]["github_minutes"])) * 60)

    def demarrer(self):
        if self.present():
            threading.Thread(target=self.boucle, daemon=True, name="suivi-github").start()
