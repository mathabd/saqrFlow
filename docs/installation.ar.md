<div dir="rtl">

# تثبيت SaqrFlow

[English](installation.md) · [Français](installation.fr.md) · **العربية**

يعمل SaqrFlow على **جهاز مضيف** (صفحة الويب والحسابات والمشاريع)، وينفذ خطوط الأنابيب على **وكلاء**: الجهاز المضيف نفسه، أو جهاز آخر عبر SSH، أو حاوية Docker جديدة.

## 1. التثبيت

تحتاج إلى Python 3.11 أو أحدث وإلى Git. أما OpenSSH وDocker فاختياريان، للوكلاء المقابلين لهما.

**على Linux وmacOS**

</div>

```sh
git clone https://github.com/mathabd/saqrFlow.git && cd saqrFlow
python3 -m saqrflow
```

<div dir="rtl">

**على Windows**: ثبّت [Python](https://www.python.org/downloads/) و[Git for Windows](https://git-scm.com/download/win). يوفّر Git برنامج bash الذي يستخدمه الوكيل المحلي لتنفيذ الخطوات.

</div>

```powershell
git clone https://github.com/mathabd/saqrFlow.git; cd saqrFlow
py -m saqrflow
```

<div dir="rtl">

يُطوَّر SaqrFlow ويُختبر على Linux. أما macOS وWindows فلم يُجرَّبا إلا قليلًا، ونرحّب بملاحظاتك.

**باستخدام Docker**

</div>

```sh
docker compose up -d --build
docker compose exec saqrflow python -m saqrflow first-account admin
```

<div dir="rtl">

يُنشر المنفذ على `127.0.0.1` فقط، وتُحفظ البيانات في وحدة التخزين `saqrflow-data`. ليرى الوكيل المحلي مشاريعك، اربط مجلدها للقراءة فقط (<code dir="ltr">~/projects:/projects:ro</code>) واضبط `SAQRFLOW_PROJETS_ESPACE=/projects`. لا تحتوي الحاوية على Node.js أو Java ونحوهما، فالأفضل استخدام وكلاء SSH منها.

**خادم بعيد**: ضعه خلف وكيل HTTPS (proxy)، ولا تعرضه مباشرة على الإنترنت أبدًا. مثال باستخدام [Caddy](https://caddyserver.com):

</div>

```
saqrflow.example.org {
    reverse_proxy 127.0.0.1:8790
}
```

<div dir="rtl">

ثم اضبط <code dir="ltr">hotes = "saqrflow.example.org"</code> و`https = true` في الملف `saqrflow.toml`. وخلف الـ proxy يُنشأ الحساب الأول من الطرفية: `python3 -m saqrflow first-account admin`.

## 2. أول خط أنابيب

1. افتح <http://127.0.0.1:8790> على الجهاز المضيف وأنشئ حساب المدير.
2. **المشاريع ← إضافة مشاريع**: مشروع واحد أو مجلد كامل. لا تُضاف إلا مشاريع Git.
3. لسان **خط الأنابيب**: راجع الخطوات المقترحة وصحّحها، ثم **حفظ واعتماد**. لا يمكن تنفيذ شيء قبل ذلك.
4. اضغط **▶ development** أعلى المشروع. يظهر السجل مباشرة، ويمكن تنزيل الملفات الناتجة في النهاية.
5. لسان **البيئات**: أضف `staging` أو `production` مع فرعها ومتغيراتها وأسرارها وهدفها. خطوات النشر في القوالب معطّلة ولا تفعل سوى عرض رسالة: ضع أمرك الخاص مكانها.

تظهر نتائج الاختبارات عندما تكتب إحدى الخطوات تقرير JUnit، وهذا ما تفعله Maven وGradle وقوالب pytest مسبقًا.

لحفظ خط الأنابيب مع الشيفرة ووصف كل مستوى من الاختبارات، اتبع [دليل `.saqrflow.toml`](pipeline-file.ar.md).

تتلقى الخطوات هذه المتغيرات إضافة إلى متغيرات البيئة:

| المتغير | المحتوى |
|---|---|
| `SAQRFLOW_ENV`، `SAQRFLOW_CIBLE` | البيئة، هدف النشر |
| `SAQRFLOW_BRANCHE`، `SAQRFLOW_REVISION` | الفرع، الإيداع |
| `SAQRFLOW_PROJET`، `SAQRFLOW_EXECUTION` | المشروع، رقم التنفيذ |

## 3. الأدوار

| الحساب | يمكنه |
|---|---|
| مدير | كل شيء، بما في ذلك الحسابات والوكلاء والوكيل المحلي |
| عضو | إنشاء المشاريع والعمل في المشاريع التي ينتمي إليها |
| قارئ | قراءة المشاريع التي ينتمي إليها |

داخل المشروع: **المسؤول** (الإعدادات وخط الأنابيب والبيئات المحمية والأعضاء)، و**المساهم** (المهام والتشغيل)، و**المراقب** (القراءة فقط).

## 4. الوكلاء

| الوكيل | ينفذ على | ما يجب تحضيره |
|---|---|---|
| local | الجهاز المضيف، بصلاحيات المستخدم الذي شغّل SaqrFlow | أدوات مشاريعك؛ للمديرين فقط افتراضيًا |
| SSH | جهاز آخر، داخل مجلد عمل | مفتاح مقبول مسبقًا (`ssh host` يعمل دون كلمة مرور)، و`sh` و`tar` والأدوات |
| Docker | حاوية جديدة تُحذف في النهاية | Docker على المضيف، وصورة مثل `maven:3-eclipse-temurin-21` |

## 5. الإعدادات

يعرض الأمر `python3 -m saqrflow config` مجلد البيانات وينشئ ملف `saqrflow.toml` مشروحًا. ولمتغير البيئة <code dir="ltr">SAQRFLOW_&lt;SECTION&gt;_&lt;KEY&gt;</code> الأولوية على الملف. أسماء المفاتيح بالفرنسية، وهي لغة الشيفرة:

| المفتاح | المعنى | الافتراضي |
|---|---|---|
| `serveur.ecoute`، `serveur.port` | عنوان الاستماع، المنفذ | `127.0.0.1`، `8790` |
| `serveur.hotes`، `serveur.https` | أسماء المضيف المقبولة، خلف HTTPS | فارغ، `false` |
| `serveur.langue` | لغة الطرفية والإشعارات: `auto`، `en`، `fr`، `ar` | `auto` |
| `projets.espace` | مجلد مشاريعك | فارغ |
| `pipelines.paralleles` | عدد عمليات التنفيذ المتزامنة | `2` |
| `pipelines.delai_etape_min` | مهلة الخطوة بالدقائق | `60` |
| `pipelines.executions_gardees` | عمليات التنفيذ المحفوظة لكل مشروع | `50` |
| `pipelines.tests_jours` | عدد أيام حفظ تاريخ الاختبارات | `365` |
| `pipelines.local_pour_tous` | السماح للأعضاء بالوكيل المحلي | `false` |
| `integrations.docker`، <code dir="ltr">.github</code>، <code dir="ltr">.notifications</code> | `auto` أو `yes` أو `no` | `auto` |

يختار كل شخص لغة الصفحة من شاشة تسجيل الدخول أو من قائمة الملف الشخصي.

مجلد البيانات، أو `SAQRFLOW_DONNEES`: ‏<code dir="ltr">~/.local/share/saqrflow</code> (Linux)، ‏<code dir="ltr">~/Library/Application Support/SaqrFlow</code> (macOS)، ‏<code dir="ltr">%APPDATA%\SaqrFlow</code> (Windows).

## 6. العناية به

- **النسخ الاحتياطي**: أوقف SaqrFlow وانسخ مجلد البيانات. إنه يحتوي على أسرارك، فاحمِ النسخة.
- **التحديث**: نفّذ `git pull` ثم أعد التشغيل. تتحدث قاعدة البيانات تلقائيًا بعد أخذ نسخة منها.
- **كلمة مرور مفقودة**: `python3 -m saqrflow password USERNAME` على الجهاز المضيف.
- **«git clone … impossible»**: فرع البيئة غير موجود، أو لا يستطيع المضيف قراءة المستودع (مفتاح SSH أو رمز وصول).
- **أداة ناقصة**: يذكرها زر **فحص** في البيئة.

</div>
