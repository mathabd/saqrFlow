"""Langues : catalogues complets et cohérents, pluriels justes, journaux des outils jamais traduits."""
import ast
import glob
import json
import os
import re
import shutil
import subprocess
import unittest

from saqrflow import cadres, langue

RACINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ACCENT = re.compile(r"[àâçèéêëîïôùûœÀÉÊ’«]")
# Textes français qui ne s'affichent pas seuls, ou qui ne se traduisent pas : expressions de recherche, commandes, libellés de code.
IGNORES = re.compile(r"^(?:SELECT|ALTER|INSERT|UPDATE|DELETE|CREATE|WITH|PRAGMA) |refused|Permission denied|default-src|%d/%m|query\(|find \. |-name |\\u00a0|\\[bsdw]|\(\?:|^\$ |echo |^# |bloqu\||a-zà|<|^[^\w]*$|^\{\} · |^: |^, |^ |^«$")


def lire(*p):
    with open(os.path.join(RACINE, *p), encoding="utf-8") as f:
        return f.read()


def norme(s):
    return re.sub(r"\s+", " ", s.replace("\\'", "'").replace("'", "’")).strip()


def trous(s):
    return len(re.findall(r"\{\}", s)), {int(x) for x in re.findall(r"\{(\d+)[|}]", s)}


