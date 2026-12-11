/* wasdelo brain OS — Frontend Controller */

const state = {
  overview: null,
  currentView: "dashboard",
  uploadMode: "ai",
  queuedFiles: [],
  drawerPath: null,
  pollTimer: null,
  quickModalMode: "quick",
  review: {
    cards: [],
    idx: 0,
    revealed: false,
    sessionDone: 0,
    stats: { total: 0, due_count: 0, avg_mastery: 0 },
  },
  graph: {
    nodes: [],
    edges: [],
    filterCat: "all",
    search: "",
    rafId: null,
    hovered: null,
    dragging: null,
  },
  github: {
    data: null,
    editingHash: null,
    busy: false,
  },
  mail: {
    data: null,
    selectedPath: null,
    filter: "all",
    query: "",
    syncing: false,
  },
  rec: {
    mediaRecorder: null,
    stream: null,
    audioCtx: null,
    analyser: null,
    rafId: null,
    chunks: [],
    startedAt: 0,
    elapsedMs: 0,
    timerId: null,
    status: "idle", // idle | recording | paused
  },
};

const VIEW_LABELS = {
  courses: ["Corsi del Master", "Hub dei 4 corsi, lezioni, appunti a mano e schemi PDF"],
  mail: ["Mail IED", "Comunicazioni, avvisi, workshop e allegati importati dalla casella IED"],
  atomic: ["Note Atomiche", "Concetti permanenti distillati e collegati tra i corsi"],
  projects: ["Progetti Attivi", "Dossier, consegne e project work del Master"],
  pdfs: ["Schemi & PDF", "Slide dei corsi, bibliografie e schemi riassuntivi pronti da leggere"],
  recordings: ["Registrazioni Lezioni", "Audio registrati direttamente da wasdelo brain OS"],
  inbox: ["00 - Inbox", "Catture rapide, appunti e file in attesa di smistamento"],
  daily: ["05 - Daily", "Diario operativo e priorità giornaliere"],
};

const $ = (sel) => document.querySelector(sel);

function escHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg, kind = "info") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = msg;
  $("#toastContainer").appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

async function apiGet(url) {
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function apiPost(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

/* Theme */
function initTheme() {
  const saved = localStorage.getItem("wbo-theme") || "dark";
  applyTheme(saved);
  $("#themeToggleBtn").addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
  });
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("wbo-theme", theme);
  const isDark = theme === "dark";
  $("#themeIconSun").classList.toggle("hidden", !isDark);
  $("#themeIconMoon").classList.toggle("hidden", isDark);
}

/* Overview & Navigation */
async function refreshOverview() {
  try {
    const data = await apiGet("/api/overview");
    state.overview = data;
    renderOverview(data);
    manageJobPolling(data.jobs || []);
  } catch (err) {
    toast(`Errore aggiornamento vault: ${err.message}`, "error");
  }
}

function renderOverview(data) {
  const c = data.counts || {};
  $("#cnt-courses").textContent = c.courses ?? 0;
  if ($("#cnt-mail")) $("#cnt-mail").textContent = c.mail ?? 0;
  $("#cnt-atomic").textContent = c.atomic ?? 0;
  $("#cnt-projects").textContent = c.projects ?? 0;
  $("#cnt-pdfs").textContent = c.pdfs ?? 0;
  $("#cnt-recordings").textContent = c.recordings ?? 0;
  $("#cnt-inbox").textContent = c.inbox ?? 0;
  $("#cnt-daily").textContent = c.daily ?? 0;
  if ($("#cnt-review")) $("#cnt-review").textContent = c.review_due ?? 0;

  $("#dot-ai").className = `dot ${data.system?.ai_connected ? "dot-green" : "dot-red"}`;
  $("#val-ai").textContent = data.system?.ai_connected ? "Online" : "Assente";

  $("#dot-tg").className = `dot ${data.system?.telegram_running ? "dot-green" : "dot-red"}`;
  $("#val-tg").textContent = data.system?.telegram_running ? "Attivo" : "Fermo";

  const syncDate = data.moodle_last_sync || "Mai";
  $("#val-moodle").textContent = syncDate;
  $("#topMoodleBadge").textContent = syncDate;

  const gh = data.github || {};
  if ($("#cnt-github")) $("#cnt-github").textContent = gh.version_count ?? 0;
  if ($("#dot-github") && $("#val-github")) {
    if (!gh.is_repo || !gh.repo_url) {
      $("#dot-github").className = "dot dot-red";
      $("#val-github").textContent = "Locale";
    } else if (gh.synced) {
      $("#dot-github").className = "dot dot-green";
      $("#val-github").textContent = "Sync";
    } else {
      $("#dot-github").className = "dot dot-amber";
      const totalDirty = (gh.pending_count || 0) + (gh.ahead_count || 0);
      $("#val-github").textContent = totalDirty > 0 ? `${totalDirty} mod.` : "Pronto";
    }
  }

  renderCoursesGrid(data.courses || []);
  renderProjectsAndRecent(data.projects || [], data.recent_notes || []);
  renderJobsFeed(data.jobs || []);
}

function renderCoursesGrid(courses) {
  const wrap = $("#dashboardCoursesGrid");
  $("#coursesMeta").textContent = `${courses.length} corsi monitorati`;
  wrap.innerHTML = courses
    .map((course) => {
      const code = (course.modulo || "").split("—")[0].trim() || "CORSO";
      const prof = (course.docente || "").split("—")[0].trim();
      const hasSchema = Boolean(course.schema_pdf);
      return `
        <article class="course-card">
          <span class="course-code">${escHtml(code)}</span>
          <h4 class="course-title">${escHtml(course.title)}</h4>
          <div class="course-prof">${escHtml(prof)}</div>
          <div class="course-badges">
            <span class="badge-stat">${course.lessons.length} lez.</span>
            <span class="badge-stat">${course.handwritten.length} app.</span>
            <span class="badge-stat">${course.atomic.length} atom.</span>
            ${hasSchema ? `<span class="badge-stat schema-ready">Schema PDF</span>` : ""}
          </div>
          <div class="course-actions">
            <button class="btn btn-sm" data-open-note="${escHtml(course.path)}" type="button">Apri Corso</button>
            ${
              hasSchema
                ? `<button class="btn btn-primary btn-sm" data-open-pdf="${escHtml(course.schema_pdf.path)}" data-pdf-title="${escHtml(course.schema_pdf.title)}" type="button">Schema PDF</button>`
                : ""
            }
          </div>
        </article>
      `;
    })
    .join("");
}

function renderProjectsAndRecent(projects, recent) {
  $("#dashboardProjectsList").innerHTML =
    projects
      .map(
        (p) => `
      <div class="list-row" data-open-note="${escHtml(p.path)}">
        <div class="list-row-main">
          <div class="list-row-title">${escHtml(p.title)}</div>
          <div class="list-row-sub">${escHtml(p.excerpt || p.path)}</div>
        </div>
        <span class="cat-tag">${escHtml(p.scadenza ? `Scad. ${p.scadenza}` : "Progetto")}</span>
      </div>
    `
      )
      .join("") || `<div class="panel-sub">Nessun progetto attivo.</div>`;

  $("#dashboardRecentList").innerHTML = recent
    .slice(0, 6)
    .map(
      (n) => `
      <div class="list-row" data-open-note="${escHtml(n.path)}">
        <div class="list-row-main">
          <div class="list-row-title">${escHtml(n.title)}</div>
          <div class="list-row-sub">${escHtml(n.mtime_str)} · ${escHtml(n.path)}</div>
        </div>
        <span class="cat-tag">${escHtml(n.category)}</span>
      </div>
    `
    )
    .join("");
}

function renderJobsFeed(jobs) {
  const feed = $("#jobsFeed");
  const running = jobs.some((j) => j.status === "running");
  const badge = $("#aiRunningBadge");
  badge.textContent = running ? "Al lavoro…" : "Pronto";
  badge.classList.toggle("busy", running);

  const moodleRunning = jobs.some((j) => j.kind === "moodle-sync" && j.status === "running");
  $("#topMoodleBtn").classList.toggle("syncing", moodleRunning);
  $("#topMoodleLabel").textContent = moodleRunning ? "Sync in corso…" : "Sync Moodle";

  if (!jobs.length) {
    feed.innerHTML = `<div class="panel-sub">Nessuna attività AI recente. Trascina file, avvia Sync Moodle o scrivi qui sotto.</div>`;
    return;
  }

  feed.innerHTML = jobs
    .map(
      (j) => `
      <div class="job-card">
        <div class="job-top">
          <strong>${escHtml(j.label)}</strong>
          <span class="job-status ${escHtml(j.status)}">${escHtml(j.status)} ${j.elapsed ? `· ${j.elapsed}s` : ""}</span>
        </div>
        ${
          j.reply || j.error
            ? `<div class="job-reply">${escHtml(j.error || j.reply)}</div>`
            : `<div class="job-reply">Elaborazione in corso in Antigravity…</div>`
        }
        ${
          j.status === "done" && j.reply
            ? `<div class="job-actions"><button class="btn btn-secondary btn-sm" data-save-job="${escHtml(j.id)}" type="button">Salva nel Vault</button></div>`
            : ""
        }
      </div>
    `
    )
    .join("");
}

