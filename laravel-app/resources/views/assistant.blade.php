<!doctype html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#f7f4f2">
  <title>المساعد الشخصي</title>
  <link rel="stylesheet" href="/assets/assistant.css">
</head>
<body>
  <div class="shell">
    <aside class="side" id="appSidebar" aria-label="التنقل والمحادثات">
      <div class="brand"><div class="logo" aria-hidden="true">✦</div><span>المساعد الشخصي</span></div>
      <button class="new-chat" id="newChat" type="button" aria-label="بدء محادثة جديدة">
        <span class="new-chat-plus" aria-hidden="true">＋</span><span class="new-chat-label">محادثة جديدة</span>
      </button>
      <nav class="nav" aria-label="أقسام المساعد">
        <button type="button" class="active" data-view="chat" aria-current="page"><span class="nav-icon" aria-hidden="true">✦</span><span>المحادثة</span></button>
        <button type="button" data-view="memory"><span class="nav-icon" aria-hidden="true">🧠</span><span>الذاكرة</span><span class="nav-count" id="navMemory">0</span></button>
        <button type="button" data-view="tasks"><span class="nav-icon" aria-hidden="true">✓</span><span>المهام</span><span class="nav-count" id="navTasks">0</span></button>
        <button type="button" data-view="goals"><span class="nav-icon" aria-hidden="true">◎</span><span>الأهداف المكتملة</span><span class="nav-count" id="navGoals">0</span></button>
      </nav>
      <section class="history-block" aria-label="المحادثات السابقة">
        <div class="history-label"><span>محادثاتك</span><span class="readonly">محفوظة محلياً</span></div>
        <div class="history-items" id="conversationList" role="list"></div>
      </section>
      <div class="side-note">مساحة عملك الخاصة<br>المحادثات والبيانات محفوظة محلياً في قاعدة محلياً على جهازك.</div>
    </aside>

    <main>
      <header class="top">
        <button class="sidebar-toggle" id="toggleSidebar" type="button" aria-controls="appSidebar" aria-expanded="true" title="إخفاء القائمة الجانبية" aria-label="إخفاء القائمة الجانبية">
          <svg class="sidebar-toggle-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="4" width="17" height="16" rx="2.5"></rect><path d="M9 4v16"></path></svg>
        </button>
        <div class="top-heading">
          <h1 id="pageTitle">أهلاً! خلّينا نفكّر سوا.</h1>
          <p class="muted" id="pageDescription">مساعدك المحلي — محادثة وذاكرة على أجهزتك</p>
        </div>
        <div class="status" role="status" aria-live="polite"><span class="led" id="led"></span><span id="health">جاري فحص النموذج...</span></div>
      </header>

      <section class="stats" id="stats" aria-label="ملخص بياناتك">
        <div class="card stat" style="--accent:#64c99b"><div class="k">ذكريات محفوظة</div><strong id="memory">—</strong></div>
        <div class="card stat" style="--accent:#697dba"><div class="k">حقائق مسجلة</div><strong id="facts">—</strong></div>
        <div class="card stat" style="--accent:#edc65d"><div class="k">مهام مفتوحة</div><strong id="tasks">—</strong></div>
        <div class="card stat" style="--accent:#ed7969"><div class="k">أهداف مكتملة البحث</div><strong id="goals">—</strong></div>
      </section>

      <div class="content" id="chatLayout">
        <section class="card chat" aria-label="المحادثة">
          <div class="chat-head"><h2 class="chat-title" id="chatTitle">المحادثة الرئيسية</h2><span class="pill">Qwen محلي</span></div>
          <div class="messages" id="messages" aria-live="polite" aria-relevant="additions text">
            <div class="welcome"><div class="orb" aria-hidden="true">✦</div><b>أنا جاهز للنقاش.</b><br>احكيلي فكرتك، اسأل، أو خلّينا نحلّل موضوع مع بعض.</div>
          </div>
          <div class="typing" id="typing" role="status" hidden>المساعد يفكّر...</div>
          <div class="chat-error" id="chatError" role="alert" hidden></div>
          <form class="composer" id="form">
            <label class="visually-hidden" for="prompt">اكتب رسالتك</label>
            <textarea id="prompt" placeholder="اكتب رسالتك... (Enter للإرسال، Shift+Enter لسطر جديد)" rows="1" maxlength="12000" autocomplete="off"></textarea>
            <button class="send" id="send" type="submit">إرسال ↑</button>
          </form>
        </section>

        <aside class="panel" aria-label="ملخص النظام">
          <section class="card"><h2>مهامك الحالية</h2><div id="taskList" class="empty">جاري التحميل...</div></section>
          <section class="card"><h2>أهداف مكتملة البحث</h2><div id="goalList" class="empty">جاري التحميل...</div></section>
          <section class="card system-card"><h2>حالة النظام</h2><div class="item system-item">قاعدة البيانات <span class="pill">MariaDB مشتركة</span></div><div class="item system-item">تشغيل النموذج <span class="pill">على الهاتف</span></div><div class="item system-item">واجهة الاستخدام <span class="pill">محلية</span></div></section>
        </aside>
      </div>

      <section class="card library" id="libraryLayout" hidden>
        <div class="library-head">
          <div class="library-intro"><h2 id="libraryTitle">الذاكرة</h2><span class="pill" id="libraryCount">0</span><span class="readonly">عرض فقط</span></div>
          <div class="library-tools"><label class="visually-hidden" for="search">ابحث في القسم</label><input class="search" id="search" type="search" placeholder="ابحث في هذا القسم..." autocomplete="off"></div>
        </div>
        <div class="library-list" id="libraryList" aria-live="polite"></div>
      </section>
    </main>
  </div>

  <script src="/assets/assistant.js" defer></script>
</body>
</html>
