import { CampusDeskScene } from "./scene3d.js";
import {
  authHeaders,
  guestId,
  handleSessionExpired,
  initAuth,
  session,
} from "./auth.js";

// Identity: guest mode uses an anonymous per-browser UUID; logging in adds a
// server session token and the plan is scoped to the account instead.
// See auth.js. Headers are built per-request so login/logout apply instantly.
const cpHeaders = () => authHeaders();

const COURSE_STYLES = {
  "CS 301": { fg: "#2F4F6F", bg: "#E9EFF5" },
  "MATH 240": { fg: "#2D5A43", bg: "#E8F0EB" },
  "COGS 210": { fg: "#A8442E", bg: "#F8EAE6" },
  "ENG 195": { fg: "#96631B", bg: "#FBF3E4" },
};

const FALLBACK_STYLES = [
  { fg: "#2F4F6F", bg: "#E9EFF5" },
  { fg: "#2D5A43", bg: "#E8F0EB" },
  { fg: "#A8442E", bg: "#F8EAE6" },
  { fg: "#96631B", bg: "#FBF3E4" },
];

function styleForCourse(course) {
  const key = (course || "").trim().toUpperCase();
  if (COURSE_STYLES[key]) return COURSE_STYLES[key];
  let sum = 0;
  for (let i = 0; i < key.length; i += 1) sum += key.charCodeAt(i);
  return FALLBACK_STYLES[sum % FALLBACK_STYLES.length];
}

function escapeHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtMinutes(mins) {
  const m = Math.max(0, Number(mins) || 0);
  const h = Math.floor(m / 60);
  const rem = m % 60;
  if (h && rem) return `${h}h ${rem}m`;
  if (h) return `${h}h`;
  return `${rem}m`;
}

function blockDuration(block) {
  const [sh, sm] = block.start_time.split(":").map(Number);
  const [eh, em] = block.end_time.split(":").map(Number);
  return Math.max(0, eh * 60 + em - (sh * 60 + sm));
}

class CampusPilotApp {
  constructor() {
    this.state = null;
    this.selectedBlockId = null;
    this.scene3d = null;
    this.toastTimer = null;

    this._initScene();
    this._bindUI();
    this.loadState();
  }

  _initScene() {
    const wrap = document.getElementById("canvas-wrap");
    try {
      this.scene3d = new CampusDeskScene(wrap, {
        onSelectBlock: (block) => this.handleBlockSelect(block),
        onSelectTask: (task) => this.handleTaskSelect(task),
      });
    } catch (err) {
      wrap.innerHTML =
        '<div class="canvas-fallback"><div><h2 class="serif-h2">3D Studio View Unavailable</h2>' +
        '<p class="mono-meta">WebGL or Three.js CDN could not load; the full planner drawer remains active.</p></div></div>';
    }
  }