function manageJobPolling(jobs) {
  const hasRunning = jobs.some((j) => j.status === "running");
  if (hasRunning && !state.pollTimer) {
    state.pollTimer = setInterval(async () => {
      try {
        const res = await apiGet("/api/jobs");
        renderJobsFeed(res.jobs || []);
        const stillRunning = (res.jobs || []).some((j) => j.status === "running");
        if (!stillRunning) {
          clearInterval(state.pollTimer);
          state.pollTimer = null;
          state.mail.syncing = false;
          refreshOverview();
          if (state.currentView === "mail") {
            loadMailView();
          }
          toast("Operazione AI completata nel Second Brain.", "success");
        }
      } catch {
        // retry next tick
      }
    }, 2000);
  } else if (!hasRunning && state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

/* Views Switching */
function switchView(view) {
  state.currentView = view;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  $("#sidebar").classList.remove("open");

  $("#view-dashboard").classList.toggle("active", view === "dashboard");
  $("#view-list").classList.toggle("active", !["dashboard", "review", "graph", "github", "mail"].includes(view));
  $("#view-review").classList.toggle("active", view === "review");
  $("#view-graph").classList.toggle("active", view === "graph");
  $("#view-github")?.classList.toggle("active", view === "github");
  $("#view-mail")?.classList.toggle("active", view === "mail");

  if (view === "dashboard") return;
  if (view === "review") {
    loadReviewDeck();
    return;
  }
  if (view === "graph") {
    loadConceptGraph();
    return;
  }
  if (view === "github") {
    loadGithubView();
    return;
  }
  if (view === "mail") {
    loadMailView();
    return;
  }

  const [title, sub] = VIEW_LABELS[view] || [view, ""];
  $("#listTitle").textContent = title;
  $("#listSubtitle").textContent = sub;
  $("#listFilterInput").value = "";
  loadCategoryItems(view, "");
}

async function loadCategoryItems(category, q) {
  try {
    const res = await apiGet(
      `/api/items?category=${encodeURIComponent(category)}&q=${encodeURIComponent(q)}`
    );
    renderCategoryItems(res.items || []);
  } catch (err) {
    toast(`Errore caricamento lista: ${err.message}`, "error");
  }
}

function renderCategoryItems(items) {
  const grid = $("#listGrid");
  if (!items.length) {
    grid.innerHTML = `<div class="panel-sub">Nessun elemento trovato in questa sezione.</div>`;
    return;
  }

  grid.innerHTML = items
    .map((item) => {
      if (item.category === "recordings") {
        return `
          <div class="item-card">
            <div class="item-card-title">${escHtml(item.title)}</div>
            <div class="item-card-excerpt">${escHtml(item.path)}</div>
            <audio class="audio-player-inline" controls preload="metadata" src="/api/file?path=${encodeURIComponent(item.path)}"></audio>
            <div class="item-card-foot">
              <span>${escHtml(item.mtime_str)}</span>
              <span>${Math.max(1, Math.round((item.size || 0) / 1024))} KB</span>
            </div>
          </div>
        `;
      }
      if (item.type === "attachment" && item.ext === ".pdf") {
        return `
          <div class="item-card" data-open-pdf="${escHtml(item.path)}" data-pdf-title="${escHtml(item.title)}">
            <div class="item-card-title">${escHtml(item.title)}</div>
            <div class="item-card-excerpt">${escHtml(item.excerpt || item.path)}</div>
            <div class="item-card-foot">
              <span>PDF · ${Math.max(1, Math.round((item.size || 0) / 1024))} KB</span>
              <span>${escHtml(item.mtime_str)}</span>
            </div>
          </div>
        `;
      }
      return `
        <div class="item-card" data-open-note="${escHtml(item.path)}">
          <div class="item-card-title">${escHtml(item.title)}</div>
          <div class="item-card-excerpt">${escHtml(item.excerpt || item.path)}</div>
          <div class="item-card-foot">
            <span>${escHtml(item.category)}</span>
            <span>${escHtml(item.mtime_str)}</span>
          </div>
        </div>
      `;
    })
    .join("");
}

/* Safe Markdown Renderer */
function renderMarkdown(mdText, resolvedLinks = {}) {
  const lines = String(mdText || "").split(/\r?\n/);
  let html = "";
  let inCode = false;
  let codeLang = "";
  let inList = false;
  let inTable = false;

  const formatInline = (raw) => {
    let s = escHtml(raw);
    // Embeds ![[file]]
    s = s.replace(/!\[\[([^\]]+)\]\]/g, (_, target) => {
      const clean = target.trim();
      const rel = resolvedLinks[clean] || "";
      if (!rel) return `<code>![[${clean}]]</code>`;
      const ext = clean.split(".").pop().toLowerCase();
      const src = `/api/file?path=${encodeURIComponent(rel)}`;
      if (["jpg", "jpeg", "png", "webp", "gif"].includes(ext)) {
        return `<img class="drawer-embed-img" src="${src}" alt="${clean}" loading="lazy">`;
      }
      if (["m4a", "mp3", "webm", "wav", "ogg"].includes(ext)) {
        return `<audio class="audio-player-inline" controls preload="metadata" src="${src}"></audio>`;
      }
      return `<button class="wikilink-chip" data-open-resolved="${escHtml(rel)}" type="button">${clean}</button>`;
    });

    // Wikilinks [[Target|Label]]
    s = s.replace(/\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g, (_, target, alias) => {
      const clean = target.trim();
      const label = (alias || clean).trim();
      const rel = resolvedLinks[clean];
      if (rel) {
        const isPdf = rel.toLowerCase().endsWith(".pdf");
        return `<button class="wikilink-chip" ${
          isPdf ? `data-open-pdf="${escHtml(rel)}" data-pdf-title="${label}"` : `data-open-note="${escHtml(rel)}"`
        } type="button">${label}</button>`;
      }
      return `<span class="wikilink-chip">${label}</span>`;
    });

    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    return s;
  };

  const closeList = () => {
    if (inList) {
      html += "</ul>";
      inList = false;
    }
  };
  const closeTable = () => {
    if (inTable) {
      html += "</tbody></table>";
      inTable = false;
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.trim().startsWith("```")) {
      closeList();
      closeTable();
      if (!inCode) {
        inCode = true;
        codeLang = line.trim().slice(3).trim();
        html += `<pre><code data-lang="${escHtml(codeLang)}">`;
      } else {
        inCode = false;
        html += "</code></pre>";
      }
      continue;
    }
    if (inCode) {
      html += escHtml(line) + "\n";
      continue;
    }

    if (/^\|.+\|$/.test(line.trim())) {
      closeList();
      const cells = line
        .trim()
        .slice(1, -1)
        .split("|")
        .map((c) => c.trim());
      if (!inTable) {
        inTable = true;
        html += "<table><thead><tr>" + cells.map((c) => `<th>${formatInline(c)}</th>`).join("") + "</tr></thead><tbody>";
        if (lines[i + 1] && /^\|[\s:-]+\|/.test(lines[i + 1].trim())) i++;
      } else {
        html += "<tr>" + cells.map((c) => `<td>${formatInline(c)}</td>`).join("") + "</tr>";
      }
      continue;
    } else {
      closeTable();
    }

    const h = line.match(/^(#{1,4})\s+(.+)$/);
    if (h) {
      closeList();
      const lvl = h[1].length;
      html += `<h${lvl}>${formatInline(h[2])}</h${lvl}>`;
      continue;
    }

    const li = line.match(/^\s*(?:[-*]|\d+\.)\s+(.+)$/);
    if (li) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${formatInline(li[1])}</li>`;
      continue;
    } else {
      closeList();
    }

    if (line.trim().startsWith(">")) {
      html += `<blockquote>${formatInline(line.trim().replace(/^>\s*/, ""))}</blockquote>`;
      continue;
    }

    if (line.trim() === "---") {
      html += "<hr>";
      continue;
    }

    if (line.trim()) {
      html += `<p>${formatInline(line)}</p>`;
    }
  }

  closeList();
  closeTable();
  if (inCode) html += "</code></pre>";
  return html;
}

/* Reader Drawer */
async function openNoteDrawer(relPath) {
  try {
    const data = await apiGet(`/api/note?path=${encodeURIComponent(relPath)}`);
    state.drawerPath = data.path;
    $("#drawerPath").textContent = data.path;
    $("#drawerTitle").textContent = data.title;
    const tags = Array.isArray(data.meta?.tags) ? data.meta.tags : [];
    $("#drawerTags").innerHTML = tags.map((t) => `<span class="pill-mini">#${escHtml(t)}</span>`).join("");
    $("#drawerBody").innerHTML = renderMarkdown(data.body, data.resolved_links || {});
    showDrawer();
  } catch (err) {
    toast(`Impossibile aprire la nota: ${err.message}`, "error");
  }
}

function openPdfDrawer(relPath, title) {
  state.drawerPath = relPath;
  $("#drawerPath").textContent = relPath;
  $("#drawerTitle").textContent = title || relPath.split("/").pop();
  $("#drawerTags").innerHTML = `<span class="pill-mini">PDF Viewer</span>`;
  $("#drawerBody").innerHTML = `<iframe class="pdf-frame" src="/api/file?path=${encodeURIComponent(relPath)}"></iframe>`;
  showDrawer();
}

function showDrawer() {
  $("#drawerObsidianBtn")?.classList.remove("hidden");
  $("#drawerFinderBtn")?.classList.remove("hidden");
  $("#drawerBackdrop").classList.remove("hidden");
  $("#readerDrawer").classList.remove("hidden");
  $("#drawerBody").scrollTop = 0;
}

function closeDrawer() {
  $("#drawerBackdrop").classList.add("hidden");
  $("#readerDrawer").classList.add("hidden");
}

/* Upload Dropzone */
function initDropzone() {
  const dz = $("#dropzone");
  const input = $("#fileInput");

  $("#uploadModeSwitch").addEventListener("click", (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn) return;
    state.uploadMode = btn.dataset.mode;
    document.querySelectorAll("#uploadModeSwitch .seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
  });

  dz.addEventListener("click", () => input.click());
  dz.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      input.click();
    }
  });
  dz.addEventListener("dragover", (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    addFilesToQueue(e.dataTransfer.files);
  });
  input.addEventListener("change", () => {
    addFilesToQueue(input.files);
    input.value = "";
  });

  $("#uploadSubmitBtn").addEventListener("click", submitUploadQueue);
}

