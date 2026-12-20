"""Base SQLite de SaqrFlow et ses migrations numérotées.

Chaque migration s'applique une fois, dans une transaction, après une copie de la base.
Une nouvelle version du schéma s'ajoute à la fin de MIGRATIONS ; on ne modifie jamais une migration publiée.
"""
import os
import re
import sqlite3
import threading
import time

MIGRATIONS = [
    # 1 : comptes, projets, tâches, journal
    """
    CREATE TABLE utilisateurs (
        id INTEGER PRIMARY KEY, identifiant TEXT NOT NULL UNIQUE COLLATE NOCASE, nom TEXT NOT NULL,
        mot_de_passe TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('admin','membre','lecteur')),
        statut TEXT NOT NULL DEFAULT 'actif' CHECK (statut IN ('actif','suspendu')),
        cree INTEGER NOT NULL, derniere_connexion INTEGER);
    CREATE TABLE sessions (
        jeton TEXT PRIMARY KEY, utilisateur INTEGER NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
        cree INTEGER NOT NULL, expire INTEGER NOT NULL);
    CREATE TABLE projets (
        id INTEGER PRIMARY KEY, cle TEXT NOT NULL UNIQUE, nom TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
        depot TEXT NOT NULL DEFAULT '', branche TEXT NOT NULL DEFAULT 'main', dossier TEXT NOT NULL DEFAULT '',
        cree INTEGER NOT NULL, cree_par INTEGER REFERENCES utilisateurs(id), archive INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE membres (
        projet INTEGER NOT NULL REFERENCES projets(id) ON DELETE CASCADE,
        utilisateur INTEGER NOT NULL REFERENCES utilisateurs(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('responsable','contributeur','observateur')),
        PRIMARY KEY (projet, utilisateur));
    CREATE TABLE taches (
        id INTEGER PRIMARY KEY, projet INTEGER NOT NULL REFERENCES projets(id) ON DELETE CASCADE,
        titre TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
        statut TEXT NOT NULL DEFAULT 'a_faire' CHECK (statut IN ('a_faire','en_cours','bloquee','terminee')),
        priorite TEXT NOT NULL DEFAULT 'normale' CHECK (priorite IN ('basse','normale','haute')),
        assignee INTEGER REFERENCES utilisateurs(id) ON DELETE SET NULL, echeance TEXT,
        blocage TEXT NOT NULL DEFAULT '', depend_de INTEGER REFERENCES taches(id) ON DELETE SET NULL,
        cree INTEGER NOT NULL, cree_par INTEGER REFERENCES utilisateurs(id), modifie INTEGER NOT NULL, termine INTEGER);
    CREATE INDEX taches_projet ON taches(projet, statut);
    CREATE TABLE journal (
        id INTEGER PRIMARY KEY, quand INTEGER NOT NULL, utilisateur INTEGER, identifiant TEXT NOT NULL DEFAULT '',
        action TEXT NOT NULL, cible TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '', adresse TEXT NOT NULL DEFAULT '');
    CREATE INDEX journal_quand ON journal(quand);
    """,
    # 2 : agents, pipelines, environnements, exécutions
    """
    CREATE TABLE agents (
        id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE, type TEXT NOT NULL CHECK (type IN ('local','ssh','docker')),
        adresse TEXT NOT NULL DEFAULT '', image TEXT NOT NULL DEFAULT '', dossier TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '', outils TEXT NOT NULL DEFAULT '{}', verifie INTEGER, actif INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE pipelines (
        projet INTEGER PRIMARY KEY REFERENCES projets(id) ON DELETE CASCADE,
        modeles TEXT NOT NULL DEFAULT '[]', etapes TEXT NOT NULL DEFAULT '[]', outils TEXT NOT NULL DEFAULT '{}',
        artefacts TEXT NOT NULL DEFAULT '', image TEXT NOT NULL DEFAULT '', valide INTEGER NOT NULL DEFAULT 0,
        modifie INTEGER NOT NULL, modifie_par INTEGER);
    CREATE TABLE environnements (
        id INTEGER PRIMARY KEY, projet INTEGER NOT NULL REFERENCES projets(id) ON DELETE CASCADE, nom TEXT NOT NULL,
        agent INTEGER REFERENCES agents(id) ON DELETE SET NULL, branche TEXT NOT NULL DEFAULT '',
        variables TEXT NOT NULL DEFAULT '{}', cible TEXT NOT NULL DEFAULT '', protege INTEGER NOT NULL DEFAULT 0,
        ordre INTEGER NOT NULL DEFAULT 0, UNIQUE (projet, nom));
    CREATE TABLE executions (
        id INTEGER PRIMARY KEY, projet INTEGER NOT NULL REFERENCES projets(id) ON DELETE CASCADE,
        environnement INTEGER REFERENCES environnements(id) ON DELETE SET NULL, agent TEXT NOT NULL DEFAULT '',
        statut TEXT NOT NULL CHECK (statut IN ('en_attente','en_cours','reussi','echec','annule')),
        etapes TEXT NOT NULL DEFAULT '[]', revision TEXT NOT NULL DEFAULT '', branche TEXT NOT NULL DEFAULT '',
        demande_par INTEGER REFERENCES utilisateurs(id), cree INTEGER NOT NULL, debut INTEGER, fin INTEGER, erreur TEXT NOT NULL DEFAULT '');
    CREATE INDEX executions_projet ON executions(projet, id);
    """,
    # 3 : lancement local d'un projet
    """
    CREATE TABLE locaux (
        projet INTEGER PRIMARY KEY REFERENCES projets(id) ON DELETE CASCADE,
        commande TEXT NOT NULL, dossier TEXT NOT NULL DEFAULT '');
    """,
    # 4 : tâches reprises des tickets GitHub (github_id : identifiant stable, même si le dépôt est renommé)
    """
    ALTER TABLE taches ADD COLUMN github_id TEXT;
    ALTER TABLE taches ADD COLUMN github_numero INTEGER;
    ALTER TABLE taches ADD COLUMN github_url TEXT NOT NULL DEFAULT '';
    ALTER TABLE taches ADD COLUMN github_statut TEXT NOT NULL DEFAULT '';
    ALTER TABLE taches ADD COLUMN github_assignes TEXT NOT NULL DEFAULT '';
    CREATE UNIQUE INDEX taches_github ON taches(projet, github_id) WHERE github_id IS NOT NULL;
    ALTER TABLE projets ADD COLUMN github_taches INTEGER NOT NULL DEFAULT 0;
    UPDATE projets SET github_taches = 1 WHERE cree_par IN (SELECT id FROM utilisateurs WHERE role = 'admin');
    CREATE TABLE synchros (
        projet INTEGER PRIMARY KEY REFERENCES projets(id) ON DELETE CASCADE,
        vu INTEGER NOT NULL, erreur TEXT NOT NULL DEFAULT '', nombre INTEGER NOT NULL DEFAULT 0);
    """,
    # 5 : remplissage automatique (fait une fois par projet) et lancement à chaque commit
    """
    ALTER TABLE projets ADD COLUMN prepare INTEGER;
    ALTER TABLE environnements ADD COLUMN auto INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE environnements ADD COLUMN auto_vu TEXT NOT NULL DEFAULT '';
    ALTER TABLE environnements ADD COLUMN auto_par INTEGER REFERENCES utilisateurs(id) ON DELETE SET NULL;
    ALTER TABLE environnements ADD COLUMN auto_erreur TEXT NOT NULL DEFAULT '';
    ALTER TABLE executions ADD COLUMN auto INTEGER NOT NULL DEFAULT 0;
    """,
    # 6 : résultats des tests, lancement planifié (planif : « 12345 02:30 », jours de la semaine puis heure ; executions.auto vaut alors 2)
    """
    ALTER TABLE executions ADD COLUMN tests TEXT NOT NULL DEFAULT '';
    ALTER TABLE environnements ADD COLUMN planif TEXT NOT NULL DEFAULT '';
    ALTER TABLE environnements ADD COLUMN planif_vu INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE environnements ADD COLUMN planif_par INTEGER REFERENCES utilisateurs(id) ON DELETE SET NULL;
    ALTER TABLE environnements ADD COLUMN planif_erreur TEXT NOT NULL DEFAULT '';
    CREATE INDEX executions_environnement ON executions(environnement, id);
    """,
    # 7 : choix au lancement (variables changées, exécution rejouée) et temps passé à attendre un accord
    """
    ALTER TABLE executions ADD COLUMN variables TEXT NOT NULL DEFAULT '{}';
    ALTER TABLE executions ADD COLUMN rejoue INTEGER;
    ALTER TABLE executions ADD COLUMN attente INTEGER NOT NULL DEFAULT 0;
    """,
    # 8 : pipeline suivi dans le dépôt (empreinte validée ; empreinte différente vue ensuite) et réglages changés depuis la page
    """
    ALTER TABLE pipelines ADD COLUMN fichier TEXT NOT NULL DEFAULT '';
    ALTER TABLE pipelines ADD COLUMN fichier_vu TEXT NOT NULL DEFAULT '';
    CREATE TABLE preferences (cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
    """,
    # 9 : tests par étape, gardés plus longtemps que les exécutions (pas de lien vers elles : elles sont effacées avant)
    """
    CREATE TABLE bilans_tests (
        projet INTEGER NOT NULL REFERENCES projets(id) ON DELETE CASCADE, execution INTEGER NOT NULL, quand INTEGER NOT NULL,
        environnement TEXT NOT NULL DEFAULT '', etape TEXT NOT NULL DEFAULT '', niveau TEXT NOT NULL DEFAULT '',
        total INTEGER NOT NULL, reussis INTEGER NOT NULL, echecs INTEGER NOT NULL, ignores INTEGER NOT NULL, duree REAL NOT NULL);
    CREATE INDEX bilans_tests_projet ON bilans_tests(projet, execution);
    """,
    # 10 : part des lignes couvertes par les tests d'une étape, en pourcentage (vide : non mesurée)
    """
    ALTER TABLE bilans_tests ADD COLUMN couverture INTEGER;
    """,
]
# Écritures qui changent ce que les pages montrent. Ni « agents » ni « sessions » : lire une page les modifie, elle se relirait sans fin.
VISIBLES = re.compile(r"\s*(?:INSERT INTO|UPDATE|DELETE FROM)\s+(?:projets|membres|taches|pipelines|environnements|executions|locaux)\b")


