"""Outils de tests reconnus : descriptions fournies et ajoutées, scripts du projet, parties d'un dépôt mixte, étapes proposées. Rien n'est exécuté ici."""
import glob
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_saqrflow as commun  # noqa: E402
from saqrflow import bilans, cadres, modeles, resultats  # noqa: E402

MINIMAL = 'nom = "X"\nniveau = "e2e"\n[detection]\nfichiers = ["x.conf"]\n[execution]\ncommande = "x"\n'


def paquet(scripts, **deps):
    return json.dumps({"scripts": scripts, "devDependencies": {k.replace("_", "-"): "1" for k in deps}})


class Reconnaissance(commun.Detection):
    def proposes(self, fichiers, **choix):
        d = self.depot(fichiers)
        comp = [{**c, **choix} for c in modeles.detecter(d)]
        return [e for e in modeles.construire(d, comp)["etapes"] if e["type"] == "tester"]

    def test_outils_fournis(self):
        cas = {
            "Tests unitaires (JUnit)": {"pom.xml": "<project/>", "coeur/src/test/java/A.java": ""},
            "Tests d'intégration (Failsafe)": {"pom.xml": "<plugin><artifactId>maven-failsafe-plugin</artifactId><executions><goal>verify</goal></executions></plugin>"},
            "Tests unitaires (Gradle)": {"build.gradle": "", "src/test/java/A.java": ""},
            "Tests d'intégration (Gradle)": {"build.gradle.kts": 'tasks.register<Test>("integrationTest")'},
            "Tests de bout en bout (Espresso)": {"app/build.gradle": "com.android.application", "app/src/androidTest/A.kt": ""},
            "Tests unitaires (Cargo)": {"Cargo.toml": ""},
            "Tests unitaires (pytest)": {"pyproject.toml": "[tool.poetry]\n[tool.pytest.ini_options]"},
            "Tests fonctionnels (Behave)": {"requirements.txt": "", "features/steps/a.py": ""},
            "Tests fonctionnels (Robot Framework)": {"requirements.txt": "", "tests/a.robot": ""},
            "Tests unitaires (Vitest)": {"package.json": paquet({}, vitest=1)},
            "Tests unitaires (Jest)": {"package.json": paquet({"test": "jest"})},
            "Tests de bout en bout (Playwright)": {"package.json": "{}", "playwright.config.ts": ""},
            "Tests de bout en bout (Cypress)": {"package.json": "{}", "cypress.config.js": ""},
            "Tests unitaires (Node.js)": {"package.json": paquet({"test": "node --test"})}}
        for nom, fichiers in cas.items():
            with self.subTest(nom):
                e = self.proposes(fichiers)
                self.assertEqual([x["nom"] for x in e], [nom])
                self.assertNotRegex(e[0]["commande"], r"\{(?:maven|gradle|lanceur|script|run|activer|verrou)\}")
                self.app_verifie(e)

    def app_verifie(self, etapes):
        """Ce qui est proposé doit passer la même vérification qu'une saisie."""
        from saqrflow import pipelines
        self.assertEqual(len(pipelines.Pipelines._verifier({"etapes": etapes})["etapes"]), len(etapes))

    def test_failsafe_cite_sans_etre_branche(self):
        for pom in ("<!-- maven-failsafe-plugin</artifactId><goal>verify</goal> -->", "<plugin><artifactId>maven-failsafe-plugin</artifactId></plugin><plugin><goal>verify</goal></plugin>"):
            self.assertEqual([e["nom"] for e in self.proposes({"pom.xml": pom})], ["Tests"])  # l'étape du modèle

    def test_scripts_du_projet(self):
        e = self.proposes({"pnpm-lock.yaml": "", "package.json": paquet({"test": "pnpm run test:unit && pnpm run test:e2e", "test:unit": "vitest run --config u.ts", "test:e2e": "playwright test --project=chromium",
                                                                      "test:watch": "vitest", "test:integration": "docker compose up -d && node it.js", "build:e2e": "vite build"}, vitest=1), "playwright.config.ts": ""})
        self.assertEqual([(x["nom"], x["niveau"]) for x in e], [("Tests unitaires (Vitest)", "unitaires"), ("Tests d'intégration (test:integration)", "integration"), ("Tests de bout en bout (Playwright)", "e2e")])
        self.assertTrue(e[0]["commande"].endswith("--config u.ts"))
        self.assertEqual(e[1]["commande"], "npx --yes pnpm run test:integration")
        self.assertNotIn("tests_exiges", e[1])  # rien ne dit qu'il écrit un rapport
        self.assertTrue(e[2]["commande"].endswith("--project=chromium"))

    def test_script_compose_garde_tel_quel(self):
        e = self.proposes({"package.json": paquet({"test": "NODE_ENV=test vitest run && echo $X"}, vitest=1)})
        self.assertEqual([(x["nom"], x["commande"], "rapports" in x) for x in e], [("Tests unitaires (Vitest)", "npm run test", False)])
        self.assertEqual([x["nom"] for x in self.proposes({"package.json": paquet({"test": "sh tout.sh"})})], ["Tests"])
        self.assertEqual(self.proposes({"package.json": paquet({"test": 'echo "Error: no test specified" && exit 1'})}), [])
        self.assertEqual(self.proposes({"package.json": "[]"}), [])

    def test_jest_avec_rapport(self):
        e = self.proposes({"package.json": paquet({"test": "jest --coverage"}, jest_junit=1)})
        self.assertEqual([(x["nom"], x["rapports"]) for x in e], [("Tests unitaires (Jest)", "reports/jest.xml")])
        self.assertTrue(e[0]["commande"].endswith("jest-junit --coverage"))

    def test_sous_dossiers_d_une_racine_reconnue(self):
        d = self.depot({"Cargo.toml": "", "outil/Cargo.toml": "", "ui/package.json": paquet({}, vitest=1), "labs/package.json": "{}", "site/index.html": "", "api/pom.xml": "<project/>", "api/Dockerfile": ""})
        self.assertEqual([(c["dossier"], c["modele"]) for c in modeles.detecter(d)], [("", "rust"), ("api", "maven"), ("ui", "node")])

    def test_choix(self):
        f = {"package.json": paquet({}, vitest=1), "playwright.config.ts": ""}
        self.assertEqual([e["nom"] for e in self.proposes(f, tests=["vitest"])], ["Tests unitaires (Vitest)"])
        self.assertEqual(self.proposes(f, tests=[]), [])
        self.assertNotIn("preuves", self.proposes(f)[1])
        self.assertEqual(self.proposes(f, preuves=["playwright"])[1]["preuves"], "test-results/**")


