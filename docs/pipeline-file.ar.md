<div dir="rtl">

# وصف خط الأنابيب في ملف: `.saqrflow.toml`

[English](pipeline-file.md) · [Français](pipeline-file.fr.md) · **العربية**

يؤدي `.saqrflow.toml` دور Jenkinsfile: يصف خطوات خط الأنابيب، ويوجد في جذر المشروع، ويُراجَع مع الشيفرة. وهو **اختياري**: كل ما فيه يمكن ضبطه أيضًا من لسان **خط الأنابيب**.

الصيغة هي TOML، وهي صيغة إعدادات بسيطة. تكتب المنطق في `commande` بلغة shell، ويُنفَّذ على الوكيل. أما الملف نفسه فلا ينفذ شيئًا على خادم SaqrFlow. أسماء المفاتيح بالفرنسية، وهي لغة الشيفرة، وتشرح الجداول أدناه كل مفتاح.

## درس عملي: أول خط أنابيب مع اختبارات

**1. أنشئ `.saqrflow.toml` في جذر المشروع.** مثال لمشروع Node.js يستخدم Vitest وPlaywright:

</div>

```toml
image = "node:22"          # only used by a Docker agent

[outils]
node = "22"                # minimum version expected on the agent

[[etapes]]
type = "compiler"
nom = "Dependencies"
commande = "npm ci"

[[etapes]]
type = "tester"
nom = "Unit tests"
niveau = "unitaires"
commande = "npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/unit.xml"
rapports = "reports/unit.xml"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Browser journeys"
niveau = "e2e"
commande = '''
npx playwright install chromium
PLAYWRIGHT_JUNIT_OUTPUT_FILE=reports/e2e.xml npx playwright test --reporter=list,junit
'''
rapports = "reports/e2e.xml"
preuves = "test-results/**"
tests_exiges = true
essais = 2
delai_min = 20

[[etapes]]
type = "deployer"
nom = "Deploy"
commande = "./deploy.sh"
environnements = ["production"]
approbation = true
```

<div dir="rtl">

**2. أضفه في commit** على الفرع الرئيسي للمشروع.

**3. اعتمده.** في لسان **خط الأنابيب** يعرض SaqrFlow ما سيغيّره الملف. راجعه ثم اعتمد نسخة المستودع. لا يُنفَّذ شيء قبل أن يعتمده أحد المسؤولين.

**4. شغّله** بالزر ▶. تعرض بطاقة **الاختبارات** في التنفيذ نتائج كل خطوة، ويفتح زر **عرض كل الاختبارات** القائمة الكاملة. وبعد الإخفاق تجد لقطات الشاشة والآثار في **أدلة الإخفاق**.

**5. عدّله متى شئت.** بعد commit يغيّره، تبقى النسخة المعتمدة هي المستخدمة، ويطلب منك تنبيه مراجعة النسخة الجديدة.

لديك خط أنابيب في SaqrFlow؟ زر **نسخ** أو **تنزيل** في لسان خط الأنابيب يكتب الملف لك. احفظه باسم `.saqrflow.toml`.

## دع SaqrFlow يتعرف على الاختبارات

في لسان **خط الأنابيب**، عند اكتشاف التقنيات، يقرأ SaqrFlow ملفات المشروع ومجلداته الفرعية ويعرض الاختبارات التي تعرّف عليها. حدّد ما تريد الاحتفاظ به ثم اقترح خط الأنابيب. لا يُنفَّذ شيء، ولا يتغير خط أنابيب معتمد ما لم تقترح آخر جديدًا.

| المستوى | الأدوات المعروفة |
|---|---|
| وحدات | JUnit (Maven وGradle وAndroid) وpytest وVitest وJest و`node --test` وCargo |
| تكامل | Failsafe ومهمة Gradle المسماة `integrationTest` |
| وظيفية | Behave وRobot Framework |
| من البداية إلى النهاية | Playwright وCypress وEspresso (تُقترح غير مفعّلة لأنها تحتاج إلى جهاز) |

تُحتسب أيضًا سكربتات `package.json`: يعطي كل من `test:unit` و`test:integration` و`test:e2e` خطوة في المستوى المناسب. ولا يكتب `cargo test` تقريرًا، فيقرأ SaqrFlow نتائجه من السجل دون المدد.

## إضافة أداة اختبار

توصف الأداة في ملف دون المساس بشيفرة SaqrFlow. مثال لأداة PHPUnit:

</div>

```toml
nom = "PHPUnit"
niveau = "unitaires"

[detection]
fichiers = ["phpunit.xml", "phpunit.xml.dist"]

[execution]
commande = "composer install --no-interaction && vendor/bin/phpunit --log-junit reports/phpunit.xml"

[rapports]
tests = "reports/phpunit.xml"
exiges = true
```

