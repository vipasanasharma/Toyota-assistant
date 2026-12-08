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
  const personaBadge  = document.getElementById("persona-badge");
  const emptySubtitle = document.getElementById("empty-subtitle");
  const hrInsights    = document.getElementById("hr-insights");
  const tracePanel    = document.getElementById("trace-panel");
  const traceRuns     = document.getElementById("trace-runs");
  const traceToggle   = document.getElementById("trace-toggle-btn");
  const traceClose    = document.getElementById("trace-close-btn");
  const connDetail    = document.getElementById("mcp-connection-detail");
  const connBox       = document.getElementById("mcp-connection");
  const roleHint      = document.getElementById("role-hint");
  const benefitCards  = document.getElementById("benefit-cards");
  const serviceList   = document.getElementById("service-list");
  const serviceLabel  = document.getElementById("service-list-label");
  const topbarBadge   = document.getElementById("topbar-badge");
  let loginRole = "employee";
  let profileData = null;
  let overviewCache = null;
  let hrCache = null;

  const lang = () => window.toyotaLanguage?.get() || "en";
  const t = (en, ja) => lang() === "ja" ? ja : en;
  const SERVICES = {
    stock:    ["Shareholding association", "持株会"],
    pension:  ["Corporate DC", "企業型DC"],
    equity:   ["Equity compensation", "株式報酬"],
    custody:  ["Trust & custody", "信託・資産管理"],
    wellness: ["Financial wellness", "金融ウェルネス"],
    nisa:     ["Workplace NISA", "職場つみたてNISA"],
    zaikei:   ["Zaikei savings", "財形貯蓄"],
    overview: ["Plan overview", "制度全体"],
  };
  const svcName = key => { const v = SERVICES[key] || [key, key]; return t(v[0], v[1]); };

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

    // Headings
    html = html.replace(/(^|\n)#{3,6}\s+(.+)/g, "$1<h4>$2</h4>\n");
    html = html.replace(/(^|\n)#{1,2}\s+(.+)/g, "$1<h3>$2</h3>\n");
    html = html.replace(/(^|\n)---+\s*(?=\n|$)/g, "$1");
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
      const start = parseInt(block.trim(), 10) || 1;
      const items = block.trim().split("\n").map(l => `<li>${l.replace(/^\d+\.\s*/, "")}</li>`).join("");
      return `<ol${start > 1 ? ` start="${start}"` : ""}>${items}</ol>`;
    });

    // Paragraphs
    html = html.split(/\n{2,}/).map(p => {
      p = p.trim();
      if (!p || p.startsWith("<table") || p.startsWith("<ul") || p.startsWith("<ol") || p.startsWith("<h3") || p.startsWith("<h4")) return p;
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

  document.querySelectorAll(".role-tab").forEach(tab => tab.addEventListener("click", () => {
    loginRole = tab.dataset.role;
    document.querySelectorAll(".role-tab").forEach(t => {
      t.classList.toggle("active", t === tab);
      t.setAttribute("aria-selected", String(t === tab));
    });
    roleHint.textContent = roleHintText();
    loadEmployees();
  }));

  function roleHintText() {
    return loginRole === "hr"
      ? t("HR sees aggregate, privacy-protected plan statistics only — never an individual's account.",
          "人事は個人を特定できない集計データのみ閲覧できます。個人の口座情報は表示されません。")
      : t("Employees see only their own records, fetched live from NMR through MCP.",
          "従業員はMCP経由でNMRから取得した本人の記録のみ閲覧できます。");
  }

  async function loadEmployees() {
    show(loginScreen);
    hide(chatScreen);
    try {
      if (!profileData) {
        const res = await fetch("/api/employees", { cache: "no-store" });
        if (!res.ok) throw new Error(`Profile request failed (${res.status})`);
        profileData = await res.json();
      }
      const data = profileData;
      const list = loginRole === "hr" ? data.hr : data.employees;
      const employees = Array.isArray(list) ? list : [];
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
          <div class="avatar ${loginRole === "hr" ? "avatar-hr" : `avatar-c${i % 5}`}">${escapeHtml(emp.initials || "")}</div>
          <div class="emp-info">
            <span class="emp-name">${escapeHtml(emp.name || "")}</span>
            <span class="emp-role">${escapeHtml(emp.role || "")}</span>
            <span class="emp-services">${(emp.allowed_services || []).filter(s => s !== "custody" && s !== "wellness").map(s => `<i class="dot svc-${s}" title="${escapeHtml(svcName(s))}"></i>`).join("")}</span>
          </div>
          <span class="emp-go" aria-hidden="true">→</span>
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

    const isHr = currentUser.persona === "hr";
    const idx = ["E1001","E1002","E1003"].indexOf(currentUser.employee_id);
    sidebarAvatar.className = `avatar-sm ${isHr ? "avatar-hr" : `avatar-c${idx >= 0 ? idx : 0}`}`;
    sidebarAvatar.textContent = currentUser.initials;
    sidebarName.textContent = currentUser.name;
    sidebarRole.textContent = currentUser.role;
    overviewCache = null; hrCache = null;
    applyPersonaText();
    renderServiceList();
    traceRuns.innerHTML = '<p class="trace-empty">Ask a question to see how the agent chooses NMR tools, calls them over MCP, and checks every figure.</p>';
    loadConnection();
    if (isHr) { hide(benefitCards); loadHrInsights(); }
    else { hrInsights.innerHTML = ""; hide(hrInsights); loadBenefitCards(); }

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

  function applyPersonaText() {
    if (!currentUser) return;
    const isHr = currentUser.persona === "hr";
    personaBadge.textContent = isHr ? t("HR admin · aggregate only", "人事管理者・集計のみ") : t("Employee · own records", "従業員・本人の記録");
    personaBadge.className = `persona-badge ${isHr ? "hr" : "emp"}`;
    topbarBadge.textContent = isHr ? t("HR view · Toyota benefits team", "人事ビュー・Toyota 福利厚生チーム") : t("Employee view", "従業員ビュー");
    topbarBadge.className = `topbar-badge ${isHr ? "hr" : ""}`;
    emptySubtitle.textContent = isHr
      ? t("Ask about plan participation, vesting load, NISA uptake and more. Figures are aggregate and privacy-protected.",
          "制度加入率、権利確定の見通し、NISAの利用状況などを質問できます。数値はすべて集計値です。")
      : t("Here is a live snapshot of your benefits from NMR. Ask anything about them.",
          "NMRから取得した福利厚生の最新状況です。何でも質問してください。");
    greeting.textContent = greetingText(currentUser.first_name);
    inputEl.placeholder = isHr ? t("Ask about plan participation, vesting, NISA uptake…", "制度加入率、権利確定、NISA利用状況について質問…")
                               : t("Ask about your benefits…", "福利厚生について質問してください…");
    serviceLabel.textContent = isHr ? t("Plans in scope", "対象制度") : t("My services", "加入中のサービス");
  }

  function renderServiceList() {
    const list = currentUser.persona === "hr" ? currentUser.allowed_services : currentUser.allowed_services;
    serviceList.innerHTML = list.map(s => `<button type="button" class="svc-item" data-svc="${s}"><i class="dot svc-${s}"></i>${escapeHtml(svcName(s))}</button>`).join("");
  }
  serviceList.addEventListener("click", e => {
    const b = e.target.closest(".svc-item");
    if (!b || streaming) return;
    const s = b.dataset.svc;
    const hr = currentUser?.persona === "hr";
    const q = hr ? t(`Give me the key statistics for our ${svcName(s)} plan, with HR insights.`, `${svcName(s)}制度の主要な統計と人事向けの示唆を教えてください。`)
                 : t(`Summarise my ${svcName(s)} account.`, `私の${svcName(s)}の状況をまとめてください。`);
    inputEl.value = q; closeSidebar(); sendMessage();
  });

  async function loadBenefitCards() {
    show(benefitCards);
    if (!overviewCache) {
      benefitCards.innerHTML = `<div class="insight-loading">${t("Loading your benefits from NMR…", "NMRから福利厚生情報を読み込んでいます…")}</div>`;
      try {
        const res = await fetch("/api/me/overview");
        overviewCache = await res.json();
        if (!res.ok) throw new Error();
      } catch { benefitCards.innerHTML = `<div class="insight-loading">${t("Benefit snapshot unavailable.", "福利厚生の概要を取得できません。")}</div>`; return; }
    }
    renderBenefitCards();
  }

  function renderBenefitCards() {
    if (!overviewCache) return;
    const ja = lang() === "ja";
    benefitCards.innerHTML = overviewCache.cards.map(c => {
      if (!c.ok) return `<button type="button" class="benefit-card off" data-svc="${c.service}"><span class="bc-label"><i class="dot svc-${c.service}"></i>${escapeHtml(svcName(c.service))}</span>
        <strong>—</strong><small>${escapeHtml(c.error_code === "SERVICE_ACCESS_DISABLED" || c.error_code === "MCP_ACCESS_DISABLED" ? t("Access turned off by Toyota", "Toyotaによりアクセス停止中") : c.error_code)}</small></button>`;
      const unit = ja ? c.unit_ja : c.unit_en;
      return `<button type="button" class="benefit-card svc-border-${c.service}" data-svc="${c.service}"><span class="bc-label"><i class="dot svc-${c.service}"></i>${escapeHtml(svcName(c.service))}</span>
        <strong>${escapeHtml(c.value)}${unit ? ` <em>${escapeHtml(unit)}</em>` : ""}</strong>
        <small>${escapeHtml(ja ? c.sub_ja : c.sub_en)}</small>${c.gain ? `<span class="bc-gain">+${escapeHtml(c.gain)} ${t("tax-free gain", "非課税の含み益")}</span>` : ""}</button>`;
    }).join("");
  }
  benefitCards.addEventListener("click", e => {
    const b = e.target.closest(".benefit-card");
    if (!b || streaming) return;
    inputEl.value = t(`Explain my ${svcName(b.dataset.svc)} in detail.`, `私の${svcName(b.dataset.svc)}について詳しく説明してください。`);
    sendMessage();
  });

  async function loadConnection() {
    try {
      const [h, c] = await Promise.all([fetch("/api/health").then(r => r.json()),
                                        fetch("/api/mcp-catalog").then(r => r.json())]);
      connBox.classList.toggle("down", !h.mcp_reachable);
      connDetail.textContent = h.mcp_reachable
        ? t(`${c.tools.length} ${currentUser.persona === "hr" ? "HR" : "employee"} tools · ${h.tools_discovered} total · Claude Haiku`,
            `${currentUser.persona === "hr" ? "人事" : "従業員"}向け ${c.tools.length} ツール・全 ${h.tools_discovered}・Claude Haiku`)
        : t("Not reachable", "接続できません");
    } catch { connBox.classList.add("down"); connDetail.textContent = "Not reachable"; }
  }

  const yen = n => typeof n === "number" ? "¥" + Math.round(n).toLocaleString("en-US") : "—";

  async function loadHrInsights() {
    show(hrInsights);
    if (hrCache) return renderHrInsights(hrCache);
    hrInsights.innerHTML = `<div class="insight-loading">${t("Loading live plan overview from NMR…", "NMRから制度の概要を読み込んでいます…")}</div>`;
    try {
      const res = await fetch("/api/hr/overview");
      const d = await res.json();
      if (!res.ok || d.error) throw new Error(d.error?.code || "unavailable");
      hrCache = d;
      renderHrInsights(d);
    } catch (e) {
      hrInsights.innerHTML = `<div class="insight-loading">${t("Plan overview unavailable", "制度の概要を取得できません")} (${escapeHtml(e.message)}).</div>`;
    }
  }

  function renderHrInsights(d) {
    try {
      const h = d.headline || {};
      const cards = [
        [t("Employees", "従業員数"), (d.employees || 0).toLocaleString(), t(`${d.active_employees} active`, `在籍 ${d.active_employees}名`)],
        [svcName("stock"), `${h.stock_association_participation_percent}%`, t("participation", "加入率")],
        [svcName("nisa"), `${h.nisa_participation_percent}%`, t(`${yen(h.nisa_assets_jpy)} assets`, `資産 ${yen(h.nisa_assets_jpy)}`)],
        [t("Stock payroll YTD", "持株会 給与天引き（年初来）"), yen(h.stock_payroll_ytd_jpy), t("employee contributions", "従業員拠出")],
      ];
      const services = (d.services || []).map(s => `
        <div class="svc-row"><span><i class="dot svc-${s.service}"></i>${escapeHtml(svcName(s.service))}</span>
          <div class="svc-bar"><i style="width:${s.eligibility_percent}%"></i></div>
          <b>${s.eligibility_percent}%</b>
          <em class="${s.external_access ? "on" : "off"}">${s.external_access ? t("MCP on", "MCP 有効") : t("MCP off", "MCP 停止")}</em></div>`).join("");
      hrInsights.innerHTML = `<div class="insight-cards">${cards.map(([l, v, sub]) =>
        `<div class="insight-card"><span>${l}</span><strong>${v}</strong><small>${sub}</small></div>`).join("")}</div>
        <div class="svc-table"><div class="svc-head">${t("Eligibility by plan", "制度別の加入資格")} <small>${t("as of", "基準日")} ${escapeHtml(String(d.as_of))} · hr_plan_overview</small></div>${services}</div>`;
    } catch (e) {
      hrInsights.innerHTML = `<div class="insight-loading">${t("Plan overview unavailable.", "制度の概要を取得できません。")}</div>`;
    }
  }

  // ── Agent trace panel ─────────────────────────────────────────
  const SERVICE_NAMES = { stock: "Shareholding", pension: "Corporate DC", equity: "Equity", custody: "Custody",
                          wellness: "Wellness", nisa: "NISA", zaikei: "Zaikei", overview: "Overview" };

  function setTraceVisible(v) {
    tracePanel.classList.toggle("collapsed", !v);
    traceToggle.setAttribute("aria-pressed", String(v));
  }
  traceToggle.addEventListener("click", () => setTraceVisible(tracePanel.classList.contains("collapsed")));
  traceClose.addEventListener("click", () => setTraceVisible(false));

  function newTraceRun(question) {
    const empty = traceRuns.querySelector(".trace-empty");
    if (empty) empty.remove();
    const run = document.createElement("div");
    run.className = "trace-run";
    run.innerHTML = `<div class="trace-q">${escapeHtml(question)}</div><ol class="trace-steps"></ol>`;
    traceRuns.prepend(run);
    return run.querySelector(".trace-steps");
  }

  function traceStep(steps, cls, html) {
    const li = document.createElement("li");
    li.className = `trace-step ${cls}`;
    li.innerHTML = html;
    steps.appendChild(li);
    return li;
  }

  function handleTrace(steps, t) {
    if (!steps) return;
    const T = (en, ja) => lang() === "ja" ? ja : en;
    if (t.stage === "start") {
      traceStep(steps, "start", `<b>${T("Session", "セッション")}</b> ${t.persona === "hr" ? T("HR principal (corporate_admin)", "人事プリンシパル（corporate_admin）") : T("Employee identity", "従業員ID")} · ${T(`${t.catalog_size} tools offered`, `${t.catalog_size} ツールを提示`)}`);
    } else if (t.stage === "route") {
      const chips = (t.tools || []).map(n => {
        const svc = n.split("_")[0] === "hr" ? (n.split("_")[1] || "overview") : n.split("_")[0];
        return `<span class="chip svc-${svc}">${escapeHtml((t.tool_titles || {})[n] || n)}</span>`;
      }).join("") || `<span class="chip none">${T("no tools needed", "ツール不要")}</span>`;
      const plan = (t.plan || []).map(p => `<li>${escapeHtml(p)}</li>`).join("");
      traceStep(steps, "route", `<b>${T("Router", "ルーター")}</b> <span class="tag">${escapeHtml(t.method)}</span> <span class="ms">${t.ms} ms</span>
        <div class="intent">${escapeHtml(t.intent || "")}</div><div class="chips">${chips}</div>${plan ? `<ol class="plan">${plan}</ol>` : ""}`);
    } else if (t.stage === "tool_start") {
      const li = traceStep(steps, "tool pending", `<b>${T("MCP call", "MCP呼び出し")}</b> <code>${escapeHtml(t.tool)}</code>
        <span class="chip svc-${t.service}">${escapeHtml(svcName(t.service))}</span>
        <span class="result">${T("calling…", "呼び出し中…")}</span>`);
      li.dataset.id = t.id;
    } else if (t.stage === "tool_end") {
      const li = steps.querySelector(`[data-id="${CSS.escape(t.id)}"]`) || traceStep(steps, "tool", `<code>${escapeHtml(t.tool)}</code><span class="result"></span>`);
      li.classList.remove("pending");
      li.classList.add(t.ok ? "ok" : "fail");
      li.querySelector(".result").innerHTML = t.ok
        ? `✓ <span class="ms">${t.ms} ms</span>${t.request_id ? `<div class="rid">${T("NMR request", "NMRリクエスト")} ${escapeHtml(t.request_id.slice(0, 16))}</div>` : ""}`
        : `✗ <b class="err">${escapeHtml(t.error_code || "ERROR")}</b> <span class="ms">${t.ms} ms</span><div class="why">${escapeHtml(t.summary || "")}</div>${t.request_id ? `<div class="rid">${T("NMR request", "NMRリクエスト")} ${escapeHtml(t.request_id.slice(0, 16))}</div>` : ""}`;
    } else if (t.stage === "verify") {
      const ok = !t.unmatched?.length;
      traceStep(steps, ok ? "verify ok" : "verify warn", `<b>${T("Verifier", "検証")}</b> ${T(`${t.matched}/${t.checked} figures traced to NMR data`, `${t.matched}/${t.checked} 件の数値をNMRデータで確認`)}${t.repaired ? T(" · answer repaired", "・回答を修正") : ""}${ok ? " ✓" : ` · ${T("unverified", "未確認")}: ${t.unmatched.join(", ")}`}`);
    } else if (t.stage === "done") {
      traceStep(steps, "done", `<b>${T("Done", "完了")}</b> ${(t.ms / 1000).toFixed(1)} s · ${T(`${t.llm_calls} LLM calls · ${t.tools_called} MCP calls`, `LLM ${t.llm_calls}回・MCP ${t.tools_called}回`)} · ${(t.input_tokens + t.output_tokens).toLocaleString()} tokens`);
    } else if (t.stage === "error") {
      traceStep(steps, "fail", `<b>${T("Error", "エラー")}</b> ${escapeHtml(t.message || "")}`);
    }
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
      return currentUser?.persona === 'hr' ? `${greeting}、福利厚生チームの皆さん` : `${greeting}、${firstName}さん`;
    }
    return `Good ${timeOfDay()}, ${firstName}`;
  }

  window.addEventListener('toyota-language-change', () => {
    roleHint.textContent = roleHintText();
    if (!currentUser) { if (profileData) loadEmployees(); return; }
    applyPersonaText();
    renderServiceList();
    if (currentUser.persona === "hr") { if (hrCache) renderHrInsights(hrCache); } else renderBenefitCards();
    loadConnection();
    loadSuggestions();
  });

  function showEmptyState() {
    messagesEl.innerHTML = "";
    show(emptyState);
    if (currentUser?.persona === "hr") show(hrInsights); else if (currentUser) show(benefitCards);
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
    showStatus(t("Thinking…", "考えています…"));

    abortCtrl = new AbortController();
    const traceSteps = newTraceRun(text);
    hide(hrInsights); hide(benefitCards);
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
      let eventType = null; // persists across network chunks

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split("\n");
        buffer = lines.pop(); // keep incomplete line

        for (const line of lines) {
          if (line.startsWith("event: ")) {
            eventType = line.slice(7).trim();
          } else if (line.startsWith("data: ") && eventType) {
            const raw = line.slice(6);
            let data;
            try { data = JSON.parse(raw); } catch { data = raw; }

            if (eventType === "trace") {
              handleTrace(traceSteps, data);
            } else if (eventType === "status") {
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
    profileData = null;
    show(loginScreen);
    closeSidebar();
    loadEmployees();
  });

  // ── Init ──────────────────────────────────────────────────────
  checkSession();
})();