class Base:
    """Une connexion par fil ; écritures sérialisées par SQLite (WAL)."""

    def __init__(self, chemin):
        self.chemin = chemin
        self.signaler = lambda: None  # appelé après chaque écriture visible
        self.local = threading.local()
        os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
        self.migrer()

    def cx(self):
        c = getattr(self.local, "c", None)
        if c is None:
            c = sqlite3.connect(self.chemin, timeout=15, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys = ON")
            c.execute("PRAGMA journal_mode = WAL")
            c.execute("PRAGMA busy_timeout = 15000")
            self.local.c = c
        return c

    def fermer(self):
        """Ferme la connexion du fil courant (fin d'une exécution en arrière-plan)."""
        c = getattr(self.local, "c", None)
        if c is not None:
            c.close()
            self.local.c = None

    def version(self):
        return self.cx().execute("PRAGMA user_version").fetchone()[0]

    def migrer(self):
        """Applique les migrations manquantes. Copie la base existante avant la première."""
        v = self.version()
        if v > len(MIGRATIONS):
            self.fermer()
            raise RuntimeError(f"Base en version {v}, plus récente que ce programme ({len(MIGRATIONS)}). Mets SaqrFlow à jour.")
        if 0 < v < len(MIGRATIONS):
            # API de sauvegarde de SQLite : copie cohérente, journal WAL compris.
            copie = sqlite3.connect(f"{self.chemin}.avant-v{v + 1}-{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                self.cx().backup(copie)
            finally:
                copie.close()
        for n in range(v, len(MIGRATIONS)):
            c = self.cx()
            c.execute("BEGIN IMMEDIATE")
            try:
                for instruction in [x.strip() for x in MIGRATIONS[n].split(";") if x.strip()]:
                    c.execute(instruction)
                c.execute(f"PRAGMA user_version = {n + 1}")
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise

    def un(self, sql, *p):
        r = self.cx().execute(sql, p).fetchone()
        return dict(r) if r else None

    def tous(self, sql, *p):
        return [dict(r) for r in self.cx().execute(sql, p).fetchall()]

    def ecrire(self, sql, *p):
        i = self.cx().execute(sql, p).lastrowid
        if VISIBLES.match(sql):
            self.signaler()
        return i

    def transaction(self):
        return _Transaction(self.cx(), self)


class _Transaction:
    def __init__(self, c, base):
        self.c, self.base = c, base

    def __enter__(self):
        self.c.execute("BEGIN IMMEDIATE")
        return self.c

    def __exit__(self, t, *_):
        self.c.execute("ROLLBACK" if t else "COMMIT")
        if not t:
            self.base.signaler()