<div dir="rtl">

احفظه باسم `phpunit.toml` في المجلد الفرعي `outils` من مجلد البيانات (يعرض الأمر `python3 -m saqrflow config` مساره). يُستخدم ابتداءً من الاكتشاف التالي دون إعادة تشغيل. والملف الذي يحمل اسم أداة مدمجة يحل محلها. وإذا كان في الملف خطأ فإنه يظهر عند الاكتشاف.

| المفتاح | الدور |
|---|---|
| `nom` و`niveau` | إلزاميان: الاسم والمستوى، بالمستويات نفسها أعلاه |
| `modeles` | التقنيات المعنية (`maven` و`node` و`python-pip`…)؛ ومن دونه أي تقنية بلا قالب |
| `actif` | `false` يقترح الخطوة غير مفعّلة |
| `note` | نصيحة تظهر بجوار الأداة |
| `[detection]` | `fichiers` (ملفات) أو `dependances` (من `package.json`) أو `[detection.textes]` (ملف = تعبير نمطي)؛ يكفي واحد منها |
| `[execution]` | `commande`، إلزامي؛ و`image`، صورة Docker للخطوة |
| `[rapports]` | `tests` (ملفات JUnit) و`preuves` (الأدلة) و`exiges` (اشتراط نجاح الاختبارات) و`couverture` (التغطية) |

توجد الأدوات المدمجة في `saqrflow/outils` ويمكن اتخاذها أمثلة. تقترح هذه الملفات أوامر للتنفيذ: يجب ألا يستطيع الكتابة في هذا المجلد إلا من يدير الجهاز.

## التغطية والشروط: مثال

</div>

```toml
[[etapes]]
type = "tester"
nom = "Tests and coverage"
niveau = "unitaires"
commande = "python -m pytest --junitxml=reports/pytest.xml --cov=. --cov-report=xml:reports/coverage.xml"
rapports = "reports/pytest.xml"
tests_exiges = true
couverture = "reports/coverage.xml"
couverture_min = 80

[[etapes]]
type = "deployer"
nom = "Deploy"
commande = "./deployer.sh"
branches = ["main", "release/*"]
declencheurs = ["manuel", "commit"]
```

<div dir="rtl">

تفشل الخطوة الأولى إذا قلّت الأسطر المغطاة عن 80% أو غاب تقرير التغطية. ولا تُنفَّذ الثانية إلا على `main` وفروع `release/…`، ولا تُنفَّذ أبدًا عند تشغيل مجدول.

| الأداة | `commande` | `couverture` |
|---|---|---|
| pytest (pytest-cov) | `python -m pytest --cov=. --cov-report=xml:reports/coverage.xml` | `reports/coverage.xml` |
| Vitest (@vitest/coverage-v8) | `npx vitest run --coverage --coverage.reporter=lcov` | `coverage/lcov.info` |
| Node.js | `mkdir -p coverage && node --test --experimental-test-coverage --test-reporter=spec --test-reporter-destination=stdout --test-reporter=lcov --test-reporter-destination=coverage/lcov.info` | `coverage/lcov.info` |
| Maven (JaCoCo) | `mvn -B test jacoco:report` | `**/target/site/jacoco/jacoco.xml` |

في Maven يجب أن يكون المشروع قد أعدّ `jacoco-maven-plugin` مع الهدف `prepare-agent`. الصيغ المقروءة: LCOV وCobertura وJaCoCo (XML)، بحد أقصى 20 ميغابايت لكل تقرير. تُحسب النسبة بالأسطر وتُقرَّب إلى الأدنى. وعند وجود عدة تقارير تُجمع أسطرها: حدّد تقريرًا لكل وحدة، لا تقريرين للشيفرة نفسها.

## صورة Docker لكل خطوة

</div>

```toml
image = "maven:3-eclipse-temurin-21"

[[etapes]]
type = "compiler"
nom = "Backend"
dossier = "backend"
commande = "mvn -B package"

[[etapes]]
type = "compiler"
nom = "Frontend"
dossier = "frontend"
image = "node:22"
commande = "npm ci && npm run build"
```

<div dir="rtl">

على وكيل Docker تُنفَّذ خطوة «Frontend» في `node:22` وبقية الخطوات في صورة خط الأنابيب. ملفات المشروع مشتركة: ترى كل خطوة ما أنتجته الخطوات السابقة. وما عداها غير مشترك، كأداة ثُبّتت في `/usr`.