function addFilesToQueue(fileList) {
  for (const f of fileList) {
    state.queuedFiles.push(f);
  }
  renderFileQueue();
}

function renderFileQueue() {
  const q = $("#fileQueue");
  const btn = $("#uploadSubmitBtn");
  btn.textContent = `Carica (${state.queuedFiles.length})`;
  btn.disabled = state.queuedFiles.length === 0;

  if (!state.queuedFiles.length) {
    q.classList.add("hidden");
    q.innerHTML = "";
    return;
  }

  q.classList.remove("hidden");
  q.innerHTML = state.queuedFiles
    .map(
      (f, idx) => `
      <span class="file-chip">
        <span>${escHtml(f.name)}</span>
        <button data-remove-file="${idx}" type="button" aria-label="Rimuovi">&times;</button>
      </span>
    `
    )
    .join("");
}

function fileToBase64(fileOrBlob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error("Lettura file fallita"));
    reader.readAsDataURL(fileOrBlob);
  });
}

async function submitUploadQueue() {
  if (!state.queuedFiles.length) return;
  const btn = $("#uploadSubmitBtn");
  btn.disabled = true;
  btn.textContent = "Invio…";

  try {
    const encoded = [];
    for (const f of state.queuedFiles) {
      const b64 = await fileToBase64(f);
      encoded.push({ name: f.name, mime: f.type, content_base64: b64 });
    }
    const res = await apiPost("/api/upload", {
      files: encoded,
      mode: state.uploadMode,
      destination: $("#uploadDestSelect").value,
      caption: $("#uploadCaptionInput").value,
    });
    state.queuedFiles = [];
    $("#uploadCaptionInput").value = "";
    renderFileQueue();
    if (res.mode === "save") {
      toast(`Salvato in ${res.note_path}`, "success");
    } else {
      toast("File salvati e catalogazione AI avviata.", "success");
    }
    refreshOverview();
  } catch (err) {
    toast(`Errore upload: ${err.message}`, "error");
    renderFileQueue();
  }
}

/* Audio Lecture Recorder */
function initRecorder() {
  $("#recStartBtn").addEventListener("click", startRecording);
  $("#recPauseBtn").addEventListener("click", togglePauseRecording);
  $("#recStopBtn").addEventListener("click", stopAndSaveRecording);
  $("#topRecordBtn").addEventListener("click", () => {
    if (state.rec.status === "idle") {
      switchView("dashboard");
      startRecording();
    } else {
      stopAndSaveRecording();
    }
  });
}

function formatTimer(ms) {
  const totalSec = Math.floor(ms / 1000);
  const h = String(Math.floor(totalSec / 3600)).padStart(2, "0");
  const m = String(Math.floor((totalSec % 3600) / 60)).padStart(2, "0");
  const s = String(totalSec % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
}

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia) {
    toast("Microfono non disponibile in questo browser.", "error");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = MediaRecorder.isTypeSupported("audio/mp4")
      ? "audio/mp4"
      : MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";

    const recorder = new MediaRecorder(stream, { mimeType });
    state.rec.stream = stream;
    state.rec.mediaRecorder = recorder;
    state.rec.chunks = [];
    state.rec.elapsedMs = 0;
    state.rec.startedAt = Date.now();
    state.rec.status = "recording";

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) state.rec.chunks.push(ev.data);
    };
    recorder.start(1000);

    // Waveform analyser
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    const src = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    src.connect(analyser);
    state.rec.audioCtx = ctx;
    state.rec.analyser = analyser;
    drawWaveform();

    state.rec.timerId = setInterval(() => {
      const current =
        state.rec.status === "recording"
          ? state.rec.elapsedMs + (Date.now() - state.rec.startedAt)
          : state.rec.elapsedMs;
      const formatted = formatTimer(current);
      $("#recTimer").textContent = formatted;
      $("#topRecordLabel").textContent = `Stop (${formatted.slice(3)})`;
    }, 500);

    updateRecorderUi();
    toast("Registrazione lezione avviata.", "success");
  } catch (err) {
    toast(`Accesso microfono negato o non disponibile: ${err.message}`, "error");
  }
}

function togglePauseRecording() {
  const mr = state.rec.mediaRecorder;
  if (!mr) return;
  if (state.rec.status === "recording") {
    mr.pause();
    state.rec.elapsedMs += Date.now() - state.rec.startedAt;
    state.rec.status = "paused";
    $("#recPauseBtn").textContent = "Riprendi";
  } else if (state.rec.status === "paused") {
    mr.resume();
    state.rec.startedAt = Date.now();
    state.rec.status = "recording";
    $("#recPauseBtn").textContent = "Pausa";
  }
  updateRecorderUi();
}

async function stopAndSaveRecording() {
  const mr = state.rec.mediaRecorder;
  if (!mr) return;

  if (state.rec.status === "recording") {
    state.rec.elapsedMs += Date.now() - state.rec.startedAt;
  }
  const durationSec = Math.max(1, Math.round(state.rec.elapsedMs / 1000));
  const mime = mr.mimeType || "audio/webm";
  const ext = mime.includes("mp4") ? "m4a" : "webm";

  await new Promise((resolve) => {
    mr.onstop = resolve;
    mr.stop();
  });

  cleanupRecorderStreams();
  const blob = new Blob(state.rec.chunks, { type: mime });
  state.rec.status = "idle";
  updateRecorderUi();

  toast("Salvataggio audio lezione in corso…");
  try {
    const b64 = await fileToBase64(blob);
    const course = $("#recCourseSelect").value;
    const title = $("#recTitleInput").value.trim();
    const transcribeAi = $("#recAiToggle").checked;
    const res = await apiPost("/api/recordings", {
      name: `lezione_${new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19)}.${ext}`,
      mime,
      audio_base64: b64,
      course,
      title,
      duration_sec: durationSec,
      transcribe_ai: transcribeAi,
    });
    $("#recTitleInput").value = "";
    $("#recTimer").textContent = "00:00:00";
    toast(
      transcribeAi
        ? "Audio salvato e trascrizione AI avviata!"
        : `Audio salvato in ${res.note_path}`,
      "success"
    );
    refreshOverview();
  } catch (err) {
    toast(`Errore salvataggio registrazione: ${err.message}`, "error");
  }
}

function cleanupRecorderStreams() {
  clearInterval(state.rec.timerId);
  cancelAnimationFrame(state.rec.rafId);
  state.rec.stream?.getTracks().forEach((t) => t.stop());
  state.rec.audioCtx?.close();
  state.rec.mediaRecorder = null;
  state.rec.stream = null;
  state.rec.audioCtx = null;
  state.rec.analyser = null;
  const canvas = $("#waveformCanvas");
  const c2d = canvas.getContext("2d");
  c2d.clearRect(0, 0, canvas.width, canvas.height);
}

function updateRecorderUi() {
  const active = state.rec.status !== "idle";
  $("#recorderPanel").classList.toggle("active-recording", active);
  $("#recIdleHint").classList.toggle("hidden", active);
  $("#recStartBtn").classList.toggle("hidden", active);
  $("#recPauseBtn").classList.toggle("hidden", !active);
  $("#recStopBtn").classList.toggle("hidden", !active);
  $("#topRecordBtn").classList.toggle("recording", active);
  if (!active) {
    $("#topRecordLabel").textContent = "Registra lezione";
    $("#recPauseBtn").textContent = "Pausa";
  }
}

function drawWaveform() {
  const analyser = state.rec.analyser;
  const canvas = $("#waveformCanvas");
  if (!analyser || !canvas) return;
  const ctx = canvas.getContext("2d");
  const data = new Uint8Array(analyser.frequencyBinCount);

  const tick = () => {
    if (state.rec.status === "idle") return;
    analyser.getByteFrequencyData(data);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const barW = canvas.width / data.length;
    ctx.fillStyle = state.rec.status === "paused" ? "#94a3b8" : "#f43f5e";
    for (let i = 0; i < data.length; i++) {
      const h = Math.max(3, (data[i] / 255) * (canvas.height - 8));
      const y = (canvas.height - h) / 2;
      ctx.fillRect(i * barW + 1, y, Math.max(2, barW - 2), h);
    }
    state.rec.rafId = requestAnimationFrame(tick);
  };
  tick();
}

