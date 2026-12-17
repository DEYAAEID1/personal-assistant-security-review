const $ = (id) => document.getElementById(id);
    const ui = {
      view: "chat",
      conversationId: null,
      conversations: [],
      sectionItems: [],
      sectionTotal: 0,
      sending: false,
      sidebarVisible: true,
    };
    const sections = {
      memory: { title: "الذاكرة والحقائق", empty: "لا توجد ذكريات أو حقائق محفوظة بعد.", search: "ابحث في الذاكرة والحقائق..." },
      tasks: { title: "المهام", empty: "لا توجد مهام مسجلة بعد.", search: "ابحث في المهام..." },
      goals: { title: "الأهداف المكتملة", empty: "لا توجد أهداف مكتملة البحث بعد.", search: "ابحث في الأهداف..." },
    };
    const statusLabels = { pending: "معلّقة", in_progress: "قيد التنفيذ", done: "مكتملة", complete: "مكتمل البحث" };

    function node(tag, className, text) {
      const element = document.createElement(tag);
      if (className) element.className = className;
      if (text !== undefined && text !== null) element.textContent = String(text);
      return element;
    }

    async function requestJson(url, options) {
      const response = await fetch(url, options || {});
      let data = {};
      try { data = await response.json(); } catch (_) { data = {}; }
      if (!response.ok) {
        const error = new Error(data.reply || data.error || "تعذر إكمال الطلب.");
        error.status = response.status;
        error.data = data;
        throw error;
      }
      return data;
    }

    function showChatError(message) {
      $("chatError").textContent = message;
      $("chatError").hidden = !message;
    }

    function renderStats(stats) {
      for (const key of ["memory", "facts", "tasks", "goals"]) {
        const value = Number(stats && stats[key]) || 0;
        $(key).textContent = value.toLocaleString("ar");
      }
      $("navMemory").textContent = (Number(stats && stats.memory) || 0).toLocaleString("ar");
      $("navTasks").textContent = (Number(stats && stats.tasks) || 0).toLocaleString("ar");
      $("navGoals").textContent = (Number(stats && stats.goals) || 0).toLocaleString("ar");
    }

    function renderConversations(items) {
      const list = $("conversationList");
      list.replaceChildren();
      if (!items || !items.length) {
        list.append(node("div", "history-empty", "لا توجد محادثات محفوظة"));
        return;
      }
      for (const item of items) {
        const button = node("button", "conversation-button" + (item.active ? " active" : ""));
        button.type = "button";
        button.setAttribute("role", "listitem");
        button.setAttribute("aria-current", item.active ? "true" : "false");
        button.title = item.title || "محادثة جديدة";
        button.append(node("span", "conversation-title", item.title || "محادثة جديدة"));
        const count = Number(item.message_count) || 0;
        button.append(node("span", "conversation-meta", count.toLocaleString("ar") + " رسالة"));
        button.addEventListener("click", () => openConversation(item.id));
        list.append(button);
      }
      const active = items.find((item) => item.active);
      $("chatTitle").textContent = active && active.message_count ? active.title : "محادثة جديدة";
    }

    function renderMessages(messages) {
      const box = $("messages");
      box.replaceChildren();
      if (!messages || !messages.length) {
        const welcome = node("div", "welcome");
        welcome.append(node("div", "orb", "✦"));
        welcome.append(node("b", "", "أنا جاهز للنقاش."));
        welcome.append(document.createElement("br"));
        welcome.append(document.createTextNode("احكيلي فكرتك، اسأل، أو خلّينا نحلّل موضوع مع بعض."));
        box.append(welcome);
        return;
      }
      for (const message of messages) {
        const role = message.role === "user" ? "user" : "assistant";
        const bubble = node("div", "bubble " + role);
        bubble.setAttribute("dir", "auto");
        bubble.append(node("span", "bubble-role", role === "user" ? "أنت" : "المساعد"));
        bubble.append(document.createTextNode(message.content || ""));
        box.append(bubble);
      }
      box.scrollTop = box.scrollHeight;
    }

    function addPanelItem(target, title, detail, badge) {
      const wrapper = node("div", "item");
      const titleNode = node("div", "item-title", title);
      wrapper.append(titleNode);
      if (badge) wrapper.append(node("span", "pill", badge));
      if (detail) {
        const detailNode = node("div", "muted", detail);
        detailNode.style.marginTop = "5px";
        wrapper.append(detailNode);
      }
      target.append(wrapper);
    }

    function renderOverview(data) {
      const taskList = $("taskList");
      const goalList = $("goalList");
      taskList.replaceChildren();
      goalList.replaceChildren();
      if (!data.tasks || !data.tasks.length) {
        taskList.append(node("div", "empty", "لا توجد مهام مفتوحة"));
      } else {
        for (const task of data.tasks) addPanelItem(taskList, task.title, "", statusLabels[task.status] || task.status);
      }
      if (!data.goals || !data.goals.length) {
        goalList.append(node("div", "empty", "لا توجد أهداف مكتملة بعد"));
      } else {
        for (const goal of data.goals) addPanelItem(goalList, goal.idea, "", "مكتمل البحث");
      }
    }

    async function refreshState() {
      const data = await requestJson("/api/state");
      ui.conversationId = data.conversation_id;
      ui.conversations = data.conversations || [];
      renderStats(data.stats);
      renderConversations(ui.conversations);
      renderOverview(data);
      if (ui.view === "chat") renderMessages(data.messages || []);
      return data;
    }

    function setActiveView(view) {
      ui.view = view;
      document.querySelectorAll(".nav [data-view]").forEach((button) => {
        const active = button.dataset.view === view;
        button.classList.toggle("active", active);
        if (active) button.setAttribute("aria-current", "page");
        else button.removeAttribute("aria-current");
      });
      $("chatLayout").hidden = view !== "chat";
      $("libraryLayout").hidden = view === "chat";
      if (view === "chat") {
        $("pageTitle").textContent = "أهلاً! خلّينا نفكّر سوا.";
        $("pageDescription").textContent = "مساعدك المحلي — محادثة وذاكرة على أجهزتك";
        return;
      }
      const section = sections[view];
      $("pageTitle").textContent = section.title;
      $("pageDescription").textContent = "بياناتك محفوظة محلياً في قاعدة MariaDB";
      $("libraryTitle").textContent = section.title;
      $("search").placeholder = section.search;
      $("search").value = "";
      loadSection(view);
    }

    function dataCard(item, view) {
      const card = node("article", "data-card");
      const title = item.title || item.idea || item.content || "عنصر محفوظ";
      card.append(node("h3", "", title));
      const detail = item.description || item.research_notes || "";
      if (detail) card.append(node("p", "", detail));
      const meta = node("div", "data-meta");
      const kind = item._kind === "fact" ? "حقيقة" : item._kind === "memory" ? "ذكرى" : "";
      const category = kind || item.memory_type || item.category || item.related_skill;
      if (category) meta.append(node("span", "pill", category));
      if (item.status) meta.append(node("span", "pill", statusLabels[item.status] || item.status));
      if (item.research_status) meta.append(node("span", "pill", statusLabels[item.research_status] || item.research_status));
      if (item.confidence !== undefined && item.confidence !== null) {
        meta.append(node("span", "pill", "الثقة " + Math.round(Number(item.confidence) * 100) + "%"));
      }
      if (item.source) meta.append(node("span", "pill", "المصدر: " + item.source));
      if (item.due_at) meta.append(node("span", "pill", "موعد: " + item.due_at));
      if (item.created_at) meta.append(node("span", "pill", "أُضيفت: " + String(item.created_at).slice(0, 10)));
      if (meta.childElementCount) card.append(meta);
      card.dataset.search = [title, detail, category, item.source, item.status, item.research_status, item.due_at].filter(Boolean).join(" ").toLocaleLowerCase("ar");
      card.dataset.view = view;
      return card;
    }

    function renderSection(items, total, view) {
      ui.sectionItems = items || [];
      ui.sectionTotal = Number(total) || 0;
      const list = $("libraryList");
      list.replaceChildren();
      const query = $("search").value.trim().toLocaleLowerCase("ar");
      const filtered = ui.sectionItems.filter((item) => {
        const allText = Object.values(item).filter((value) => value !== null && value !== undefined).join(" ").toLocaleLowerCase("ar");
        return !query || allText.includes(query);
      });
      $("libraryCount").textContent = query ? filtered.length.toLocaleString("ar") + " / " + ui.sectionTotal.toLocaleString("ar") : ui.sectionTotal.toLocaleString("ar");
      if (!filtered.length) {
        const empty = query ? "لا توجد نتائج تطابق بحثك." : sections[view].empty;
        list.append(node("div", "library-empty", empty));
        return;
      }
      const fragment = document.createDocumentFragment();
      for (const item of filtered) fragment.append(dataCard(item, view));
      list.append(fragment);
      if (ui.sectionTotal > ui.sectionItems.length) {
        list.append(node("div", "library-empty", "يعرض القسم أحدث " + ui.sectionItems.length.toLocaleString("ar") + " من أصل " + ui.sectionTotal.toLocaleString("ar") + " عنصر."));
      }
    }

    async function loadSection(view) {
      if (!sections[view]) return;
      $("libraryList").replaceChildren(node("div", "loading", "جاري تحميل البيانات..."));
      try {
        let data;
        if (view === "memory") {
          const [memoryData, factsData] = await Promise.all([
            requestJson("/api/data/memory"),
            requestJson("/api/data/facts"),
          ]);
          data = {
            items: [
              ...memoryData.items.map((item) => ({ ...item, _kind: "memory" })),
              ...factsData.items.map((item) => ({ ...item, _kind: "fact" })),
            ].sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || ""))),
            total: memoryData.total + factsData.total,
          };
        } else {
          data = await requestJson("/api/data/" + encodeURIComponent(view));
        }
        if (ui.view === view) renderSection(data.items, data.total, view);
      } catch (error) {
        if (ui.view !== view) return;
        $("libraryList").replaceChildren(node("div", "library-empty", error.message || "تعذر تحميل البيانات."));
      }
    }

    async function checkHealth() {
      try {
        const data = await requestJson("/api/health");
        $("led").className = "led " + (data.ok ? "ok" : "off");
        $("health").textContent = data.ok ? "النموذج متصل" : "النموذج غير متصل";
      } catch (_) {
        $("led").className = "led off";
        $("health").textContent = "تعذر فحص النموذج";
      }
    }

    async function openConversation(conversationId) {
      if (Number(conversationId) === Number(ui.conversationId)) {
        setActiveView("chat");
        return;
      }
      try {
        await requestJson("/api/conversations/active", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ conversation_id: conversationId }),
        });
        setActiveView("chat");
        await refreshState();
        showChatError("");
      } catch (error) {
        showChatError(error.message || "تعذر فتح المحادثة.");
      }
    }

    async function createConversation() {
      $("newChat").disabled = true;
      try {
        await requestJson("/api/conversations/new", { method: "POST" });
        setActiveView("chat");
        showChatError("");
        await refreshState();
        $("prompt").focus();
      } catch (error) {
        showChatError(error.message || "تعذر بدء محادثة جديدة.");
      } finally {
        $("newChat").disabled = false;
      }
    }

    async function sendMessage(event) {
      event.preventDefault();
      if (ui.sending) return;
      const text = $("prompt").value.trim();
      if (!text) return;
      ui.sending = true;
      showChatError("");
      $("send").disabled = true;
      $("typing").hidden = false;
      $("messages").append(node("div", "bubble user", text));
      $("messages").lastElementChild.setAttribute("dir", "auto");
      $("messages").scrollTop = $("messages").scrollHeight;
      $("prompt").value = "";
      $("prompt").style.height = "auto";

      let assistantBubble = null;
      let completed = false;
      const appendDelta = (value) => {
        if (!assistantBubble) {
          assistantBubble = node("div", "bubble assistant");
          assistantBubble.setAttribute("dir", "auto");
          assistantBubble.append(node("span", "bubble-role", "المساعد"));
          $("messages").append(assistantBubble);
        }
        assistantBubble.append(document.createTextNode(value));
        $("messages").scrollTop = $("messages").scrollHeight;
      };

      try {
        const response = await fetch("/api/chat/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json", "Accept": "text/event-stream" },
          body: JSON.stringify({ message: text, conversation_id: ui.conversationId }),
        });
        if (!response.ok) {
          let data = {};
          try { data = await response.json(); } catch (_) {}
          throw new Error(data.error || "تعذر بدء بث الإجابة.");
        }
        if (!response.body || !response.body.getReader) {
          throw new Error("المتصفح لا يدعم استقبال الإجابة المتدفقة.");
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        const handleFrame = (frame) => {
          let eventName = "message";
          const dataLines = [];
          for (const line of frame.split(/\r?\n/)) {
            if (line.startsWith("event:")) eventName = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) return;
          const data = JSON.parse(dataLines.join("\n"));
          if (eventName === "delta" && typeof data.text === "string") appendDelta(data.text);
          else if (eventName === "done") completed = true;
          else if (eventName === "error") throw new Error(data.error || "حدث خطأ أثناء توليد الإجابة.");
        };

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          let boundary;
          while ((boundary = buffer.indexOf("\n\n")) !== -1) {
            const frame = buffer.slice(0, boundary);
            buffer = buffer.slice(boundary + 2);
            handleFrame(frame);
          }
          if (completed) {
            await reader.cancel();
            break;
          }
        }
        buffer += decoder.decode();
        if (buffer.trim()) handleFrame(buffer);
        if (!completed) throw new Error("انقطع الاتصال قبل اكتمال الإجابة.");
        await refreshState();
        await checkHealth();
      } catch (error) {
        try { await refreshState(); } catch (_) {}
        showChatError(error.message || "تعذر إكمال الطلب. تحقق من الاتصال قبل إعادة الإرسال.");
      } finally {
        ui.sending = false;
        $("typing").hidden = true;
        $("send").disabled = false;
        $("prompt").focus();
      }
    }

    document.querySelectorAll(".nav [data-view]").forEach((button) => {
      button.addEventListener("click", () => setActiveView(button.dataset.view));
    });
    function applySidebarVisibility(visible) {
      ui.sidebarVisible = Boolean(visible);
      const shell = document.querySelector(".shell");
      const button = $("toggleSidebar");
      shell.classList.toggle("sidebar-collapsed", !ui.sidebarVisible);
      button.setAttribute("aria-expanded", String(ui.sidebarVisible));
      const action = ui.sidebarVisible ? "إخفاء" : "إظهار";
      button.title = action + " القائمة الجانبية";
      button.setAttribute("aria-label", action + " القائمة الجانبية");
      button.querySelector(".sidebar-toggle-icon").innerHTML = ui.sidebarVisible
        ? '<rect x="3.5" y="4" width="17" height="16" rx="2.5"></rect><path d="M9 4v16"></path>'
        : '<rect x="3.5" y="4" width="17" height="16" rx="2.5"></rect><path d="M15 4v16"></path>';
    }

    $("toggleSidebar").addEventListener("click", () => {
      const visible = !ui.sidebarVisible;
      applySidebarVisibility(visible);
      try { localStorage.setItem("personalAssistant.sidebarVisible", String(visible)); } catch (_) {}
    });
    try {
      const savedVisibility = localStorage.getItem("personalAssistant.sidebarVisible");
      if (savedVisibility !== null) applySidebarVisibility(savedVisibility !== "false");
    } catch (_) {}

    $("newChat").addEventListener("click", createConversation);
    $("form").addEventListener("submit", sendMessage);
    $("search").addEventListener("input", () => renderSection(ui.sectionItems, ui.sectionTotal, ui.view));
    $("prompt").addEventListener("input", (event) => {
      const field = event.currentTarget;
      field.style.height = "auto";
      field.style.height = Math.min(field.scrollHeight, 130) + "px";
    });
    $("prompt").addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $("form").requestSubmit();
      }
    });

    (async function initialize() {
      try { await refreshState(); }
      catch (error) { showChatError(error.message || "تعذر تحميل حالة التطبيق."); }
      await checkHealth();
      window.setInterval(checkHealth, 15000);
    })();