for _nom in [x for x in dir(commun.Detection) if x.startswith("test_")]:  # déjà joués dans test_saqrflow
    setattr(Reconnaissance, _nom, None)


class Descriptions(unittest.TestCase):
    def test_fournies_valides(self):
        outils, erreurs = cadres.charger()
        self.assertEqual(erreurs, [])
        self.assertEqual(len(outils), len(glob.glob(os.path.join(cadres.FOURNIS, "*.toml"))))
        self.assertTrue(all(o["modeles"] and set(o["modeles"]) <= set(modeles.MODELES) for o in outils))
        self.assertEqual(set(cadres.LIBELLES), set(bilans.NIVEAUX))

    def test_refusees(self):
        for texte, dit in ((MINIMAL.replace("nom", "nmo"), "nmo"), (MINIMAL.replace("e2e", "lune"), "niveau"), (MINIMAL.replace("x.conf", "../x"), "relatifs"), (MINIMAL.replace('["x.conf"]', "[]"), "jamais reconnu"),
                           (MINIMAL.replace('["x.conf"]', '"x"'), "type"), (MINIMAL + "[rapports]\ntests = \"/etc/x.xml\"", "relatif"), (MINIMAL.replace('commande = "x"', ""), "obligatoires"),
                           (MINIMAL.replace("fichiers = [\"x.conf\"]", "textes = {\"a\" = \"(\"}"), "expression"), ("[", "")):
            with self.assertRaisesRegex(ValueError, dit):
                cadres.lire(texte, "x")

    def test_journal_de_cargo(self):
        r = resultats.resumer(resultats.cas_cargo(["test a::b ... ok\n", "test c ... FAILED\n", "test d ... ignored, lent\n", "test src/lib.rs - f (line 1) ... ok\n", "test bidon\n", "test result: ok. 1 passed\n"]))
        self.assertEqual((r["total"], r["echecs"], r["ignores"]), (4, 1, 1))
        for commande, oui in (("cargo test --locked", True), ("cargo +nightly test", True), ("cargo testify", False), ("cargo build", False)):
            self.assertEqual(bool(resultats.CARGO_TEST.search(commande)), oui, commande)


class Ajout(commun.Base):
    def test_outil_de_la_documentation_ajoute_sans_redemarrage(self):
        racine, blocs = os.path.join(os.path.dirname(__file__), "..", "docs"), []
        for nom in sorted(glob.glob(os.path.join(racine, "pipeline-fi*.md"))):
            with open(nom, encoding="utf-8") as f:
                blocs += [b.split("```")[0] for b in f.read().split("```toml\n")[1:] if "[execution]" in b.split("```")[0]]
        self.assertTrue(blocs)
        d = os.path.join(self.t, "php")
        commun.depot_git(d, {"phpunit.xml": "<phpunit/>"})
        cle = self.admin.ok("POST", "projets", {"nom": "Php", "dossier": d})["cle"]
        self.assertEqual(self.admin.ok("GET", f"projets/{cle}/detecter")["composants"], [])
        dossier = os.path.join(self.app.r["donnees"], "outils")
        os.makedirs(dossier)
        for n, texte in (("phpunit", blocs[0]), ("casse", "nom = 1")):
            with open(os.path.join(dossier, n + ".toml"), "w", encoding="utf-8") as f:
                f.write(texte)
        r = self.admin.ok("GET", f"projets/{cle}/detecter")
        self.assertEqual([(c["modele"], [t["nom"] for t in c["tests"]]) for c in r["composants"]], [("personnalise", ["PHPUnit"])])
        self.assertEqual([e["nom"] for e in r["proposition"]["etapes"]], ["Tests unitaires (PHPUnit)"])
        self.assertIn("casse.toml", r["erreurs"][0])
        pl = self.admin.ok("POST", f"projets/{cle}/pipeline/proposer", {"composants": r["composants"]})
        self.assertEqual((pl["valide"], len(pl["etapes"])), (0, 1))  # proposé, jamais validé d'office


if __name__ == "__main__":
    unittest.main()