/* Moodle Sync, Quick Note, Chat, Search */
async function triggerMoodleSync() {
  try {
    await apiPost("/api/actions/moodle-sync", {});
    toast("Sync Moodle IED avviato in Antigravity!", "success");
    refreshOverview();
  } catch (err) {
    toast(`Errore avvio Sync Moodle: ${err.message}`, "error");
  }
}

async function triggerMailSync() {
  try {
    await apiPost("/api/actions/mail-sync", {});
    toast("Sync Mail IED avviato in Antigravity!", "success");
    refreshOverview();
  } catch (err) {
    toast(`Errore avvio Sync Mail IED: ${err.message}`, "error");
  }
}

async function triggerChatPreset(preset, prompt = "") {
  try {
    await apiPost("/api/chat", { preset, prompt });
    toast("Richiesta inviata ad Antigravity.", "success");
    refreshOverview();
  } catch (err) {
    toast(`Errore invio richiesta AI: ${err.message}`, "error");
  }
}

function initModalsAndActions() {
  $("#topMoodleBtn").addEventListener("click", triggerMoodleSync);
  $("#qaMoodleBtn").addEventListener("click", triggerMoodleSync);
  $("#qaMailSyncBtn")?.addEventListener("click", triggerMailSync);
  $("#openObsidianBtn").addEventListener("click", () => apiPost("/api/actions/open-obsidian", {}));
  $("#refreshAllBtn").addEventListener("click", refreshOverview);

  $("#qaQuizBtn").addEventListener("click", () => triggerChatPreset("quiz"));
  $("#qaDistillBtn").addEventListener("click", () => triggerChatPreset("distill"));
  $("#qaLintBtn")?.addEventListener("click", openLintDrawer);

  // URL Capture
  const runUrlCapture = async () => {
    const url = ($("#urlCaptureInput")?.value || "").trim();
    if (!url) return toast("Incolla un URL valido da catturare.", "error");
    try {
      const res = await apiPost("/api/capture-url", {
        url,
        mode: state.uploadMode,
        destination: $("#uploadDestSelect").value,
        note: $("#uploadCaptionInput").value.trim(),
      });
      $("#urlCaptureInput").value = "";
      if (res.mode === "save") {
        toast(`URL salvato in ${res.path}`, "success");
      } else {
        toast("Analisi URL avviata in Antigravity!", "success");
      }
      refreshOverview();
    } catch (err) {
      toast(`Errore cattura URL: ${err.message}`, "error");
    }
  };
  $("#urlCaptureBtn")?.addEventListener("click", runUrlCapture);
  $("#urlCaptureInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runUrlCapture();
    }
  });

  $("#qaDailyBtn").addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/quick-note", {
        target: "daily",
        title: "Sessione Second Brain",
        body: "",
      });
      await refreshOverview();
      openNoteDrawer(res.path);
    } catch (err) {
      toast(`Errore apertura Daily: ${err.message}`, "error");
    }
  });

  $("#chatForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const val = $("#chatInput").value.trim();
    if (!val) return;
    $("#chatInput").value = "";
    await triggerChatPreset("", val);
  });

  // Quick Note & Save-Reply Modal
  const openQn = (mode = "quick", title = "", body = "", target = "inbox") => {
    state.quickModalMode = mode;
    $("#quickNoteModal .modal-head h3").textContent =
      mode === "reply" ? "Salva Risposta AI nel Vault" : "Nuova Nota Veloce";
    $("#qnTitleInput").value = title;
    $("#qnBodyInput").value = body;
    $("#qnTargetSelect").value = target;
    $("#quickNoteModal").classList.remove("hidden");
    $("#qnTitleInput").focus();
  };
  const closeQn = () => $("#quickNoteModal").classList.add("hidden");
  $("#qaQuickNoteBtn").addEventListener("click", () => openQn("quick", "", "", "inbox"));
  $("#qnCloseBtn").addEventListener("click", closeQn);
  $("#qnCancelBtn").addEventListener("click", closeQn);
  $("#quickNoteForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const target = $("#qnTargetSelect").value;
      const endpoint =
        state.quickModalMode === "reply" || target === "fonti" || target === "atomic"
          ? "/api/actions/save-reply"
          : "/api/quick-note";
      const res = await apiPost(endpoint, {
        title: $("#qnTitleInput").value,
        target,
        body: $("#qnBodyInput").value,
        content: $("#qnBodyInput").value,
      });
      $("#qnTitleInput").value = "";
      $("#qnBodyInput").value = "";
      closeQn();
      toast(`Nota salvata in ${res.path}`, "success");
      refreshOverview();
    } catch (err) {
      toast(`Errore salvataggio nota: ${err.message}`, "error");
    }
  });

  window.__openSaveJobModal = (jobId) => {
    const job = (state.overview?.jobs || []).find((j) => j.id === jobId);
    if (!job) return;
    openQn("reply", job.label || "Sintesi Console AI", job.reply || "", "fonti");
  };

  // Command Palette Search
  const openSearch = () => {
    $("#searchModal").classList.remove("hidden");
    $("#cmdSearchInput").value = "";
    $("#cmdSearchInput").focus();
    runCmdSearch("");
  };
  const closeSearch = () => $("#searchModal").classList.add("hidden");
  $("#openSearchBtn").addEventListener("click", openSearch);
  $("#searchModal").addEventListener("click", (e) => {
    if (e.target === $("#searchModal")) closeSearch();
  });
  $("#cmdSearchInput").addEventListener("input", (e) => runCmdSearch(e.target.value));

  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openSearch();
    } else if (e.key === "Escape") {
      closeSearch();
      closeQn();
      closeDrawer();
    }
  });
}

async function runCmdSearch(q) {
  try {
    const res = await apiGet(`/api/items?category=all&q=${encodeURIComponent(q)}`);
    const items = (res.items || []).slice(0, 12);
    $("#cmdSearchResults").innerHTML =
      items
        .map((it) => {
          const isPdf = it.type === "attachment" && it.ext === ".pdf";
          return `
            <div class="list-row" ${
              isPdf
                ? `data-open-pdf="${escHtml(it.path)}" data-pdf-title="${escHtml(it.title)}"`
                : `data-open-note="${escHtml(it.path)}"`
            }>
              <div class="list-row-main">
                <div class="list-row-title">${escHtml(it.title)}</div>
                <div class="list-row-sub">${escHtml(it.path)}</div>
              </div>
              <span class="cat-tag">${escHtml(it.category)}</span>
            </div>
          `;
        })
        .join("") || `<div class="panel-sub" style="padding:10px;">Nessun risultato.</div>`;
  } catch {
    // ignore
  }
}