- تتشارك الخطوات ذات الصورة نفسها حاوية واحدة. وتُحذف كل الحاويات في النهاية.
- يجب أن تحتوي الصورة على `sh` وأن تعمل بالمستخدم root، وإلا فلن تستطيع الكتابة في الملفات المشتركة.
- لصورة الخطوة الأولوية على صورة الوكيل. ويتجاهلها الوكيل المحلي أو وكيل SSH ويذكر ذلك في السجل.
- هل تكفي صورة واحدة؟ احتفظ بها: كل صورة إضافية تُنزَّل وتشغل مساحة.

## كل المفاتيح

### في أعلى الملف

| المفتاح | الدور |
|---|---|
| `image` | صورة Docker، لوكلاء Docker |
| `artefacts` | الملفات المحفوظة بعد النجاح، تفصل بينها مسافات |
| `[outils]` | أدنى الإصدارات المتوقعة على الوكيل، واحد في كل سطر: `java = "21"` |
| `[[etapes]]` | خطوة؛ تُنفَّذ الخطوات بترتيب الملف |

### في الخطوة

| المفتاح | القيمة | الدور |
|---|---|---|
| `type` | `compiler` (بناء)، `tester` (اختبار)، `analyser` (تحليل)، `empaqueter` (تحزيم)، `deployer` (نشر)، `autre` (غير ذلك) | إلزامي |
| `nom` | نص | إلزامي: اسم الخطوة |
| `commande` | أمر shell؛ عدة أسطر بين `'''` | إلزامي. رمز خروج غير 0 يعني الإخفاق |
| `dossier` | مسار نسبي | مكان تنفيذ الأمر؛ الجذر افتراضيًا |
| `actif` | `false` | يُبقي الخطوة دون تنفيذها |
| `environnements` | `["staging", "production"]` | لا تُنفَّذ إلا على هذه البيئات |
| `branches` | `["main", "release/*"]` | لا تُنفَّذ إلا على هذه الفروع؛ يتوقف `*` عند `/` ويتجاوزها `**` |
| `declencheurs` | `["manuel", "commit", "planifie"]` | لا تُنفَّذ إلا لهذه المشغّلات: عند الطلب، إيداع جديد، مجدول؛ كلها افتراضيًا |
| `image` | `"node:22"` | صورة Docker لهذه الخطوة على وكيل Docker؛ صورة خط الأنابيب افتراضيًا |
| `parallele` | `true` | بالتزامن مع الخطوة السابقة |
| `approbation` | `true` | تنتظر موافقة أحد المسؤولين |
| `facultative` | `true` | يُبلَّغ عن إخفاقها دون إيقاف خط الأنابيب |
| `toujours` | `true` | تُنفَّذ حتى بعد الإخفاق |
| `essais` | من 1 إلى 5 | تعيد المحاولة إذا أخفق الأمر |
| `delai_min` | من 1 إلى 1440 | المهلة القصوى بالدقائق |

### للاختبارات

| المفتاح | القيمة | الدور |
|---|---|---|
| `niveau` | `unitaires` (وحدات)، `integration` (تكامل)، `fonctionnels` (وظيفية)، `e2e` (من البداية إلى النهاية) | يفصل بين النتائج؛ فقط مع `type = "tester"` |
| `rapports` | `"reports/*.xml"` | ملفات JUnit المطلوب قراءتها، انطلاقًا من `dossier`. من دونه يبحث SaqrFlow عن الأسماء المعتادة (`TEST-*.xml` و`*junit*.xml` والمجلدات `surefire-reports` و`failsafe-reports` و`test-results` و`test-reports`) |
| `tests_exiges` | `true` | تخفق الخطوة إذا أخفق اختبار **أو لم يُنفَّذ أي اختبار**، حتى لو انتهى الأمر بنجاح |
| `couverture` | `"coverage/lcov.info"` | تقرير تغطية LCOV (`.info`) أو Cobertura أو JaCoCo (`.xml`)، انطلاقًا من `dossier` |
| `couverture_min` | 1 إلى 100 | تخفق الخطوة تحت هذه النسبة من الأسطر المغطاة أو دون تقرير؛ يتطلب `couverture` |
| `preuves` | `"test-results/**"` | ملفات تُحفظ إذا أخفقت الخطوة: لقطات شاشة وآثار ومقاطع فيديو |

في `rapports` و`preuves` افصل بين المسارات بمسافات. الرمز `*` يحل محل جزء من الاسم، و`**` يعبر المجلدات.

## الإيقاف أم الإبلاغ فقط

| ما تريده | ما تكتبه |
|---|---|
| التوقف إذا أخفق الأمر | لا شيء، فهذا هو السلوك العادي |
| التوقف أيضًا إذا أخفق اختبار بصمت أو لم يُنفَّذ أي اختبار | `tests_exiges = true` |
| الإيقاف إذا كانت التغطية منخفضة جدًا | `couverture` و`couverture_min = 80` |
| الإبلاغ عن الإخفاق والمتابعة | `facultative = true` |