  _bindUI() {
    // Camera buttons
    document.querySelectorAll("[data-cam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-cam]").forEach((b) => b.classList.remove("is-active"));
        btn.classList.add("is-active");
        this.scene3d?.setCameraPreset(btn.dataset.cam);
      });
    });

    // Camera zoom/reset & mobile stage expand buttons
    const expandBtn = document.getElementById("btn-expand-stage");
    const stagePane = document.querySelector(".stage-pane");
    expandBtn.addEventListener("click", () => {
      const expanded = stagePane.classList.toggle("is-expanded");
      expandBtn.textContent = expanded ? "Shrink" : "Expand";
      this.scene3d?._onResize();
    });

    document.getElementById("btn-zoom-in").addEventListener("click", () => this.scene3d?.zoomStep(0.84));
    document.getElementById("btn-zoom-out").addEventListener("click", () => this.scene3d?.zoomStep(1.18));
    document.getElementById("btn-zoom-reset").addEventListener("click", () => {
      document.querySelectorAll("[data-cam]").forEach((b) => b.classList.remove("is-active"));
      this.scene3d?.resetView();
    });

    // Lighting toggle
    const lampBtn = document.getElementById("btn-lighting");
    lampBtn.addEventListener("click", () => {
      if (!this.scene3d) return;
      const isLamp = this.scene3d.toggleLampMode();
      lampBtn.textContent = isLamp ? "Desk Lamp" : "Daylight";
      lampBtn.classList.toggle("is-warm", isLamp);
    });

    // Drawer tabs
    document.querySelectorAll(".tab-btn").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach((t) => t.classList.remove("is-active"));
        document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("is-active"));
        tab.classList.add("is-active");
        document.getElementById(`tab-${tab.dataset.tab}`).classList.add("is-active");
      });
    });

    // Rebuild 5-day plan
    document.getElementById("btn-rebuild").addEventListener("click", () => this.postAction("/api/replan", {}, "Rebuilt 5-day schedule"));

    // Add task toggle & form
    const addForm = document.getElementById("add-task-form");
    document.getElementById("btn-toggle-add").addEventListener("click", () => addForm.classList.toggle("is-hidden"));
    document.getElementById("btn-cancel-add").addEventListener("click", () => addForm.classList.add("is-hidden"));

    addForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = document.getElementById("f-title").value.trim();
      if (!title) return;
      await this.postAction(
        "/api/tasks",
        {
          title,
          course: document.getElementById("f-course").value.trim(),
          due_date: document.getElementById("f-due").value,
          estimated_minutes: Number(document.getElementById("f-mins").value || 60),
          priority: document.getElementById("f-prio").value,
          energy: document.getElementById("f-energy").value,
          notes: document.getElementById("f-notes").value.trim(),
          auto_replan: true,
        },
        "Task added & desk replanned"
      );
      addForm.reset();
      addForm.classList.add("is-hidden");
    });

    // Task filters
    document.getElementById("filter-status").addEventListener("change", () => this.renderTasks());
    document.getElementById("filter-course").addEventListener("change", () => this.renderTasks());

    // Copilot quick scenarios
    document.querySelectorAll(".scenario-btn").forEach((btn) => {
      btn.addEventListener("click", () => this.runAgent(btn.dataset.prompt));
    });

    // Copilot custom form
    document.getElementById("copilot-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = document.getElementById("copilot-input");
      const prompt = input.value.trim();
      if (!prompt) return;
      input.value = "";
      await this.runAgent(prompt);
    });

    // Profile form
    document.getElementById("profile-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      await this.postAction(
        "/api/profile",
        {
          student_name: document.getElementById("p-name").value,
          term_name: document.getElementById("p-term").value,
          daily_study_cap_minutes: Number(document.getElementById("p-cap").value),
          session_length_minutes: Number(document.getElementById("p-sess").value),
          break_minutes: Number(document.getElementById("p-break").value),
          preferred_window: document.getElementById("p-window").value,
          day_start: document.getElementById("p-start").value,
          day_end: document.getElementById("p-end").value,
        },
        "Preferences saved & schedule updated"
      );
    });

    // Demo reset
    document.getElementById("btn-reset-demo").addEventListener("click", () => {
      this.postAction("/api/reset", {}, "Restored demo semester");
    });

    document.getElementById("insp-close").addEventListener("click", () => {
      this.selectedBlockId = null;
      this.scene3d?.selectBlockById(null);
      this.renderInspector(null);
      this.renderToday();
    });

    document.getElementById("gemini-key").addEventListener("input", () => this.updateEngineBadge());
  }

  showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.remove("is-hidden");
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => el.classList.add("is-hidden"), 2600);
  }

  wireExportLink() {
    const current = session();
    document.querySelectorAll('a[href^="/api/export.ics"]').forEach((a) => {
      a.href = current
        ? "/api/export.ics?s=" + encodeURIComponent(current.token)
        : "/api/export.ics?u=" + encodeURIComponent(guestId());
    });
  }

  async loadState() {
    this.wireExportLink();
    let res = await fetch("/api/state", { headers: cpHeaders() });
    if (res.status === 401) {
      handleSessionExpired();
      this.showToast("Session expired — continuing as guest");
      this.wireExportLink();
      res = await fetch("/api/state", { headers: cpHeaders() });
    }
    this.state = await res.json();
    this.renderAll();
  }

  async postAction(url, payload, toastMsg) {
    let res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...cpHeaders() },
      body: JSON.stringify(payload),
    });
    if (res.status === 401) {
      handleSessionExpired();
      this.showToast("Session expired — continuing as guest");
      res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...cpHeaders() },
        body: JSON.stringify(payload),
      });
    }
    this.state = await res.json();
    this.renderAll();
    if (toastMsg) this.showToast(toastMsg);
  }

  async runAgent(prompt) {
    const btn = document.getElementById("btn-run-agent");
    btn.disabled = true;
    btn.textContent = "Agent replanning...";
    try {
      const apiKey = document.getElementById("gemini-key").value.trim();
      await this.postAction("/api/agent", { prompt, api_key: apiKey }, "Desk updated by CampusPilot");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Agent & Replan Desk";
    }
  }

  handleBlockSelect(block) {
    this.selectedBlockId = block ? block.id : null;
    this.renderInspector(block);
    this.renderToday();
  }

  handleTaskSelect(task) {
    this.selectedBlockId = null;
    this.renderTaskInspector(task);
  }

  updateEngineBadge() {
    const hasCustomKey = Boolean(document.getElementById("gemini-key").value.trim());
    const hasEnvKey = Boolean(this.state?.gemini_env_configured);
    document.getElementById("engine-badge").textContent =
      hasCustomKey || hasEnvKey ? "Engine · Gemini Tool-Calling" : "Engine · Local Heuristic";
  }

  renderAll() {
    if (!this.state) return;
    const { profile, horizon_days, blocks, warnings } = this.state;

    document.getElementById("hud-term").textContent = profile.term_name;
    document.getElementById("hud-student").textContent = `${profile.student_name} · Interactive 3D Study Desk`;

    // Warnings banner
    const warnEl = document.getElementById("warning-banner");
    if (warnings && warnings.length) {
      warnEl.innerHTML = warnings.map((w) => escapeHtml(w)).join("<br>");
      warnEl.classList.remove("is-hidden");
    } else {
      warnEl.classList.add("is-hidden");
    }

    this.scene3d?.setScheduleData(horizon_days, blocks, profile.day_start, profile.day_end, this.state.tasks);

    if (this.selectedBlockId) {
      const found = blocks.find((b) => b.id === this.selectedBlockId) || null;
      this.renderInspector(found);
    }

    this.renderKpis();
    this.renderToday();
    this.renderTasks();
    this.renderLogs();
    this.renderProfile();
    this.updateEngineBadge();
  }

  renderKpis() {
    const { tasks, blocks, today } = this.state;
    const active = tasks.filter((t) => t.status !== "Done");
    const doneCount = tasks.length - active.length;
    const pct = tasks.length ? Math.round((doneCount / tasks.length) * 100) : 0;

    const todayStudy = blocks.filter((b) => b.block_date === today && b.block_type === "Study" && b.status !== "Skipped");
    const todayMins = todayStudy.reduce((acc, b) => acc + blockDuration(b), 0);

    document.getElementById("drawer-kpis").innerHTML = `
      <div class="kpi-box">
        <div class="kpi-label">Active</div>
        <div class="kpi-val">${active.length}</div>
        <div class="kpi-sub">${tasks.filter((t) => t.status !== "Done" && t.due_date <= today).length} due today</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-label">Today</div>
        <div class="kpi-val">${fmtMinutes(todayMins)}</div>
        <div class="kpi-sub">${todayStudy.filter((b) => b.status === "Completed").length}/${todayStudy.length} blocks</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-label">Progress</div>
        <div class="kpi-val">${pct}%</div>
        <div class="kpi-sub">${doneCount}/${tasks.length} done</div>
      </div>
    `;
  }

  renderInspector(block) {
    const el = document.getElementById("block-inspector");
    if (!block) {
      el.classList.add("is-hidden");
      return;
    }
    const { fg, bg } = styleForCourse(block.course);
    document.getElementById("insp-time").textContent = `${block.block_date} · ${block.start_time}–${block.end_time}`;
    const courseEl = document.getElementById("insp-course");
    courseEl.textContent = block.course;
    courseEl.style.color = fg;
    courseEl.style.background = bg;

    document.getElementById("insp-title").textContent = block.title;
    document.getElementById("insp-rationale").textContent =
      block.block_type === "Class" ? "Recurring campus commitment" : block.rationale || `${block.energy} focus block`;

    const actEl = document.getElementById("insp-actions");
    actEl.innerHTML = "";
    if (block.block_type === "Study") {
      if (block.status === "Planned") {
        actEl.append(
          this._makeBtn("Mark Done", "btn-mini accent", () =>
            this.postAction("/api/blocks/status", { block_id: block.id, status: "Completed" }, "Block completed")
          ),
          this._makeBtn("Skip", "btn-mini", () =>
            this.postAction("/api/blocks/status", { block_id: block.id, status: "Skipped" }, "Block skipped")
          )
        );
      } else {
        actEl.append(
          this._makeBtn("Undo", "btn-mini", () =>
            this.postAction("/api/blocks/status", { block_id: block.id, status: "Planned" }, "Restored block")
          )
        );
      }
    }
    el.classList.remove("is-hidden");
  }

  renderTaskInspector(task) {
    const el = document.getElementById("block-inspector");
    if (!task) {
      el.classList.add("is-hidden");
      return;
    }
    const { fg, bg } = styleForCourse(task.course);
    document.getElementById("insp-time").textContent = `Task · Due ${task.due_date} · ${fmtMinutes(task.remaining_minutes)}`;
    const courseEl = document.getElementById("insp-course");
    courseEl.textContent = task.course;
    courseEl.style.color = fg;
    courseEl.style.background = bg;

    document.getElementById("insp-title").textContent = task.title;
    document.getElementById("insp-rationale").textContent = task.notes || task.priority_reason || `${task.energy} focus`;

    const actEl = document.getElementById("insp-actions");
    actEl.innerHTML = "";
    if (task.status !== "Done") {
      actEl.append(
        this._makeBtn("Mark Done", "btn-mini accent", () =>
          this.postAction("/api/tasks/status", { task_id: task.id, status: "Done" }, "Task completed")
        ),
        this._makeBtn("+1 Day", "btn-mini", () =>
          this.postAction("/api/tasks/defer", { task_id: task.id, extra_days: 1 }, "Deferred +1 day")
        )
      );
    } else {
      actEl.append(
        this._makeBtn("Reopen", "btn-mini", () =>
          this.postAction("/api/tasks/status", { task_id: task.id, status: "Todo" }, "Task reopened")
        )
      );
    }
    el.classList.remove("is-hidden");
  }

  renderToday() {
    const { today, blocks, profile } = this.state;
    const todayBlocks = blocks.filter((b) => b.block_date === today);
    const dt = new Date(`${today}T12:00:00`);
    document.getElementById("today-heading").textContent = dt.toLocaleDateString("en-US", {
      weekday: "long",
      month: "short",
      day: "numeric",
    });
    document.getElementById("today-meta").textContent = `${todayBlocks.length} blocks · ${profile.day_start}–${profile.day_end}`;

    const list = document.getElementById("today-blocks-list");
    list.innerHTML = "";
    if (!todayBlocks.length) {
      list.innerHTML = '<div class="item-card"><div class="item-note">No blocks planned today. Click Rebuild Plan.</div></div>';
      return;
    }

    todayBlocks.forEach((b) => {
      const { fg, bg } = styleForCourse(b.course);
      const card = document.createElement("div");
      card.className = "item-card is-clickable";
      if (b.block_type === "Class") card.classList.add("is-class");
      if (b.status === "Completed") card.classList.add("is-done");
      if (b.status === "Skipped") card.classList.add("is-skipped");
      if (b.id === this.selectedBlockId) card.classList.add("is-selected");
      if (b.block_type !== "Class") card.style.borderLeftColor = fg;

      card.innerHTML = `
        <div class="item-top">
          <span class="mono-meta">${escapeHtml(b.start_time)} – ${escapeHtml(b.end_time)}</span>
          <span class="course-pill" style="color:${fg};background:${bg};">${escapeHtml(b.course)}</span>
        </div>
        <div class="item-title ${b.status === "Completed" ? "strike" : ""}">${escapeHtml(b.title)}</div>
        <div class="item-note">${escapeHtml(b.block_type === "Class" ? "Class commitment" : b.rationale || b.energy)}</div>
      `;

      card.addEventListener("click", (e) => {
        if (e.target.tagName === "BUTTON") return;
        this.selectedBlockId = b.id;
        this.scene3d?.selectBlockById(b.id);
        this.renderInspector(b);
        this.renderToday();
      });

      if (b.block_type === "Study") {
        const actions = document.createElement("div");
        actions.className = "item-actions";
        if (b.status === "Planned") {
          actions.append(
            this._makeBtn("Done", "btn-mini accent", () =>
              this.postAction("/api/blocks/status", { block_id: b.id, status: "Completed" }, "Block completed")
            ),
            this._makeBtn("Skip", "btn-mini", () =>
              this.postAction("/api/blocks/status", { block_id: b.id, status: "Skipped" }, "Block skipped")
            )
          );
        } else {
          actions.append(
            this._makeBtn("Undo", "btn-mini", () =>
              this.postAction("/api/blocks/status", { block_id: b.id, status: "Planned" }, "Block restored")
            )
          );
        }
        card.appendChild(actions);
      }
      list.appendChild(card);
    });
  }

  renderTasks() {
    const { tasks, today } = this.state;
    const statusSel = document.getElementById("filter-status");
    const courseSel = document.getElementById("filter-course");

    const currentCourse = courseSel.value || "All";
    const courses = ["All", ...new Set(tasks.map((t) => t.course))];
    courseSel.innerHTML = courses
      .map((c) => `<option value="${escapeHtml(c)}">${c === "All" ? "All Courses" : escapeHtml(c)}</option>`)
      .join("");
    courseSel.value = courses.includes(currentCourse) ? currentCourse : "All";

    const dueInput = document.getElementById("f-due");
    if (!dueInput.value) {
      const plus2 = new Date(`${today}T12:00:00`);
      plus2.setDate(plus2.getDate() + 2);
      dueInput.value = plus2.toISOString().slice(0, 10);
    }

    const filtered = tasks.filter((t) => {
      if (statusSel.value === "Active" && t.status === "Done") return false;
      if (!["All", "Active"].includes(statusSel.value) && t.status !== statusSel.value) return false;
      if (courseSel.value !== "All" && t.course !== courseSel.value) return false;
      return true;
    });

    document.getElementById("tasks-meta").textContent = `${filtered.length} task(s) shown`;
    const list = document.getElementById("tasks-list");
    list.innerHTML = "";

    filtered.forEach((t) => {
      const { fg, bg } = styleForCourse(t.course);
      const card = document.createElement("div");
      card.className = `item-card ${t.status === "Done" ? "is-done" : ""}`;
      card.style.borderLeftColor = fg;
      card.innerHTML = `
        <div class="item-top">
          <span class="course-pill" style="color:${fg};background:${bg};">${escapeHtml(t.course)} · ${escapeHtml(t.priority)}</span>
          <span class="mono-meta">Due ${escapeHtml(t.due_date)} · ${fmtMinutes(t.remaining_minutes)}</span>
        </div>
        <div class="item-title ${t.status === "Done" ? "strike" : ""}">${escapeHtml(t.title)}</div>
        ${t.notes ? `<div class="item-note">${escapeHtml(t.notes)}</div>` : ""}
        <div class="item-note">${escapeHtml(t.priority_reason || t.energy)}</div>
      `;

      const actions = document.createElement("div");
      actions.className = "item-actions";
      if (t.status !== "Done") {
        actions.append(
          this._makeBtn("Done", "btn-mini accent", () =>
            this.postAction("/api/tasks/status", { task_id: t.id, status: "Done" }, "Task completed")
          ),
          this._makeBtn("+1d", "btn-mini", () =>
            this.postAction("/api/tasks/defer", { task_id: t.id, extra_days: 1 }, "Deferred +1 day")
          ),
          this._makeBtn("Delete", "btn-mini danger", () =>
            this.postAction("/api/tasks/delete", { task_id: t.id }, "Task deleted")
          )
        );
      } else {
        actions.append(
          this._makeBtn("Reopen", "btn-mini", () =>
            this.postAction("/api/tasks/status", { task_id: t.id, status: "Todo" }, "Task reopened")
          )
        );
      }
      card.appendChild(actions);
      list.appendChild(card);
    });
  }

  renderLogs() {
    const logs = this.state.agent_logs || [];
    document.getElementById("logs-count").textContent = `${logs.length} run(s)`;
    const list = document.getElementById("agent-logs-list");
    list.innerHTML = "";

    logs.forEach((log) => {
      const card = document.createElement("div");
      card.className = "ledger-card";
      const callsHtml = (log.tool_calls || [])
        .map(
          (c) => `
          <div class="ledger-call">
            <div class="ledger-call-name">${escapeHtml(c.tool)}()</div>
            <div>${escapeHtml(c.result)}</div>
          </div>`
        )
        .join("");
      card.innerHTML = `
        <div class="item-top">
          <span class="mono-meta">${escapeHtml(log.engine)}</span>
          <span class="mono-meta">${escapeHtml(String(log.timestamp).replace("T", " ").slice(0, 16))}</span>
        </div>
        <div class="ledger-prompt">“${escapeHtml(log.user_prompt)}”</div>
        <div class="ledger-summary">${escapeHtml(log.summary)}</div>
        ${callsHtml}
      `;
      list.appendChild(card);
    });
  }

  renderProfile() {
    const p = this.state.profile;
    document.getElementById("p-name").value = p.student_name;
    document.getElementById("p-term").value = p.term_name;
    document.getElementById("p-cap").value = p.daily_study_cap_minutes;
    document.getElementById("p-sess").value = p.session_length_minutes;
    document.getElementById("p-break").value = p.break_minutes;
    document.getElementById("p-window").value = p.preferred_window;
    document.getElementById("p-start").value = p.day_start;
    document.getElementById("p-end").value = p.day_end;
  }

  _makeBtn(label, cls, onClick) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = cls;
    btn.textContent = label;
    btn.addEventListener("click", onClick);
    return btn;
  }
}

initAuth();
const app = new CampusPilotApp();
window.addEventListener("campuspilot-auth-change", (e) => {
  app.wireExportLink();
  app.loadState();
  app.showToast(e.detail ? `Logged in as ${e.detail.email}` : "Guest mode — your guest plan is here");
});
