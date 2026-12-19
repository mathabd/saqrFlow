"""Docker de ce PC, par le socket local. Le navigateur ne le voit jamais.

Le socket donne les droits de l'administrateur : seules les lectures et les commandes listées ici sont possibles.
Une suppression vise un élément nommé, demandé par un administrateur, jamais « force » : ce qui sert encore est refusé ici, puis
par Docker lui-même. Un volume demande en plus son nom recopié. Rien n'est supprimé tout seul.
Les variables d'environnement des conteneurs ne sont jamais lues : elles contiennent souvent des secrets.
"""
import calendar
import contextlib
import http.client
import json
import os
import re
import socket
import struct
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import rapport

SOCKET = os.environ.get("DOCKER_SOCKET", "/var/run/docker.sock")
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
INSTANT = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z$")
IMAGE = re.compile(r"^(?:sha256:)?[0-9a-f]{12,64}$")
ARRETES = ("exited", "created", "dead")
ACTIONS = {"demarrer": "start", "arreter": "stop", "redemarrer": "restart"}
SYSTEME = ("bridge", "host", "none", "docker_gwbridge", "ingress")


class Injoignable(RuntimeError):
    pass


class _Unix(http.client.HTTPConnection):
    def __init__(self, delai):
        super().__init__("docker", timeout=delai)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def appel_json(methode, chemin, corps, delai=20):
    return appel(methode, chemin, delai, corps=corps)


def appel(methode, chemin, delai=20, brut=False, corps=None):
    c = _Unix(delai)
    try:
        if corps is None:
            c.request(methode, chemin)
        else:
            c.request(methode, chemin, json.dumps(corps), {"Content-Type": "application/json"})
        r = c.getresponse()
        corps = r.read()
    except PermissionError as e:
        raise Injoignable("Accès au socket Docker refusé : ce compte n'est pas dans le groupe docker.") from e
    except (FileNotFoundError, ConnectionRefusedError) as e:
        raise Injoignable("Docker ne répond pas sur ce PC (service arrêté ou absent).") from e
    except (OSError, http.client.HTTPException) as e:
        raise Injoignable(f"Docker ne répond pas : {e}") from e
    finally:
        c.close()
    if r.status >= 400:
        try:
            motif = json.loads(corps).get("message", "")
        except ValueError:
            motif = ""
        raise RuntimeError(f"Docker a refusé ({r.status}) {motif}".strip())
    if brut:
        return corps
    return json.loads(corps) if corps else {}


def demultiplexer(b):
    """Journal d'un conteneur sans terminal : blocs de 8 octets d'en-tête, puis le texte."""
    if not b or b[0] not in (0, 1, 2) or b[1:4] != b"\0\0\0":
        return b.decode("utf-8", "replace")
    sortie, i = [], 0
    while i + 8 <= len(b):
        n = struct.unpack(">I", b[i + 4:i + 8])[0]
        sortie.append(b[i + 8:i + 8 + n])
        i += 8 + n
    return b"".join(sortie).decode("utf-8", "replace")


def expose(ports):
    """Ports publiés hors de ce PC : joignables par les autres appareils du réseau."""
    return sorted({p["PublicPort"] for p in ports if p.get("PublicPort") and p.get("IP") in ("0.0.0.0", "::", "")})


