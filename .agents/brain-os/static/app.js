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
    clusters: [],
    stats: {},
    filterCat: "all",
    courseFilter: "all",
    showMail: false,
    showSystem: false,
    layoutMode: "force",
    search: "",
    searchMatches: [],
    searchIdx: 0,
    rafId: null,
    hovered: null,
    dragging: null,
    panning: false,
    panStartX: 0,
    panStartY: 0,
    camX: 0,
    camY: 0,
    zoom: 1,
    targetCamX: 0,
    targetCamY: 0,
    targetZoom: 1,
    animatingCam: false,
    autoFitted: false,
    ticks: 0,
    selectedId: null,
    localDepth: 0,
    pathMode: false,
    pathStartId: null,
    pathEndId: null,
    pathNodeIds: new Set(),
    pathOrder: [],
    pathEdgeKeys: new Set(),
    linkMode: false,
    linkSourceId: null,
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
  whatsapp: {
    status: null,
    availableGroups: [],
    pollTimer: null,
    busy: false,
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

async function apiDelete(url) {
  const res = await fetch(url, { method: "DELETE" });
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
  if ($("#cnt-whatsapp")) $("#cnt-whatsapp").textContent = c.whatsapp ?? 0;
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

  updateWhatsappSidebarDot(data.system?.whatsapp);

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
            <button class="btn btn-sm btn-schema-refresh action-schemas" data-update-schema="${escHtml(course.stem)}" type="button" title="Aggiorna Schema PDF di questo corso da slide, appunti e note">
              <svg class="sync-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>
            </button>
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

  const schemasRunning = jobs.some((j) => j.kind === "update-schemas" && j.status === "running");
  document.querySelectorAll(".action-schemas").forEach((btn) => {
    btn.classList.toggle("syncing", schemasRunning);
    btn.disabled = schemasRunning;
    const lbl = btn.querySelector("span");
    if (lbl) lbl.textContent = schemasRunning ? "Aggiorno schemi…" : "Aggiorna Schemi PDF";
  });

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
          } else if (state.currentView === "pdfs" || state.currentView === "courses") {
            loadCategoryItems(state.currentView, $("#listFilterInput")?.value || "");
          }
          const latest = (res.jobs || [])[0];
          if (latest && latest.status === "error") {
            toast(
              "Operazione AI fallita: " + (latest.error || latest.label),
              "error"
            );
            if (latest.needs_credentials) {
              openMoodleCredsModal(true);
            }
          } else {
            toast("Operazione AI completata nel Second Brain.", "success");
          }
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
  if (view !== "whatsapp") stopWhatsappPolling();
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  $("#sidebar").classList.remove("open");

  $("#view-dashboard").classList.toggle("active", view === "dashboard");
  $("#view-list").classList.toggle("active", !["dashboard", "review", "graph", "github", "mail", "whatsapp"].includes(view));
  $("#view-review").classList.toggle("active", view === "review");
  $("#view-graph").classList.toggle("active", view === "graph");
  $("#view-github")?.classList.toggle("active", view === "github");
  $("#view-mail")?.classList.toggle("active", view === "mail");
  $("#view-whatsapp")?.classList.toggle("active", view === "whatsapp");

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
  if (view === "whatsapp") {
    loadWhatsappView();
    return;
  }

  const [title, sub] = VIEW_LABELS[view] || [view, ""];
  $("#listTitle").textContent = title;
  $("#listSubtitle").textContent = sub;
  $("#listFilterInput").value = "";
  $("#listUpdateSchemasBtn")?.classList.toggle("hidden", view !== "courses" && view !== "pdfs");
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
  $("#drawerBody").innerHTML = `<iframe class="pdf-frame" src="/api/file?path=${encodeURIComponent(relPath)}&t=${Date.now()}"></iframe>`;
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

/* Moodle Sync, Credentials, Quick Note, Chat, Search */
function closeMoodleCredsModal() {
  $("#moodleCredsModal")?.classList.add("hidden");
  if ($("#mcPasswordInput")) $("#mcPasswordInput").value = "";
}

async function openMoodleCredsModal(fromSync = false) {
  const modal = $("#moodleCredsModal");
  if (!modal) return;
  modal.classList.remove("hidden");
  if ($("#mcPasswordInput")) $("#mcPasswordInput").value = "";
  const badge = $("#mcStatusBadge");
  const delBtn = $("#mcDeleteBtn");
  try {
    const status = await apiGet("/api/moodle/credentials");
    if (status.configured) {
      badge.textContent = `Configurate per ${status.username}`;
      badge.classList.add("configured");
      $("#mcUsernameInput").value = status.username || "";
      delBtn?.classList.remove("hidden");
    } else {
      badge.textContent = fromSync
        ? "Credenziali richieste per avviare Sync Moodle"
        : "Non configurate";
      badge.classList.remove("configured");
      delBtn?.classList.add("hidden");
    }
  } catch (err) {
    badge.textContent = `Errore lettura stato: ${err.message}`;
    badge.classList.remove("configured");
  }
  if ($("#mcUsernameInput").value.trim()) {
    $("#mcPasswordInput").focus();
  } else {
    $("#mcUsernameInput").focus();
  }
}

async function saveMoodleCredentialsAndMaybeSync(alsoSync) {
  const username = ($("#mcUsernameInput").value || "").trim();
  const password = $("#mcPasswordInput").value || "";
  if (!username || !password) {
    toast("Inserisci sia username che password LEARN IED.", "error");
    return;
  }
  await apiPost("/api/moodle/credentials", { username, password });
  closeMoodleCredsModal();
  toast("Credenziali LEARN IED salvate nel Portachiavi macOS.", "success");
  if (alsoSync) {
    await triggerMoodleSync();
  }
}

async function triggerMoodleSync() {
  try {
    const res = await apiPost("/api/actions/moodle-sync", {});
    if (res && res.needs_credentials) {
      toast(res.error || "Inserisci le credenziali LEARN IED.", "info");
      await openMoodleCredsModal(true);
      return;
    }
    toast("Sync Moodle IED avviato!", "success");
    refreshOverview();
  } catch (err) {
    toast(`Errore avvio Sync Moodle: ${err.message}`, "error");
  }
}

async function triggerMailSync() {
  try {
    await apiPost("/api/actions/mail-sync", {});
    toast("Sync Mail IED avviato!", "success");
    refreshOverview();
  } catch (err) {
    toast(`Errore avvio Sync Mail IED: ${err.message}`, "error");
  }
}

async function triggerUpdateSchemas(courseStem = "") {
  try {
    await apiPost("/api/actions/update-schemas", courseStem ? { course: courseStem } : {});
    toast(
      courseStem
        ? `Aggiornamento Schema PDF avviato per ${courseStem.replace("Corso - ", "")}…`
        : "Aggiornamento Schemi PDF di tutti i corsi avviato…",
      "info"
    );
    refreshOverview();
  } catch (err) {
    toast(`Errore aggiornamento Schemi PDF: ${err.message}`, "error");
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
  $("#topMoodleCredsBtn")?.addEventListener("click", () => openMoodleCredsModal(false));
  $("#qaMoodleBtn").addEventListener("click", triggerMoodleSync);
  $("#qaMailSyncBtn")?.addEventListener("click", triggerMailSync);
  $("#qaUpdateSchemasBtn")?.addEventListener("click", () => triggerUpdateSchemas(""));
  $("#coursesUpdateAllSchemasBtn")?.addEventListener("click", () => triggerUpdateSchemas(""));
  $("#listUpdateSchemasBtn")?.addEventListener("click", () => triggerUpdateSchemas(""));
  $("#mcCloseBtn")?.addEventListener("click", closeMoodleCredsModal);
  $("#mcCancelBtn")?.addEventListener("click", closeMoodleCredsModal);
  $("#moodleCredsModal")?.addEventListener("click", (e) => {
    if (e.target.id === "moodleCredsModal") closeMoodleCredsModal();
  });
  $("#mcSaveOnlyBtn")?.addEventListener("click", async () => {
    try {
      await saveMoodleCredentialsAndMaybeSync(false);
    } catch (err) {
      toast(`Errore salvataggio credenziali: ${err.message}`, "error");
    }
  });
  $("#moodleCredsForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await saveMoodleCredentialsAndMaybeSync(true);
    } catch (err) {
      toast(`Errore salvataggio credenziali: ${err.message}`, "error");
    }
  });
  $("#mcDeleteBtn")?.addEventListener("click", async () => {
    try {
      await apiDelete("/api/moodle/credentials");
      toast("Credenziali LEARN IED rimosse dal Portachiavi.", "success");
      await openMoodleCredsModal(false);
    } catch (err) {
      toast(`Errore rimozione credenziali: ${err.message}`, "error");
    }
  });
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
      closeMoodleCredsModal();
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

    const updateSchemaBtn = e.target.closest("[data-update-schema]");
    if (updateSchemaBtn) {
      triggerUpdateSchemas(updateSchemaBtn.dataset.updateSchema || "");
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
  initWhatsappControls();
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
      toast("Audit Lint Vault avviato!", "success");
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

/* Interactive Concept Graph 2.0 */
const GRAPH_CAT_LABELS = {
  courses: "Corso",
  atomic: "Nota Atomica",
  projects: "Progetto",
  areas: "MOC",
  lessons: "Lezione",
  handwritten: "Appunti a mano",
  sources: "Libro / Fonte",
  mail: "Mail IED",
  system: "Sistema",
};

function graphEdgeKey(a, b) {
  return a < b ? `${a}||${b}` : `${b}||${a}`;
}

function graphNodeColor(n) {
  if (state.graph.layoutMode === "srs") {
    if (n.category === "atomic") {
      const p = Number(n.padronanza ?? 0);
      if (n.due && p === 0) return "#f43f5e";
      if (p < 3) return "#f59e0b";
      return "#22c55e";
    }
    return "#64748b";
  }
  const cat = n.category;
  if (cat === "courses") return "#6366f1";
  if (cat === "atomic") return "#22c55e";
  if (cat === "projects") return "#f59e0b";
  if (cat === "areas") return "#ec4899";
  if (cat === "lessons" || cat === "handwritten") return "#38bdf8";
  if (cat === "sources") return "#a78bfa";
  if (cat === "mail") return "#fb7185";
  return "#94a3b8";
}

function populateGraphCourseFilter() {
  const sel = $("#graphCourseFilter");
  if (!sel) return;
  const prev = state.graph.courseFilter || "all";
  const opts = ['<option value="all">Tutti i corsi</option>'];
  for (const c of state.graph.clusters || []) {
    opts.push(`<option value="${escHtml(c.id)}">${escHtml(c.label)} (${c.node_count ?? 0})</option>`);
  }
  opts.push('<option value="trasversale">Trasversali / Generali</option>');
  sel.innerHTML = opts.join("");
  if ([...sel.options].some((o) => o.value === prev)) {
    sel.value = prev;
  } else {
    sel.value = "all";
    state.graph.courseFilter = "all";
  }
}

function computeClusterAnchors() {
  const clusters = state.graph.clusters || [];
  const anchors = new Map();
  const count = Math.max(1, clusters.length);
  const radius = count <= 2 ? 210 : 270;
  clusters.forEach((c, idx) => {
    const ang = -Math.PI / 2 + (idx / count) * Math.PI * 2;
    anchors.set(c.id, {
      x: Math.cos(ang) * radius,
      y: Math.sin(ang) * radius,
      label: c.short_label || c.label,
      color: c.color || "#6366f1",
    });
  });
  anchors.set("trasversale", { x: 0, y: 0, label: "Trasversale", color: "#94a3b8" });
  return anchors;
}

function getVisibleGraph() {
  const g = state.graph;
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  const noiseAllowed = (n) => {
    if ((n.category === "mail" || n.category === "whatsapp") && !g.showMail) return false;
    if (n.category === "system" && !g.showSystem) return false;
    return true;
  };

  let visSet = new Set();
  if (g.selectedId && byId.has(g.selectedId) && g.localDepth > 0) {
    const adjAll = new Map();
    for (const e of g.edges) {
      const na = byId.get(e.source);
      const nb = byId.get(e.target);
      if (!na || !nb || !noiseAllowed(na) || !noiseAllowed(nb)) continue;
      if (!adjAll.has(e.source)) adjAll.set(e.source, []);
      if (!adjAll.has(e.target)) adjAll.set(e.target, []);
      adjAll.get(e.source).push(e.target);
      adjAll.get(e.target).push(e.source);
    }
    const q = [[g.selectedId, 0]];
    visSet.add(g.selectedId);
    while (q.length > 0) {
      const [cur, depth] = q.shift();
      if (depth >= g.localDepth) continue;
      for (const nb of adjAll.get(cur) || []) {
        if (!visSet.has(nb)) {
          visSet.add(nb);
          q.push([nb, depth + 1]);
        }
      }
    }
  } else {
    const fc = g.filterCat;
    const cf = g.courseFilter;
    for (const n of g.nodes) {
      if (!noiseAllowed(n)) continue;
      if (cf !== "all") {
        const belongs = n.course_id === cf || (Array.isArray(n.courses) && n.courses.includes(cf));
        if (!belongs) continue;
      }
      if (fc !== "all") {
        if (fc === "lessons") {
          if (n.category !== "lessons" && n.category !== "handwritten") continue;
        } else if (n.category !== fc) {
          continue;
        }
      }
      visSet.add(n.id);
    }
    if (g.selectedId && byId.has(g.selectedId) && noiseAllowed(byId.get(g.selectedId))) {
      visSet.add(g.selectedId);
    }
    for (const pid of g.pathNodeIds || []) {
      if (byId.has(pid)) visSet.add(pid);
    }
  }

  const nodes = g.nodes.filter((n) => visSet.has(n.id));
  const edges = g.edges.filter((e) => visSet.has(e.source) && visSet.has(e.target));
  const adj = new Map();
  for (const n of nodes) adj.set(n.id, new Set());
  for (const e of edges) {
    adj.get(e.source)?.add(e.target);
    adj.get(e.target)?.add(e.source);
  }
  return { nodes, edges, visSet, adj, byId };
}

function updateGraphMetaBanner() {
  const g = state.graph;
  const { nodes, edges } = getVisibleGraph();
  const s = g.stats || {};
  const meta = $("#graphMetaLabel");
  if (meta) {
    const hiddenNoise = (!g.showMail ? (s.mail_nodes || 0) : 0) + (!g.showSystem ? (s.system_nodes || 0) : 0);
    const extra = hiddenNoise > 0 ? ` (${hiddenNoise} Mail/Sistema nascoste)` : "";
    const bridges = s.cross_course_edges ? ` · ${s.cross_course_edges} ponti tra corsi` : "";
    meta.textContent = `${nodes.length} nodi visibili · ${edges.length} collegamenti${bridges}${extra}`;
  }

  const banner = $("#graphModeBanner");
  const bannerTxt = $("#graphModeBannerText");
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  if (banner && bannerTxt) {
    if (g.linkMode && g.linkSourceId) {
      const src = byId.get(g.linkSourceId);
      bannerTxt.textContent = `Collega "${src?.label || "nota"}" — clicca un nodo sul grafo o sceglilo nel pannello`;
      banner.classList.remove("hidden");
    } else if (g.pathMode) {
      if (!g.pathStartId) {
        bannerTxt.textContent = "Percorso A→B: clicca il nodo di partenza (A)";
      } else {
        const startN = byId.get(g.pathStartId);
        bannerTxt.textContent = `Partenza: "${startN?.label || "A"}" — ora clicca il nodo di arrivo (B)`;
      }
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  $("#graphPathModeBtn")?.classList.toggle("active", g.pathMode);
  $("#graphToggleMail")?.classList.toggle("active", g.showMail);
  $("#graphToggleMail")?.setAttribute("aria-pressed", String(g.showMail));
  $("#graphToggleSystem")?.classList.toggle("active", g.showSystem);
  $("#graphToggleSystem")?.setAttribute("aria-pressed", String(g.showSystem));
  $("#graphSrsLegend")?.classList.toggle("hidden", g.layoutMode !== "srs");
}

function updateGraphSearchMatches() {
  const sq = state.graph.search.trim().toLowerCase();
  const { nodes } = getVisibleGraph();
  if (!sq) {
    state.graph.searchMatches = [];
    state.graph.searchIdx = 0;
    const cnt = $("#graphSearchCount");
    if (cnt) cnt.classList.add("hidden");
    return;
  }
  const matches = nodes.filter(
    (n) => n.label.toLowerCase().includes(sq) || (n.course_label || "").toLowerCase().includes(sq)
  );
  state.graph.searchMatches = matches.map((n) => n.id);
  if (state.graph.searchIdx >= matches.length) state.graph.searchIdx = 0;
  const cnt = $("#graphSearchCount");
  if (cnt) {
    cnt.textContent = `${matches.length}`;
    cnt.classList.remove("hidden");
  }
}

function updateZoomHudLabel() {
  const lbl = $("#graphZoomLabel");
  if (lbl) lbl.textContent = `${Math.round(state.graph.zoom * 100)}%`;
}

function animateCameraTo(camX, camY, zoom) {
  state.graph.targetCamX = camX;
  state.graph.targetCamY = camY;
  state.graph.targetZoom = Math.max(0.32, Math.min(3.4, zoom));
  state.graph.animatingCam = true;
}

function fitGraphToView(subsetIds = null, immediate = false) {
  const wrap = $("#graphCanvasWrap");
  if (!wrap) return;
  const rect = wrap.getBoundingClientRect();
  if (rect.width < 40 || rect.height < 40) return;

  const { nodes } = getVisibleGraph();
  const pool = subsetIds && subsetIds.length
    ? nodes.filter((n) => subsetIds.includes(n.id))
    : nodes;
  if (!pool.length) {
    animateCameraTo(0, 0, 1);
    return;
  }

  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const n of pool) {
    if (n.x < minX) minX = n.x;
    if (n.x > maxX) maxX = n.x;
    if (n.y < minY) minY = n.y;
    if (n.y > maxY) maxY = n.y;
  }
  const spanX = Math.max(180, maxX - minX + 120);
  const spanY = Math.max(160, maxY - minY + 110);
  const zoom = Math.max(0.42, Math.min(1.55, Math.min((rect.width * 0.84) / spanX, (rect.height * 0.82) / spanY)));
  const cx = -(minX + maxX) / 2;
  const cy = -(minY + maxY) / 2;
  if (immediate) {
    state.graph.camX = cx;
    state.graph.camY = cy;
    state.graph.zoom = zoom;
    state.graph.targetCamX = cx;
    state.graph.targetCamY = cy;
    state.graph.targetZoom = zoom;
    state.graph.animatingCam = false;
    updateZoomHudLabel();
  } else {
    animateCameraTo(cx, cy, zoom);
  }
}

function focusNodeInCamera(nodeId) {
  const n = state.graph.nodes.find((item) => item.id === nodeId);
  if (!n) return;
  const targetZ = Math.max(state.graph.zoom, 1.15);
  animateCameraTo(-n.x, -n.y, targetZ);
}

function computeShortestPath(startId, endId) {
  if (!startId || !endId || startId === endId) return null;
  const g = state.graph;
  const byId = new Map(g.nodes.map((n) => [n.id, n]));
  const allow = (n) => {
    if (!n) return false;
    if (n.category === "mail" && !g.showMail) return false;
    if (n.category === "system" && !g.showSystem) return false;
    return true;
  };
  const adj = new Map();
  for (const e of g.edges) {
    if (!allow(byId.get(e.source)) || !allow(byId.get(e.target))) continue;
    if (!adj.has(e.source)) adj.set(e.source, []);
    if (!adj.has(e.target)) adj.set(e.target, []);
    adj.get(e.source).push(e.target);
    adj.get(e.target).push(e.source);
  }
  const queue = [startId];
  const parent = new Map([[startId, null]]);
  while (queue.length > 0) {
    const cur = queue.shift();
    if (cur === endId) break;
    for (const nb of adj.get(cur) || []) {
      if (!parent.has(nb)) {
        parent.set(nb, cur);
        queue.push(nb);
      }
    }
  }
  if (!parent.has(endId)) return null;
  const order = [];
  let cur = endId;
  while (cur) {
    order.push(cur);
    cur = parent.get(cur);
  }
  order.reverse();
  return order;
}

function clearGraphPath() {
  state.graph.pathMode = false;
  state.graph.pathStartId = null;
  state.graph.pathEndId = null;
  state.graph.pathNodeIds = new Set();
  state.graph.pathOrder = [];
  state.graph.pathEdgeKeys = new Set();
  updateGraphMetaBanner();
  renderGraphInspector();
}

function cancelGraphLinkMode() {
  state.graph.linkMode = false;
  state.graph.linkSourceId = null;
  $("#graphLinkPicker")?.classList.add("hidden");
  updateGraphMetaBanner();
}

function selectGraphNode(nodeId, centerCam = false) {
  state.graph.selectedId = nodeId || null;
  if (!nodeId) {
    state.graph.localDepth = 0;
  }
  renderGraphInspector();
  updateGraphMetaBanner();
  if (centerCam && nodeId) {
    focusNodeInCamera(nodeId);
  }
}

function renderLinkPickerOptions() {
  const box = $("#graphLinkOptions");
  const srcId = state.graph.linkSourceId || state.graph.selectedId;
  if (!box || !srcId) return;
  const q = ($("#graphLinkSearch")?.value || "").trim().toLowerCase();
  const neighbors = new Set();
  for (const e of state.graph.edges) {
    if (e.source === srcId) neighbors.add(e.target);
    if (e.target === srcId) neighbors.add(e.source);
  }
  const candidates = state.graph.nodes
    .filter((n) => {
      if (n.id === srcId || n.is_noise || neighbors.has(n.id)) return false;
      if (!q) return true;
      return n.label.toLowerCase().includes(q) || (n.course_label || "").toLowerCase().includes(q);
    })
    .slice(0, 14);

  if (!candidates.length) {
    box.innerHTML = `<div class="panel-sub">Nessun altro nodo trovato.</div>`;
    return;
  }
  box.innerHTML = candidates
    .map(
      (n) => `
      <button class="graph-neighbor-item" data-link-target="${escHtml(n.id)}" type="button">
        <span class="graph-neighbor-main">
          <span class="gdot" style="background:${graphNodeColor(n)}"></span>
          <span class="graph-neighbor-title">${escHtml(n.label)}</span>
        </span>
        <span class="pill-mini">${escHtml(n.course_label || GRAPH_CAT_LABELS[n.category] || "")}</span>
      </button>
    `
    )
    .join("");
}

async function linkGraphNodes(sourceId, targetId) {
  if (!sourceId || !targetId || sourceId === targetId) return;
  try {
    const res = await apiPost("/api/graph/link", {
      source_path: sourceId,
      target_path: targetId,
    });
    if (res.already_linked) {
      toast("Le due note sono già collegate.", "info");
    } else {
      toast(`Collegamento bidirezionale creato: ${res.source_stem} ↔ ${res.target_stem}`, "success");
    }
    if (res.graph) {
      applyGraphPayload(res.graph, true);
    }
    cancelGraphLinkMode();
    selectGraphNode(sourceId, false);
    refreshOverview();
  } catch (err) {
    toast(`Errore collegamento: ${err.message}`, "error");
  }
}

function renderGraphInspector() {
  const ws = $("#graphWorkspace");
  const insp = $("#graphInspector");
  if (!ws || !insp) return;

  const node = state.graph.nodes.find((n) => n.id === state.graph.selectedId);
  const hasPath = (state.graph.pathOrder || []).length >= 2;
  if (!node && !hasPath) {
    ws.classList.remove("has-inspector");
    insp.classList.add("hidden");
    return;
  }

  ws.classList.add("has-inspector");
  insp.classList.remove("hidden");

  const activeNode = node || state.graph.nodes.find((n) => n.id === state.graph.pathOrder[0]);
  if (!activeNode) return;

  const badges = [];
  badges.push(`<span class="insp-badge"><span class="gdot" style="background:${graphNodeColor(activeNode)}"></span>${escHtml(GRAPH_CAT_LABELS[activeNode.category] || activeNode.category)}</span>`);
  if (activeNode.course_label) {
    badges.push(`<span class="insp-badge">${escHtml(activeNode.course_label)}</span>`);
  }
  if (activeNode.is_bridge) {
    badges.push(`<span class="insp-badge bridge">Ponte tra corsi</span>`);
  }
  $("#graphInspBadges").innerHTML = badges.join("");
  $("#graphInspTitle").textContent = activeNode.label;
  $("#graphInspExcerpt").textContent = activeNode.excerpt || "Nessuna anteprima testuale disponibile.";

  const srsBox = $("#graphInspSrs");
  if (srsBox) {
    if (activeNode.category === "atomic") {
      const p = Number(activeNode.padronanza ?? 0);
      const pct = Math.min(100, Math.round((p / 5) * 100));
      const color = p >= 3 ? "var(--green)" : p > 0 ? "var(--amber)" : "var(--rose)";
      const dueTxt = activeNode.due ? " · Da ripassare oggi" : activeNode.prossimo_ripasso ? ` · Prossimo: ${activeNode.prossimo_ripasso}` : "";
      srsBox.innerHTML = `
        <div>Padronanza SRS: <strong>${p}/5</strong>${escHtml(dueTxt)}</div>
        <div class="insp-srs-bar"><span style="width:${pct}%;background:${color}"></span></div>
      `;
      srsBox.classList.remove("hidden");
    } else {
      srsBox.classList.add("hidden");
    }
  }

  document.querySelectorAll("#graphFocusTabs [data-gfocus]").forEach((btn) => {
    btn.classList.toggle("active", Number(btn.dataset.gfocus) === Number(state.graph.localDepth));
  });

  const linkDisable = activeNode.is_noise;
  const linkBtn = $("#graphInspLinkBtn");
  if (linkBtn) {
    linkBtn.disabled = linkDisable;
    linkBtn.title = linkDisable ? "Non disponibile per Mail IED o note di sistema" : "Crea [[wikilink]] bidirezionale";
  }

  const pathCard = $("#graphPathCard");
  if (pathCard) {
    if (hasPath) {
      const byId = new Map(state.graph.nodes.map((n) => [n.id, n]));
      const hops = state.graph.pathOrder.length - 1;
      $("#graphPathTitle").textContent = `Percorso concettuale (${hops} passaggi)`;
      $("#graphPathChain").innerHTML = state.graph.pathOrder
        .map((pid, idx) => {
          const pn = byId.get(pid);
          const sep = idx > 0 ? '<span class="muted">→</span>' : "";
          return `${sep}<button class="path-node-btn" data-nav-node="${escHtml(pid)}" type="button">${escHtml(pn?.label || pid)}</button>`;
        })
        .join("");
      pathCard.classList.remove("hidden");
    } else {
      pathCard.classList.add("hidden");
    }
  }

  const byId = new Map(state.graph.nodes.map((n) => [n.id, n]));
  const neighbors = [];
  for (const e of state.graph.edges) {
    if (e.source === activeNode.id && byId.has(e.target)) {
      neighbors.push({ node: byId.get(e.target), cross: e.cross_course });
    } else if (e.target === activeNode.id && byId.has(e.source)) {
      neighbors.push({ node: byId.get(e.source), cross: e.cross_course });
    }
  }
  neighbors.sort((a, b) => Number(b.cross) - Number(a.cross) || (b.node.degree - a.node.degree));
  $("#graphNeighborTitle").textContent = `Collegamenti diretti (${neighbors.length})`;
  const listEl = $("#graphNeighborList");
  if (!neighbors.length) {
    listEl.innerHTML = `<div class="panel-sub">Nessun collegamento diretto trovato.</div>`;
  } else {
    listEl.innerHTML = neighbors
      .map(
        ({ node: nb, cross }) => `
        <button class="graph-neighbor-item" data-nav-node="${escHtml(nb.id)}" type="button">
          <span class="graph-neighbor-main">
            <span class="gdot" style="background:${graphNodeColor(nb)}"></span>
            <span class="graph-neighbor-title">${escHtml(nb.label)}</span>
          </span>
          <span class="pill-mini">${cross ? "Ponte" : escHtml(GRAPH_CAT_LABELS[nb.category] || "")}</span>
        </button>
      `
      )
      .join("");
  }

  if (state.graph.linkMode) {
    $("#graphLinkPicker")?.classList.remove("hidden");
    renderLinkPickerOptions();
  }
}

function applyGraphPayload(data, preservePositions = false) {
  const prevPos = new Map(state.graph.nodes.map((n) => [n.id, { x: n.x, y: n.y, vx: n.vx, vy: n.vy }]));
  const clusters = data.clusters || [];
  const anchors = new Map();
  const count = Math.max(1, clusters.length);
  clusters.forEach((c, idx) => {
    const ang = -Math.PI / 2 + (idx / count) * Math.PI * 2;
    anchors.set(c.id, { x: Math.cos(ang) * 200, y: Math.sin(ang) * 200 });
  });

  state.graph.clusters = clusters;
  state.graph.stats = data.stats || {};
  state.graph.edges = data.edges || [];
  state.graph.nodes = (data.nodes || []).map((n, i, arr) => {
    const old = preservePositions ? prevPos.get(n.id) : null;
    if (old) {
      return { ...n, x: old.x, y: old.y, vx: old.vx, vy: old.vy };
    }
    const anchor = anchors.get(n.course_id);
    const ang = (i / Math.max(1, arr.length)) * Math.PI * 2;
    const rad = anchor ? 65 + (i % 4) * 26 : 110 + (i % 4) * 38;
    return {
      ...n,
      x: (anchor ? anchor.x : 0) + Math.cos(ang) * rad,
      y: (anchor ? anchor.y : 0) + Math.sin(ang) * rad,
      vx: 0,
      vy: 0,
    };
  });

  populateGraphCourseFilter();
  if (!preservePositions) {
    state.graph.ticks = 0;
    state.graph.autoFitted = false;
  }
  updateGraphSearchMatches();
  updateGraphMetaBanner();
  renderGraphInspector();
}

async function loadConceptGraph() {
  try {
    const data = await apiGet("/api/graph");
    applyGraphPayload(data, false);
    startGraphSimulation();
  } catch (err) {
    toast(`Errore grafo: ${err.message}`, "error");
  }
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

  const step = () => {
    if (state.currentView !== "graph") return;
    const g = state.graph;
    const rect = wrap.getBoundingClientRect();
    if (Math.floor(rect.width * (window.devicePixelRatio || 1)) !== canvas.width ||
        Math.floor(rect.height * (window.devicePixelRatio || 1)) !== canvas.height) {
      resize();
    }

    const { nodes, edges, visSet, adj, byId } = getVisibleGraph();
    const anchors = computeClusterAnchors();

    if (g.ticks < 240 || g.dragging) {
      g.ticks += 1;
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        if (g.layoutMode === "cluster") {
          const anc = anchors.get(a.course_id) || { x: 0, y: 0 };
          a.vx += (anc.x - a.x) * 0.014;
          a.vy += (anc.y - a.y) * 0.014;
        } else {
          a.vx += -a.x * 0.0012;
          a.vy += -a.y * 0.0012;
        }
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dx = b.x - a.x || 0.5;
          const dy = b.y - a.y || 0.5;
          const d2 = Math.max(120, dx * dx + dy * dy);
          const f = 4800 / d2;
          const dist = Math.sqrt(d2);
          const fx = (f * dx) / dist;
          const fy = (f * dy) / dist;
          a.vx -= fx;
          a.vy -= fy;
          b.vx += fx;
          b.vy += fy;
        }
      }
      for (const e of edges) {
        const a = byId.get(e.source);
        const b = byId.get(e.target);
        if (!a || !b) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy));
        const targetDist = g.layoutMode === "cluster" && e.cross_course ? 230 : 145;
        const k = e.cross_course && g.layoutMode === "cluster" ? 0.005 : 0.013;
        const force = (dist - targetDist) * k;
        const fx = (force * dx) / dist;
        const fy = (force * dy) / dist;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
      for (const n of nodes) {
        if (g.dragging === n) continue;
        n.vx *= 0.82;
        n.vy *= 0.82;
        n.x += n.vx;
        n.y += n.vy;
      }
      if (!g.autoFitted && g.ticks >= 110) {
        g.autoFitted = true;
        fitGraphToView(null, false);
      }
    }

    if (g.animatingCam) {
      g.camX += (g.targetCamX - g.camX) * 0.16;
      g.camY += (g.targetCamY - g.camY) * 0.16;
      g.zoom += (g.targetZoom - g.zoom) * 0.16;
      updateZoomHudLabel();
      if (
        Math.abs(g.targetCamX - g.camX) < 0.4 &&
        Math.abs(g.targetCamY - g.camY) < 0.4 &&
        Math.abs(g.targetZoom - g.zoom) < 0.003
      ) {
        g.camX = g.targetCamX;
        g.camY = g.targetCamY;
        g.zoom = g.targetZoom;
        g.animatingCam = false;
      }
    }

    const cx = rect.width / 2;
    const cy = rect.height / 2;
    const toScreen = (wx, wy) => ({
      sx: cx + (wx + g.camX) * g.zoom,
      sy: cy + (wy + g.camY) * g.zoom,
    });

    ctx.clearRect(0, 0, rect.width, rect.height);
    const isLight = document.documentElement.getAttribute("data-theme") === "light";

    // Cluster halos & headings
    if (g.layoutMode === "cluster") {
      const grouped = new Map();
      for (const n of nodes) {
        if (!grouped.has(n.course_id)) grouped.set(n.course_id, []);
        grouped.get(n.course_id).push(n);
      }
      for (const [cid, groupNodes] of grouped.entries()) {
        if (!groupNodes.length) continue;
        let gx = 0, gy = 0;
        for (const gn of groupNodes) {
          gx += gn.x;
          gy += gn.y;
        }
        gx /= groupNodes.length;
        gy /= groupNodes.length;
        let maxR = 64;
        for (const gn of groupNodes) {
          maxR = Math.max(maxR, Math.hypot(gn.x - gx, gn.y - gy) + 34);
        }
        const anc = anchors.get(cid) || { label: cid, color: "#6366f1" };
        const centerScr = toScreen(gx, gy);
        const scrR = maxR * g.zoom;
        ctx.save();
        ctx.beginPath();
        ctx.arc(centerScr.sx, centerScr.sy, scrR, 0, Math.PI * 2);
        ctx.fillStyle = isLight ? "rgba(99, 102, 241, 0.05)" : "rgba(148, 163, 184, 0.05)";
        ctx.fill();
        ctx.strokeStyle = isLight ? "rgba(100, 116, 139, 0.16)" : "rgba(148, 163, 184, 0.15)";
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.font = "700 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
        ctx.fillStyle = anc.color;
        ctx.textAlign = "center";
        ctx.fillText(anc.label.toUpperCase(), centerScr.sx, Math.max(16, centerScr.sy - scrR - 6));
        ctx.restore();
      }
    }

    const focusNodeId = g.hovered?.id || g.selectedId;
    const focusNeighbors = focusNodeId ? adj.get(focusNodeId) || new Set() : new Set();
    const hasPath = (g.pathEdgeKeys?.size || 0) > 0;
    const matchSet = new Set(g.searchMatches || []);

    // Draw edges
    for (const e of edges) {
      const a = byId.get(e.source);
      const b = byId.get(e.target);
      if (!a || !b) continue;
      const p1 = toScreen(a.x, a.y);
      const p2 = toScreen(b.x, b.y);
      const eKey = graphEdgeKey(a.id, b.id);
      const isPathEdge = g.pathEdgeKeys.has(eKey);
      const isFocusEdge = focusNodeId && (a.id === focusNodeId || b.id === focusNodeId);

      ctx.save();
      ctx.beginPath();
      ctx.moveTo(p1.sx, p1.sy);
      ctx.lineTo(p2.sx, p2.sy);
      if (isPathEdge) {
        ctx.strokeStyle = "#fbbf24";
        ctx.lineWidth = 3.2;
      } else if (isFocusEdge) {
        ctx.strokeStyle = e.cross_course ? "#fbbf24" : "#818cf8";
        ctx.lineWidth = 1.9;
      } else if (focusNodeId || hasPath) {
        ctx.strokeStyle = isLight ? "rgba(100,116,139,0.08)" : "rgba(148,163,184,0.07)";
        ctx.lineWidth = 1;
      } else if (e.cross_course) {
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = isLight ? "rgba(217,119,6,0.36)" : "rgba(251,191,36,0.30)";
        ctx.lineWidth = 1.3;
      } else {
        ctx.strokeStyle = isLight ? "rgba(100,116,139,0.22)" : "rgba(148,163,184,0.16)";
        ctx.lineWidth = 1;
      }
      ctx.stroke();
      ctx.restore();
    }

    // Draw nodes & collect label candidates
    const labelCandidates = [];
    const pathOrderMap = new Map((g.pathOrder || []).map((pid, idx) => [pid, idx + 1]));

    for (const n of nodes) {
      const { sx, sy } = toScreen(n.x, n.y);
      if (sx < -40 || sx > rect.width + 40 || sy < -40 || sy > rect.height + 40) continue;

      const visDeg = adj.get(n.id)?.size ?? n.degree ?? 0;
      const baseR = 4.5 + Math.min(7.5, Math.sqrt(visDeg) * 1.8);
      const isSel = g.selectedId === n.id;
      const isHov = g.hovered?.id === n.id;
      const isPath = g.pathNodeIds.has(n.id);
      const isMatch = matchSet.has(n.id);
      const isNeighbor = focusNeighbors.has(n.id);
      const isLinkSrc = g.linkMode && g.linkSourceId === n.id;
      const r = (isSel || isHov || isPath || isMatch ? baseR + 2.4 : baseR) * Math.min(1.35, Math.max(0.75, Math.sqrt(g.zoom)));

      let alpha = 0.95;
      if (matchSet.size > 0 && !isMatch && !isHov && !isSel) {
        alpha = 0.22;
      } else if (hasPath && !isPath && !isHov && !isSel) {
        alpha = 0.25;
      } else if (focusNodeId && !isSel && !isHov && !isNeighbor && !isPath) {
        alpha = 0.28;
      }

      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.arc(sx, sy, r, 0, Math.PI * 2);
      ctx.fillStyle = graphNodeColor(n);
      ctx.fill();

      if (isSel || isHov || isPath || isMatch || isLinkSrc || n.is_bridge) {
        ctx.globalAlpha = 1;
        ctx.beginPath();
        ctx.arc(sx, sy, r + 2.5, 0, Math.PI * 2);
        ctx.lineWidth = isPath || isSel ? 2.2 : 1.4;
        ctx.strokeStyle = isLinkSrc
          ? "#22c55e"
          : isPath
          ? "#fbbf24"
          : isSel
          ? "#ffffff"
          : isMatch || isHov
          ? "#818cf8"
          : "rgba(251, 191, 36, 0.55)";
        ctx.stroke();
      }

      const stepNum = pathOrderMap.get(n.id);
      if (stepNum) {
        ctx.globalAlpha = 1;
        ctx.font = "700 9.5px -apple-system, BlinkMacSystemFont, sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = "#0a0e17";
        ctx.fillText(String(stepNum), sx, sy + 3.2);
      }
      ctx.restore();

      const isHub = n.category === "courses" || n.category === "areas" || n.category === "projects";
      let priority = 0;
      if (isSel || isHov || isPath || isMatch) priority = 3;
      else if (isNeighbor || isHub) priority = 2;
      else if (g.zoom >= 1.1 || (g.filterCat !== "all" && nodes.length <= 28) || g.localDepth > 0) priority = 1;

      if (priority > 0) {
        labelCandidates.push({ n, sx, sy, r, priority, visDeg, isSel, isHov, isPath, isMatch });
      }
    }

    // Anti-overlap label rendering
    labelCandidates.sort((a, b) => b.priority - a.priority || b.visDeg - a.visDeg);
    const placedBoxes = [];
    ctx.font = "600 11px -apple-system, BlinkMacSystemFont, sans-serif";
    for (const item of labelCandidates) {
      const label = item.n.label.slice(0, 32) + (item.n.label.length > 32 ? "…" : "");
      const tw = ctx.measureText(label).width;
      const tx = item.sx + item.r + 6;
      const ty = item.sy + 3.5;
      const box = { l: tx - 4, t: ty - 11, r: tx + tw + 4, b: ty + 4 };
      if (box.r > rect.width - 4 || box.t < 4 || box.b > rect.height - 4) continue;

      if (item.priority < 3) {
        const overlaps = placedBoxes.some(
          (b) => !(box.r < b.l || box.l > b.r || box.b < b.t || box.t > b.b)
        );
        if (overlaps) continue;
      }
      placedBoxes.push(box);

      ctx.fillStyle = isLight ? "rgba(255,255,255,0.86)" : "rgba(10,14,23,0.84)";
      ctx.fillRect(box.l, box.t, box.r - box.l, box.b - box.t);
      ctx.fillStyle = item.isPath
        ? "#fbbf24"
        : item.isHov || item.isSel || item.isMatch
        ? "#818cf8"
        : isLight
        ? "#0f172a"
        : "#e2e8f0";
      ctx.fillText(label, tx, ty);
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

  $("#graphModeTabs")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-gmode]");
    if (!btn) return;
    const mode = btn.dataset.gmode;
    if (state.graph.layoutMode === mode) return;
    state.graph.layoutMode = mode;
    document.querySelectorAll("#graphModeTabs [data-gmode]").forEach((b) => {
      b.classList.toggle("active", b === btn);
    });
    if (mode === "force" || mode === "cluster") {
      state.graph.ticks = 0;
      state.graph.autoFitted = false;
    }
    updateGraphMetaBanner();
    renderGraphInspector();
  });

  $("#graphCourseFilter")?.addEventListener("change", (e) => {
    state.graph.courseFilter = e.target.value;
    updateGraphSearchMatches();
    updateGraphMetaBanner();
    fitGraphToView(null, false);
  });

  $("#graphLegend")?.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-gcat]");
    if (!chip) return;
    state.graph.filterCat = chip.dataset.gcat;
    $("#graphLegend").querySelectorAll("[data-gcat]").forEach((c) => {
      c.classList.toggle("active", c === chip);
    });
    updateGraphSearchMatches();
    updateGraphMetaBanner();
  });

  $("#graphToggleMail")?.addEventListener("click", () => {
    state.graph.showMail = !state.graph.showMail;
    updateGraphSearchMatches();
    updateGraphMetaBanner();
  });

  $("#graphToggleSystem")?.addEventListener("click", () => {
    state.graph.showSystem = !state.graph.showSystem;
    updateGraphSearchMatches();
    updateGraphMetaBanner();
  });

  $("#graphSearchInput")?.addEventListener("input", (e) => {
    state.graph.search = e.target.value;
    state.graph.searchIdx = 0;
    updateGraphSearchMatches();
  });

  $("#graphSearchInput")?.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const matches = state.graph.searchMatches || [];
    if (!matches.length) {
      toast("Nessun nodo corrispondente nella vista corrente.", "info");
      return;
    }
    const targetId = matches[state.graph.searchIdx % matches.length];
    state.graph.searchIdx = (state.graph.searchIdx + 1) % matches.length;
    selectGraphNode(targetId, true);
  });

  $("#graphZoomInBtn")?.addEventListener("click", () => {
    animateCameraTo(state.graph.camX, state.graph.camY, state.graph.zoom * 1.25);
  });
  $("#graphZoomOutBtn")?.addEventListener("click", () => {
    animateCameraTo(state.graph.camX, state.graph.camY, state.graph.zoom / 1.25);
  });
  $("#graphResetBtn")?.addEventListener("click", () => {
    fitGraphToView(null, false);
  });

  $("#graphPathModeBtn")?.addEventListener("click", () => {
    cancelGraphLinkMode();
    if (state.graph.pathMode) {
      clearGraphPath();
      return;
    }
    state.graph.pathMode = true;
    state.graph.pathStartId = null;
    state.graph.pathEndId = null;
    state.graph.pathNodeIds = new Set();
    state.graph.pathOrder = [];
    state.graph.pathEdgeKeys = new Set();
    updateGraphMetaBanner();
  });

  $("#graphModeBannerCancel")?.addEventListener("click", () => {
    cancelGraphLinkMode();
    clearGraphPath();
  });

  $("#graphBridgesBtn")?.addEventListener("click", async () => {
    const btn = $("#graphBridgesBtn");
    if (btn) btn.disabled = true;
    try {
      const res = await apiPost("/api/actions/graph-bridges", {});
      toast("Ricerca Ponti AI avviata: controlla la Dashboard per i suggerimenti.", "success");
      const jobsRes = await apiGet("/api/jobs");
      renderJobsFeed(jobsRes.jobs || []);
      manageJobPolling(jobsRes.jobs || []);
      if (res.job?.status === "error") {
        toast(res.job.error || "Errore Ponti AI", "error");
      }
    } catch (err) {
      toast(`Errore Ponti AI: ${err.message}`, "error");
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  // Inspector controls
  $("#graphInspectorClose")?.addEventListener("click", () => {
    cancelGraphLinkMode();
    selectGraphNode(null, false);
    if (!state.graph.pathOrder.length) {
      $("#graphWorkspace")?.classList.remove("has-inspector");
      $("#graphInspector")?.classList.add("hidden");
    }
  });

  $("#graphFocusTabs")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-gfocus]");
    if (!btn) return;
    state.graph.localDepth = Number(btn.dataset.gfocus) || 0;
    renderGraphInspector();
    updateGraphMetaBanner();
    fitGraphToView(null, false);
  });

  $("#graphInspOpenBtn")?.addEventListener("click", () => {
    if (state.graph.selectedId) openNoteDrawer(state.graph.selectedId);
  });

  $("#graphInspObsidianBtn")?.addEventListener("click", () => {
    if (state.graph.selectedId) apiPost("/api/actions/open-obsidian", { path: state.graph.selectedId });
  });

  $("#graphInspPathBtn")?.addEventListener("click", () => {
    if (!state.graph.selectedId) return;
    cancelGraphLinkMode();
    state.graph.pathMode = true;
    state.graph.pathStartId = state.graph.selectedId;
    state.graph.pathEndId = null;
    state.graph.pathNodeIds = new Set([state.graph.selectedId]);
    state.graph.pathOrder = [];
    state.graph.pathEdgeKeys = new Set();
    updateGraphMetaBanner();
  });

  $("#graphInspLinkBtn")?.addEventListener("click", () => {
    if (!state.graph.selectedId) return;
    clearGraphPath();
    if (state.graph.linkMode) {
      cancelGraphLinkMode();
      return;
    }
    state.graph.linkMode = true;
    state.graph.linkSourceId = state.graph.selectedId;
    if ($("#graphLinkSearch")) $("#graphLinkSearch").value = "";
    $("#graphLinkPicker")?.classList.remove("hidden");
    renderLinkPickerOptions();
    updateGraphMetaBanner();
  });

  $("#graphLinkSearch")?.addEventListener("input", renderLinkPickerOptions);

  $("#graphLinkOptions")?.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-link-target]");
    if (!btn) return;
    const srcId = state.graph.linkSourceId || state.graph.selectedId;
    linkGraphNodes(srcId, btn.dataset.linkTarget);
  });

  $("#graphPathClearBtn")?.addEventListener("click", clearGraphPath);

  $("#graphInspector")?.addEventListener("click", (e) => {
    const navBtn = e.target.closest("[data-nav-node]");
    if (!navBtn) return;
    selectGraphNode(navBtn.dataset.navNode, true);
  });

  const canvas = $("#graphCanvas");
  const wrap = $("#graphCanvasWrap");
  const tooltip = $("#graphTooltip");
  if (!canvas || !wrap) return;

  const clientToWorld = (clientX, clientY) => {
    const rect = wrap.getBoundingClientRect();
    const g = state.graph;
    const sx = clientX - rect.left;
    const sy = clientY - rect.top;
    return {
      wx: (sx - rect.width / 2) / g.zoom - g.camX,
      wy: (sy - rect.height / 2) / g.zoom - g.camY,
      sx,
      sy,
      rect,
    };
  };

  const findNodeAt = (clientX, clientY) => {
    const { wx, wy } = clientToWorld(clientX, clientY);
    const { nodes, adj } = getVisibleGraph();
    const tol = 10 / Math.max(0.5, state.graph.zoom);
    for (let i = nodes.length - 1; i >= 0; i--) {
      const n = nodes[i];
      const deg = adj.get(n.id)?.size ?? n.degree ?? 0;
      const r = 4.5 + Math.min(7.5, Math.sqrt(deg) * 1.8) + tol;
      if ((n.x - wx) ** 2 + (n.y - wy) ** 2 <= r * r) {
        return n;
      }
    }
    return null;
  };

  let moved = false;
  canvas.addEventListener("mousedown", (e) => {
    if (e.button !== 0) return;
    state.graph.animatingCam = false;
    const node = findNodeAt(e.clientX, e.clientY);
    moved = false;
    if (node) {
      state.graph.dragging = node;
      canvas.style.cursor = "grabbing";
    } else {
      state.graph.panning = true;
      state.graph.panStartX = e.clientX;
      state.graph.panStartY = e.clientY;
      canvas.style.cursor = "grabbing";
    }
  });

  window.addEventListener("mousemove", (e) => {
    if (state.currentView !== "graph") return;
    const g = state.graph;
    if (g.dragging) {
      const { wx, wy } = clientToWorld(e.clientX, e.clientY);
      if (Math.hypot(wx - g.dragging.x, wy - g.dragging.y) > 2) moved = true;
      g.dragging.x = wx;
      g.dragging.y = wy;
      return;
    }
    if (g.panning) {
      const dx = e.clientX - g.panStartX;
      const dy = e.clientY - g.panStartY;
      if (Math.hypot(dx, dy) > 2) moved = true;
      g.camX += dx / g.zoom;
      g.camY += dy / g.zoom;
      g.targetCamX = g.camX;
      g.targetCamY = g.camY;
      g.panStartX = e.clientX;
      g.panStartY = e.clientY;
      return;
    }
    const node = findNodeAt(e.clientX, e.clientY);
    g.hovered = node || null;
    canvas.style.cursor = node ? "pointer" : "grab";
    if (node && tooltip) {
      const rect = wrap.getBoundingClientRect();
      const srsPart = node.category === "atomic" ? ` · Padronanza ${node.padronanza ?? 0}/5` : "";
      tooltip.textContent = `${node.label} (${node.course_label || "Nota"} · ${node.degree} link${srsPart})`;
      tooltip.style.left = `${Math.min(rect.width - 240, e.clientX - rect.left + 12)}px`;
      tooltip.style.top = `${Math.max(8, e.clientY - rect.top - 30)}px`;
      tooltip.classList.remove("hidden");
    } else if (tooltip) {
      tooltip.classList.add("hidden");
    }
  });

  window.addEventListener("mouseup", () => {
    const g = state.graph;
    if (g.dragging && !moved) {
      const clicked = g.dragging;
      if (g.linkMode && g.linkSourceId && clicked.id !== g.linkSourceId && !clicked.is_noise) {
        linkGraphNodes(g.linkSourceId, clicked.id);
      } else if (g.pathMode) {
        if (!g.pathStartId) {
          g.pathStartId = clicked.id;
          g.pathNodeIds = new Set([clicked.id]);
          updateGraphMetaBanner();
        } else if (clicked.id !== g.pathStartId) {
          const order = computeShortestPath(g.pathStartId, clicked.id);
          if (!order) {
            toast("Nessun percorso concettuale collega questi due nodi.", "error");
          } else {
            g.pathEndId = clicked.id;
            g.pathOrder = order;
            g.pathNodeIds = new Set(order);
            const eKeys = new Set();
            for (let i = 0; i < order.length - 1; i++) {
              eKeys.add(graphEdgeKey(order[i], order[i + 1]));
            }
            g.pathEdgeKeys = eKeys;
            g.pathMode = false;
            g.selectedId = clicked.id;
            updateGraphMetaBanner();
            renderGraphInspector();
            fitGraphToView(order, false);
          }
        }
      } else {
        selectGraphNode(clicked.id, false);
      }
    }
    g.dragging = null;
    g.panning = false;
    if (canvas) canvas.style.cursor = g.hovered ? "pointer" : "grab";
  });

  canvas.addEventListener("dblclick", (e) => {
    const node = findNodeAt(e.clientX, e.clientY);
    if (node) openNoteDrawer(node.path);
  });

  canvas.addEventListener(
    "wheel",
    (e) => {
      if (state.currentView !== "graph") return;
      e.preventDefault();
      const { wx, wy, sx, sy, rect } = clientToWorld(e.clientX, e.clientY);
      const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
      const newZoom = Math.max(0.32, Math.min(3.4, state.graph.zoom * factor));
      state.graph.zoom = newZoom;
      state.graph.camX = (sx - rect.width / 2) / newZoom - wx;
      state.graph.camY = (sy - rect.height / 2) / newZoom - wy;
      state.graph.targetZoom = newZoom;
      state.graph.targetCamX = state.graph.camX;
      state.graph.targetCamY = state.graph.camY;
      state.graph.animatingCam = false;
      updateZoomHudLabel();
    },
    { passive: false }
  );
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