class Catalogues(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.c = {x: json.loads(lire("tableau", "langues", f"{x}.json")) for x in ("en", "ar")}

    def test_memes_phrases_et_memes_valeurs(self):
        self.assertEqual(set(self.c["en"]), set(self.c["ar"]))
        self.assertGreater(len(self.c["en"]), 1800)
        for x, mots in self.c.items():
            for fr, t in mots.items():
                self.assertTrue(t.strip(), f"{x} : {fr}")
                n, (suite, places) = fr.count("{}"), trous(t)
                self.assertFalse(suite and places, f"{x} : {{}} et {{0}} mélangés : {fr}")
                self.assertLessEqual(suite, n, f"{x} : {fr}")
                self.assertLessEqual(max(places, default=-1), n - 1, f"{x} : {fr}")
                for formes in re.findall(r"\{\d+\|([^{}]*)\}", t):
                    self.assertEqual(len(formes.split(";")), {"en": 2, "ar": 4}[x], f"{x} : {fr}")

    def test_arabe_ecrit_en_arabe(self):
        latins = [k for k, v in self.c["ar"].items() if not re.search(r"[\u0600-\u06ff]", v) and re.search(r"[A-Za-z]{3}", k)]
        # Noms propres, commandes et exemples à recopier seulement.
        self.assertLess(len(latins), 40, latins)

    def test_phrases_du_serveur_traduites(self):
        oubliees = set()
        for f in glob.glob(os.path.join(RACINE, "saqrflow", "*.py")) + [os.path.join(RACINE, "tableau", x) for x in ("docker.py", "serveur.py", "rapport.py")]:
            arbre = ast.parse(lire(f))
            hors = {id(n.value) for n in ast.walk(arbre) if isinstance(n, ast.Expr)} | {id(v) for n in ast.walk(arbre) if isinstance(n, ast.JoinedStr) for v in n.values}
            for n in ast.walk(arbre):
                s = n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in hors else \
                    "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values) if isinstance(n, ast.JoinedStr) and id(n) not in hors else ""
                s = norme(s)
                if ACCENT.search(s) and not IGNORES.search(s) and s not in self.c["en"] and langue.tr(s.replace("{}", "7"), "en") == s.replace("{}", "7"):
                    oubliees.add(f"{os.path.basename(f)} : {s}")
        self.assertEqual(sorted(oubliees), [])

    def test_conseils_des_outils_de_tests_traduits(self):
        notes = {norme(o["note"]) for o in cadres.charger(None)[0] if o["note"]}
        self.assertTrue(notes)
        self.assertEqual(notes - set(self.c["en"]), set())
        for nom in cadres.LIBELLES.values():
            self.assertIn(norme(nom) + " ({})", self.c["en"])

    def test_phrases_de_la_page_traduites(self):
        oubliees = set()
        for f in glob.glob(os.path.join(RACINE, "tableau", "*.js")):
            if os.path.basename(f) in ("i18n.js", "theme.js"):
                continue
            code = re.sub(r"// .*", "", lire(f))
            for s in re.findall(r"'((?:[^'\\\n]|\\.)+)'", code) + re.findall(r">([^<>{}$`']+)<", code):
                s = norme(s)
                if ACCENT.search(s) and not IGNORES.search(s) and not re.search(r"[<>${}=`]|\w\(", s) and s not in self.c["en"] and langue.tr(s, "en") == s:
                    oubliees.add(f"{os.path.basename(f)} : {s}")
        self.assertEqual(sorted(oubliees), [])


class Moteurs(unittest.TestCase):
    """Les deux moteurs, page et console, disent la même chose."""
    CAS = [("3 tâche(s) ouverte(s)", "3 open tasks", "3 مهام مفتوحة"), ("1 tâche(s) ouverte(s)", "1 open task", "مهمة مفتوحة واحدة"),
           ("25 tâche(s) ouverte(s)", "25 open tasks", "25 مهمة مفتوحة"), ("2 projets", "2 projects", "مشروعان"),
           ("Aucun compte « ana ».", "No account “ana”.", "لا يوجد حساب «ana»."), ("Enregistrer", "Save", "حفظ"),
           ("Étape « E2E » : 2 test(s) en échec", "Step “E2E”: 2 failed tests", "الخطوة «E2E»: اختباران أخفقا"),
           ("Étape « E2E » : 79 % de lignes couvertes, 80 % exigés", "Step “E2E”: 79% of lines covered, 80% required", "الخطوة «E2E»: 79% من الأسطر مغطاة، والمطلوب 80%"),
           ("Étape « E2E » : aucun test joué", "Step “E2E”: no test was run", "الخطوة «E2E»: لم يُنفَّذ أي اختبار")]
    LIGNES = ("« E2E » exige des tests réussis : 2 test(s) en échec", "Preuves de « E2E » : 1 fichier(s) gardé(s). Les secrets n'y sont pas masqués",
              "Couverture de « E2E » : 79 % (79 lignes sur 100)", "« E2E » exige une couverture suffisante : 79 % de lignes couvertes, 80 % exigés", "Étapes non jouées pour cette branche ou ce déclencheur : Déployer")

    def test_console(self):
        for fr, en, ar in self.CAS:
            self.assertEqual((langue.tr(fr, "fr"), langue.tr(fr, "en"), langue.tr(fr, "ar")), (fr, en, ar))
        self.assertEqual(langue.tr("Nothing known here", "en"), "Nothing known here")

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_page(self):
        code = """
const fs=require('fs'),vm=require('vm');
for (const l of ['fr','en','ar']) {
  const c={localStorage:{getItem:()=>l},navigator:{language:'de'},document:{documentElement:{}},NodeFilter:{},WeakMap,Map,Set,MutationObserver:class{observe(){}},
    XMLHttpRequest:class{open(m,u){this.u=u}send(){this.responseText=fs.readFileSync('tableau'+this.u,'utf8')}}};
  vm.runInNewContext(fs.readFileSync('tableau/i18n.js','utf8')+';this.sortie=I18N',c);
  const t=JSON.parse(process.argv[1]);
  console.log(JSON.stringify({t:t.map(x=>c.sortie.tr(x).replace(/[\\u2068\\u2069]/g,'')),dir:c.document.documentElement.dir,
    lignes:JSON.parse(process.argv[2]).map(x=>c.sortie.journal(x)!==x),outil:c.sortie.journal('Erreur dans mon programme : rien'),saqr:c.sortie.journal('Résultat : réussi')}));
}"""
        r = subprocess.run(["node", "-e", code, json.dumps([x[0] for x in self.CAS]), json.dumps(self.LIGNES)], capture_output=True, text=True, cwd=RACINE, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        for i, (ligne, sens, saqr) in enumerate(zip(map(json.loads, r.stdout.splitlines()), ("ltr", "ltr", "rtl"), ("Résultat : réussi", "Result: succeeded", "النتيجة: نجح"), strict=True)):
            self.assertEqual(ligne["t"], [x[i] for x in self.CAS])
            self.assertEqual((ligne["dir"], ligne["saqr"]), (sens, saqr))
            self.assertEqual(ligne["lignes"], [i > 0] * len(self.LIGNES))  # écrites par SaqrFlow : traduites dans le journal
            self.assertEqual(ligne["outil"], "Erreur dans mon programme : rien")  # ligne d'un programme, pas de SaqrFlow


if __name__ == "__main__":
    unittest.main()
