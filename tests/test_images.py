"""Une image Docker par étape : un conteneur par image, des fichiers partagés, et rien de changé sans cette option. Docker est simulé."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import test_saqrflow as commun  # noqa: E402
from saqrflow import agents as ag  # noqa: E402
from saqrflow import cadres, fichier, moteur  # noqa: E402


def docker(image="", pipeline="", etapes=()):
    """Commandes docker envoyées pour préparer puis nettoyer, et la session."""
    s = ag.Session({"type": "docker", "image": image}, "/src", "demo-1", pipeline, images=etapes)
    with mock.patch.object(ag.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
        s.preparer(lambda t: None)
        s.nettoyer()
    return [c.args[0][1:] for c in run.call_args_list], s


class Conteneurs(unittest.TestCase):
    def test_sans_image_d_etape_rien_ne_change(self):
        l, s = docker(pipeline="a:1")
        self.assertEqual(l, [["create", "--name", "saqrflow-demo-1", "--entrypoint", "sh", "-w", "/travail", "a:1", "-c", "sleep 86400"], ["cp", "/src/.", "saqrflow-demo-1:/travail"],
                             ["start", "saqrflow-demo-1"], ["rm", "-f", "-v", "saqrflow-demo-1"]])
        self.assertIn("saqrflow-demo-1", s.commande("true", "", {})[0])

    def test_un_conteneur_par_image(self):
        l, s = docker(pipeline="a:1", etapes=["b:1", "a:1", "c:1", "b:1"])
        self.assertEqual([(x[2], x[3:5]) for x in l if x[0] == "create"], [("saqrflow-demo-1", ["-v", "/travail"]), ("saqrflow-demo-1.2", ["--volumes-from", "saqrflow-demo-1"]), ("saqrflow-demo-1.3", ["--volumes-from", "saqrflow-demo-1"])])
        self.assertEqual(sum(x[0] == "cp" for x in l), 1)  # les fichiers ne sont copiés qu'une fois
        self.assertEqual(l[-1], ["rm", "-f", "-v", "saqrflow-demo-1.3", "saqrflow-demo-1.2", "saqrflow-demo-1"])
        self.assertEqual([next(x for x in s.commande("true", "", {}, i)[0] if x.startswith("saqrflow")) for i in ("", "a:1", "b:1", "c:1")], ["saqrflow-demo-1", "saqrflow-demo-1", "saqrflow-demo-1.2", "saqrflow-demo-1.3"])

    def test_image_principale(self):
        self.assertEqual(list(docker("agent:1", "pipeline:1", ["b:1"])[1].conteneurs), ["agent:1", "b:1"])
        self.assertEqual(list(docker(etapes=["b:1"])[1].conteneurs), ["b:1"])  # sans image de pipeline, celle de la première étape qui en a une
        for images in ([], ["-v/:/h"]):
            with self.assertRaisesRegex(RuntimeError, "absente ou invalide"):
                docker(etapes=images)


class Description(unittest.TestCase):
    def test_options_et_fichier(self):
        self.assertEqual(moteur.options({"image": " node:22 "}, 0), {"image": "node:22"})
        self.assertEqual(moteur.options({"image": ""}, 0), {})
        for x in ("--privileged", "a b", "a;b"):
            with self.assertRaisesRegex(ValueError, "image Docker invalide"):
                moteur.options({"image": x}, 0)
        pl = {"etapes": [{"type": "autre", "nom": "T", "commande": "true", "image": "node:22"}]}
        self.assertEqual(fichier.lire(fichier.ecrire(pl)), pl)

    def test_outil_de_tests_avec_son_image(self):
        texte = 'nom = "X"\nniveau = "e2e"\n[detection]\nfichiers = ["x.conf"]\n[execution]\ncommande = "x"\nimage = "{}"\n'
        self.assertEqual(cadres.lire(texte.format("x:1"), "x")["execution"]["image"], "x:1")
        with self.assertRaisesRegex(ValueError, "Image Docker invalide"):
            cadres.lire(texte.format("-x"), "x")


class Executions(commun.Executions):
    """Reprend le projet de démonstration ; ses propres essais restent dans test_saqrflow."""

    def test_ignoree_par_un_agent_local(self):
        self.etapes({"nom": "A", "commande": "true", "image": "node:22"})
        x = self.jouer()
        self.assertEqual(x["statut"], "reussi")
        self.assertIn("Images Docker des étapes ignorées", self.admin.ok("GET", f"projets/{self.cle}/executions/{x['id']}/journal"))

    def test_prerequis_cherches_dans_les_images_des_etapes(self):
        a = self.admin.ok("POST", "agents", {"nom": "dk", "type": "docker"})["id"]
        self.admin.ok("POST", f"projets/{self.cle}/environnements", {"nom": "developpement", "agent": a})
        self.admin.ok("POST", f"projets/{self.cle}/pipeline", {"etapes": [{"type": "autre", "nom": "A", "commande": "true"}, {"type": "autre", "nom": "B", "commande": "true", "image": "node:22"},
                                                                            {"type": "autre", "nom": "C", "commande": "true", "image": "jamais:1"}], "image": "jdk:21", "outils": {"java": "21", "node": "22"}, "valide": True})
        vues, images = [], {"jdk:21": {"java": "21.0", "node": "18.0"}, "node:22": {"node": "22.1"}}
        with mock.patch.object(ag, "sonder", lambda agent, image="": vues.append(image) or images[image]):
            r = self.admin.ok("GET", f"projets/{self.cle}/prerequis/developpement")
        self.assertEqual((r["manquants"], r["presents"], vues), ([], {"java": "21.0", "node": "22.1"}, ["jdk:21", "node:22"]))  # rien ne manque plus : la dernière image n'est pas téléchargée


# Les essais hérités se jouent déjà dans test_saqrflow.
for _nom in [x for x in dir(commun.Executions) if x.startswith("test_")]:
    setattr(Executions, _nom, None)


if __name__ == "__main__":
    unittest.main()