/* WhatsApp WAHA Controller */
function stopWhatsappPolling() {
  if (state.whatsapp.pollTimer) {
    clearInterval(state.whatsapp.pollTimer);
    state.whatsapp.pollTimer = null;
  }
}

function manageWhatsappPolling(status) {
  const needsPoll =
    state.currentView === "whatsapp" &&
    status?.waha_reachable &&
    ["SCAN_QR_CODE", "STARTING"].includes(status?.session_status);
  if (needsPoll && !state.whatsapp.pollTimer) {
    state.whatsapp.pollTimer = setInterval(() => {
      if (state.currentView !== "whatsapp") {
        stopWhatsappPolling();
        return;
      }
      loadWhatsappView(true);
    }, 4000);
  } else if (!needsPoll) {
    stopWhatsappPolling();
  }
}

async function loadWhatsappView(silent = false) {
  try {
    const data = await apiGet("/api/whatsapp/status");
    state.whatsapp.status = data;
    renderWhatsappView(data);
    manageWhatsappPolling(data);
  } catch (err) {
    if (!silent) toast(`Errore stato WhatsApp: ${err.message}`, "error");
  }
}

function updateWhatsappSidebarDot(wa) {
  const dot = $("#dot-wa");
  const val = $("#val-wa");
  if (!dot || !val) return;
  const st = String(wa?.status || "OFFLINE").toUpperCase();
  const reachable = Boolean(wa?.reachable);
  if (st === "WORKING") {
    dot.className = "dot dot-green";
    val.textContent = "Attivo";
  } else if (st === "SCAN_QR_CODE") {
    dot.className = "dot dot-amber";
    val.textContent = "QR";
  } else if (st === "STARTING") {
    dot.className = "dot dot-amber";
    val.textContent = "Avvio…";
  } else if (st === "UNAUTHORIZED") {
    dot.className = "dot dot-amber";
    val.textContent = "Auth";
  } else if (!reachable) {
    dot.className = "dot dot-red";
    val.textContent = "Offline";
  } else {
    dot.className = "dot dot-red";
    val.textContent = "Fermo";
  }
}