class Moteur:
    def __init__(self):
        self.verrou = threading.Lock()
        self.mesures, self.disque, self.racines, self.vu, self.remesurer = {}, None, {}, 0, False
        self.lecture, self.sources_lues = threading.Lock(), (0, [])
        self.actif = False
        threading.Thread(target=self._boucle, daemon=True).start()

    # --- Mesures lentes, en arrière-plan et seulement quand une page les lit
    def _boucle(self):
        dernier_df = 0
        while True:
            if time.time() - self.vu < 120:
                try:
                    en_cours = [c["Id"] for c in appel("GET", "/containers/json")]
                    with ThreadPoolExecutor(8) as ex:
                        m = dict(zip(en_cours, ex.map(self._mesure, en_cours)))
                    with self.verrou:
                        self.mesures = {k: v for k, v in m.items() if v}
                    if self.remesurer or time.time() - dernier_df > 300:
                        self.remesurer = False
                        self._peser()
                        dernier_df = time.time()
                except Exception:  # noqa: BLE001 - la page affiche l'erreur à la lecture suivante
                    pass
            time.sleep(10)

    def _peser(self, delai=120):
        df = appel("GET", "/system/df", delai=delai)
        with self.verrou:
            self.disque = {"quand": int(time.time()), "volumes": {v["Name"]: v["UsageData"]["Size"] for v in df.get("Volumes") or [] if v.get("UsageData")}, **tailles(df)}

    def rapport(self):
        """Rapport à télécharger. La place est mesurée si elle ne l'a pas encore été."""
        if not self.disque:
            self._peser(300)
        v = self.vue()
        return rapport.texte(v, nettoyage(v))

    @staticmethod
    def _mesure(cid):
        try:
            s = appel("GET", f"/containers/{cid}/stats?stream=false", delai=15)
        except Exception:  # noqa: BLE001
            return None
        cpu, pre = s["cpu_stats"], s["precpu_stats"]
        dt = cpu["cpu_usage"]["total_usage"] - pre["cpu_usage"].get("total_usage", 0)
        ds = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
        n = cpu.get("online_cpus") or 1
        mem = s.get("memory_stats", {})
        utile = mem.get("usage", 0) - mem.get("stats", {}).get("inactive_file", 0)
        net = s.get("networks") or {}
        return {"cpu": round(100 * dt / ds * n, 1) if ds > 0 and dt >= 0 else None, "memoire": max(utile, 0), "limite": mem.get("limit"),
                "recu": sum(x["rx_bytes"] for x in net.values()), "envoye": sum(x["tx_bytes"] for x in net.values())}

    def _racine(self, image_id):
        """Image lancée en administrateur (aucun utilisateur déclaré) ; ne change pas : gardé."""
        if image_id not in self.racines:
            try:
                u = appel("GET", f"/images/{image_id}/json")["Config"].get("User") or ""
                self.racines[image_id] = u in ("", "0", "root") or u.startswith(("0:", "root:"))
            except Exception:  # noqa: BLE001
                return None
        return self.racines[image_id]

    # --- Vue complète
    def vue(self):
        self.vu = time.time()
        info = appel("GET", "/info")
        conteneurs = appel("GET", "/containers/json?all=1")
        images = appel("GET", "/images/json")
        volumes = appel("GET", "/volumes").get("Volumes") or []
        reseaux = appel("GET", "/networks")
        with ThreadPoolExecutor(8) as ex:
            details = dict(zip([c["Id"] for c in conteneurs], ex.map(lambda c: appel("GET", f"/containers/{c['Id']}/json"), conteneurs)))
            membres = dict(zip([n["Id"] for n in reseaux], ex.map(lambda n: appel("GET", f"/networks/{n['Id']}").get("Containers") or {}, reseaux)))
        with self.verrou:
            mesures, disque = dict(self.mesures), self.disque
        nom = {c["Id"]: c["Names"][0].lstrip("/") for c in conteneurs}
        utilisees = {}
        C = []
        for c in conteneurs:
            d, lab = details[c["Id"]], c.get("Labels") or {}
            utilisees.setdefault(c["ImageID"], []).append(nom[c["Id"]])
            etat = d["State"]
            C.append({"id": c["Id"][:12], "nom": nom[c["Id"]], "image": c["Image"], "image_id": c["ImageID"], "etat": c["State"], "statut": c["Status"],
                      "sante": (etat.get("Health") or {}).get("Status"), "code": etat.get("ExitCode"), "erreur": etat.get("Error") or "",
                      "projet": lab.get("com.docker.compose.project"), "service": lab.get("com.docker.compose.service"),
                      "depend": [x.split(":")[0] for x in lab.get("com.docker.compose.depends_on", "").split(",") if x], "supprimable": c["State"] in ARRETES,
                      "dossier": lab.get("com.docker.compose.project.working_dir"), "cree": c["Created"],
                      "demarre": etat.get("StartedAt"), "fini": etat.get("FinishedAt"), "redemarrages": d.get("RestartCount", 0),
                      "politique": d["HostConfig"]["RestartPolicy"]["Name"] or "no", "memoire_max": d["HostConfig"].get("Memory") or 0,
                      "cpu_max": (d["HostConfig"].get("NanoCpus") or 0) / 1e9, "utilisateur": d["Config"].get("User") or "",
                      "privilegie": d["HostConfig"].get("Privileged", False),
                      "ports": [{"ip": p.get("IP", ""), "public": p.get("PublicPort"), "interne": p["PrivatePort"], "type": p["Type"]} for p in c["Ports"]],
                      "expose": expose(c["Ports"]), "reseaux": sorted(c["NetworkSettings"]["Networks"]),
                      "volumes": [{"nom": m.get("Name") or m.get("Source"), "type": m["Type"], "vers": m["Destination"], "ecriture": m.get("RW", True)} for m in c["Mounts"]],
                      "mesure": mesures.get(c["Id"])})
        I = []
        for i in images:
            I.append({"id": i["Id"].split(":")[-1][:12], "plein": i["Id"], "tags": [t for t in i.get("RepoTags") or [] if t != "<none>:<none>"],
                      "digest": (i.get("RepoDigests") or [""])[0].split("@")[-1], "taille": i["Size"], "cree": i["Created"],
                      "conteneurs": utilisees.get(i["Id"], []), "racine": self._racine(i["Id"]) if i["Id"] in utilisees else None})
        V = []
        attache = {}
        for c in C:
            for m in c["volumes"]:
                if m["type"] == "volume":
                    attache.setdefault(m["nom"], []).append(c["nom"])
        for v in volumes:
            lab = v.get("Labels") or {}
            V.append({"nom": v["Name"], "chemin": v.get("Mountpoint", ""), "pilote": v["Driver"], "cree": v.get("CreatedAt"), "projet": lab.get("com.docker.compose.project"),
                      "anonyme": bool(re.fullmatch(r"[0-9a-f]{64}", v["Name"])), "conteneurs": attache.get(v["Name"], []),
                      "taille": (disque or {}).get("volumes", {}).get(v["Name"])})
        N, arretes = [], {}
        for c in C:
            if c["etat"] != "running":
                for r in c["reseaux"]:
                    arretes.setdefault(r, []).append(c["nom"])
        for n in reseaux:
            s = [x["Subnet"] for x in (n.get("IPAM") or {}).get("Config") or [] if x.get("Subnet")]
            marche, repos = sorted(nom.get(k, k[:12]) for k in membres[n["Id"]]), sorted(arretes.get(n["Name"], []))
            N.append({"nom": n["Name"], "pilote": n["Driver"], "interne": n.get("Internal", False), "sous_reseaux": s,
                      "projet": (n.get("Labels") or {}).get("com.docker.compose.project"),
                      "conteneurs": marche, "arretes": repos,
                      "systeme": n["Name"] in SYSTEME, "classe": "systeme" if n["Name"] in SYSTEME else "actif" if marche else "dormant" if repos else "orphelin"})
        return {"quand": int(time.time()), "version": info.get("ServerVersion"), "racine": info.get("DockerRootDir"), "processeurs": info.get("NCPU"),
                "memoire": info.get("MemTotal"), "conteneurs": C, "images": I, "volumes": V, "reseaux": N,
                "disque": disque,
                "mesures_age": 10 if mesures else None}

    def journal(self, cid, lignes=2000, depuis=""):
        """Dernières lignes horodatées ; avec « depuis » (heure de la dernière ligne lue), seulement la suite."""
        if not ID.match(cid) or (depuis and not INSTANT.match(depuis)):
            raise ValueError("conteneur ou instant invalide")
        apres = f"&since={calendar.timegm(time.strptime(depuis[:19], '%Y-%m-%dT%H:%M:%S'))}{depuis[19:-1]}" if depuis else ""
        t = demultiplexer(appel("GET", f"/containers/{cid}/logs?stdout=1&stderr=1&timestamps=1&tail={min(max(lignes, 10), 5000)}{apres}", brut=True))
        # Docker inclut l'instant demandé : les lignes déjà lues sont retirées.
        return "".join(x for x in t.splitlines(keepends=True) if x.split(" ", 1)[0] > depuis) if depuis else t

    def sources(self, compter):
        """Conteneurs et nombre d'erreurs et d'avertissements de la dernière heure. Gardé 10 s : plusieurs pages peuvent le lire."""
        with self.lecture:
            if time.time() - self.sources_lues[0] < 10:
                return self.sources_lues[1]
            debut = int(time.time()) - 3600

            def une(c):
                e = a = None
                if c["State"] == "running":
                    with contextlib.suppress(RuntimeError, Injoignable):
                        e, a = compter(demultiplexer(appel("GET", f"/containers/{c['Id']}/logs?stdout=1&stderr=1&tail=2000&since={debut}", brut=True)))
                return {"id": c["Id"][:12], "nom": c["Names"][0].lstrip("/"), "projet": (c.get("Labels") or {}).get("com.docker.compose.project") or "",
                        "etat": c["State"], "statut": c["Status"], "erreurs": e, "alertes": a}
            with ThreadPoolExecutor(8) as ex:
                self.sources_lues = (time.time(), list(ex.map(une, appel("GET", "/containers/json?all=1"))))
            return self.sources_lues[1]

    def agir(self, action, cid):
        if action not in ACTIONS or not ID.match(cid):
            raise ValueError("action invalide")
        appel("POST", f"/containers/{cid}/{ACTIONS[action]}?t=20", delai=60)

    @staticmethod
    def detail(cid):
        """Où vivent les fichiers d'un conteneur. Ni ses variables ni sa commande : elles portent souvent des secrets."""
        if not ID.match(cid):
            raise ValueError("conteneur invalide")
        d = appel("GET", f"/containers/{cid}/json?size=1", delai=60)
        lab = d["Config"].get("Labels") or {}
        return {"nom": d["Name"].lstrip("/"), "image": d["Config"]["Image"], "etat": d["State"]["Status"], "journal": d.get("LogPath") or "", "ecrit": d.get("SizeRw") or 0,
                "compose": [x for x in lab.get("com.docker.compose.project.config_files", "").split(",") if x],
                "montages": [{"type": m["Type"], "source": m.get("Source") or "", "vers": m["Destination"], "ecriture": m.get("RW", True)} for m in d.get("Mounts") or []],
                "reseaux": [{"nom": k, "ip": v.get("IPAddress") or ""} for k, v in (d["NetworkSettings"].get("Networks") or {}).items()]}

    def supprimer(self, genre, ident, confirme=""):
        """Supprime un élément qui ne sert plus. Renvoie {nom, libere}. Refus expliqué par RuntimeError."""
        faire = {"conteneur": self._oter_conteneur, "image": self._oter_image, "volume": self._oter_volume, "reseau": self._oter_reseau}.get(genre)
        if genre == "cache":
            r = {"nom": "cache de construction", "libere": appel("POST", "/build/prune", delai=900).get("SpaceReclaimed", 0)}
        elif not faire or not isinstance(ident, str):
            raise ValueError("suppression inconnue")
        else:
            r = {"nom": faire(ident, confirme), "libere": None}
        self.remesurer = True
        return r

    @staticmethod
    def _oter_conteneur(cid, _confirme):
        if not ID.match(cid):
            raise ValueError("conteneur invalide")
        d = appel("GET", f"/containers/{cid}/json")
        nom = d["Name"].lstrip("/")
        if d["State"]["Status"] not in ARRETES:
            raise RuntimeError(f"« {nom} » est en marche : arrête-le d'abord.")
        appel("DELETE", f"/containers/{d['Id']}?force=0&v=0", delai=60)  # ses volumes restent, même anonymes
        return nom

    @staticmethod
    def _oter_image(iid, _confirme):
        if not IMAGE.match(iid):
            raise ValueError("image invalide")
        d = appel("GET", f"/images/{iid}/json")
        tags = [t for t in d.get("RepoTags") or [] if t != "<none>:<none>"]
        servent = [c["Names"][0].lstrip("/") for c in appel("GET", "/containers/json?all=1") if c["ImageID"] == d["Id"]]
        if servent:
            raise RuntimeError(f"Cette image sert à {', '.join(servent[:3])}{'…' if len(servent) > 3 else ''}.")
        for ref in tags or [d["Id"]]:  # nom par nom : effacer par identifiant demanderait « force » dès le deuxième nom
            appel("DELETE", f"/images/{urllib.parse.quote(ref, safe='')}?force=0", delai=120)
        return ", ".join(tags) or d["Id"][7:19]

    @staticmethod
    def _oter_volume(nom, confirme):
        if not ID.match(nom):
            raise ValueError("volume invalide")
        if confirme not in (nom, nom[:12] if re.fullmatch(r"[0-9a-f]{64}", nom) else nom):
            raise RuntimeError("Recopie le nom exact du volume pour confirmer.")
        servent = [c["Names"][0].lstrip("/") for c in appel("GET", "/containers/json?all=1") if any(m.get("Name") == nom for m in c["Mounts"])]
        if servent:
            raise RuntimeError(f"Ce volume sert à {', '.join(servent[:3])}{'…' if len(servent) > 3 else ''}, même à l'arrêt.")
        appel("DELETE", f"/volumes/{nom}", delai=60)
        return nom

    @staticmethod
    def _oter_reseau(nom, _confirme):
        if not ID.match(nom) or nom in SYSTEME:
            raise ValueError("réseau invalide")
        n = next((x for x in appel("GET", "/networks") if x["Name"] == nom), None)
        if not n:
            raise RuntimeError("Réseau introuvable.")
        # Un conteneur arrêté garde son réseau : Docker ne le cite pas parmi les membres, il faut le demander.
        if any(nom in ((c.get("NetworkSettings") or {}).get("Networks") or {}) for c in appel("GET", "/containers/json?all=1")):
            raise RuntimeError("Ce réseau sert encore à un conteneur, même arrêté.")
        appel("DELETE", f"/networks/{n['Id']}")
        return nom


