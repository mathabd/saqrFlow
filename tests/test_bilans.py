"""Tests par étape, règle « tests exigés », preuves d'un échec, historique et droits. De vraies commandes sh, dans un dossier temporaire."""
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_saqrflow as commun  # noqa: E402
from saqrflow import agents as ag  # noqa: E402
from saqrflow import bilans, fichier, resultats  # noqa: E402

OK = '<testsuite><testcase classname="c" name="{}" time="1"/></testsuite>'
KO = '<testsuite><testcase classname="c" name="{}"><failure message="attendu {}"/></testcase></testsuite>'
VIDE = '<testsuite><testcase name="plus tard"><skipped/></testcase></testsuite>'


def ecrire(chemin, xml):
    return f"mkdir -p $(dirname {chemin}) && printf '%s' '{xml}' > {chemin}"


class Motifs(unittest.TestCase):
    CAS = (("*.xml", "a.xml", "d/a.xml"), ("out/**", "out/a/b.png", "autre/out.png"), ("**/r.xml", "a/b/r.xml", "a/xr.xml"), ("**/r.xml", "r.xml", "rr.xml"),
           ("a+b/?.xml", "a+b/c.xml", "aab/c.xml"), ("./out/x.xml", "out/x.xml", "out/xyxml"))

    def test_meme_sens_pour_python_et_grep(self):
        for motif, oui, non in self.CAS:
            x = resultats.expression(motif)
            self.assertTrue(resultats.correspond(oui, [x]), motif)
            self.assertFalse(resultats.correspond(non, [x]), motif)
            grep = subprocess.run(["grep", "-iE", f"^\\./{x}$"], input=f"./{oui}\n./{non}\n", capture_output=True, text=True, check=False).stdout
            self.assertEqual(grep, f"./{oui}\n", motif)
        self.assertTrue(resultats.correspond("ui (v2)/a.xml", resultats.expressions("*.xml", "ui (v2)")))

    def test_chemins_refuses(self):
        for m in ("../a.xml", "/etc/a.xml", "a/../../b.xml", "~/a.xml", "a'b.xml", "$(id).xml", "C:/a.xml", "-x.xml", "a.txt"):
            with self.assertRaises(ValueError, msg=m):
                resultats.motifs(m, "Rapports", ".xml")
        self.assertEqual(resultats.motifs("  a.xml   b/**/*.xml ", "Rapports", ".xml"), "a.xml b/**/*.xml")

    def test_duree_aberrante(self):
        r = resultats.lire([b'<s><testcase name="a" time="nan"/><testcase name="b" time="inf"/><testcase name="c" time="-4"/></s>'])
        self.assertEqual((r["total"], r["duree"]), (3, 0))


class Attribution(unittest.TestCase):
    def relever(self, etapes, *chemins):
        session = mock.Mock()
        session.rapports.return_value = ([(c, OK.format(c).encode(), 1) for c in chemins], True)
        base = {"type": "tester", "dossier": ""}
        etapes = [{**base, "id": str(n), "nom": str(n), **e} for n, e in enumerate(etapes)]
        c = bilans.Collecte(session, etapes, lambda t: t, lambda t: None)
        return {k: v["total"] for k, v in c.relever(etapes).items()}, c

    def test_etapes_simultanees(self):
        r, _ = self.relever([{"dossier": "api"}, {"dossier": "web"}, {"rapports": "e2e.xml"}], "api/junit.xml", "web/junit.xml", "e2e.xml", "junit.xml")
        self.assertEqual(r, {"0": 1, "1": 1, "2": 1, None: 1})  # le dernier a pu être écrit par plusieurs : compté, sans l'attribuer
        self.assertEqual(self.relever([{}, {"type": "analyser"}], "junit.xml")[0], {"0": 1})

    def test_deja_vu_et_incomplet(self):
        r, c = self.relever([{}], "junit.xml")
        self.assertEqual((r, c.relever([])), ({"0": 1}, {}))
        dit = []
        c.ecrire = dit.append
        c.session.rapports.return_value = ([], False)
        c.relever([])
        c.relever([])
        self.assertEqual(len(dit), 1)


