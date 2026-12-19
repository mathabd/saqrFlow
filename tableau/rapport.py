"""Rapport Docker à télécharger : un fichier Markdown pour une personne ou un agent qui doit analyser, ranger ou libérer de la place.

Il ne contient que ce que la page Docker montre déjà : jamais les variables d'environnement, les commandes ni les journaux.
"""
import os
import time


def octets(n):
    if n is None or n < 0:
        return "?"
    for u in ("o", "Ko", "Mo", "Go"):
        if n < 1000 or u == "Go":
            return f"{n:.0f} {u}" if u == "o" or n >= 100 else f"{n:.1f} {u}".replace(".", ",")
        n /= 1000
    return "?"


def chemin(c):
    """Le dossier personnel s'écrit « ~ » : le nom du compte ne sort pas."""
    maison = os.path.expanduser("~")
    return "~" + c[len(maison):] if c == maison or c.startswith(maison + os.sep) else c


def tableau(titres, lignes):
    def cellule(x):
        return " ".join(str("–" if x in (None, "") else x).replace("|", "\\|").split())
    return "\n".join(["| " + " | ".join(titres) + " |", "|" + " --- |" * len(titres)] + ["| " + " | ".join(map(cellule, x)) + " |" for x in lignes]) if lignes else "Aucun."


def date(x):
    """Instant Docker (texte ISO ou secondes) réduit au jour ; vide pour « jamais »."""
    if isinstance(x, (int, float)):
        return time.strftime("%Y-%m-%d", time.localtime(x)) if x > 0 else ""
    return "" if not x or x.startswith("0001") else x[:10]


def _conteneurs(v, ecrits):
    return tableau(["Nom", "État", "Application / service", "Image", "Écrit hors volumes", "Mémoire", "Ports (adresse:public→interne)", "Données (source → dans le conteneur)", "Réseaux", "Redémarrage", "Créé", "Arrêté le"], [
        [c["nom"], c["statut"], " / ".join(x for x in (c["projet"], c["service"]) if x), c["image"], octets(ecrits.get(c["id"])), octets(c["mesure"]["memoire"]) if c["mesure"] else "",
         ", ".join(f"{p['ip']}:{p['public']}→{p['interne']}" for p in c["ports"] if p["public"]), " ; ".join(f"{m['type']} {chemin(m['nom'] or '?')} → {m['vers']}" for m in c["volumes"]),
         ", ".join(c["reseaux"]), c["politique"], date(c["cree"]), "" if c["etat"] == "running" else date(c["fini"])]
        for c in sorted(v["conteneurs"], key=lambda c: (c["etat"] != "running", c["projet"] or "~", c["nom"]))])


def _applications(v):
    groupes = {}
    for c in v["conteneurs"]:
        if c["projet"]:
            groupes.setdefault(c["projet"], []).append(c)
    return tableau(["Application", "En marche", "Dossier Compose", "Volumes"], [
        [n, f"{sum(c['etat'] == 'running' for c in l)} sur {len(l)}", chemin(next((c["dossier"] for c in l if c["dossier"]), "")),
         ", ".join(sorted({m["nom"] for c in l for m in c["volumes"] if m["type"] == "volume"}))] for n, l in sorted(groupes.items())])