/* Global Delegated Clicks */
function initDelegatedClicks() {
  document.body.addEventListener("click", (e) => {
    const rm = e.target.closest("[data-remove-file]");
    if (rm) {
      state.queuedFiles.splice(Number(rm.dataset.removeFile), 1);
      renderFileQueue();
      return;
    }

    const navBtn = e.target.closest(".nav-item[data-view]");
    if (navBtn) {
      switchView(navBtn.dataset.view);
      return;
    }

    const jumpBtn = e.target.closest("[data-jump]");
    if (jumpBtn) {
      switchView(jumpBtn.dataset.jump);
      return;
    }

    const noteTrigger = e.target.closest("[data-open-note]");
    if (noteTrigger) {
      $("#searchModal").classList.add("hidden");
      openNoteDrawer(noteTrigger.dataset.openNote);
      return;
    }

    const pdfTrigger = e.target.closest("[data-open-pdf]");
    if (pdfTrigger) {
      $("#searchModal").classList.add("hidden");
      openPdfDrawer(pdfTrigger.dataset.openPdf, pdfTrigger.dataset.pdfTitle);
      return;
    }

    const saveJobBtn = e.target.closest("[data-save-job]");
    if (saveJobBtn && window.__openSaveJobModal) {
      window.__openSaveJobModal(saveJobBtn.dataset.saveJob);
      return;
    }

    const resTrigger = e.target.closest("[data-open-resolved]");
    if (resTrigger) {
      const rel = resTrigger.dataset.openResolved;
      if (rel.toLowerCase().endsWith(".pdf")) {
        openPdfDrawer(rel, rel.split("/").pop());
      } else {
        window.open(`/api/file?path=${encodeURIComponent(rel)}`, "_blank");
      }
    }
  });

  $("#brandHomeBtn").addEventListener("click", () => switchView("dashboard"));
  $("#mobileNavBtn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  $("#drawerCloseBtn").addEventListener("click", closeDrawer);
  $("#drawerBackdrop").addEventListener("click", closeDrawer);
  $("#drawerObsidianBtn").addEventListener("click", () => {
    if (state.drawerPath) apiPost("/api/actions/open-obsidian", { path: state.drawerPath });
  });
  $("#drawerFinderBtn").addEventListener("click", () => {
    if (state.drawerPath) apiPost("/api/actions/reveal-finder", { path: state.drawerPath });
  });
  $("#listFilterInput").addEventListener("input", (e) => {
    loadCategoryItems(state.currentView, e.target.value);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  initDropzone();
  initRecorder();
  initModalsAndActions();
  initDelegatedClicks();
  initReviewAndGraphControls();
  initGithubControls();
  initMailControls();
  refreshOverview();

  setInterval(() => {
    if (document.visibilityState === "visible" || state.rec.status !== "idle") {
      fetch("/api/ping").catch(() => {});
    }
  }, 180000);
});

/* Lint Vault Drawer */
async function openLintDrawer() {
  try {
    const rep = await apiGet("/api/lint");
    const s = rep.summary || {};
    $("#drawerPath").textContent = `Audit Second Brain · ${rep.checked_at || ""}`;
    $("#drawerTitle").textContent = `Lint Vault — Salute ${rep.health_score ?? 0}/100`;
    $("#drawerTags").innerHTML = "";
    $("#drawerObsidianBtn").classList.add("hidden");
    $("#drawerFinderBtn").classList.add("hidden");

    const listBlock = (title, items, fmt) =>
      items && items.length
        ? `<h4 style="margin:14px 0 6px;">${title} (${items.length})</h4><ul>${items.map(fmt).join("")}</ul>`
        : "";

    $("#drawerBody").innerHTML = `
      <div class="lint-summary-grid">
        <div class="lint-metric"><strong>${s.yaml_errors ?? 0}</strong><span>Errori YAML</span></div>
        <div class="lint-metric"><strong>${s.broken_wikilinks ?? 0}</strong><span>Wikilink rotti</span></div>
        <div class="lint-metric"><strong>${s.orphan_notes ?? 0}</strong><span>Note orfane</span></div>
        <div class="lint-metric"><strong>${s.pending_distillation ?? 0}</strong><span>Da distillare</span></div>
        <div class="lint-metric"><strong>${s.sparse_atomic ?? 0}</strong><span>Atomiche poco collegate</span></div>
        <div class="lint-metric"><strong>${s.duplicate_attachments ?? 0}</strong><span>Allegati duplicati</span></div>
      </div>
      <div style="display:flex;gap:8px;margin-bottom:12px;">
        <button id="drawerRunAiLintBtn" class="btn btn-primary btn-sm" type="button">Avvia Audit AI profondo (/lint-vault)</button>
        <button class="btn btn-secondary btn-sm" data-open-note="99 - Sistema/Log Conoscenza.md" type="button">Apri Log Conoscenza</button>
      </div>
      ${listBlock("Wikilink rotti", rep.broken_wikilinks, (b) => `<li><a href="#" data-open-note="${escHtml(b.source)}">${escHtml(b.source)}</a> → <code>[[${escHtml(b.target)}]]</code></li>`)}
      ${listBlock("Note orfane", rep.orphan_notes, (p) => `<li><a href="#" data-open-note="${escHtml(p)}">${escHtml(p)}</a></li>`)}
      ${listBlock("Fonti / Inbox da distillare", rep.pending_distillation, (p) => `<li><a href="#" data-open-note="${escHtml(p.path)}">${escHtml(p.path)}</a> <small>(${escHtml(p.reason)})</small></li>`)}
      ${listBlock("Atomiche poco collegate", rep.sparse_atomic, (a) => `<li><a href="#" data-open-note="${escHtml(a.path)}">${escHtml(a.path)}</a> <small>(link atomici: ${a.atomic_links}, in MOC: ${a.in_moc ? "sì" : "no"})</small></li>`)}
    `;
    $("#drawerRunAiLintBtn")?.addEventListener("click", async () => {
      await apiPost("/api/actions/lint", {});
      toast("Audit /lint-vault avviato in Antigravity!", "success");
      closeDrawer();
      switchView("dashboard");
      refreshOverview();
    });
    $("#drawerBackdrop").classList.remove("hidden");
    $("#readerDrawer").classList.remove("hidden");
    $("#drawerBody").scrollTop = 0;
  } catch (err) {
    toast(`Errore Lint Vault: ${err.message}`, "error");
  }
}

/* Spaced Repetition Module */
async function loadReviewDeck() {
  try {
    const data = await apiGet("/api/review");
    state.review.cards = data.cards || [];
    state.review.stats = {
      total: data.total || 0,
      due_count: data.due_count || 0,
      avg_mastery: data.avg_mastery || 0,
    };
    state.review.idx = 0;
    state.review.revealed = false;
    renderReviewStage();
  } catch (err) {
    toast(`Errore caricamento ripasso: ${err.message}`, "error");
  }
}

function getFilteredReviewCards() {
  const course = $("#reviewCourseFilter")?.value || "all";
  const dueOnly = Boolean($("#reviewDueOnlyToggle")?.checked);
  return state.review.cards.filter((c) => {
    if (course !== "all" && c.course !== course) return false;
    if (dueOnly && !c.due) return false;
    return true;
  });
}

function renderReviewStage() {
  const s = state.review.stats;
  $("#revDueCnt").textContent = s.due_count;
  $("#revTotalCnt").textContent = s.total;
  $("#revAvgMastery").textContent = `${s.avg_mastery}/5`;
  $("#revSessionCnt").textContent = state.review.sessionDone;

  const list = getFilteredReviewCards();
  const stage = $("#reviewStage");
  if (!list.length) {
    stage.innerHTML = `
      <div class="flashcard" style="text-align:center;">
        <h3>Ottimo lavoro, wasdelo!</h3>
        <p class="panel-sub">Nessuna nota atomica in scadenza con questo filtro. Disattiva "Solo in scadenza" per un ripasso extra.</p>
      </div>`;
    return;
  }

  const idx = state.review.idx % list.length;
  const card = list[idx];
  stage.innerHTML = `
    <div class="flashcard">
      <div class="flashcard-top">
        <span class="cat-tag">${escHtml(card.course)}</span>
        <span class="pill-mini">Scheda ${idx + 1}/${list.length} · Padronanza ${card.padronanza}/5 · Prossimo: ${escHtml(card.prossimo_ripasso)}</span>
      </div>
      <h3 class="flashcard-title">${escHtml(card.title)}</h3>
      ${
        !state.review.revealed
          ? `<p class="panel-sub">Prova a formulare ad alta voce definizione, principio chiave ed esempio pratico.</p>
             <div style="display:flex;gap:8px;margin-top:14px;">
               <button id="revRevealBtn" class="btn btn-primary" type="button">Mostra risposta</button>
               <button class="btn btn-secondary" data-open-note="${escHtml(card.path)}" type="button">Apri nota</button>
             </div>`
          : `<div class="flashcard-answer">
               ${card.one_liner ? `<div class="fc-block"><div class="fc-label">In una frase</div>${renderMarkdown(card.one_liner, {})}</div>` : ""}
               ${card.explanation ? `<div class="fc-block"><div class="fc-label">Spiegazione</div>${renderMarkdown(card.explanation, {})}</div>` : ""}
               ${card.example ? `<div class="fc-block"><div class="fc-label">Esempio</div>${renderMarkdown(card.example, {})}</div>` : ""}
               <div style="display:flex;justify-content:flex-end;">
                 <button class="btn btn-secondary btn-sm" data-open-note="${escHtml(card.path)}" type="button">Apri nota completa</button>
               </div>
             </div>
             <div class="srs-bar">
               <button class="srs-btn srs-again" data-srs="again" type="button">Ripeti (1g)</button>
               <button class="srs-btn srs-hard" data-srs="hard" type="button">Difficile</button>
               <button class="srs-btn srs-good" data-srs="good" type="button">Bene</button>
               <button class="srs-btn srs-easy" data-srs="easy" type="button">Facile</button>
             </div>`
      }
    </div>
  `;

  $("#revRevealBtn")?.addEventListener("click", () => {
    state.review.revealed = true;
    renderReviewStage();
  });

  stage.querySelectorAll("[data-srs]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const res = await apiPost("/api/review/grade", {
          path: card.path,
          rating: btn.dataset.srs,
        });
        card.padronanza = res.updated.padronanza;
        card.prossimo_ripasso = res.updated.prossimo_ripasso;
        card.due = false;
        state.review.stats.due_count = res.due_count;
        state.review.stats.avg_mastery = res.avg_mastery;
        state.review.sessionDone += 1;
        state.review.revealed = false;
        state.review.idx = (idx + 1) % Math.max(1, getFilteredReviewCards().length);
        $("#cnt-review").textContent = res.due_count;
        toast(`Prossimo ripasso: ${res.updated.prossimo_ripasso} (${res.updated.intervallo_giorni}g)`, "success");
        renderReviewStage();
      } catch (err) {
        toast(`Errore salvataggio ripasso: ${err.message}`, "error");
      }
    });
  });
}

/* Interactive Concept Graph */
async function loadConceptGraph() {
  try {
    const data = await apiGet("/api/graph");
    state.graph.nodes = (data.nodes || []).map((n, i, arr) => {
      const ang = (i / Math.max(1, arr.length)) * Math.PI * 2;
      const rad = 140 + (i % 4) * 38;
      return {
        ...n,
        x: Math.cos(ang) * rad,
        y: Math.sin(ang) * rad,
        vx: 0,
        vy: 0,
      };
    });
    state.graph.edges = data.edges || [];
    $("#graphMetaLabel").textContent = `${state.graph.nodes.length} note · ${state.graph.edges.length} collegamenti attivi — trascina i nodi o clicca per aprire`;
    startGraphSimulation();
  } catch (err) {
    toast(`Errore grafo: ${err.message}`, "error");
  }
}

