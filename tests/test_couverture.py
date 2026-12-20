"""Couverture de code (LCOV, Cobertura, JaCoCo), seuil minimal, et étapes réservées à des branches ou à des déclencheurs."""
import os
import shlex
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_saqrflow as commun  # noqa: E402
from saqrflow import agents as ag  # noqa: E402
from saqrflow import couverture, fichier, moteur, resultats  # noqa: E402

LCOV = "TN:\nSF:src/a.js\nDA:1,3\nDA:2,0\nend_of_record\nSF:src/a.js\nDA:2,1\nDA:3,0,abc\nend_of_record\nSF:src/b.js\nDA:1,0\nend_of_record\n"
COBERTURA = """<?xml version="1.0"?><!DOCTYPE coverage SYSTEM "http://cobertura.sourceforge.net/xml/coverage-04.dtd"><coverage><packages><package name="p"><classes>
<class name="A" filename="a.py"><methods><method name="m"><lines><line number="1" hits="1"/></lines></method></methods><lines><line number="1" hits="1"/><line number="2" hits="0"/></lines></class>
<class name="B" filename="a.py"><lines><line number="2" hits="4"/><line number="3" hits="0"/></lines></class></classes></package></packages></coverage>"""
JACOCO = """<?xml version="1.0"?><!DOCTYPE report PUBLIC "-//JACOCO//DTD Report 1.1//EN" "report.dtd"><report name="r"><group name="m1"><package name="p"><class name="p/A" sourcefilename="A.java"><method name="x"><counter type="LINE" missed="9" covered="9"/></method></class>
<sourcefile name="A.java"><line nr="3" mi="0" ci="2" mb="0" cb="0"/><line nr="4" mi="2" ci="0" mb="0" cb="0"/></sourcefile></package></group><group name="m2"><package name="p"><sourcefile name="A.java"><line nr="3" mi="0" ci="1"/></sourcefile></package></group></report>"""


def lcov(couvertes, total):
    return "SF:a\n" + "".join(f"DA:{n},{int(n <= couvertes)}\n" for n in range(1, total + 1))


def poser(chemin, texte):
    return f"mkdir -p $(dirname {chemin}) && printf '%s' {shlex.quote(texte)} > {chemin}"


class Formats(unittest.TestCase):
    def test_trois_formats(self):
        for texte, attendu in ((LCOV, (2, 4)), (LCOV.replace("\n", "\r\n"), (2, 4)), (COBERTURA, (2, 3)), (JACOCO, (2, 3))):
            self.assertEqual(couverture.lignes(texte.encode()), attendu, texte[:40])
        self.assertEqual(couverture.resumer([LCOV.encode(), COBERTURA.encode()]), {"couvertes": 4, "lignes": 7, "taux": 57})

    def test_rapports_illisibles_ou_douteux(self):
        bombe = '<!DOCTYPE r [<!ENTITY a "b">]><coverage><class filename="a"><line number="1" hits="1"/></class></coverage>'
        for octets in (b"", b"<coverage>", b"rien", b"DA:1,1\n", b"SF:a\nDA:x,y\n", b'<c><class filename="a"><line number="1"/></class></c>', bombe.encode(), bombe.encode("utf-16"),
                       b'<!DOCTYPE r [ ]><c><class filename="a"><line number="1" hits="1"/></class></c>', b'<?xml version="1.0" encoding="lune"?><c/>'):
            self.assertEqual(couverture.lignes(octets), (0, 0), octets[:40])
        self.assertIsNone(couverture.resumer([b"rien"]))
        self.assertEqual(resultats.cas('<s><testcase name="a"/></s>'.encode("utf-16")), [])

    def test_seuil_jamais_arrondi_vers_le_haut(self):
        r = couverture.resumer([lcov(799, 1000).encode()])
        self.assertEqual((r["taux"], couverture.refus({"couverture_min": 80}, r)), (79, "79 % de lignes couvertes, 80 % exigés"))
        self.assertEqual(couverture.refus({"couverture_min": 80}, couverture.resumer([lcov(8, 10).encode()])), "")
        self.assertEqual((couverture.refus({}, None), couverture.refus({"couverture_min": 1}, None)), ("", "aucune couverture trouvée"))


