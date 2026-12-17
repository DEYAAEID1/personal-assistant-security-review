# ترحيل محرك مساعد ضياء إلى MariaDB

## الحالة الحالية

تم تحويل محرك Python الفعلي إلى MariaDB بنجاح. المتغير الفعلي في ملف .env هو:

    ASSISTANT_DB_BACKEND=mariadb

خدمة systemd تشغّل Python من البيئة الافتراضية للمشروع حتى يتوفر PyMySQL:

    /home/deyaa/personal-assistant/.venv/bin/python -m personal_assistant.server

تستخدم طبقة الاتصال Unix Socket المحلي ومصادقة unix_socket لحساب deyaa@localhost. خدمة MariaDB مربوطة على 127.0.0.1:3306 فقط.

## ما تم تنفيذه

- إنشاء طبقة اتصال Python في src/personal_assistant/mariadb.py.
- إضافة واجهة متوافقة مع استعمال SQLite داخل التطبيق: execute، executemany، fetchone، fetchall، lastrowid، rowcount، commit، rollback.
- ترجمة placeholders من ? إلى %s.
- ترجمة INSERT OR IGNORE وINSERT OR REPLACE وON CONFLICT ... excluded إلى صياغة MariaDB.
- إضافة HybridRow لدعم الوصول للحقول بالاسم وبالفهرس كما كان متوقعاً من SQLite.
- إضافة اختيار المحرك في src/personal_assistant/db.py، مع إبقاء SQLite خياراً افتراضياً في بيئات التطوير والاختبارات.
- تحديث بدء تشغيل الخادم كي لا ينفذ PRAGMA أو نسخة SQLite الاحتياطية عند اختيار MariaDB.
- تحديث سجل الأدوات ليعرض MariaDB بوصفها قاعدة بيانات المساعد.
- تشغيل الخدمة من .venv حتى يتوفر PyMySQL في بيئة التشغيل.

## نتائج الترحيل

- 23 جدولاً منقولاً.
- 86 سجلاً منقولاً.
- تطابق كامل لأعداد السجلات وبصمات محتواها بين SQLite وMariaDB.
- 4 قيود مفاتيح خارجية مستعادة ومفعلة.
- سلامة SQLite قبل النقل: integrity_check = ok.
- مخالفات مفاتيح SQLite الخارجية: صفر.
- اختبار CRUD على الجداول التجريبية والجداول النهائية: ناجح.
- اختبار إدخال سجل يتيم: MariaDB رفضته بسبب قيد المفتاح الخارجي.
- اختبار تهيئة Python على MariaDB: ناجح.
- اختبار قراءة المحادثات والذاكرة والموافقات والأدوات عبر API: ناجح.
- اختبار محادثة حقيقية مع Qwen عبر محرك MariaDB: نجح؛ تم إنشاء محادثة اختبار مؤقتة وحذفها بعد التحقق.
- اختبارات Python: 12 passed.
- اختبارات Laravel: 2 passed.
- واجهة Laravel على 8000 تتصل بخادم Python على 8765، وفحص الصحة لكليهما ناجح.

التقرير التفصيلي:
- backups/mariadb-trial-report.json
- backups/mariadb-runtime-promotion-report.json

## النسخ الأصلية والنسخ الاحتياطية

لم يتم حذف ملف SQLite الأصلي assistant.db أو تعديله أثناء الترحيل. نسخة مستقلة أُخذت قبل التحويل:

    backups/assistant-before-runtime-switch-20261209T031726Z.db

حجمها 192512 بايت، ونتيجة integrity_check = ok. كما بقيت جداول migtrial_* التجريبية في MariaDB دون حذف.

## الاختبارات

    cd /home/deyaa/personal-assistant
    .venv/bin/python -m pytest -q
    .venv/bin/python -m compileall -q src scripts

    cd laravel-app
    php artisan test --compact

## التراجع

لا تحذف قاعدة SQLite أو النسخ الاحتياطية. إذا فشل بدء الخدمة قبل استقبال بيانات جديدة على MariaDB، يمكن إيقاف الخدمة وإعادة تعيين ASSISTANT_DB_BACKEND=sqlite في .env ثم تشغيل الخدمة من جديد.

بعد بدء استقبال محادثات أو تعديلات جديدة على MariaDB، لا تبدّل إلى SQLite مباشرة؛ يجب أولاً تنفيذ مزامنة عكسية لتلك التغييرات حتى لا تفقد بيانات ما بعد التحويل.

## ملاحظة تشغيلية

من الآن فصاعداً، MariaDB هي المحرك الأساسي لبيانات Python. Laravel كان متصلاً بـ MariaDB مسبقاً، وأصبح كل من Laravel وPython يعملان على قاعدة deyaa_assistant نفسها. لا تستخدم الجداول ذات البادئة migtrial_ في التطبيق؛ هي نسخة التحقق والاحتفاظ فقط.