function graphNodeColor(cat) {
  if (cat === "courses") return "#6366f1";
  if (cat === "atomic") return "#22c55e";
  if (cat === "projects") return "#f59e0b";
  if (cat === "areas") return "#ec4899";
  if (cat === "lessons" || cat === "handwritten") return "#38bdf8";
  return "#94a3b8";
}

function startGraphSimulation() {
  cancelAnimationFrame(state.graph.rafId);
  const canvas = $("#graphCanvas");
  const wrap = $("#graphCanvasWrap");
  if (!canvas || !wrap) return;
  const ctx = canvas.getContext("2d");

  const resize = () => {
    const r = wrap.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(300, Math.floor(r.width * dpr));
    canvas.height = Math.max(300, Math.floor(r.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  resize();

  const byId = new Map(state.graph.nodes.map((n) => [n.id, n]));
  const visibleSet = () => {
    const fc = state.graph.filterCat;
    return new Set(
      state.graph.nodes
        .filter((n) => {
          if (fc === "all") return true;
          if (fc === "lessons") return n.category === "lessons" || n.category === "handwritten";
          return n.category === fc;
        })
        .map((n) => n.id)
    );
  };

  let ticks = 0;
  const step = () => {
    if (state.currentView !== "graph") return;
    const vis = visibleSet();
    const nodes = state.graph.nodes.filter((n) => vis.has(n.id));
    const rect = wrap.getBoundingClientRect();
    const cx = rect.width / 2;
    const cy = rect.height / 2;

    if (ticks < 240 || state.graph.dragging) {
      ticks += 1;
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        a.vx += -a.x * 0.0015;
        a.vy += -a.y * 0.0015;
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dx = b.x - a.x || 0.5;
          const dy = b.y - a.y || 0.5;
          const d2 = Math.max(90, dx * dx + dy * dy);
          const f = 4400 / d2;
          const dist = Math.sqrt(d2);
          const fx = (f * dx) / dist;
          const fy = (f * dy) / dist;
          a.vx -= fx; a.vy -= fy;
          b.vx += fx; b.vy += fy;
        }
      }
      for (const e of state.graph.edges) {
        if (!vis.has(e.source) || !vis.has(e.target)) continue;
        const a = byId.get(e.source);
        const b = byId.get(e.target);
        if (!a || !b) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy));
        const force = (dist - 145) * 0.012;
        const fx = (force * dx) / dist;
        const fy = (force * dy) / dist;
        a.vx += fx; a.vy += fy;
        b.vx -= fx; b.vy -= fy;
      }
      for (const n of nodes) {
        if (state.graph.dragging === n) continue;
        n.vx *= 0.84;
        n.vy *= 0.84;
        n.x = Math.max(-cx + 52, Math.min(cx - 52, n.x + n.vx));
        n.y = Math.max(-cy + 28, Math.min(cy - 28, n.y + n.vy));
      }
    }

    ctx.clearRect(0, 0, rect.width, rect.height);
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const hov = state.graph.hovered;
    const sq = state.graph.search.trim().toLowerCase();
    const hovNeighbors = new Set();

    for (const e of state.graph.edges) {
      if (!vis.has(e.source) || !vis.has(e.target)) continue;
      const a = byId.get(e.source);
      const b = byId.get(e.target);
      if (!a || !b) continue;
      const activeEdge = hov && (hov.id === a.id || hov.id === b.id);
      if (activeEdge) {
        hovNeighbors.add(a.id);
        hovNeighbors.add(b.id);
      }
      ctx.beginPath();
      ctx.moveTo(cx + a.x, cy + a.y);
      ctx.lineTo(cx + b.x, cy + b.y);
      ctx.strokeStyle = activeEdge
        ? "#818cf8"
        : isLight
        ? "rgba(100,116,139,0.22)"
        : "rgba(148,163,184,0.16)";
      ctx.lineWidth = activeEdge ? 1.8 : 1;
      ctx.stroke();
    }

    const fc = state.graph.filterCat;
    for (const n of nodes) {
      const r = 4.5 + Math.min(8, Math.sqrt(n.degree || 0) * 1.9);
      const match = sq && n.label.toLowerCase().includes(sq);
      const isHov = hov && hov.id === n.id;
      const isNeighbor = hovNeighbors.has(n.id);
      ctx.beginPath();
      ctx.arc(cx + n.x, cy + n.y, isHov || match ? r + 2.5 : r, 0, Math.PI * 2);
      ctx.fillStyle = graphNodeColor(n.category);
      ctx.globalAlpha = sq && !match && !isHov ? 0.3 : hov && !isHov && !isNeighbor ? 0.45 : 0.95;
      ctx.fill();
      ctx.globalAlpha = 1;

      const isHub = n.category === "courses" || n.category === "areas" || n.category === "projects";
      const showLabel = isHov || isNeighbor || match || isHub || (fc !== "all" && nodes.length <= 24);
      if (showLabel) {
        const label = n.label.slice(0, 30) + (n.label.length > 30 ? "…" : "");
        ctx.font = "600 11px -apple-system, BlinkMacSystemFont, sans-serif";
        const tx = cx + n.x + r + 5;
        const ty = cy + n.y + 3.5;
        const tw = ctx.measureText(label).width;
        ctx.fillStyle = isLight ? "rgba(255,255,255,0.82)" : "rgba(10,14,23,0.78)";
        ctx.fillRect(tx - 3, ty - 10, tw + 6, 13.5);
        ctx.fillStyle = isHov || match ? "#818cf8" : isLight ? "#0f172a" : "#e2e8f0";
        ctx.fillText(label, tx, ty);
      }
    }

    state.graph.rafId = requestAnimationFrame(step);
  };
  step();
}

function initReviewAndGraphControls() {
  $("#reviewCourseFilter")?.addEventListener("change", () => {
    state.review.idx = 0;
    state.review.revealed = false;
    renderReviewStage();
  });
  $("#reviewDueOnlyToggle")?.addEventListener("change", () => {
    state.review.idx = 0;
    state.review.revealed = false;
    renderReviewStage();
  });

  $("#graphLegend")?.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-gcat]");
    if (!chip) return;
    state.graph.filterCat = chip.dataset.gcat;
    $("#graphLegend").querySelectorAll(".legend-chip").forEach((c) => {
      c.classList.toggle("active", c === chip);
    });
  });

  $("#graphSearchInput")?.addEventListener("input", (e) => {
    state.graph.search = e.target.value;
  });

  $("#graphResetBtn")?.addEventListener("click", loadConceptGraph);

  const canvas = $("#graphCanvas");
  const wrap = $("#graphCanvasWrap");
  const tooltip = $("#graphTooltip");
  if (!canvas || !wrap) return;

  const findNodeAt = (clientX, clientY) => {
    const rect = wrap.getBoundingClientRect();
    const px = clientX - rect.left - rect.width / 2;
    const py = clientY - rect.top - rect.height / 2;
    return state.graph.nodes.find((n) => {
      const r = 8 + Math.min(8, Math.sqrt(n.degree || 0) * 1.9);
      return (n.x - px) ** 2 + (n.y - py) ** 2 <= r * r;
    });
  };

  let moved = false;
  canvas.addEventListener("mousedown", (e) => {
    const node = findNodeAt(e.clientX, e.clientY);
    if (node) {
      state.graph.dragging = node;
      moved = false;
    }
  });
  window.addEventListener("mousemove", (e) => {
    if (state.currentView !== "graph") return;
    if (state.graph.dragging) {
      const rect = wrap.getBoundingClientRect();
      state.graph.dragging.x = e.clientX - rect.left - rect.width / 2;
      state.graph.dragging.y = e.clientY - rect.top - rect.height / 2;
      moved = true;
      return;
    }
    const node = findNodeAt(e.clientX, e.clientY);
    state.graph.hovered = node || null;
    canvas.style.cursor = node ? "pointer" : "grab";
    if (node && tooltip) {
      const rect = wrap.getBoundingClientRect();
      tooltip.textContent = `${node.label} (${node.degree} link)`;
      tooltip.style.left = `${Math.min(rect.width - 200, e.clientX - rect.left + 12)}px`;
      tooltip.style.top = `${Math.max(8, e.clientY - rect.top - 28)}px`;
      tooltip.classList.remove("hidden");
    } else if (tooltip) {
      tooltip.classList.add("hidden");
    }
  });
  window.addEventListener("mouseup", () => {
    if (state.graph.dragging && !moved) {
      openNoteDrawer(state.graph.dragging.path);
    }
    state.graph.dragging = null;
  });
}

/* GitHub Versions Controller */
async function loadGithubView() {
  try {
    const data = await apiGet("/api/github");
    state.github.data = data;
    renderGithubView(data);
  } catch (err) {
    toast(`Errore caricamento GitHub: ${err.message}`, "error");
  }
}