function renderWhatsappView(data) {
  const st = data.session_status || "OFFLINE";
  updateWhatsappSidebarDot({ reachable: data.waha_reachable, status: st });
  const sub = $("#waMetaSub");
  if (sub) {
    const syncPart = data.last_sync ? ` · Ultimo sync: ${data.last_sync}` : "";
    sub.textContent = `WAHA ${data.waha_reachable ? "raggiungibile" : "non raggiungibile"} · Stato: ${st} · ${data.total_imported || 0} msg importati${syncPart}`;
  }

  const pill = $("#waStatusPill");
  if (pill) {
    pill.textContent = st;
    pill.style.color =
      st === "WORKING"
        ? "var(--green)"
        : st === "SCAN_QR_CODE" || st === "STARTING"
        ? "var(--amber)"
        : "var(--rose)";
  }

  const connBody = $("#waConnBody");
  if (connBody) {
    if (!data.waha_reachable) {
      connBody.innerHTML = `<div class="panel-sub">Container Docker WAHA non raggiungibile su <code>127.0.0.1:3000</code>. Avvia Docker Desktop e il container <code>waha</code>.</div>`;
    } else if (st === "WORKING") {
      const meName = data.me?.pushName || data.me?.id || "Account collegato";
      connBody.innerHTML = `<div>Connesso in sola lettura come <strong>${escHtml(meName)}</strong>. I nuovi messaggi dei gruppi monitorati vengono acquisiti automaticamente e filtrati.</div>`;
    } else if (st === "SCAN_QR_CODE") {
      connBody.innerHTML = `<div>Sessione pronta per il login: inquadra il QR qui sotto con <strong>WhatsApp → Dispositivi collegati</strong>.</div>`;
    } else if (st === "STARTING") {
      connBody.innerHTML = `<div>Avvio motore NOWEB in corso… il QR code apparirà tra pochi secondi.</div>`;
    } else {
      connBody.innerHTML = `<div>Sessione non attiva (<code>${escHtml(st)}</code>). Premi <strong>Avvia / Ricarica QR</strong> per generare il codice QR.</div>`;
    }
  }

  const qrWrap = $("#waQrWrap");
  const qrImg = $("#waQrImg");
  if (qrWrap && qrImg) {
    if (data.waha_reachable && st === "SCAN_QR_CODE") {
      qrWrap.classList.remove("hidden");
      qrImg.src = `/api/whatsapp/qr?t=${Date.now()}`;
    } else {
      qrWrap.classList.add("hidden");
    }
  }

  const syncBtn = $("#waSyncBtn");
  if (syncBtn) syncBtn.disabled = !data.waha_reachable || st !== "WORKING" || state.whatsapp.busy;
  const loadGrpBtn = $("#waLoadGroupsBtn");
  if (loadGrpBtn) loadGrpBtn.disabled = !data.waha_reachable || st !== "WORKING";
  const resyncBtn = $("#waResyncHistoryBtn");
  if (resyncBtn) resyncBtn.disabled = !data.waha_reachable || state.whatsapp.busy;
  const allMsgToggle = $("#waAllMessagesToggle");
  if (allMsgToggle) allMsgToggle.checked = !data.ignore_noise;
  const catBtn = $("#waCatalogBtn");
  if (catBtn) catBtn.disabled = !(data.notes && data.notes.length);

  const monitored = data.monitored_groups || [];
  const monWrap = $("#waMonitoredSummary");
  if (monWrap) {
    monWrap.innerHTML = monitored.length
      ? monitored
          .map((g) => `<span class="pill-mini">${escHtml(g.name || g.id)}</span>`)
          .join("")
      : `<span class="panel-sub">Nessun gruppo ancora selezionato.</span>`;
  }

  renderWhatsappGroupsList();

  const notes = data.notes || [];
  if ($("#waNotesCount")) $("#waNotesCount").textContent = notes.length;
  const notesWrap = $("#waNotesList");
  if (notesWrap) {
    if (!notes.length) {
      notesWrap.innerHTML = `<div class="panel-sub">Nessuna nota WhatsApp ancora salvata. Completa il login QR, scegli un gruppo e premi <strong>Sincronizza ora</strong>.</div>`;
    } else {
      notesWrap.innerHTML = notes
        .map(
          (n) => `
          <button class="wa-note-card" data-open-note="${escHtml(n.path)}" type="button">
            <div class="wa-note-top">
              <span>${escHtml(n.data || n.mtime_str)}</span>
              <span class="pill-mini">${n.messaggi_salvati || 0} msg</span>
            </div>
            <strong>${escHtml(n.title)}</strong>
            <div class="panel-sub">${escHtml(n.excerpt || "")}</div>
          </button>
        `
        )
        .join("");
    }
  }
}