def tailles(df):
    """Place réelle. Les images partagent des couches : additionner leurs tailles les compterait plusieurs fois.
    « propres » : ce qu'une image est seule à occuper, donc le minimum rendu si elle part."""
    cache, types, limite = df.get("BuildCache") or [], {}, time.strftime("%Y-%m-%d", time.gmtime(time.time() - 30 * 86400))
    for x in cache:
        t = types.setdefault(x.get("Type") or "autre", {"nombre": 0, "taille": 0, "vieux": 0})
        t["nombre"] += 1
        t["taille"] += x["Size"]
        t["vieux"] += x["Size"] if (x.get("LastUsedAt") or x.get("CreatedAt") or "9")[:10] < limite else 0
    return {"images": df.get("LayersSize"),
            "propres": {i["Id"]: i["Size"] - i["SharedSize"] for i in df.get("Images") or [] if i.get("SharedSize", -1) >= 0},
            "ecrits": {c["Id"][:12]: c.get("SizeRw") or 0 for c in df.get("Containers") or []}, "cache_types": types,
            "cache": sum(x["Size"] for x in cache), "cache_libre": sum(x["Size"] for x in cache if not x.get("InUse") and not x.get("Shared"))}


def nettoyage(v):
    """Ce qu'un nettoyage pourrait retirer, sans rien retirer. Les volumes ne sont jamais proposés en bloc."""
    arretes = [c for c in v["conteneurs"] if c["etat"] in ("exited", "created", "dead")]
    gardees = {c["image_id"] for c in v["conteneurs"]}
    sans_nom = [i for i in v["images"] if not i["tags"] and i["plein"] not in gardees]
    inutilisees = [i for i in v["images"] if i["tags"] and i["plein"] not in gardees]
    libres = [n for n in v["reseaux"] if not n["systeme"] and not n["conteneurs"]]
    # Un conteneur arrêté n'apparaît pas parmi les membres d'un réseau : prévenir s'il en dépend.
    dependants = sorted({c["nom"] for c in arretes for n in libres if n["nom"] in c["reseaux"]})
    orphelins = [x for x in v["volumes"] if not x["conteneurs"]]
    d = v.get("disque") or {}
    propres = d.get("propres") or {}

    def place(images):
        return sum(propres.get(i["plein"], 0) for i in images) if propres else None
    return [
        {"cle": "conteneurs", "titre": "Conteneurs arrêtés", "nombre": len(arretes), "octets": None,
         "liste": [f"{c['nom']} ({c['statut']})" for c in arretes], "commande": "docker container prune",
         "risque": "Leurs fichiers internes non enregistrés dans un volume sont perdus. Un service Compose arrêté se recrée avec « docker compose up »."},
        {"cle": "sans_nom", "titre": "Images sans nom, inutilisées", "nombre": len(sans_nom), "octets": place(sans_nom), "minimum": True,
         "liste": [i["id"] for i in sans_nom], "commande": "docker image prune", "risque": "Anciennes versions remplacées : les supprimer est sans conséquence en général."},
        {"cle": "images", "titre": "Images nommées qu'aucun conteneur n'utilise", "nombre": len(inutilisees), "octets": place(inutilisees), "minimum": True,
         "liste": [", ".join(i["tags"]) for i in inutilisees], "commande": "docker image prune -a",
         "risque": "Elles seront retéléchargées ou reconstruites au prochain usage. La place partagée avec d'autres images n'est rendue que si toutes partent."},
        {"cle": "cache", "titre": "Cache de construction", "nombre": None, "octets": d.get("cache_libre"),
         "liste": [], "commande": "docker builder prune", "risque": "Les prochaines constructions d'images seront plus lentes, une fois."},
        {"cle": "reseaux", "titre": "Réseaux sans conteneur en marche", "nombre": len(libres), "octets": None,
         "liste": [n["nom"] for n in libres], "commande": None,
         "risque": "Pas de « docker network prune » : il retirerait aussi les réseaux de conteneurs arrêtés, qui ne redémarreraient plus. "
                   "L'onglet Réseaux permet de supprimer un par un ceux sans aucun conteneur, même arrêté."
                   + (f" {len(dependants)} conteneur(s) arrêté(s) dépendent de ces réseaux : {', '.join(dependants[:8])}" + ("…" if len(dependants) > 8 else ".") if dependants else "")},
        {"cle": "volumes", "titre": "Volumes attachés à aucun conteneur", "nombre": len(orphelins), "octets": sum(x["taille"] or 0 for x in orphelins) if d else None,
         "liste": [x["nom"] + (f" ({x['projet']})" if x["projet"] else "") for x in orphelins], "commande": None,
         "risque": "Ils contiennent des données, par exemple des bases. Pas de suppression groupée : vérifie chacun et sauvegarde-le avant."},
    ]