function renderGithubView(data) {
  const link = $("#ghRepoLink");
  if (link) {
    if (data.repo_url) {
      link.textContent = data.repo_slug || data.repo_url;
      link.href = data.repo_url;
      link.style.pointerEvents = "auto";
    } else {
      link.textContent = "Nessun remote configurato";
      link.removeAttribute("href");
      link.style.pointerEvents = "none";
    }
  }

  $("#ghBranchPill").textContent = data.branch || "main";
  $("#ghPendingPill").textContent = data.pending_count ?? 0;
  $("#ghCountPill").textContent = data.version_count ?? 0;
  $("#ghHistoryCount").textContent = data.version_count ?? 0;

  const syncPill = $("#ghSyncPill");
  if (syncPill) {
    if (data.synced) {
      syncPill.textContent = "Allineato";
      syncPill.style.color = "var(--green)";
    } else if ((data.pending_count || 0) > 0 || (data.ahead_count || 0) > 0) {
      syncPill.textContent = "Da caricare";
      syncPill.style.color = "var(--amber)";
    } else {
      syncPill.textContent = "Locale";
      syncPill.style.color = "var(--text-muted)";
    }
  }

  const pushBtn = $("#ghPushBtn");
  if (pushBtn && !state.github.busy) {
    const dirtyOrAhead = (data.pending_count || 0) + (data.ahead_count || 0);
    pushBtn.textContent = dirtyOrAhead > 0
      ? `Carica versione corrente (${dirtyOrAhead})`
      : "Carica versione corrente";
    pushBtn.disabled = !data.is_repo || !data.repo_url;
  }

  const changesWrap = $("#ghChangesWrap");
  const changes = data.changes || [];
  if (!changes.length) {
    changesWrap.innerHTML = `<div class="gh-clean-msg">Nessuna modifica locale in sospeso: il Second Brain è allineato con l'ultimo commit.</div>`;
  } else {
    const shown = changes.slice(0, 14);
    const extra = changes.length - shown.length;
    changesWrap.innerHTML = `
      <div class="gh-changes-title">${changes.length} file pronti da includere nella prossima versione:</div>
      <div class="gh-changes-list">
        ${shown
          .map(
            (ch) => `
          <span class="gh-change-chip" title="${escHtml(ch.path)}">
            <strong>${escHtml(ch.label)}</strong>
            <span>${escHtml(ch.path)}</span>
          </span>`
          )
          .join("")}
        ${extra > 0 ? `<span class="gh-change-chip"><strong>+${extra} altri</strong></span>` : ""}
      </div>
    `;
  }

  const list = $("#ghVersionsList");
  const versions = data.versions || [];
  if (!versions.length) {
    list.innerHTML = `<div class="panel-sub">Nessuna versione ancora salvata nella cronologia Git.</div>`;
    return;
  }

  list.innerHTML = versions
    .map((v) => {
      const isEditing = state.github.editingHash === v.hash;
      const statusBadge = v.pushed
        ? `<span class="gh-badge gh-badge-synced">Su GitHub</span>`
        : `<span class="gh-badge gh-badge-local">Solo locale</span>`;
      const headBadge = v.is_head
        ? `<span class="gh-badge gh-badge-head">Attuale</span>`
        : "";

      if (isEditing) {
        return `
          <div class="gh-version-row editing" data-gh-hash="${escHtml(v.hash)}">
            <div class="gh-rename-form">
              <input class="input-compact gh-rename-input" type="text" value="${escHtml(v.title)}" maxlength="140" aria-label="Nuovo nome versione">
              <div class="gh-rename-actions">
                <button class="btn btn-primary btn-sm" data-gh-save="${escHtml(v.hash)}" type="button">Salva</button>
                <button class="btn btn-secondary btn-sm" data-gh-cancel type="button">Annulla</button>
              </div>
            </div>
            <div class="gh-version-meta">
              <span class="gh-sha">${escHtml(v.short_hash)}</span>
              <span>${escHtml(v.date_fmt)}</span>
              <span class="gh-note-hint">Aggiorna il titolo sia in locale che su GitHub</span>
            </div>
          </div>
        `;
      }

      return `
        <div class="gh-version-row" data-gh-hash="${escHtml(v.hash)}">
          <div class="gh-version-main">
            <div class="gh-version-title-line">
              <span class="gh-version-title">${escHtml(v.title)}</span>
              ${statusBadge}
              ${headBadge}
            </div>
            <div class="gh-version-meta">
              <span class="gh-sha">${escHtml(v.short_hash)}</span>
              <span>${escHtml(v.date_fmt)}</span>
              <span>${escHtml(v.relative_time)}</span>
              ${v.stats ? `<span>${escHtml(v.stats)}</span>` : ""}
            </div>
          </div>
          <div class="gh-version-actions">
            <button class="btn btn-secondary btn-sm" data-gh-rename="${escHtml(v.hash)}" type="button">Rinomina</button>
            ${
              v.commit_url
                ? `<a class="btn btn-secondary btn-sm gh-ext-link" href="${escHtml(v.commit_url)}" target="_blank" rel="noopener">Apri su GitHub</a>`
                : ""
            }
          </div>
        </div>
      `;
    })
    .join("");

  if (state.github.editingHash) {
    const inp = list.querySelector(".gh-rename-input");
    if (inp) {
      inp.focus();
      inp.select();
    }
  }
}

async function submitGithubPush() {
  if (state.github.busy) return;
  const input = $("#ghCommitMsgInput");
  const btn = $("#ghPushBtn");
  const msg = (input?.value || "").trim();
  state.github.busy = true;
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Caricamento su GitHub…";
  }
  try {
    const res = await apiPost("/api/github/push", { message: msg });
    if (res.nothing_to_push) {
      toast(res.message || "GitHub è già aggiornato.", "info");
    } else {
      toast(`Versione "${res.commit_title}" caricata su GitHub!`, "success");
      if (input) input.value = "";
    }
    if (res.github) {
      state.github.data = res.github;
      renderGithubView(res.github);
    }
    refreshOverview();
  } catch (err) {
    toast(`Errore push GitHub: ${err.message}`, "error");
  } finally {
    state.github.busy = false;
    if (state.github.data) renderGithubView(state.github.data);
  }
}

async function submitGithubRename(sha, newTitle) {
  if (state.github.busy) return;
  const clean = (newTitle || "").trim();
  if (!clean) {
    toast("Inserisci un titolo valido per rinominare la versione.", "error");
    return;
  }
  state.github.busy = true;
  const saveBtn = document.querySelector(`[data-gh-save="${sha}"]`);
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.textContent = "Salvataggio…";
  }
  try {
    const res = await apiPost("/api/github/rename", { hash: sha, title: clean });
    state.github.editingHash = null;
    toast("Versione rinominata su Git locale e GitHub!", "success");
    if (res.github) {
      state.github.data = res.github;
      renderGithubView(res.github);
    }
    refreshOverview();
  } catch (err) {
    toast(`Errore rinomina versione: ${err.message}`, "error");
  } finally {
    state.github.busy = false;
    if (state.github.data) renderGithubView(state.github.data);
  }
}

function initGithubControls() {
  $("#ghRefreshBtn")?.addEventListener("click", loadGithubView);
  $("#ghPushBtn")?.addEventListener("click", submitGithubPush);
  $("#ghCommitMsgInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      submitGithubPush();
    }
  });

  const list = $("#ghVersionsList");
  list?.addEventListener("click", (e) => {
    const renameBtn = e.target.closest("[data-gh-rename]");
    if (renameBtn) {
      state.github.editingHash = renameBtn.dataset.ghRename;
      if (state.github.data) renderGithubView(state.github.data);
      return;
    }
    const cancelBtn = e.target.closest("[data-gh-cancel]");
    if (cancelBtn) {
      state.github.editingHash = null;
      if (state.github.data) renderGithubView(state.github.data);
      return;
    }
    const saveBtn = e.target.closest("[data-gh-save]");
    if (saveBtn) {
      const row = saveBtn.closest("[data-gh-hash]");
      const inp = row?.querySelector(".gh-rename-input");
      submitGithubRename(saveBtn.dataset.ghSave, inp?.value || "");
    }
  });

  list?.addEventListener("keydown", (e) => {
    if (!e.target.classList?.contains("gh-rename-input")) return;
    const row = e.target.closest("[data-gh-hash]");
    if (e.key === "Enter" && row) {
      e.preventDefault();
      submitGithubRename(row.dataset.ghHash, e.target.value);
    } else if (e.key === "Escape") {
      state.github.editingHash = null;
      if (state.github.data) renderGithubView(state.github.data);
    }
  });
}

/* Mail IED Reader Controller */
async function loadMailView() {
  try {
    const data = await apiGet("/api/mail");
    state.mail.data = data;
    state.mail.syncing = Boolean(data.sync_running);
    renderMailView();
  } catch (err) {
    toast(`Errore caricamento Mail IED: ${err.message}`, "error");
  }
}

