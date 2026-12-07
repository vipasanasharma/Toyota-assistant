/* ───────────────────────────────────────────────────────────────
   Toyota Workplace Finance Assistant – Client
   ─────────────────────────────────────────────────────────────── */

(function () {
  "use strict";

  // ── DOM refs ──────────────────────────────────────────────────
  const loginScreen   = document.getElementById("login-screen");
  const chatScreen    = document.getElementById("chat-screen");
  const employeeList  = document.getElementById("employee-list");
  const emptyState    = document.getElementById("empty-state");
  const greeting      = document.getElementById("greeting");
  const suggBtns      = document.getElementById("suggestion-buttons");
  const messagesEl    = document.getElementById("messages");
  const inputEl       = document.getElementById("input");
  const sendBtn       = document.getElementById("send-btn");
  const stopBtn       = document.getElementById("stop-btn");
  const newConvoBtn   = document.getElementById("new-convo-btn");
  const logoutBtn     = document.getElementById("logout-btn");
  const sidebarAvatar = document.getElementById("sidebar-avatar");
  const sidebarName   = document.getElementById("sidebar-name");
  const sidebarRole   = document.getElementById("sidebar-role");
  const sidebar       = document.getElementById("sidebar");
  const mobileMenuBtn = document.getElementById("mobile-menu-btn");
  const chatColumn    = document.getElementById("chat-column");

  let currentUser = null;
  let streaming   = false;
  let abortCtrl   = null;

  // ── Helpers ───────────────────────────────────────────────────

  function show(el)   { el.classList.remove("hidden"); }
  function hide(el)   { el.classList.add("hidden"); }

  function scrollToBottom() {
    chatColumn.scrollTop = chatColumn.scrollHeight;
  }

  function autoResize(el) {
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 128) + "px";
  }

  // Very lightweight Markdown → HTML (bold, tables, lists, line-breaks)
  function mdToHtml(md) {
    if (!md) return "";
    let html = md;

    // Tables
    const tableRegex = /(?:^|\n)(\|.+\|)\n(\|[\s:|-]+\|)\n((?:\|.+\|\n?)+)/g;
    html = html.replace(tableRegex, (_, header, sep, body) => {
      const ths = header.split("|").filter(c => c.trim()).map(c => `<th>${c.trim()}</th>`).join("");
      const rows = body.trim().split("\n").map(row => {
        const tds = row.split("|").filter(c => c.trim()).map(c => `<td>${c.trim()}</td>`).join("");
        return `<tr>${tds}</tr>`;
      }).join("");
      return `<table><thead><tr>${ths}</tr></thead><tbody>${rows}</tbody></table>`;
    });

    // Bold
    html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    // Italic
    html = html.replace(/\*(.+?)\*/g, "<em>$1</em>");

    // Unordered lists
    html = html.replace(/(?:^|\n)((?:- .+\n?)+)/g, (_, block) => {
      const items = block.trim().split("\n").map(l => `<li>${l.replace(/^- /, "")}</li>`).join("");
      return `<ul>${items}</ul>`;
    });

    // Ordered lists
    html = html.replace(/(?:^|\n)((?:\d+\. .+\n?)+)/g, (_, block) => {
      const items = block.trim().split("\n").map(l => `<li>${l.replace(/^\d+\.\s*/, "")}</li>`).join("");
      return `<ol>${items}</ol>`;
    });

    // Paragraphs
    html = html.split(/\n{2,}/).map(p => {
      p = p.trim();
      if (!p || p.startsWith("<table") || p.startsWith("<ul") || p.startsWith("<ol")) return p;
      return `<p>${p.replace(/\n/g, "<br>")}</p>`;
    }).join("");

    return html;
  }

  // ── Sidebar overlay (mobile) ──────────────────────────────────

  let overlay = document.createElement("div");
  overlay.className = "sidebar-overlay";
  document.body.appendChild(overlay);

  function openSidebar()  { sidebar.classList.add("open"); overlay.classList.add("visible"); }
  function closeSidebar() { sidebar.classList.remove("open"); overlay.classList.remove("visible"); }

  mobileMenuBtn.addEventListener("click", openSidebar);
  overlay.addEventListener("click", closeSidebar);
  employeeList.addEventListener("click", (event) => {
    const card = event.target.closest(".emp-card[data-employee-id]");
    if (card) loginAs({ employee_id: card.dataset.employeeId });
  });

  // ── Login ─────────────────────────────────────────────────────

  async function loadEmployees() {
    show(loginScreen);
    hide(chatScreen);
    try {
      const res = await fetch("/api/employees", { cache: "no-store" });
      if (!res.ok) throw new Error(`Profile request failed (${res.status})`);
      const data = await res.json();
      const employees = Array.isArray(data.employees) ? data.employees : [];
      if (!employees.length) throw new Error("No demo profiles are available.");

      const cards = document.createDocumentFragment();
      employees.forEach((emp, i) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "emp-card";
        btn.setAttribute("role", "radio");
        btn.setAttribute("aria-checked", "false");
        btn.dataset.employeeId = emp.employee_id;
        btn.innerHTML = `
          <div class="avatar avatar-c${i % 5}">${escapeHtml(emp.initials || "")}</div>
          <div class="emp-info">
            <span class="emp-name">${escapeHtml(emp.name || "")}</span>
            <span class="emp-role">${escapeHtml(emp.role || "")}</span>
          </div>
        `;
        cards.appendChild(btn);
      });
      employeeList.replaceChildren(cards);
    } catch (err) {
      const message = document.createElement("p");
      message.className = "profile-load-error";
      message.setAttribute("role", "alert");
      message.textContent = err.message || "Unable to load employee profiles. Please refresh the page.";
      if (!employeeList.querySelector(".emp-card")) employeeList.appendChild(message);
    }
  }

  async function loginAs(emp) {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ employee_id: emp.employee_id }),
    });
    if (!res.ok) return;
    currentUser = await res.json();
    enterChat();
  }

  async function checkSession() {
    try {
      const res = await fetch("/api/me");
      if (res.ok) {
        currentUser = await res.json();
        enterChat();
      } else {
        loadEmployees();
      }
    } catch {
      loadEmployees();
    }
  }

  // ── Enter chat ────────────────────────────────────────────────

  async function enterChat() {
    hide(loginScreen);
    show(chatScreen);

    const idx = ["E1001","E1002","E1003"].indexOf(currentUser.employee_id);
    sidebarAvatar.className = `avatar-sm avatar-c${idx >= 0 ? idx : 0}`;
    sidebarAvatar.textContent = currentUser.initials;
    sidebarName.textContent = currentUser.name;
    sidebarRole.textContent = currentUser.role;

      greeting.textContent = greetingText(currentUser.first_name);

    await loadSuggestions();

    showEmptyState();
    inputEl.focus();
  }

  async function loadSuggestions() {
    try {
      const res = await fetch(`/api/suggestions?language=${window.toyotaLanguage?.get() || 'en'}`);
      const data = await res.json();
      suggBtns.innerHTML = "";
      data.suggestions.forEach(q => {
        const btn = document.createElement("button");
        btn.className = "suggestion-btn";
        btn.textContent = q;
        btn.addEventListener("click", () => { inputEl.value = q; sendMessage(); });
        suggBtns.appendChild(btn);
      });
    } catch { /* ignore */ }
  }

  function timeOfDay() {
    const h = new Date().getHours();
    if (h < 12) return "morning";
    if (h < 17) return "afternoon";
    return "evening";
  }

  function greetingText(firstName) {
    const language = window.toyotaLanguage?.get() || 'en';
    if (language === 'ja') {
      const h = new Date().getHours();
      const greeting = h < 12 ? 'おはようございます' : h < 17 ? 'こんにちは' : 'こんばんは';
      return `${greeting}、${firstName}さん`;
    }
    return `Good ${timeOfDay()}, ${firstName}`;
  }

  window.addEventListener('toyota-language-change', () => {
    if (!currentUser) return;
    greeting.textContent = greetingText(currentUser.first_name);
    loadSuggestions();
  });

  function showEmptyState() {
    messagesEl.innerHTML = "";
    show(emptyState);
  }

  // ── Messages ──────────────────────────────────────────────────

  function addUserMessage(text) {
    hide(emptyState);
    const msg = document.createElement("div");
    msg.className = "msg msg-user";
    msg.innerHTML = `<div class="msg-bubble">${escapeHtml(text)}</div>`;
    messagesEl.appendChild(msg);
    scrollToBottom();
  }

  function createAssistantMessage() {
    const msg = document.createElement("div");
    msg.className = "msg msg-assistant";
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    msg.appendChild(bubble);
    messagesEl.appendChild(msg);
    return bubble;
  }

  function showStatus(text) {
    // Remove existing status
    removeStatus();
    const el = document.createElement("div");
    el.className = "status-line";
    el.id = "current-status";
    el.setAttribute("role", "status");
    el.setAttribute("aria-live", "polite");
    el.innerHTML = `<span class="status-spinner" aria-hidden="true"></span><span>${escapeHtml(text)}</span>`;
    messagesEl.appendChild(el);
    scrollToBottom();
  }

  function removeStatus() {
    const el = document.getElementById("current-status");
    if (el) el.remove();
  }

  function showError(text) {
    removeStatus();
    const msg = document.createElement("div");
    msg.className = "msg msg-error";
    msg.innerHTML = `<div class="msg-bubble">${escapeHtml(text)}</div>`;
    messagesEl.appendChild(msg);
    scrollToBottom();
  }

  function escapeHtml(s) {
    const d = document.createElement("div");
    d.textContent = s;
    return d.innerHTML;
  }

  // ── Send & stream ─────────────────────────────────────────────

  async function sendMessage() {
    const text = inputEl.value.trim();
    if (!text || streaming) return;

    addUserMessage(text);
    inputEl.value = "";
    autoResize(inputEl);
    setStreaming(true);
    showStatus("Thinking…");

    abortCtrl = new AbortController();
    let bubble = null;
    let responseText = "";

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, language: window.toyotaLanguage?.get() || 'en' }),
        signal: abortCtrl.signal,
      });

      if (!res.ok) {
        const err = await res.json().catch(() => null);
        showError(err?.detail || "Something went wrong. Please try again.");
        setStreaming(false);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop(); // keep incomplete line

        let eventType = null;
        for (const line of lines) {
          if (line.startsWith("event: ")) {
            eventType = line.slice(7).trim();
          } else if (line.startsWith("data: ") && eventType) {
            const raw = line.slice(6);
            let data;
            try { data = JSON.parse(raw); } catch { data = raw; }

            if (eventType === "status") {
              showStatus(data.text || data);
            } else if (eventType === "token") {
              removeStatus();
              if (!bubble) bubble = createAssistantMessage();
              responseText += data.text || "";
              bubble.innerHTML = mdToHtml(responseText);
              scrollToBottom();
            } else if (eventType === "error") {
              showError(data.message || "Something went wrong.");
            } else if (eventType === "done") {
              // end
            }
            eventType = null;
          }
        }
      }
    } catch (err) {
      if (err.name !== "AbortError") {
        showError("Connection lost. Please try again.");
      }
    } finally {
      removeStatus();
      setStreaming(false);
    }
  }

  function stopStreaming() {
    if (abortCtrl) abortCtrl.abort();
  }

  function setStreaming(val) {
    streaming = val;
    sendBtn.disabled = val;
    if (val) {
      hide(sendBtn);
      show(stopBtn);
      inputEl.disabled = true;
    } else {
      show(sendBtn);
      hide(stopBtn);
      inputEl.disabled = false;
      sendBtn.disabled = !inputEl.value.trim();
      inputEl.focus();
    }
  }

  // ── Input events ──────────────────────────────────────────────

  inputEl.addEventListener("input", () => {
    autoResize(inputEl);
    sendBtn.disabled = !inputEl.value.trim() || streaming;
  });

  inputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  sendBtn.addEventListener("click", sendMessage);
  stopBtn.addEventListener("click", stopStreaming);

  // ── New conversation ──────────────────────────────────────────

  newConvoBtn.addEventListener("click", async () => {
    await fetch("/api/new-conversation", { method: "POST" });
    showEmptyState();
    closeSidebar();
    inputEl.focus();
  });

  // ── Logout ────────────────────────────────────────────────────

  logoutBtn.addEventListener("click", async () => {
    await fetch("/api/logout", { method: "POST" });
    currentUser = null;
    hide(chatScreen);
    show(loginScreen);
    closeSidebar();
    loadEmployees();
  });

  // ── Init ──────────────────────────────────────────────────────
  checkSession();
})();