لا يعيد `essais` المحاولة إلا إذا أخفق الأمر نفسه، لا إذا رفض `tests_exiges` أو `couverture_min` النتيجة.

## أوامر جاهزة للنسخ

| الأداة | `commande` | `rapports` |
|---|---|---|
| Maven، وحدات | `mvn -B test` | غير لازم |
| Maven، وحدات وتكامل | `mvn -B verify` | غير لازم |
| Gradle | `./gradlew test` | غير لازم |
| pytest | `python -m pytest --junitxml=reports/pytest.xml` | `reports/pytest.xml` |
| Vitest | `npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/vitest.xml` | `reports/vitest.xml` |
| Playwright | `PLAYWRIGHT_JUNIT_OUTPUT_FILE=reports/e2e.xml npx playwright test --reporter=list,junit` | `reports/e2e.xml` |
| Cypress | `npx cypress run --reporter junit --reporter-options "mochaFile=reports/cypress-[hash].xml"` | `reports/*.xml` |
| Node.js | `mkdir -p reports && node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=junit --test-reporter-destination=reports/node.xml` | `reports/node.xml` |

مع Maven لا ينفذ `verify` اختبارات التكامل إلا إذا كان المشروع قد ضبط إضافة Failsafe. وتصلح أي أداة أخرى تستطيع كتابة تقرير JUnit.

## مثال: واجهة خلفية Java وواجهة أمامية في مستودع واحد

</div>

```toml
[[etapes]]
type = "tester"
nom = "Backend"
niveau = "integration"
dossier = "backend"
commande = "./mvnw -B verify"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Frontend"
niveau = "unitaires"
dossier = "frontend"
commande = '''
npm ci
npx vitest run --reporter=default --reporter=junit --outputFile.junit=reports/vitest.xml
'''
rapports = "reports/vitest.xml"
tests_exiges = true
parallele = true
```

<div dir="rtl">

## مثال: الإبلاغ دون إيقاف

</div>

```toml
[[etapes]]
type = "tester"
nom = "Unit tests"
niveau = "unitaires"
commande = "python -m pytest --junitxml=reports/pytest.xml"
rapports = "reports/pytest.xml"
tests_exiges = true

[[etapes]]
type = "tester"
nom = "Slow journeys"
niveau = "e2e"
commande = "./journeys.sh"
facultative = true

[[etapes]]
type = "autre"
nom = "Clean up"
commande = "rm -rf tmp"
toujours = true
```

<div dir="rtl">

## المتغيرات المتاحة

`SAQRFLOW_ENV` و`SAQRFLOW_CIBLE` (هدف النشر) و`SAQRFLOW_BRANCHE` و`SAQRFLOW_REVISION` و`SAQRFLOW_PROJET` و`SAQRFLOW_EXECUTION` (رقم التنفيذ)، إضافة إلى متغيرات البيئة المختارة وأسرارها. **لا تكتب سرًّا في هذا الملف أبدًا**: أضفه من لسان **البيئات**، ثم استخدم <code dir="ltr">$ITS_NAME</code> في الأمر.

## ما الذي يُحفظ

- السجلات وقائمة الاختبارات والملفات الناتجة والأدلة: لآخر عمليات التنفيذ في المشروع (50، الإعداد `pipelines.executions_gardees`).
- عدد الاختبارات والإخفاقات ونسبة التغطية لكل خطوة: سنة واحدة (الإعداد `pipelines.tests_jours`).
- الأدلة: 200 ملف و100 ميغابايت على الأكثر لكل خطوة. الأسرار فيها **غير** محجوبة، لذلك لا يفتحها إلا مساهمو المشروع.

## حل المشكلات

| ما تراه | السبب |
|---|---|
| مفتاح غير معروف | خطأ في الكتابة، أو إصدار SaqrFlow أقدم من هذا المفتاح |
| «لم يُنفَّذ أي اختبار» | لم تكتب الأداة تقريرًا، أو يشير `rapports` إلى مكان خاطئ. يبدأ المسار من `dossier` |
| «لا توجد خطوة للتنفيذ…» | يستبعد `branches` أو `declencheurs` كل الخطوات في هذا التشغيل |
| «لم يُعثر على أي تغطية» | لم تكتب الأداة تقريرًا في هذا المكان، أو أنه غير مقروء أو كبير جدًا |
| «ليس مسارًا نسبيًا لملف .xml» | لا تُقرأ إلا تقارير JUnit بصيغة `.xml` |
| لا أدلة محفوظة مع Playwright | يُنشأ `test-results` بجوار `package.json`، وليس دائمًا بجوار ملف إعداداته |
| لم يتغير خط الأنابيب بعد الـ commit | النسخة الجديدة تنتظر المراجعة في لسان خط الأنابيب |

</div>