function getFilteredMailMessages() {
  const msgs = state.mail.data?.messages || [];
  const f = state.mail.filter;
  const q = state.mail.query.trim().toLowerCase();
  return msgs.filter((m) => {
    if (f === "unread" && m.stato !== "da-leggere") return false;
    if (f !== "all" && f !== "unread" && m.category !== f) return false;
    if (q) {
      const hay = `${m.subject} ${m.sender} ${m.category} ${m.content}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderMailView() {
  const data = state.mail.data || { last_sync: "", total: 0, unread: 0, categories: [], messages: [] };
  const sub = $("#mailMetaSub");
  if (sub) {
    sub.textContent = `Ultimo aggiornamento: ${data.last_sync || "Mai"} · ${data.total} email (${data.unread} da leggere)`;
  }
  const syncBtn = $("#mailSyncBtn");
  if (syncBtn) {
    syncBtn.disabled = state.mail.syncing;
    syncBtn.textContent = state.mail.syncing ? "Aggiornamento in corso…" : "Aggiorna mail";
  }

  renderMailFilters(data);
  const filtered = getFilteredMailMessages();
  if (!filtered.some((m) => m.path === state.mail.selectedPath)) {
    state.mail.selectedPath = filtered[0]?.path || null;
  }
  renderMailList(filtered);
  const selected = filtered.find((m) => m.path === state.mail.selectedPath) || null;
  renderMailReader(selected);
}

function renderMailFilters(data) {
  const wrap = $("#mailFilterChips");
  if (!wrap) return;
  const chips = [
    { id: "all", label: `Tutte (${data.total || 0})` },
    { id: "unread", label: `Da leggere (${data.unread || 0})` },
    ...(data.categories || []).map((c) => ({ id: c, label: c })),
  ];
  wrap.innerHTML = chips
    .map(
      (c) => `<button class="legend-chip ${state.mail.filter === c.id ? "active" : ""}" data-mail-filter="${escHtml(c.id)}" type="button">${escHtml(c.label)}</button>`
    )
    .join("");
}

function renderMailList(messages) {
  const pane = $("#mailListPane");
  if (!pane) return;
  if (!messages.length) {
    pane.innerHTML = `<div class="panel-sub" style="padding:14px;">Nessuna email corrisponde ai filtri selezionati.</div>`;
    return;
  }
  pane.innerHTML = messages
    .map((m) => {
      const active = m.path === state.mail.selectedPath ? "active" : "";
      const unread = m.stato === "da-leggere" ? "unread" : "";
      const attBadge = m.attachments?.length ? `<span class="pill-mini">${m.attachments.length} all.</span>` : "";
      const senderShort = (m.sender || "").split("(")[0].trim() || m.sender;
      const cleanSnippet = (m.snippet || "").replace(/\[cid:[^\]]+\]\s*/gi, "").trim();
      return `
        <button class="mail-row ${active} ${unread}" data-mail-path="${escHtml(m.path)}" type="button">
          <div class="mail-row-top">
            <span class="mail-sender">${unread ? `<span class="mail-unread-dot"></span>` : ""}${escHtml(senderShort)}</span>
            <span class="mail-date">${escHtml((m.date || "").slice(0, 10))}</span>
          </div>
          <div class="mail-subject">${escHtml(m.subject)}</div>
          <div class="mail-row-foot">
            <span class="mail-snippet">${escHtml(cleanSnippet)}</span>
            ${attBadge}
          </div>
        </button>
      `;
    })
    .join("");
}

function formatMailBody(text) {
  let clean = String(text || "").replace(/\r\n/g, "\n");
  clean = clean.replace(/\[https?:\/\/[^\]]+Logo_IED\.png\]<https?:\/\/[^>]+>/gi, "");
  clean = clean.replace(/\[cid:[^\]]+\]\s*/gi, "");
  clean = clean.replace(/([^\s<])<((?:https?:\/\/|mailto:)[^>]+)>/gi, "$1 $2");
  clean = clean.replace(/<((?:https?:\/\/|mailto:)[^>]+)>/gi, "$1");
  const escaped = escHtml(clean);
  const linked = escaped.replace(
    /(https?:\/\/[^\s<)]+)/g,
    (url) => `<a class="mail-link" href="${url}" target="_blank" rel="noopener">${url}</a>`
  );
  return linked
    .split(/\n{2,}/)
    .map((blk) => `<p>${blk.trim().replace(/\n/g, "<br>")}</p>`)
    .filter((p) => p !== "<p></p>")
    .join("");
}

function renderMailReader(msg) {
  const pane = $("#mailReaderPane");
  if (!pane) return;
  if (!msg) {
    pane.innerHTML = `<div class="mail-empty">Seleziona un'email dalla lista a sinistra per leggerla qui.</div>`;
    return;
  }
  const isUnread = msg.stato === "da-leggere";
  const nextStatus = isUnread ? "letta" : "da-leggere";
  const toggleLabel = isUnread ? "Segna letta" : "Segna da leggere";
  const atts = msg.attachments || [];

  const attHtml = atts.length
    ? `
      <div class="mail-attachments-section">
        <h4>Allegati (${atts.length})</h4>
        <div class="mail-attachments-grid">
          ${atts
            .map((a) => {
              const fileUrl = `/api/file?path=${encodeURIComponent(a.path)}`;
              if (a.is_image) {
                return `
                  <a class="mail-thumb-card" href="${fileUrl}" target="_blank" rel="noopener">
                    <img src="${fileUrl}" alt="${escHtml(a.name)}" loading="lazy">
                    <span>${escHtml(a.name)}</span>
                  </a>
                `;
              }
              if (a.is_pdf) {
                return `
                  <button class="mail-pdf-card" data-open-pdf="${escHtml(a.path)}" data-pdf-title="${escHtml(a.name)}" type="button">
                    <span class="mail-pdf-badge">PDF</span>
                    <span class="mail-pdf-name">${escHtml(a.name)}</span>
                  </button>
                `;
              }
              return `
                <a class="mail-pdf-card" href="${fileUrl}" target="_blank" rel="noopener">
                  <span class="mail-pdf-badge">FILE</span>
                  <span class="mail-pdf-name">${escHtml(a.name)}</span>
                </a>
              `;
            })
            .join("")}
        </div>
      </div>
    `
    : "";

  pane.innerHTML = `
    <div class="mail-reader-head">
      <div>
        <div class="mail-reader-badges">
          <span class="cat-tag">${escHtml(msg.category)}</span>
          <span class="pill-mini">${escHtml(msg.date)}</span>
          ${isUnread ? `<span class="gh-badge gh-badge-local">Da leggere</span>` : `<span class="gh-badge gh-badge-synced">Letta</span>`}
        </div>
        <h3 class="mail-reader-title">${escHtml(msg.subject)}</h3>
        <div class="mail-reader-sender">Da: <strong>${escHtml(msg.sender)}</strong></div>
      </div>
      <div class="mail-reader-actions">
        <button class="btn btn-secondary btn-sm" data-mail-toggle="${escHtml(nextStatus)}" data-mail-target="${escHtml(msg.path)}" type="button">${toggleLabel}</button>
        <button class="btn btn-secondary btn-sm" data-mail-obsidian="${escHtml(msg.path)}" type="button">Obsidian</button>
        <button class="btn btn-secondary btn-sm" data-mail-finder="${escHtml(msg.path)}" type="button">Finder</button>
      </div>
    </div>
    <div class="mail-body">${formatMailBody(msg.content)}</div>
    ${attHtml}
  `;
  pane.scrollTop = 0;
}

async function selectMailMessage(path) {
  state.mail.selectedPath = path;
  const msg = (state.mail.data?.messages || []).find((m) => m.path === path);
  renderMailView();
  if (msg && msg.stato === "da-leggere") {
    await updateMailReadStatus(path, "letta", true);
  }
}

async function updateMailReadStatus(path, newStatus, silent = false) {
  try {
    const res = await apiPost("/api/mail/mark-read", { path, status: newStatus });
    const msg = (state.mail.data?.messages || []).find((m) => m.path === path);
    if (msg) msg.stato = res.stato;
    if (state.mail.data && typeof res.unread === "number") state.mail.data.unread = res.unread;
    renderMailView();
    if (!silent) toast(newStatus === "letta" ? "Email segnata come letta." : "Email segnata da leggere.", "success");
  } catch (err) {
    if (!silent) toast(`Errore stato email: ${err.message}`, "error");
  }
}

async function triggerMailSyncFromView() {
  if (state.mail.syncing) return;
  state.mail.syncing = true;
  renderMailView();
  try {
    await apiPost("/api/actions/mail-sync", {});
    toast("Controllo nuove email IED avviato…", "success");
    refreshOverview();
  } catch (err) {
    state.mail.syncing = false;
    renderMailView();
    toast(`Errore avvio Sync Mail IED: ${err.message}`, "error");
  }
}

function initMailControls() {
  $("#mailSyncBtn")?.addEventListener("click", triggerMailSyncFromView);
  $("#mailRefreshBtn")?.addEventListener("click", loadMailView);
  $("#mailSearchInput")?.addEventListener("input", (e) => {
    state.mail.query = e.target.value;
    renderMailView();
  });
  $("#mailFilterChips")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mail-filter]");
    if (!btn) return;
    state.mail.filter = btn.dataset.mailFilter;
    renderMailView();
  });
  $("#mailListPane")?.addEventListener("click", (e) => {
    const row = e.target.closest("[data-mail-path]");
    if (row) selectMailMessage(row.dataset.mailPath);
  });
  $("#mailReaderPane")?.addEventListener("click", (e) => {
    const toggle = e.target.closest("[data-mail-toggle]");
    if (toggle) {
      updateMailReadStatus(toggle.dataset.mailTarget, toggle.dataset.mailToggle, false);
      return;
    }
    const obs = e.target.closest("[data-mail-obsidian]");
    if (obs) {
      apiPost("/api/actions/open-obsidian", { path: obs.dataset.mailObsidian });
      return;
    }
    const finder = e.target.closest("[data-mail-finder]");
    if (finder) {
      apiPost("/api/actions/reveal-finder", { path: finder.dataset.mailFinder });
    }
  });
}