function renderWhatsappGroupsList() {
  const listEl = $("#waGroupsList");
  const saveBtn = $("#waSaveGroupsBtn");
  if (!listEl || !saveBtn) return;
  const groups = state.whatsapp.availableGroups || [];
  if (!groups.length) {
    listEl.innerHTML = "";
    saveBtn.classList.add("hidden");
    return;
  }
  const monIds = new Set((state.whatsapp.status?.monitored_groups || []).map((g) => g.id));
  listEl.innerHTML = groups
    .map((g) => {
      const checked = monIds.has(g.id) || g.monitored ? "checked" : "";
      const cnt = g.participants_count ? `${g.participants_count} part.` : "Gruppo";
      return `
        <label class="wa-group-row">
          <span class="wa-group-left">
            <input type="checkbox" data-wa-gid="${escHtml(g.id)}" data-wa-gname="${escHtml(g.name)}" ${checked}>
            <span>${escHtml(g.name)}</span>
          </span>
          <span class="pill-mini">${escHtml(cnt)}</span>
        </label>
      `;
    })
    .join("");
  saveBtn.classList.remove("hidden");
}

function initWhatsappControls() {
  $("#waStartBtn")?.addEventListener("click", async () => {
    try {
      const res = await apiPost("/api/whatsapp/start", {});
      state.whatsapp.status = res;
      renderWhatsappView(res);
      manageWhatsappPolling(res);
      toast("Sessione WAHA avviata / aggiornata.", "success");
    } catch (err) {
      toast(`Errore avvio WAHA: ${err.message}`, "error");
    }
  });

  $("#waLoadGroupsBtn")?.addEventListener("click", async () => {
    try {
      const res = await apiGet("/api/whatsapp/groups");
      state.whatsapp.availableGroups = res.groups || [];
      renderWhatsappGroupsList();
      if (!state.whatsapp.availableGroups.length) {
        toast("Nessun gruppo trovato su questa sessione.", "info");
      }
    } catch (err) {
      toast(`Errore caricamento gruppi: ${err.message}`, "error");
    }
  });

  $("#waSaveGroupsBtn")?.addEventListener("click", async () => {
    const boxes = [...document.querySelectorAll("#waGroupsList input[type='checkbox']:checked")];
    const selected = boxes.map((b) => ({
      id: b.dataset.waGid,
      name: b.dataset.waGname || b.dataset.waGid,
    }));
    try {
      const res = await apiPost("/api/whatsapp/groups", { groups: selected });
      if (res.status) {
        state.whatsapp.status = res.status;
        renderWhatsappView(res.status);
      }
      toast(`Salvati ${selected.length} gruppi monitorati.`, "success");
    } catch (err) {
      toast(`Errore salvataggio gruppi: ${err.message}`, "error");
    }
  });

  $("#waSyncBtn")?.addEventListener("click", async () => {
    if (state.whatsapp.busy) return;
    state.whatsapp.busy = true;
    renderWhatsappView(state.whatsapp.status || {});
    try {
      const res = await apiPost("/api/whatsapp/sync", {});
      if (res.status) {
        state.whatsapp.status = res.status;
        renderWhatsappView(res.status);
      }
      const imp = (res.new_imported || []).length;
      const ign = (res.new_skipped || []).length;
      if (imp === 0 && (res.total_imported || 0) === 0) {
        toast("0 messaggi trovati nello store WAHA. Usa 'Ricollega per Cronologia Completa (QR)' oppure 'Importa Export (.zip/.txt)' per caricare lo storico.", "info");
      } else {
        toast(`Sync WhatsApp completato: +${imp} importati, ${ign} tecnici filtrati.`, "success");
      }
      refreshOverview();
    } catch (err) {
      toast(`Errore sync WhatsApp: ${err.message}`, "error");
    } finally {
      state.whatsapp.busy = false;
      if (state.whatsapp.status) renderWhatsappView(state.whatsapp.status);
    }
  });

  $("#waResyncHistoryBtn")?.addEventListener("click", async () => {
    const ok = window.confirm(
      "Ricollegare WhatsApp con cronologia completa? Verrà rigenerato il QR code da inquadrare sul telefono del bot."
    );
    if (!ok) return;
    try {
      const res = await apiPost("/api/whatsapp/resync-history", {});
      state.whatsapp.status = res;
      renderWhatsappView(res);
      manageWhatsappPolling(res);
      toast("Sessione resettata con fullSync attivo: inquadra il QR code per scaricare la cronologia.", "info");
    } catch (err) {
      toast(`Errore ricollegamento cronologia: ${err.message}`, "error");
    }
  });

  $("#waAllMessagesToggle")?.addEventListener("change", async (e) => {
    const saveAll = Boolean(e.target.checked);
    try {
      const res = await apiPost("/api/whatsapp/settings", { ignore_noise: !saveAll });
      if (res.status) {
        state.whatsapp.status = res.status;
        renderWhatsappView(res.status);
      }
      toast(
        saveAll
          ? "Modalità completa attiva: verranno salvati tutti i messaggi."
          : "Filtro rumore riattivato.",
        "success"
      );
    } catch (err) {
      toast(`Errore impostazioni WhatsApp: ${err.message}`, "error");
    }
  });

  const exportInput = $("#waExportFileInput");
  $("#waImportExportBtn")?.addEventListener("click", () => exportInput?.click());
  exportInput?.addEventListener("change", async () => {
    const file = exportInput.files?.[0];
    if (!file) return;
    try {
      const b64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Lettura file fallita"));
        reader.readAsDataURL(file);
      });
      toast(`Importazione cronologia da ${file.name} in corso…`, "info");
      const res = await apiPost("/api/whatsapp/import-export", {
        filename: file.name,
        content_b64: b64,
      });
      if (res.status) {
        state.whatsapp.status = res.status;
        renderWhatsappView(res.status);
      }
      const imp = (res.new_imported || []).length;
      const att = res.attachments_saved || 0;
      toast(`Export importato (${res.group_name}): +${imp} messaggi, +${att} allegati.`, "success");
      refreshOverview();
    } catch (err) {
      toast(`Errore import export: ${err.message}`, "error");
    } finally {
      exportInput.value = "";
    }
  });

  $("#waCatalogBtn")?.addEventListener("click", async () => {
    try {
      await apiPost("/api/whatsapp/catalog-ai", {});
      toast("Analisi e catalogazione AI avviate (vedi feed AI in Dashboard).", "success");
      refreshOverview();
    } catch (err) {
      toast(`Errore Cataloga WhatsApp AI: ${err.message}`, "error");
    }
  });
}
