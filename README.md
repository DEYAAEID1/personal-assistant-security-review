# مساعد ضياء الشخصي

مساعد عام مستقل يعمل محلياً باستخدام Python وQwen. المحادثات والذاكرة والشخصية والأدوات والصلاحيات طبقات منفصلة.

## المتطلبات
- Python 3.12+
- Qwen عبر OpenAI-compatible endpoint. الإعداد الحالي على Note8 عبر ADB forward إلى 127.0.0.1:18080.
- MariaDB محلية عبر Unix Socket (محرك التشغيل الأساسي لـ Python وLaravel). SQLite تبقى خياراً احتياطياً للاختبارات والصيانة.
- ADB لتكامل Note8 عبر USB

## التشغيل
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
./scripts/assistantctl start
```
افتح واجهة الويب: http://127.0.0.1:8000/

منفذ Python API هو `127.0.0.1:8765`، وليس واجهة المستخدم. واجهة الاستخدام الرئيسية الوحيدة هي Laravel على المنفذ `8000`؛ جذر Python (`/` و`/index.html`) لا يقدم صفحات HTML.

## إدارة الخدمة
```bash
./scripts/assistantctl start
./scripts/assistantctl status
./scripts/assistantctl logs
./scripts/assistantctl stop
./scripts/assistantctl install-user-service
```
إغلاق المتصفح لا يوقف خدمة Python. الواجهة لا تفتح تلقائياً.

## الهيكل
- `src/personal_assistant/server.py`: HTTP API والتطبيق.
- `memory.py`: ذاكرة دائمة منظمة منفصلة عن سجل المحادثة.
- `config/system_prompt.md`: شخصية Qwen وتعليماته.
- `tools/registry.py` و`tools/manager.py`: فحص الأدوات وتنفيذ allowlist.
- `security.py`: طلبات الموافقة والتدقيق.
- `bridge.py`: جلسات محلية بين ChatGPT وQwen مع idempotency وحد للجولات.
- `phone.py`: فحص هوية الهاتف والخدمة والقدرات بشكل منفصل.
- `phone/companion.py`: خدمة Termux صغيرة للقراءة فقط.
- `web/index.html`: واجهة قديمة محفوظة كمرجع/نسخة احتياطية، ولا تُقدَّم من خادم Python.
- `scripts/assistantctl`: إدارة الخدمة وإعداد الهاتف.

## الذاكرة
تُخزن في MariaDB مع المصدر والثقة والحساسية والحالة والتواريخ وسجل التدقيق. لا تحفظ الأسرار. الحفظ يتطلب موافقة صريحة. ملف seed المرجعي المحلي يستورد مرة واحدة إذا كان موجوداً؛ لا يرفع إلى Git.

## عناوين المحادثات
- يُنشأ عنوان أولي من أول رسالة ذات معنى، ثم يصوغه Qwen المحلي بعد اكتمال الرد؛ لا توجد خدمة سحابية أو API مدفوع.
- إذا تعذّر توليد العنوان، يبقى العنوان الأولي. يُحفظ العنوان مرة واحدة ولا يُعاد تغييره عند استمرار النقاش.
- لتسمية المحادثات القديمة ذات العنوان الافتراضي فقط: شغّل PYTHONPATH=src python3 scripts/backfill_conversation_titles.py للمعاينة، ثم أضف --apply للتطبيق. المحادثات المستوردة والفارغة والعناوين المخصصة مستثناة.

## التعلّم المستمر (الإصدار الأول)
- يسجل التجارب والنتائج وملاحظات المستخدم في learning_experiences.
- تُحفظ التجربة فوراً، ويصوغ Qwen درساً مقترحاً في الخلفية؛ لا يصبح فعالاً حتى يراجعه المستخدم ويعتمده.
- الدروس المعتمدة فقط تُسترجع عند صلة الموضوع وتضاف إلى سياق المحادثة بحد أقصى.
- يمكن تسجيل التعلم من المحادثة بأمر صريح مثل: «تعلّم من هذا» أو «لا تكرر هذا الخطأ».
- واجهة الإدارة تعرض سجل التعلم وتتيح اعتماد الدروس أو رفضها.
- هذا تعلم تشغيلي عبر الاسترجاع، وليس تدريباً لأوزان Qwen أو تعديلاً ذاتياً للصلاحيات.
- التفاصيل والقيود في docs/personal-assistant-spec/05_CONTINUOUS_LEARNING_SPEC.md.

## الأمان
خادما Laravel وPython مربوطان على loopback. كل مسارات `/api/*` على Python تتطلب رمزاً داخلياً مشتركاً بين Laravel وPython (`ASSISTANT_INTERNAL_API_TOKEN` في Laravel و`INTERNAL_API_TOKEN` في Python)، ولا يُرسل الرمز إلى المتصفح. الطلبات المباشرة إلى API دون الرمز تُرفض، وPython لا يقدم واجهة HTML. الأدوات محصورة في allowlist ولا توجد أداة shell عامة للنموذج. العمليات عالية المخاطر لها سجل موافقات، ولا تُنفذ لمجرد موافقة النموذج. لا تفتح الخدمة على الإنترنت.

## Bridge
يوفر Bridge المحلي endpoints محمية بـ Bearer token عند ضبط BRIDGE_TOKEN. هذا لا يعني أن ChatGPT متصل. يتطلب التكامل الخارجي خدمة TLS موثوقة وموصل ChatGPT متوافقاً واختباراً حياً من ChatGPT؛ لم يتم تفعيل ذلك.

## Note8
Qwen3.5-2B يعمل داخل Termux ويصل إليه اللابتوب عبر ADB forward. Companion service مستقلة ومربوطة على loopback، وتعرض health وdevice-info وقائمة Download محدودة بعد منح إذن Android. لا root ولا shell عام ولا قراءة عشوائية للملفات.
لإعداد هاتف جديد أو إعادة الإعداد:
1. شغّل `./scripts/assistantctl setup-phone`.
2. بعد منح Termux إذن التخزين عند الحاجة، شغّل `./scripts/assistantctl push-phone-companion`.
3. داخل Termux نفّذ `bash storage/shared/Download/deyaa-companion-start.sh`؛ ينقل الملف والرمز إلى مساحة Termux الخاصة ويحذف النسخ المشتركة.
4. شغّل `./scripts/assistantctl install-phone-monitor` على اللابتوب. المراقب يطابق هوية ADB ويحافظ على تحويلات Qwen وCompanion ويزيلها عند فصل الهاتف.

## البيانات
لا يحذف التطبيق جداول legacy. قبل الترحيل ينشئ نسخة SQLite احتياطية في `backups/`، ثم ينشئ الجداول الجديدة وينسخ سجل الرسائل القديم دون حذف الأصل. قواعد البيانات والنسخ والذاكرة الشخصية مستثناة من Git.

## الاختبارات
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
نجاح الاختبارات المحلية لا يثبت اتصال ChatGPT الخارجي؛ يلزم اختبار حي منفصل لهذا التكامل.

## محرك الأدوات والتحكم المحلي
راجع [دليل محرك الأدوات](docs/TOOL_ENGINE.md). يتضمن المشروع الآن سجل أدوات موحداً، سياسة صلاحيات مغلقة افتراضياً، سجل تدقيق لمحاولات التنفيذ، وأدوات Linux للقراءة فقط. لا يدعم تنفيذ أوامر shell حرة أو تغييرات النظام في هذه المرحلة.