class Conditions(unittest.TestCase):
    def joue(self, auto=0, branche=None, **e):
        return moteur.concernee({"actif": True, "environnements": [], **e}, "recette", auto, branche)

    def test_branches_et_declencheurs(self):
        for motifs, oui, non in ((["main"], "main", "Main"), (["release/*"], "release/1.2", "release/1/2"), (["feat/**"], "feat/a/b", "fix/a"), (["main", "v*"], "v2", "dev"), (["a.b"], "a.b", "axb")):
            self.assertEqual((self.joue(branche=oui, branches=motifs), self.joue(branche=non, branches=motifs)), (True, False), motifs)
        self.assertTrue(self.joue(branches=["main"]))  # branche pas encore choisie
        self.assertEqual([self.joue(auto=a, declencheurs=["commit", "planifie"]) for a in (0, 1, 2)], [False, True, True])
        self.assertFalse(self.joue(environnements=["production"], branches=["main"], branche="main"))

    def test_options(self):
        o = moteur.options({"type": "tester", "branches": [" main "], "declencheurs": ["planifie", "manuel"], "couverture": "out/lcov.info", "couverture_min": "80"}, 0)
        self.assertEqual(o, {"branches": ["main"], "declencheurs": ["manuel", "planifie"], "couverture": "out/lcov.info", "couverture_min": 80})
        self.assertEqual(moteur.options({"declencheurs": list(moteur.DECLENCHEURS), "branches": []}, 0), {})
        for e, dit in (({"couverture_min": 80}, "demande le chemin"), ({"couverture": "a.info", "couverture_min": 101}, "entre 1 et 100"), ({"couverture": "a.json"}, ".xml ou .info"), ({"couverture": "../a.xml"}, "chemin relatif"),
                       ({"branches": ["a b"]}, "branche invalide"), ({"branches": ["$(id)"]}, "branche invalide"), ({"branches": ["a"] * 11}, "10 branches"), ({"declencheurs": ["lune"]}, "déclencheurs attendus")):
            with self.assertRaisesRegex(ValueError, dit):
                moteur.options(e, 0)

    def test_fichier_du_depot(self):
        pl = {"etapes": [{"type": "tester", "nom": "T", "commande": "true", "branches": ["main"], "declencheurs": ["commit"], "couverture": "a.info", "couverture_min": 80}]}
        self.assertEqual(fichier.lire(fichier.ecrire(pl)), pl)
        for ligne in ('branches = "main"', 'couverture_min = "80"', "declencheurs = [1]"):
            with self.assertRaises(ValueError):
                fichier.lire(f'[[etapes]]\ntype = "tester"\nnom = "T"\ncommande = "true"\n{ligne}\n')


class Executions(commun.Executions):
    """Reprend le projet de démonstration ; ses propres essais restent dans test_saqrflow."""

    def test_seuil(self):
        e = {"nom": "T", "type": "tester", "couverture": "out/*.info", "couverture_min": 80}
        for commande, dit in ((poser("out/l.info", lcov(7, 10)), "70 % de lignes couvertes, 80 % exigés"), ("true", "aucune couverture trouvée")):
            self.etapes({**e, "commande": commande}, {"nom": "Suite", "commande": "true"})
            x = self.jouer()
            self.assertEqual((x["statut"], x["erreur"], [y["statut"] for y in x["etapes"]]), ("echec", f"Étape « T » : {dit}", ["echec", "ignoree"]))
        self.etapes({**e, "commande": "true", "facultative": True}, {"nom": "Suite", "commande": "true"})
        self.assertEqual(self.jouer()["statut"], "reussi")
        self.etapes({**e, "commande": poser("out/l.info", lcov(8, 10))}, {**e, "nom": "Sans rapport", "commande": "true", "couverture_min": ""})
        x = self.jouer()
        self.assertEqual((x["statut"], [y.get("couverture") for y in x["etapes"]]), ("reussi", [{"couvertes": 8, "lignes": 10, "taux": 80}, None]))  # le rapport d'avant n'est pas le sien
        h = self.admin.ok("GET", f"projets/{self.cle}/tests-historique")
        self.assertEqual([(y["etape"], y["total"], y["couverture"]) for y in h], [("T", 0, 80), ("T", 0, 70)])

    def test_branche_et_declencheur(self):
        self.etapes({"nom": "Toujours", "commande": "true"}, {"nom": "Ailleurs", "commande": "false", "branches": ["release/*"]}, {"nom": "Nuit", "commande": "false", "declencheurs": ["planifie"]})
        x = self.jouer()
        self.assertEqual((x["statut"], [e["nom"] for e in x["etapes"]]), ("reussi", ["Toujours"]))
        with open(os.path.join(self.app.pipelines.dossier_exec, f"{x['id']}.log"), encoding="utf-8") as f:
            self.assertIn("Étapes non jouées pour cette branche ou ce déclencheur : Ailleurs, Nuit\n", f.read())
        self.etapes({"nom": "Ailleurs", "commande": "true", "branches": ["release/*"]})
        with self.assertRaisesRegex(AssertionError, "Aucune étape à jouer"):
            self.jouer()


# Les essais hérités se jouent déjà dans test_saqrflow.
for _nom in [x for x in dir(commun.Executions) if x.startswith("test_")]:
    setattr(Executions, _nom, None)


class AgentDistant(commun.Base):
    def test_seulement_les_rapports_demandes(self):
        d = os.path.join(self.t, "distant")
        os.makedirs(d)
        s = ag.Session({"type": "docker"}, d, "t")
        with mock.patch.object(s, "_distante", lambda commande, **k: subprocess.run(["sh", "-c", commande], cwd=d, check=False, **{"capture_output": True, **k})):
            s.marquer()
            os.utime(os.path.join(d, s.marque), (1, 1))
            subprocess.run(["sh", "-c", f"{poser('ui/out/lcov.info', LCOV)}; cp ui/out/lcov.info junit.xml"], cwd=d, check=True)
            l, complet = s.rapports(resultats.expressions("out/*.info", "ui"), True)
            self.assertEqual(([x[0] for x in l], complet, couverture.lignes(l[0][1])), (["ui/out/lcov.info"], True, (2, 4)))


if __name__ == "__main__":
    unittest.main()
