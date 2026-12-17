# محرك أدوات مساعد ضياء الشخصي

## المكونات
- `tools/catalog.py`: سجل الأدوات والإجراءات المعلنة.
- `tools/policy.py`: التحقق من أسماء الأدوات والإجراءات والمدخلات والصلاحيات.
- `tools/manager.py`: المنفذ الموحد.
- `tools/audit.py`: يسجل محاولات التنفيذ دون حفظ محتوى المدخلات.
- `tools/linux_system.py`: فحوصات Linux الحالية للقراءة فقط.
- `tools/system_operations.py`: طبقة متعددة الأنظمة لأوامر Bash/Zsh وPowerShell/CMD، العمليات، الخدمات، أدوات التطوير وتشغيل المشاريع.
- `tools/filesystem.py`: استعراض وبحث وقراءة ونسخ وإنشاء ونقل/إعادة تسمية ضمن الجذور المسموحة.
- `tools/computer_control.py`: التحكم الرسومي بالماوس ولوحة المفاتيح والتقاط الشاشة.
- `tools/document_engine.py`: قراءة وإنشاء وتحرير نسخ من المستندات.

## وظائف النظام المعلنة برمجياً
- تنفيذ أوامر عبر shell المناسب للنظام: PowerShell أو CMD على Windows، Bash على Linux، وZsh/Bash على macOS.
- عرض قائمة العمليات وإنهاء عملية بواسطة PID.
- قراءة حالة الخدمات والتحكم بها (start/stop/restart).
- اكتشاف بيئة التطوير والأدوات المتاحة مثل Python وNode وPHP وGit وComposer وJava و.NET وGo وDocker.
- تشغيل أوامر مشروع ضمن مجلد عمل محدد.
- نقل الملفات والمجلدات وإعادة تسميتها دون استبدال وجهة موجودة.

## حالة التنفيذ الحالية
هذه الوظائف مضافة إلى الكتالوج وطبقة التنفيذ، لكن أوامر shell وتشغيل المشاريع وإنهاء العمليات والتحكم بالخدمات ونقل/إنشاء/تعديل الملفات ما زالت محجوبة بسياسة الصلاحيات الحالية. لم يتم ربطها باختيار Qwen ولم يتم اختبار تشغيلها الفعلي على أنظمة Windows أو macOS. طبقة النظام تختار backend حسب نظام التشغيل.

## حدود الأمان الحالية
- لا يوجد تنفيذ حر متاح للمساعد حالياً؛ إجراءات التغيير مصنفة admin/write وتُرفض السياسة حتى لو وُجدت منحة صلاحية.
- لا يوجد حذف ملفات ضمن الوظائف الجديدة.
- نقل/إعادة تسمية الملفات مصمم لرفض استبدال الوجهة الموجودة.
- مهلة أوامر shell محدودة بحد أقصى 30 ثانية ومخرجاتها محدودة.
- أسماء الخدمات لم تُحصر بعد بقائمة سماح خاصة بكل نظام؛ لذلك التحكم بالخدمات يبقى محجوباً حتى مراجعة الأمان.
- مراجعة الأمان الشاملة مطلوبة قبل تفعيل أي إجراء تغييري أو التوزيع.

## API
- `GET /api/tools` يعرض سجل الأدوات وحالتها.
- `POST /api/tools/execute` ينفذ إجراءً معلناً بعد التحقق من السياسة.
- الواجهات الداخلية خلف تحقق loopback و`INTERNAL_API_TOKEN`.

## Assistant chat integration (desktop control)

The local assistant chat now routes explicit desktop-status requests through the
Python tool manager. Example prompts include:

- `افحص حالة التحكم بسطح المكتب`
- `هل أداة التحكم بالكمبيوتر متاحة؟`
- `desktop control status`

For any declared tool action, the chat also accepts an explicit invocation:
`/tool <tool_id> <action> <JSON payload>` (omit the payload for `{}`). This
passes through the same catalog, permission policy, enabled-state check, and audit
trail as the internal API. Mutating/admin actions remain denied by the current
policy; this connection does not activate them.

The assistant routes these requests directly through `execute_tool`, retaining
catalog validation, permission checks, enabled-state checks, and tool audit
logging. The response includes a `tools_used` trace (also emitted in the streaming
`done` event). The current local model endpoint advertises completion-only
capability rather than native tool calling, so this deterministic adapter makes
the built-in engine reachable independently of model function-calling support.
