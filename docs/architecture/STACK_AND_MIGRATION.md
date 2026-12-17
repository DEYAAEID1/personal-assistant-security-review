# بنية مساعد ضياء الشخصي

## الطبقات الحالية
- `laravel-app/`: بوابة الويب وتقديم الواجهة العربية.
- `laravel-app/app/Http/Controllers/AssistantProxyController.php`: تمرير API المحلي إلى محرك Python عبر loopback.
- `src/personal_assistant/`: محرك المساعد، الاتصال بـ Qwen، الذاكرة، الأدوات، الصلاحيات، وBridge.
- `phone/companion.py`: Companion محدود القراءة داخل Termux على Note8.
- `scripts/phone-monitor.py`: مراقبة اتصال ADB وإدارة تحويلات loopback للهاتف.
- `scripts/assistantctl`: إدارة الخدمات وإعداد تكامل الهاتف.

## قواعد الأمان والتشغيل
- Laravel متاح محلياً على `127.0.0.1:8000`.
- محرك Python API متاح داخلياً على `127.0.0.1:8765` فقط، ولا يقدم واجهة HTML على `/` أو `/index.html` (يعيد 404).
- جميع مسارات `/api/*` في Python تتطلب `X-Assistant-Internal-Token`؛ Laravel يمرر الرمز من `ASSISTANT_INTERNAL_API_TOKEN`، ويطابقه Python مع `INTERNAL_API_TOKEN`. الرمز محفوظ في ملفات البيئة بصلاحية `600` ولا يصل إلى المتصفح.
- يجب أن يبقى `ASSISTANT_HOST` عنوان loopback؛ يرفض إعداد Python أي عنوان استماع غير loopback.
- MariaDB تستخدم قاعدة `deyaa_assistant` والمستخدم المحلي `deyaa@localhost` عبر `unix_socket`.
- Qwen يعمل على Note8 داخل Termux، ويصل إليه اللابتوب عبر ADB forward إلى `127.0.0.1:18080`.
- Companion الهاتف تستمع على loopback داخل Termux، وتُعرض عبر ADB forward على `127.0.0.1:18766` مع Bearer token.
- لا يوجد ADB عبر Wi-Fi أو shell عام للنموذج أو وصول عشوائي لملفات الهاتف.
- لا تُرسل أسرار Bridge إلى المتصفح، ولا تُرفع ملفات البيئة أو قواعد البيانات أو النسخ الاحتياطية إلى Git.

## وضع قاعدة البيانات
MariaDB هي محرك التشغيل الأساسي لكل من Python وLaravel. SQLite محفوظة كخيار احتياطي للاختبارات والصيانة، ولم تُحذف النسخة الأصلية أو النسخ الاحتياطية. تفاصيل الترحيل ونتائجه في `docs/MARIADB_TRIAL_MIGRATION.md`.

## التشغيل
```bash
./scripts/assistantctl status
systemctl --user status deyaa-personal-assistant.service
systemctl --user status deyaa-assistant-web.service
systemctl --user status deyaa-phone-monitor.service
```

## عناوين محلية
- واجهة الويب: http://127.0.0.1:8000/
- Python API (داخلي ومحمي، ليس واجهة مستخدم): `127.0.0.1:8765`
- فحص صحة الواجهة والمحرك عبر Laravel: http://127.0.0.1:8000/api/health