def texte(v, nettoyage):
    """Le rapport complet. « v » : vue du moteur Docker, mesures de place comprises."""
    d = v["disque"] or {}
    propres, ecrits, volumes = d.get("propres") or {}, d.get("ecrits") or {}, d.get("volumes") or {}
    reseaux = {}
    for c in v["conteneurs"]:  # Docker ne cite que les conteneurs en marche : les arrêtés comptent aussi
        for n in c["reseaux"]:
            reseaux.setdefault(n, []).append(c["nom"])
    parties = [
        "# Rapport Docker\n\n" + f"Fait le {time.strftime('%d/%m/%Y à %H:%M', time.localtime(v['quand']))} par SaqrFlow, en lecture seule.",
        "Il contient des noms d'applications et des chemins, mais ni variable d'environnement, ni commande, ni journal. « ~ » est le dossier personnel. Relis-le avant de l'envoyer hors de ta machine.",
        "## Pour l'agent qui lit ce rapport\n\n"
        "- Propose un plan, du plus sûr au plus risqué, avec la place rendue par chaque étape. N'exécute rien sans accord.\n"
        "- Un volume contient des données (bases, fichiers). Même attaché à aucun conteneur, il se vérifie et se sauvegarde avant toute suppression.\n"
        "- Évite « docker system prune -a », « docker volume prune » et « docker network prune » : ils suppriment en bloc, conteneurs arrêtés utiles compris.\n"
        "- Les images partagent des couches : « place propre » est le minimum rendu si l'image part seule.\n"
        "- Ce rapport est une photo : vérifie l'état actuel avant d'agir.",
        "## Machine et place occupée\n\n" + tableau(["Élément", "Valeur"], [
            ["Docker", v["version"]], ["Dossier des données", chemin(v["racine"] or "")], ["Processeurs", v["processeurs"]], ["Mémoire", octets(v["memoire"])],
            ["Images", f"{len(v['images'])}, {octets(d.get('images'))}"], ["Cache de construction", f"{octets(d.get('cache'))}, dont {octets(d.get('cache_libre'))} libérables"],
            ["Volumes", f"{len(v['volumes'])}, {octets(sum(x for x in volumes.values() if x > 0) if d else None)}"],
            ["Conteneurs", f"{len(v['conteneurs'])}, dont {sum(c['etat'] == 'running' for c in v['conteneurs'])} en marche ; {octets(sum(ecrits.values()) if d else None)} écrits hors volumes"]]),
        "## Ce qui pourrait partir\n\n" + tableau(["Quoi", "Nombre", "Place rendue", "Ce que tu perds"], [
            [x["titre"], x["nombre"], ("au moins " if x.get("minimum") and x["octets"] is not None else "") + octets(x["octets"]) if x["octets"] is not None else "", x["risque"]] for x in nettoyage]),
        "## Applications Compose\n\n" + _applications(v),
        "## Conteneurs\n\n" + _conteneurs(v, ecrits),
        "## Images\n\n" + tableau(["Nom", "Identifiant", "Taille", "Place propre", "Créée", "Utilisée par"], [
            [", ".join(i["tags"]) or "(sans nom)", i["id"], octets(i["taille"]), octets(propres.get(i["plein"])), date(i["cree"]), ", ".join(i["conteneurs"])]
            for i in sorted(v["images"], key=lambda i: -(propres.get(i["plein"]) or 0))]),
        "## Volumes\n\n" + tableau(["Nom", "Taille", "Application", "Utilisé par", "Créé", "Chemin"], [
            [x["nom"], octets(x["taille"]), x["projet"], ", ".join(x["conteneurs"]) or "personne", date(x["cree"]), chemin(x["chemin"])]
            for x in sorted(v["volumes"], key=lambda x: -(x["taille"] or 0))]),
        "## Cache de construction\n\n" + tableau(["Type", "Éléments", "Taille", "Sans usage depuis 30 jours"], [
            [k, x["nombre"], octets(x["taille"]), octets(x["vieux"])] for k, x in sorted((d.get("cache_types") or {}).items(), key=lambda y: -y[1]["taille"])]),
        "## Réseaux\n\n" + tableau(["Nom", "Pilote", "Adresses", "Application", "Conteneurs, arrêtés compris"], [
            [n["nom"], n["pilote"], ", ".join(n["sous_reseaux"]), n["projet"], ", ".join(sorted(reseaux.get(n["nom"], []))) or ("réseau de Docker" if n["systeme"] else "aucun")] for n in sorted(v["reseaux"], key=lambda n: n["nom"])])]
    return "\n\n".join(parties) + "\n"