class Etapes(commun.Executions):
    """Reprend le projet de démonstration ; ses propres essais restent dans test_saqrflow."""

    def api(self, chemin, qui=None):
        return (qui or self.admin)("GET", f"projets/{self.cle}/{chemin}")

    def test_meme_fichier_ecrit_par_deux_etapes(self):
        self.etapes({"nom": "Unitaires", "type": "tester", "niveau": "unitaires", "commande": ecrire("junit.xml", KO.format("a", "1")), "facultative": True},
                    {"nom": "Navigateur", "type": "tester", "niveau": "e2e", "commande": ecrire("junit.xml", OK.format("b"))}, {"nom": "Fin", "commande": "true"})
        x = self.jouer()
        self.assertEqual((x["tests"]["total"], x["tests"]["echecs"]), (2, 1))
        self.assertEqual([(e["nom"], e["niveau"], e["total"], e["echecs"]) for e in x["tests"]["etapes"]], [("Unitaires", "unitaires", 1, 1), ("Navigateur", "e2e", 1, 0)])
        self.assertEqual([e.get("tests", {}).get("total") for e in x["etapes"]], [1, 1, None])
        d = self.api(f"executions/{x['id']}/tests")[1]
        self.assertEqual(([(e["nom"], e["tests"][0][:2]) for e in d["etapes"]], d["complet"]), ([("Unitaires", ["c › a", "echec"]), ("Navigateur", ["c › b", "reussi"])], True))

    def test_rapport_identique_reecrit(self):
        e = {"type": "tester", "commande": ecrire("junit.xml", OK.format("a")), "tests_exiges": True}
        self.etapes({"nom": "Un", **e}, {"nom": "Deux", **e})
        x = self.jouer()
        self.assertEqual((x["statut"], [y["tests"]["total"] for y in x["etapes"]]), ("reussi", [1, 1]))

    def test_tests_exiges(self):
        for commande, raison in ((ecrire("out/r.xml", KO.format("a", "1")), "1 test(s) en échec"), ("true", "aucun test joué"), (ecrire("out/r.xml", VIDE), "aucun test joué")):
            self.etapes({"nom": "T", "type": "tester", "commande": commande, "rapports": "out/*.xml", "tests_exiges": True}, {"nom": "Suite", "commande": "true"})
            x = self.jouer()
            self.assertEqual((x["statut"], x["erreur"], [e["statut"] for e in x["etapes"]]), ("echec", f"Étape « T » : {raison}", ["echec", "ignoree"]))
        self.etapes({"nom": "T", "type": "tester", "commande": ecrire("out/r.xml", OK.format("a")), "rapports": "out/*.xml", "tests_exiges": True})
        self.assertEqual(self.jouer()["statut"], "reussi")
        self.etapes({"nom": "T", "type": "tester", "commande": "true", "tests_exiges": True, "facultative": True}, {"nom": "Suite", "commande": "true"})
        x = self.jouer()
        self.assertEqual((x["statut"], x["etapes"][0]["toleree"], x["etapes"][1]["statut"]), ("reussi", True, "reussi"))

    def test_preuves_d_un_echec_seulement_et_reservees(self):
        commande = "mkdir -p test-results/a && echo image > test-results/a/capture.png && ln -s /etc/hostname test-results/lien; exit {}"
        self.etapes({"nom": "E2E", "type": "tester", "commande": commande.format(0), "preuves": "test-results/**"})
        self.assertEqual(self.jouer()["preuves"], [])
        self.etapes({"nom": "E2E", "type": "tester", "commande": commande.format(1), "preuves": "test-results/**"})
        x = self.jouer()
        self.assertEqual((x["preuves"], x["artefacts"]), (["_preuves/e1/test-results/a/capture.png"], []))
        chemin = f"executions/{x['id']}/artefacts/{x['preuves'][0]}"
        self.assertEqual(self.api(chemin), (200, b"image\n"))
        paul = self.compte("paul")
        self.admin.ok("POST", f"projets/{self.cle}/membres", {"identifiant": "paul", "role": "observateur"})
        self.assertEqual(self.api(chemin, paul)[0], 403)
        self.assertEqual(self.api(f"executions/{x['id']}/artefacts/x/../{x['preuves'][0]}", paul)[0], 403)
        self.assertEqual(self.api(f"executions/{x['id']}/tests", paul)[0], 200)
        self.assertEqual(self.api("tests-historique", self.compte("zoe"))[0], 403)

    def test_historique_survit_aux_executions(self):
        self.app.pipelines.r["pipelines"]["executions_gardees"] = 1
        self.etapes({"nom": "T", "type": "tester", "commande": ecrire("junit.xml", OK.format("a"))})
        un, deux = self.jouer(), self.jouer()
        # l'effacement suit de peu la fin annoncée
        for _ in range(50):
            if self.api(f"executions/{un['id']}")[0] == 404:
                break
            commun.time.sleep(0.1)
        self.assertEqual([x["execution"] for x in self.api("tests-historique")[1]], [deux["id"], un["id"]])
        self.assertEqual(sorted(f for f in os.listdir(self.app.pipelines.dossier_exec)), [f"{deux['id']}.log", f"{deux['id']}.tests.json.gz"])

    def test_options_refusees(self):
        for e, dit in (({"niveau": "lune"}, "niveau de tests attendu"), ({"type": "autre", "niveau": "e2e"}, "type Tests"), ({"rapports": "../x.xml"}, "chemin relatif"), ({"rapports": "x.trx"}, ".xml")):
            code, c = self.admin("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "tester", "nom": "A", "commande": "true", **e}]})
            self.assertEqual(code, 400)
            self.assertIn(dit, str(c))

    def test_exemples_de_la_documentation(self):
        """Les fichiers complets donnés en exemple sont acceptés tels quels."""
        racine, n = os.path.join(os.path.dirname(__file__), "..", "docs"), 0
        for nom in sorted(os.listdir(racine)):
            if nom.startswith("pipeline-fichier") or nom.startswith("pipeline-file"):
                with open(os.path.join(racine, nom), encoding="utf-8") as f:
                    for bloc in [b.split("```")[0] for b in f.read().split("```toml\n")[1:]]:
                        if "[[etapes]]" in bloc:  # les autres décrivent un outil : voir test_cadres
                            self.app.pipelines._verifier(fichier.lire(bloc))
                            n += 1
        self.assertGreater(n, 2)


# Les essais hérités se jouent déjà dans test_saqrflow.
for _nom in [x for x in dir(commun.Executions) if x.startswith("test_")]:
    setattr(Etapes, _nom, None)


class AgentDistant(commun.Base):
    """Les commandes des agents ssh et docker, jouées ici par sh dans un dossier."""

    def test_rapports_et_preuves(self):
        d = os.path.join(self.t, "distant")
        os.makedirs(d)
        s = ag.Session({"type": "docker"}, d, "t")

        def distante(commande, **k):
            return subprocess.run(["sh", "-c", commande], cwd=d, check=False, **{"capture_output": True, **k})
        with mock.patch.object(s, "_distante", distante):
            s.marquer()
            os.utime(os.path.join(d, s.marque), (1, 1))
            subprocess.run(["sh", "-c", f"{ecrire('ui/out/r.xml', OK.format('a'))}; mkdir -p 'ui/test-results/a b'; echo x > 'ui/test-results/a b/c.png'; ln -s /etc/hostname ui/test-results/lien; echo {'y' * 2000} > ui/test-results/gros"], cwd=d, check=True)
            self.assertEqual(s.rapports(), ([], True))
            l, complet = s.rapports(resultats.expressions("out/*.xml", "ui"))
            self.assertEqual(([x[0] for x in l], complet), (["ui/out/r.xml"], True))
            dest = os.path.join(self.t, "dest")
            self.assertEqual(s.preuves(resultats.expressions("test-results/**", "ui"), dest), 2)
            self.assertTrue(os.path.isfile(os.path.join(dest, "ui", "test-results", "a b", "c.png")))
            shutil.rmtree(dest)
            with mock.patch.object(ag, "PREUVES_OCTETS", 100):
                self.assertLessEqual(s.preuves(resultats.expressions("test-results/**", "ui"), dest), 1)


if __name__ == "__main__":
    unittest.main()
