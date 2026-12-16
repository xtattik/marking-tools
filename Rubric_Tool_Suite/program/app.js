// Rubric Tool Suite: build assessment rubrics from the shared rubric sets, mark from imported class lists,
// export to Canvas and to the marks database. Runs from a double-click (file://), saves in this browser.
"use strict";

const STORE_KEY = "rubricToolSuite.v1";
const LEVEL_KEYS = ["emerging", "developing", "competent", "proficient", "mastery", "extending"];
const COMPONENTS = { knowledge: "Knowledge", application: "Application" };

// A rubric set can name the two rows its own way (Mathematics: Understanding and fluency / Problem solving and reasoning).
function componentLabels(setId) {
  const set = state.sets[setId];
  return { ...COMPONENTS, ...((set && set.components) || {}) };
}
const MODIFIERS = [
  { key: "minus", label: "−", index: 0, help: "just into this level" },
  { key: "solid", label: "=", index: 1, help: "secure at this level" },
  { key: "plus", label: "+", index: 2, help: "nearly at the next level" },
];
// Canvas "simple" points, highest first. The ranged export uses the top of each level's band on the 16-point scale.
const CANVAS_SIMPLE_POINTS = { extending: 6, mastery: 5, proficient: 4, competent: 3, developing: 2, emerging: 1 };
const CLASS_COLUMNS = ["student_id", "first_name", "last_name", "year_group", "subject", "class_code"];
const AI_DEFAULTS = { enabled: false, endpoint: "http://127.0.0.1:8080/v1/chat/completions", model: "local-model" };

// ---------------------------------------------------------------- state and storage

const state = loadState();
const ui = { assessmentId: null, markAssessmentId: null, markClassKey: null, markStudentId: null, setFilter: "", search: "" };

function emptyState() {
  return { sets: {}, classes: {}, assessments: {}, settings: { ai: { ...AI_DEFAULTS }, tone: "balanced" } };
}

function loadState() {
  let data = emptyState();
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (raw) data = { ...data, ...JSON.parse(raw) };
  } catch {
    data = emptyState();
  }
  data.settings = { ...emptyState().settings, ...(data.settings || {}) };
  data.settings.ai = { ...AI_DEFAULTS, ...(data.settings.ai || {}) };
  // Older saves gave each assessment one class. Marks now carry their own class, and marks made then count as saved.
  Object.values(data.assessments || {}).forEach((asmt) => {
    if (asmt.classKey === undefined) return;
    Object.values(asmt.marks || {}).forEach((entry) => {
      if (!entry.classKey) entry.classKey = asmt.classKey;
      if (entry.saved === undefined) entry.saved = hasMarks(entry);
    });
    asmt.lastClassKey = asmt.lastClassKey || asmt.classKey || "";
    delete asmt.classKey;
    delete asmt.studentIds;
  });
  // First run, or a set the bundle has that this browser lacks: install the rubric sets shipped with the tool.
  (window.RUBRIC_LIBRARY_BUNDLE || []).forEach((set) => {
    if (isLibrarySet(set) && !data.sets[set.id]) data.sets[set.id] = set;
  });
  return data;
}

function save() {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(state));
    return true;
  } catch (error) {
    toast("Could not save in this browser (storage full?). Download a backup now.", "error");
    return false;
  }
}

// ---------------------------------------------------------------- small helpers

const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#039;");
}

function newId(prefix) {
  const rand = (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`).replace(/[^a-z0-9]/gi, "").slice(0, 16);
  return `${prefix}-${rand}`;
}

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function safeFilename(value) {
  return String(value || "file").trim().replace(/[^a-z0-9]+/gi, "-").replace(/^-+|-+$/g, "").toLowerCase() || "file";
}

function csvEscape(value) {
  let text = String(value ?? "").replace(/\r?\n/g, "\n");
  // Excel reads a cell starting with = + - or @ as a formula (#NAME?). Numbers such as -1 are fine.
  if (/^[=+\-@]/.test(text) && !/^[-+]?\d+(\.\d+)?$/.test(text)) text = `\u2022 ${text.replace(/^[-+]\s*/, "")}`;
  return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

function toCsv(rows) {
  return rows.map((row) => row.map(csvEscape).join(",")).join("\r\n") + "\r\n";
}

// RFC 4180 parser: quoted fields, doubled quotes, newlines inside quotes, a UTF-8 BOM.
function parseCsv(text) {
  const rows = [];
  let row = [], field = "", quoted = false;
  text = text.replace(/^﻿/, "");
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { field += '"'; i += 1; }
      else if (ch === '"') quoted = false;
      else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(field); field = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i += 1;
      row.push(field); rows.push(row); row = []; field = "";
    } else field += ch;
  }
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  return rows.filter((r) => r.some((cell) => cell.trim() !== ""));
}

function downloadFile(filename, text, type = "text/csv;charset=utf-8") {
  const blob = new Blob([type.startsWith("text/csv") ? "﻿" + text : text], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function toast(message, kind = "") {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  document.body.append(el);
  setTimeout(() => el.remove(), kind === "error" ? 6000 : 2600);
}

// ---------------------------------------------------------------- rubric sets

function isLibrarySet(data) {
  return data && data.format === "rubric-library" && typeof data.id === "string" && Array.isArray(data.outcomes) && Array.isArray(data.levels);
}

function setsInOrder() {
  return Object.values(state.sets).sort((a, b) => `${a.subject} ${a.stage} ${a.year || ""}`.localeCompare(`${b.subject} ${b.stage} ${b.year || ""}`));
}

function findTopic(criterion) {
  const set = state.sets[criterion.setId];
  if (!set) return null;
  const outcome = set.outcomes.find((o) => o.code === criterion.outcome);
  const topic = outcome && outcome.topics.find((t) => t.key === criterion.topic);
  return topic ? { set, outcome, topic, bullets: topic.components[criterion.component] || {} } : null;
}

function levelsFor(set) {
  const byKey = {};
  (set ? set.levels : []).forEach((level) => { byKey[level.key] = level; });
  return LEVEL_KEYS.map((key) => byKey[key] || { key, name: key[0].toUpperCase() + key.slice(1), scores: [0, 0, 0] });
}

function score(set, level, modifier) {
  const lvl = levelsFor(set).find((l) => l.key === level);
  const mod = MODIFIERS.find((m) => m.key === modifier) || MODIFIERS[1];
  return lvl ? lvl.scores[mod.index] : "";
}

function criterionName(criterion) {
  if (criterion.label && criterion.label.trim()) return criterion.label.trim();
  const found = findTopic(criterion);
  const title = found ? found.topic.title : criterion.topic;
  return `${criterion.outcome} ${title} - ${componentLabels(criterion.setId)[criterion.component]}`;
}

async function installFiles(fileList) {
  const report = { added: [], updated: [], unchanged: [], skipped: [] };
  const texts = [];
  for (const file of fileList) {
    if (/\.zip$/i.test(file.name)) {
      try {
        for (const entry of await readZipEntries(await file.arrayBuffer())) {
          if (/\.json$/i.test(entry.name)) texts.push({ name: entry.name, read: entry.read });
        }
      } catch (error) {
        report.skipped.push(`${file.name}: ${error.message}`);
      }
    } else if (/\.json$/i.test(file.name)) {
      texts.push({ name: file.webkitRelativePath || file.name, read: () => file.text() });
    }
  }
  for (const item of texts) {
    let data;
    try {
      data = JSON.parse(await item.read());
    } catch {
      report.skipped.push(`${item.name}: not readable JSON`);
      continue;
    }
    if (!isLibrarySet(data)) {
      report.skipped.push(`${item.name}: not a rubric set`);
      continue;
    }
    const old = state.sets[data.id];
    if (old && old.version === data.version) report.unchanged.push(data.name);
    else (old ? report.updated : report.added).push(data.name);
    state.sets[data.id] = data;
  }
  save();
  return report;
}

function renderRubrics(report) {
  if (report) {
    const parts = [];
    if (report.added.length) parts.push(`<p class="good">Added: ${escapeHtml(report.added.join(", "))}</p>`);
    if (report.updated.length) parts.push(`<p class="good">Updated to the newest version: ${escapeHtml(report.updated.join(", "))}</p>`);
    if (report.unchanged.length) parts.push(`<p>Already up to date: ${escapeHtml(report.unchanged.join(", "))}</p>`);
    if (report.skipped.length) parts.push(`<p class="warn">Skipped: ${escapeHtml(report.skipped.join("; "))}</p>`);
    if (!parts.length) parts.push(`<p class="warn">No rubric files were found there. Choose the folder that holds the .json rubric files.</p>`);
    $("#libraryReport").innerHTML = `<div class="report">${parts.join("")}</div>`;
  }
  const sets = setsInOrder();
  $("#setList").innerHTML = sets.length
    ? `<table class="data-table"><thead><tr><th>Rubric set</th><th>Outcomes</th><th>Topics</th><th>Version</th><th>Made</th><th></th></tr></thead><tbody>
      ${sets.map((set) => `<tr><td>${escapeHtml(set.name)}</td><td>${set.outcomes.length}</td>
        <td>${set.outcomes.reduce((n, o) => n + o.topics.length, 0)}</td><td><code>${escapeHtml(set.version)}</code></td>
        <td>${escapeHtml(set.generated || "")}</td><td><button type="button" data-remove-set="${escapeHtml(set.id)}">Remove</button></td></tr>`).join("")}
      </tbody></table>`
    : `<p class="empty-state">No rubric sets yet. Use Update rubrics and choose the shared rubrics folder.</p>`;
}

// ---------------------------------------------------------------- classes

function classLabel(cls) {
  if (!cls) return "No class";
  return `${cls.subject} Year ${cls.year_group}${cls.class_code ? ` (${cls.class_code})` : ""}`;
}

function studentName(student) {
  return `${student.first_name} ${student.last_name}`.trim();
}

function importClassCsv(text, fileName) {
  const rows = parseCsv(text);
  if (!rows.length) return { error: `${fileName}: the file is empty.` };
  const header = rows[0].map((h) => h.trim().toLowerCase().replace(/\s+/g, "_"));
  const missing = CLASS_COLUMNS.filter((c) => c !== "class_code" && !header.includes(c));
  if (missing.length) return { error: `${fileName}: missing column${missing.length > 1 ? "s" : ""} ${missing.join(", ")}. Use the class list exported from the marks database.` };
  const col = (row, name) => (header.indexOf(name) >= 0 ? (row[header.indexOf(name)] || "").trim() : "");
  const groups = {};
  const problems = [];
  rows.slice(1).forEach((row, n) => {
    const student = { student_id: col(row, "student_id"), first_name: col(row, "first_name"), last_name: col(row, "last_name") };
    const year = col(row, "year_group").replace(/^year\s*/i, "");
    const subject = col(row, "subject");
    if (!student.student_id || !student.first_name || !subject || !year) {
      problems.push(`row ${n + 2} is missing a student number, first name, subject or year`);
      return;
    }
    const code = col(row, "class_code");
    const key = `${subject}|${year}|${code}`.toLowerCase();
    groups[key] = groups[key] || { key, subject, year_group: year, class_code: code, students: [] };
    if (!groups[key].students.some((s) => s.student_id === student.student_id)) groups[key].students.push(student);
  });
  Object.values(groups).forEach((group) => {
    group.students.sort((a, b) => `${a.last_name} ${a.first_name}`.localeCompare(`${b.last_name} ${b.first_name}`));
    group.imported = today();
    state.classes[group.key] = group;
  });
  save();
  return { classes: Object.values(groups), problems };
}

function renderClasses(results) {
  if (results) {
    $("#classReport").innerHTML = `<div class="report">${results.map((r) => r.error
      ? `<p class="warn">${escapeHtml(r.error)}</p>`
      : `<p class="good">Imported ${r.classes.map((c) => `${escapeHtml(classLabel(c))}: ${c.students.length} students`).join("; ")}</p>
         ${r.problems.length ? `<p class="warn">Skipped ${escapeHtml(r.problems.join("; "))}</p>` : ""}`).join("")}</div>`;
  }
  const classes = Object.values(state.classes).sort((a, b) => classLabel(a).localeCompare(classLabel(b)));
  $("#classList").innerHTML = classes.length
    ? classes.map((cls) => `<details class="class-card"><summary><strong>${escapeHtml(classLabel(cls))}</strong>
        <span class="meta">${cls.students.length} students, imported ${escapeHtml(cls.imported || "")}</span></summary>
        <table class="data-table"><thead><tr><th>Student number</th><th>Name</th></tr></thead><tbody>
        ${cls.students.map((s) => `<tr><td>${escapeHtml(s.student_id)}</td><td>${escapeHtml(studentName(s))}</td></tr>`).join("")}
        </tbody></table><button type="button" data-remove-class="${escapeHtml(cls.key)}">Remove this class</button></details>`).join("")
    : `<p class="empty-state">No classes yet. Import the class list CSV from the marks database.</p>`;
}

// ---------------------------------------------------------------- assessments

function newAssessment() {
  const id = newId("asmt");
  state.assessments[id] = {
    id, title: "New assessment", date: today(), lastClassKey: "",
    criteria: [], marks: {}, taskContext: "", created: new Date().toISOString(),
  };
  save();
  return id;
}

// The students of a class, sorted by name
function classStudents(classKey) {
  const cls = state.classes[classKey];
  return cls ? cls.students : [];
}

// A marked student, found in the class they were marked in, or from the names saved with their marks
function studentFor(asmt, studentId) {
  const entry = asmt.marks[studentId] || {};
  const found = classStudents(entry.classKey || ui.markClassKey).find((s) => s.student_id === studentId);
  return found || (entry.student ? { student_id: studentId, ...entry.student } : null);
}

// Saved results are ready to export; "pending" ones have not been exported since they were saved
function savedEntries(asmt) {
  return Object.entries(asmt.marks).filter(([, entry]) => entry.saved && hasMarks(entry));
}

function pendingEntries(asmt) {
  return savedEntries(asmt).filter(([, entry]) => !entry.exported);
}

function hasMarks(entry) {
  return entry && Object.values(entry.criteria || {}).some((m) => m && m.level);
}

function assessmentsInOrder() {
  return Object.values(state.assessments).sort((a, b) => (b.date || "").localeCompare(a.date || "") || a.title.localeCompare(b.title));
}

function renderAssessmentList() {
  const list = assessmentsInOrder();
  $("#assessmentSelect").innerHTML = list.length
    ? `${ui.assessmentId ? "" : `<option value="">Choose an assessment</option>`}${list.map((a) => {
        const saved = savedEntries(a).length;
        return `<option value="${escapeHtml(a.id)}" ${a.id === ui.assessmentId ? "selected" : ""}>${escapeHtml(a.title)} \u00b7 ${escapeHtml(a.date)} \u00b7 ${a.criteria.length} criteria \u00b7 ${saved} saved result${saved === 1 ? "" : "s"}</option>`;
      }).join("")}`
    : `<option value="">No assessments yet: press New assessment</option>`;
}

function criterionKey(c) {
  return `${c.setId}|${c.outcome}|${c.topic}|${c.component}`;
}

function renderPicker(asmt) {
  const chosen = new Set(asmt.criteria.map(criterionKey));
  const query = ui.search.trim().toLowerCase();
  const sets = setsInOrder().filter((s) => !ui.setFilter || s.id === ui.setFilter);
  const blocks = sets.map((set) => {
    const outcomes = set.outcomes.map((outcome) => {
      const topics = outcome.topics.filter((t) => !query || `${outcome.code} ${outcome.statement} ${t.title}`.toLowerCase().includes(query));
      if (!topics.length) return "";
      return `<div class="outcome-block"><div class="outcome-head"><span class="code-pill">${escapeHtml(outcome.code)}</span>
        <span>${escapeHtml(outcome.statement)}</span></div>
        ${topics.map((topic) => `<div class="topic-row"><span>${escapeHtml(topic.title)}</span>
          ${Object.entries(componentLabels(set.id)).map(([comp, label]) => {
            const key = `${set.id}|${outcome.code}|${topic.key}|${comp}`;
            return `<label class="check"><input type="checkbox" data-pick="${escapeHtml(key)}" ${chosen.has(key) ? "checked" : ""}> ${label}</label>`;
          }).join("")}</div>`).join("")}</div>`;
    }).join("");
    return outcomes ? `<details class="set-block" ${ui.setFilter || query ? "open" : ""}><summary>${escapeHtml(set.name)}</summary>${outcomes}</details>` : "";
  }).join("");
  return blocks || `<p class="empty-state">${Object.keys(state.sets).length ? "Nothing matches that search." : "No rubric sets yet: open Rubrics and choose Update rubrics."}</p>`;
}

function renderAssessmentEditor() {
  const asmt = state.assessments[ui.assessmentId];
  const editor = $("#assessmentEditor");
  if (!asmt) {
    editor.innerHTML = `<div class="panel"><p class="empty-state">Choose an assessment above, or press New assessment.</p></div>`;
    return;
  }
  editor.innerHTML = `
    <div class="panel">
      <div class="form-grid">
        <label class="grow"><span>Title</span><input id="asmtTitle" type="text" value="${escapeHtml(asmt.title)}"></label>
        <label><span>Date</span><input id="asmtDate" type="date" value="${escapeHtml(asmt.date)}"></label>
      </div>
      <p class="meta">Choose the class when you mark. One assessment can be marked for as many classes as you like.</p>
      <div class="button-row" id="asmtButtons"></div>
    </div>

    <div class="builder">
      <aside class="panel picker-panel">
        <h3>Outcomes</h3>
        <label><span>Rubric set</span><select id="setFilter"><option value="">All rubric sets</option>
          ${setsInOrder().map((s) => `<option value="${escapeHtml(s.id)}" ${s.id === ui.setFilter ? "selected" : ""}>${escapeHtml(s.name)}</option>`).join("")}</select></label>
        <label><span>Search</span><input id="pickSearch" type="search" value="${escapeHtml(ui.search)}" placeholder="Outcome code, topic or words"></label>
        <p class="meta">Tick a part for each topic. You can mix topics from different rubric sets.</p>
        <div id="picker" class="picker">${renderPicker(asmt)}</div>
      </aside>
      <div class="panel preview-panel" id="rubricPreview"></div>
    </div>`;
  renderRubricPreview();
}

function renderAssessmentButtons(asmt) {
  const noCriteria = asmt.criteria.length ? "" : "disabled";
  $("#asmtButtons").innerHTML = `
    <button id="markThis" type="button" ${noCriteria}>Mark this assessment</button>
    ${exportButton(asmt, "exportMarks")}
    <button id="copyAssessment" type="button">Copy</button>
    <button id="deleteAssessment" class="danger" type="button">Delete</button>`;
}

// The whole rubric, built up as criteria are ticked: one row of level descriptors per criterion
function renderRubricPreview() {
  const asmt = state.assessments[ui.assessmentId];
  if (!asmt || !$("#rubricPreview")) return;
  renderAssessmentButtons(asmt);
  const noCriteria = asmt.criteria.length ? "" : "disabled";
  const blocks = asmt.criteria.map((c, i) => {
    const found = findTopic(c);
    const levels = levelsFor(found && found.set);
    return `<div class="rubric-criterion">
      <div class="criterion-head">
        <span class="code-pill">${escapeHtml(c.outcome)}</span>
        <div class="grow"><strong>${escapeHtml(found ? found.topic.title : `${c.topic} (rubric not installed)`)}</strong> · ${escapeHtml(componentLabels(c.setId)[c.component] || c.component)}
          <div class="meta">${escapeHtml(found ? `${found.outcome.statement} (${found.set.name})` : c.setId)}</div></div>
        <span class="row-buttons"><button type="button" data-move="${i}" data-dir="-1" title="Move up">↑</button><button type="button" data-move="${i}" data-dir="1" title="Move down">↓</button>
          <button type="button" data-unpick="${i}" title="Remove">✕</button></span>
      </div>
      <label class="criterion-name"><span>Name in Canvas and exports <span class="meta">(optional)</span></span>
        <input type="text" data-label="${i}" value="${escapeHtml(c.label || "")}" placeholder="${escapeHtml(criterionName({ ...c, label: "" }))}"></label>
      <div class="rubric-scroll"><table class="rubric-grid"><thead><tr>${levels.map((l) => `<th>${escapeHtml(l.name)}</th>`).join("")}</tr></thead>
        <tbody><tr>${levels.map((l) => `<td><ul>${(found ? found.bullets[l.key] || [] : []).map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul></td>`).join("")}</tr></tbody></table></div>
    </div>`;
  }).join("");
  $("#rubricPreview").innerHTML = `
    <div class="panel-heading">
      <div><h3>${escapeHtml(asmt.title)}</h3><span class="meta">${asmt.criteria.length} criteria</span></div>
      <div class="button-row">
        <button id="printRubric" type="button" ${noCriteria}>Print rubric</button>
        <button id="canvasSimple" type="button" ${noCriteria}>Canvas rubric (simple)</button>
        <button id="canvasRanged" type="button" ${noCriteria}>Canvas rubric (ranged)</button>
      </div>
    </div>
    ${blocks || `<p class="empty-state">Your assessment rubric will appear here as you tick outcomes on the left.</p>`}`;
}

function updateAssessment(mutate, rerender = true) {
  const asmt = state.assessments[ui.assessmentId];
  if (!asmt) return;
  mutate(asmt);
  asmt.updated = new Date().toISOString();
  save();
  renderAssessmentList();
  if (rerender === "preview") renderRubricPreview();
  else if (rerender) renderAssessmentEditor();
}

// ---------------------------------------------------------------- exports

function canvasRubric(asmt, ranged) {
  const header = ["Rubric Name", "Criteria Name", "Criteria Description", "Criteria Enable Range"];
  for (let i = 0; i < 7; i += 1) header.push("Rating Name", "Rating Description", "Rating Points");
  const rows = asmt.criteria.map((c) => {
    const found = findTopic(c);
    const levels = levelsFor(found && found.set).slice().reverse();
    const row = [asmt.title, criterionName(c), found ? `${found.outcome.code}: ${found.outcome.statement}` : c.outcome, ranged];
    levels.forEach((level) => {
      const bullets = found ? found.bullets[level.key] || [] : [];
      row.push(level.name, bullets.map((b) => `\u2022 ${b}`).join("\n") || level.name,
        ranged ? Number(level.scores[2]).toFixed(1) : CANVAS_SIMPLE_POINTS[level.key]);
    });
    row.push("No evidence", "No evidence was provided for this criterion, or this part was not submitted.", 0);
    return row;
  });
  return toCsv([header, ...rows]);
}

const MARK_COLUMNS = ["assessment_id", "assessment_title", "assessment_date", "subject", "year_group", "class_code",
  "student_id", "first_name", "last_name", "rubric_set", "outcome_code", "topic_key", "topic_title", "component",
  "level", "score", "evidence_note", "comment", "exported_at"];

function exportButton(asmt, id) {
  const pending = pendingEntries(asmt).length;
  const saved = savedEntries(asmt).length;
  const label = pending ? `Export for the database (${pending} result${pending === 1 ? "" : "s"})`
    : saved ? `Export all ${saved} saved results again` : "Export for the database";
  return `<button id="${id}" type="button" data-export="${saved && !pending ? "all" : "new"}" ${saved ? "" : "disabled"}
    title="${saved ? "" : "Save at least one result on the Mark page first"}">${label}</button>`;
}

// One row per marked criterion for each saved result: new ones only, or every saved result again
function marksRows(asmt, which = "new") {
  const exportedAt = new Date().toISOString();
  const rows = [];
  (which === "all" ? savedEntries(asmt) : pendingEntries(asmt)).forEach(([studentId, entry]) => {
    const student = studentFor(asmt, studentId) || { first_name: "", last_name: "" };
    const cls = state.classes[entry.classKey] || entry.cls || {};
    asmt.criteria.forEach((c) => {
      const mark = entry.criteria[criterionKey(c)];
      if (!mark || !mark.level) return;
      const found = findTopic(c);
      rows.push([asmt.id, asmt.title, asmt.date, cls.subject || "", cls.year_group || "", cls.class_code || "",
        studentId, student.first_name, student.last_name, c.setId, c.outcome, c.topic,
        found ? found.topic.title : "", c.component, mark.level, score(found && found.set, mark.level, mark.modifier),
        mark.note || "", entry.comment || "", exportedAt]);
    });
  });
  return rows;
}

function exportMarks(asmt, which) {
  const rows = marksRows(asmt, which);
  if (!rows.length) return toast("No saved results to export yet");
  const ids = new Set(rows.map((r) => r[6]));
  const classes = [...new Set(rows.map((r) => r[5]).filter(Boolean))].join("-");
  downloadFile(`${safeFilename(asmt.title)}-${safeFilename(classes || "marks")}-${today()}-marks.csv`, toCsv([MARK_COLUMNS, ...rows]));
  ids.forEach((id) => { asmt.marks[id].exported = true; });
  save();
  toast(`Exported ${ids.size} result${ids.size === 1 ? "" : "s"}. Put the file in the marks inbox folder.`);
}

function printRubric(asmt) {
  const blocks = asmt.criteria.map((c) => {
    const found = findTopic(c);
    const levels = levelsFor(found && found.set);
    return `<table class="print-table"><thead><tr><th colspan="${levels.length}">${escapeHtml(criterionName(c))}
      ${found ? `<div class="print-outcome">${escapeHtml(found.outcome.code)}: ${escapeHtml(found.outcome.statement)}</div>` : ""}</th></tr>
      <tr>${levels.map((l) => `<th>${escapeHtml(l.name)}</th>`).join("")}</tr></thead>
      <tbody><tr>${levels.map((l) => `<td><ul>${(found ? found.bullets[l.key] || [] : []).map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul></td>`).join("")}</tr></tbody></table>`;
  }).join("");
  $("#printArea").innerHTML = `<h1>${escapeHtml(asmt.title)}</h1>${blocks}`;
  window.print();
}

// ---------------------------------------------------------------- marking

function markAssessment() {
  return state.assessments[ui.markAssessmentId];
}

// create = true means the caller is about to change this result, so it must be saved again before export
function markEntry(asmt, studentId, create = false) {
  if (!asmt.marks[studentId] && create) {
    asmt.marks[studentId] = { classKey: ui.markClassKey, criteria: {}, comment: "", commentEdited: false, note: "", saved: false };
  }
  const entry = asmt.marks[studentId];
  if (entry && create) { entry.saved = false; entry.exported = false; }
  return entry;
}

function saveResult(asmt, studentId) {
  const entry = asmt.marks[studentId];
  if (!hasMarks(entry)) return toast("Mark at least one criterion first");
  const student = studentFor(asmt, studentId);
  const cls = state.classes[entry.classKey] || {};
  entry.student = student ? { first_name: student.first_name, last_name: student.last_name } : entry.student;
  entry.cls = { subject: cls.subject, year_group: cls.year_group, class_code: cls.class_code };
  entry.saved = true;
  entry.exported = false;
  entry.savedAt = new Date().toISOString();
  save();
  return true;
}

function resultStatus(entry) {
  if (!hasMarks(entry)) return { icon: "", label: "Not marked" };
  if (!entry.saved) return { icon: "\u270e", label: "Marked, not saved" };
  return entry.exported ? { icon: "\u2713", label: "Saved and exported" } : { icon: "\u2713", label: "Saved, ready to export" };
}

function renderMarkSelectors() {
  const list = assessmentsInOrder();
  if (!state.assessments[ui.markAssessmentId]) ui.markAssessmentId = list[0] ? list[0].id : null;
  $("#markAssessment").innerHTML = list.length
    ? list.map((a) => `<option value="${escapeHtml(a.id)}" ${a.id === ui.markAssessmentId ? "selected" : ""}>${escapeHtml(a.title)} (${escapeHtml(a.date)})</option>`).join("")
    : `<option value="">No assessments yet</option>`;
  const asmt = markAssessment();
  const classes = Object.values(state.classes).sort((a, b) => classLabel(a).localeCompare(classLabel(b)));
  if (!state.classes[ui.markClassKey]) ui.markClassKey = asmt && state.classes[asmt.lastClassKey] ? asmt.lastClassKey : null;
  $("#markClass").innerHTML = classes.length
    ? `${ui.markClassKey ? "" : `<option value="">Choose a class</option>`}${classes.map((c) => {
        const n = asmt ? savedEntries(asmt).filter(([, e]) => e.classKey === c.key).length : 0;
        return `<option value="${escapeHtml(c.key)}" ${c.key === ui.markClassKey ? "selected" : ""}>${escapeHtml(classLabel(c))}${n ? ` (${n} saved)` : ""}</option>`;
      }).join("")}`
    : `<option value="">No classes: import one on the Classes page</option>`;
  const students = classStudents(ui.markClassKey);
  if (!students.some((s) => s.student_id === ui.markStudentId)) ui.markStudentId = null;
  $("#studentList").innerHTML = !asmt ? "" : students.length
    ? students.map((s) => {
        const status = resultStatus(asmt.marks[s.student_id]);
        return `<button type="button" class="student-item ${s.student_id === ui.markStudentId ? "active" : ""}" data-student="${escapeHtml(s.student_id)}" title="${status.label}">
          <span class="status ${status.icon === "\u270e" ? "unsaved" : ""}">${status.icon}</span><span>${escapeHtml(studentName(s))}</span></button>`;
      }).join("")
    : `<p class="meta">${classes.length ? "Choose a class to see its students." : "Import a class list on the Classes page first."}</p>`;
  const saved = asmt ? savedEntries(asmt).length : 0;
  const pending = asmt ? pendingEntries(asmt).length : 0;
  $("#exportBox").innerHTML = asmt ? `<strong>Ready to export</strong>
    <span class="meta">${pending ? `${pending} result${pending === 1 ? "" : "s"} saved and not yet exported` : saved ? "Everything saved has been exported." : "Nothing saved yet."}</span>
    ${exportButton(asmt, "exportFromMark")}` : "";
  $("#taskContext").value = asmt ? asmt.taskContext || "" : "";
}

function renderMarking() {
  renderMarkSelectors();
  const asmt = markAssessment();
  const list = $("#markingList");
  if (!asmt || !ui.markStudentId) {
    list.innerHTML = `<p class="empty-state panel">${!asmt ? "Make an assessment first." : ui.markClassKey ? "Choose a student from the list on the left." : "Choose the class you are marking."}</p>`;
    renderComment();
    return;
  }
  if (!asmt.criteria.length) {
    list.innerHTML = `<p class="empty-state panel">This assessment has no criteria yet. Add some on the Assessments page.</p>`;
    renderComment();
    return;
  }
  const entry = markEntry(asmt, ui.markStudentId) || { criteria: {} };
  list.innerHTML = asmt.criteria.map((c) => {
    const key = criterionKey(c);
    const found = findTopic(c);
    const levels = levelsFor(found && found.set);
    const mark = entry.criteria[key] || {};
    const chosen = levels.find((l) => l.key === mark.level);
    const shown = chosen || null;
    return `<article class="mark-card ${mark.level ? "done" : ""}">
      <header><h3>${escapeHtml(criterionName(c))}</h3>
        ${found ? `<p class="meta">${escapeHtml(found.outcome.code)}: ${escapeHtml(found.outcome.statement)}</p>` : `<p class="warn">This rubric set is not installed. Update rubrics to see its descriptions.</p>`}</header>
      <div class="level-row" role="group" aria-label="Level">
        ${levels.map((l) => `<button type="button" class="level ${mark.level === l.key ? "active" : ""}" data-key="${escapeHtml(key)}" data-level="${l.key}">${escapeHtml(l.name)}</button>`).join("")}
        ${mark.level ? `<button type="button" class="clear-level" data-key="${escapeHtml(key)}" data-level="" title="Clear this mark">Clear</button>` : ""}
      </div>
      ${mark.level ? `<div class="modifier-row">${MODIFIERS.map((m) => `<button type="button" class="modifier ${(mark.modifier || "solid") === m.key ? "active" : ""}"
          data-key="${escapeHtml(key)}" data-modifier="${m.key}" title="${m.help}" ${mark.level === "extending" && m.key !== "solid" ? "disabled" : ""}>${m.label}</button>`).join("")}
          <span class="meta">Score ${score(found && found.set, mark.level, mark.modifier)} of 16 · ${escapeHtml((MODIFIERS.find((m) => m.key === (mark.modifier || "solid")) || MODIFIERS[1]).help)}</span></div>` : ""}
      <div class="descriptor">${shown && found ? `<ul>${(found.bullets[shown.key] || []).map((b) => `<li>${escapeHtml(b)}</li>`).join("")}</ul>`
        : `<span class="meta">Choose the level that best matches the evidence.</span>`}</div>
      <label><span>Evidence note</span><textarea rows="2" data-note="${escapeHtml(key)}" placeholder="Optional: what did the student do that showed this?">${escapeHtml(mark.note || "")}</textarea></label>
    </article>`;
  }).join("");
  renderComment();
}

function saveBar(asmt) {
  const entry = asmt.marks[ui.markStudentId];
  const status = resultStatus(entry);
  return `<div class="save-bar"><span class="${entry && hasMarks(entry) && !entry.saved ? "warn" : "meta"}">${status.label}</span>
    <button type="button" id="saveResult" ${hasMarks(entry) ? "" : "disabled"}>Save result</button>
    <button type="button" id="saveNext" class="primary" ${hasMarks(entry) ? "" : "disabled"}>Save and next student &rarr;</button></div>`;
}

function setMark(key, change) {
  const asmt = markAssessment();
  if (!asmt || !ui.markStudentId) return;
  const entry = markEntry(asmt, ui.markStudentId, true);
  const mark = { ...(entry.criteria[key] || {}), ...change };
  if (mark.level === "extending") mark.modifier = "solid";
  if (!mark.level) delete entry.criteria[key];
  else entry.criteria[key] = { modifier: "solid", ...mark };
  if (!entry.commentEdited) entry.comment = templateComment(asmt, ui.markStudentId);
  asmt.updated = new Date().toISOString();
  save();
}

// ---------------------------------------------------------------- comments

function markedItems(asmt, studentId) {
  const entry = asmt.marks[studentId];
  if (!entry) return [];
  return asmt.criteria.map((c) => {
    const mark = entry.criteria[criterionKey(c)];
    const found = findTopic(c);
    if (!mark || !mark.level || !found) return null;
    const index = LEVEL_KEYS.indexOf(mark.level);
    return { c, mark, found, index, score: score(found.set, mark.level, mark.modifier) };
  }).filter(Boolean);
}

// "I can justify my choice." -> "justify their choice": the bullet, in the third person, to follow "<name> can".
function ability(bullet) {
  return String(bullet || "").trim()
    .replace(/^I can\s+/i, "")
    .replace(/\.$/, "")
    .replace(/\bmyself\b/g, "themselves")
    .replace(/\bmy\b/g, "their")
    .replace(/\bmine\b/g, "theirs")
    .replace(/\bI am\b/g, "they are")
    .replace(/\bI\b/g, "they")
    .replace(/\bme\b/g, "them");
}

// One item per topic (the lowest or highest mark when Knowledge and Application are both assessed).
function onePerTopic(items) {
  const seen = new Set();
  return items.filter((item) => {
    const key = `${item.c.setId}|${item.c.topic}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function topicName(item) {
  return item.c.label && item.c.label.trim() ? item.c.label.trim() : item.found.topic.title;
}

function templateComment(asmt, studentId) {
  const student = studentFor(asmt, studentId);
  const items = markedItems(asmt, studentId);
  if (!student || !items.length) return "";
  const first = student.first_name || "This student";
  const tone = state.settings.tone || "balanced";
  const context = asmt.taskContext ? ` in ${asmt.taskContext}` : "";
  const entry = asmt.marks[studentId] || {};
  const byScore = [...items].sort((a, b) => b.score - a.score);
  // Strengths: work at Competent or above. A student working below that hears what they can already do, not "strength".
  const strong = onePerTopic(byScore.filter((item) => item.index >= 2)).slice(0, 2);
  const lines = [];
  if (tone === "encouraging") lines.push(`${first} has put real effort into this work${context}.`);
  else if (tone === "direct") lines.push(`${first}'s work${context} shows the following.`);
  else lines.push(`${first} has shown their understanding and skills${context}.`);
  if (strong.length) {
    lines.push(strong.map((item) => {
      const can = ability((item.found.bullets[item.mark.level] || [])[0]);
      const note = item.mark.note ? ` This showed when ${item.mark.note.trim().replace(/\.$/, "")}.` : "";
      return `In ${topicName(item)}, ${first} can ${can}.${note}`;
    }).join(" "));
  } else {
    const item = byScore[0];
    const can = ability((item.found.bullets[item.mark.level] || [])[0]);
    lines.push(`In ${topicName(item)}, ${first} can ${can}.${item.mark.note ? ` This showed when ${item.mark.note.trim().replace(/\.$/, "")}.` : ""}`);
  }
  const targets = onePerTopic([...items].sort((a, b) => a.score - b.score).filter((item) => item.index < LEVEL_KEYS.length - 1)).slice(0, 2);
  if (targets.length) {
    lines.push(targets.map((item) => {
      const next = ability((item.found.bullets[LEVEL_KEYS[item.index + 1]] || [])[0]);
      return next ? `A next step in ${topicName(item)} is to ${next}.` : "";
    }).filter(Boolean).join(" "));
  } else {
    lines.push(`${first} is working beyond the course in every part assessed here; keep extending the depth and independence of the work.`);
  }
  if (entry.note) lines.push(entry.note.trim());
  return lines.filter(Boolean).join("\n\n");
}

function aiPrompt(asmt, studentId) {
  const student = studentFor(asmt, studentId);
  const items = markedItems(asmt, studentId);
  if (!student || !items.length) return "";
  const entry = asmt.marks[studentId] || {};
  const evidence = items.map((item) => {
    const now = (item.found.bullets[item.mark.level] || []).join(" ");
    const next = item.index < LEVEL_KEYS.length - 1 ? (item.found.bullets[LEVEL_KEYS[item.index + 1]] || []).join(" ") : "";
    return [`Topic: ${topicName(item)}`, `What the student can do: ${now}`,
      `Evidence note: ${item.mark.note || "none"}`, `Next steps: ${next || "extend the depth and independence of the work"}`].join("\n");
  }).join("\n\n");
  return `You are helping an Australian high school teacher write concise feedback for a student.

Student first name: ${student.first_name}
Task: ${asmt.taskContext || asmt.title}
Tone: ${state.settings.tone || "balanced"}
Teacher note to include if relevant: ${entry.note || "none"}

${evidence}

Write one feedback comment to the student.
Rules:
- Do not mention marks, scores, grades, levels or level names, or the rubric.
- Start with what the student can do, using the evidence notes.
- Give one or two clear next steps from the next-step lines, written as actions.
- Use Australian English. Keep it warm, specific and about 30 to 50 words per topic.`;
}

function renderComment() {
  const asmt = markAssessment();
  const entry = asmt && ui.markStudentId ? asmt.marks[ui.markStudentId] : null;
  $("#commentTone").value = state.settings.tone || "balanced";
  $("#commentOutput").value = entry ? entry.comment || "" : "";
  $("#teacherNote").value = entry ? entry.note || "" : "";
  $("#generateAi").hidden = !state.settings.ai.enabled;
  $("#saveBox").innerHTML = asmt && ui.markStudentId && asmt.criteria.length ? saveBar(asmt) : "";
}

async function callAi(prompt) {
  const { endpoint, model } = state.settings.ai;
  const response = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model, messages: [{ role: "user", content: prompt }], temperature: 0.4, max_tokens: 600 }),
  });
  if (!response.ok) throw new Error(`the server answered ${response.status}`);
  const data = await response.json();
  const text = data && data.choices && data.choices[0] && data.choices[0].message && data.choices[0].message.content;
  if (!text) throw new Error("the server's answer had no text");
  return text.replace(/<think>[\s\S]*?<\/think>/g, "").trim();
}

// ---------------------------------------------------------------- settings

function renderSettings() {
  $("#aiEnabled").checked = !!state.settings.ai.enabled;
  $("#aiEndpoint").value = state.settings.ai.endpoint;
  $("#aiModel").value = state.settings.ai.model;
}

// ---------------------------------------------------------------- views and events

function showView(name) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === name));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `${name}View`));
  if (name === "assessments") { renderAssessmentList(); renderAssessmentEditor(); }
  if (name === "mark") renderMarking();
  if (name === "classes") renderClasses();
  if (name === "rubrics") renderRubrics();
  if (name === "settings") renderSettings();
}

document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => showView(tab.dataset.view)));

// Assessments
$("#newAssessment").addEventListener("click", () => {
  ui.assessmentId = newAssessment();
  renderAssessmentList();
  renderAssessmentEditor();
  $("#asmtTitle").select();
});

$("#assessmentSelect").addEventListener("change", (event) => {
  ui.assessmentId = event.target.value || null;
  renderAssessmentList();
  renderAssessmentEditor();
});

$("#assessmentEditor").addEventListener("change", (event) => {
  const t = event.target;
  if (t.id === "asmtTitle") updateAssessment((a) => { a.title = t.value.trim() || "Untitled assessment"; });
  else if (t.id === "asmtDate") updateAssessment((a) => { a.date = t.value || today(); });
  else if (t.dataset.pick) updateAssessment((a) => {
    const [setId, outcome, topic, component] = t.dataset.pick.split("|");
    if (t.checked) a.criteria.push({ setId, outcome, topic, component, label: "" });
    else a.criteria = a.criteria.filter((c) => criterionKey(c) !== t.dataset.pick);
  }, "preview");
  else if (t.dataset.label !== undefined) updateAssessment((a) => { a.criteria[Number(t.dataset.label)].label = t.value; }, "preview");
  else if (t.id === "setFilter") { ui.setFilter = t.value; $("#picker").innerHTML = renderPicker(state.assessments[ui.assessmentId]); }
});

$("#assessmentEditor").addEventListener("input", (event) => {
  if (event.target.id !== "pickSearch") return;
  ui.search = event.target.value;
  $("#picker").innerHTML = renderPicker(state.assessments[ui.assessmentId]);
});

$("#assessmentEditor").addEventListener("click", (event) => {
  const t = event.target.closest("button");
  if (!t) return;
  const asmt = state.assessments[ui.assessmentId];
  if (t.dataset.unpick !== undefined) {
    updateAssessment((a) => { a.criteria.splice(Number(t.dataset.unpick), 1); }, "preview");
    $("#picker").innerHTML = renderPicker(asmt);
  } else if (t.dataset.move !== undefined) updateAssessment((a) => {
    const i = Number(t.dataset.move), j = i + Number(t.dataset.dir);
    if (j < 0 || j >= a.criteria.length) return;
    [a.criteria[i], a.criteria[j]] = [a.criteria[j], a.criteria[i]];
  }, "preview");
  else if (t.id === "printRubric") {
    if (!asmt.criteria.length) return toast("Add criteria first");
    printRubric(asmt);
  } else if (t.id === "canvasSimple" || t.id === "canvasRanged") {
    if (!asmt.criteria.length) return toast("Add criteria first");
    const ranged = t.id === "canvasRanged";
    downloadFile(`${safeFilename(asmt.title)}-${ranged ? "ranged" : "simple"}-canvas-rubric.csv`, canvasRubric(asmt, ranged));
    toast("Canvas rubric downloaded");
  } else if (t.id === "exportMarks") {
    exportMarks(asmt, t.dataset.export);
    renderAssessmentList();
    renderRubricPreview();
  } else if (t.id === "markThis") {
    ui.markAssessmentId = asmt.id;
    ui.markClassKey = null;
    ui.markStudentId = null;
    showView("mark");
  } else if (t.id === "copyAssessment") {
    const id = newId("asmt");
    state.assessments[id] = { ...JSON.parse(JSON.stringify(asmt)), id, title: `${asmt.title} (copy)`, marks: {}, created: new Date().toISOString() };
    save();
    ui.assessmentId = id;
    renderAssessmentList();
    renderAssessmentEditor();
  } else if (t.id === "deleteAssessment") {
    const marked = Object.values(asmt.marks).filter(hasMarks).length;
    if (!confirm(`Delete "${asmt.title}"${marked ? ` and the marks for ${marked} students` : ""}? Export the marks first if you need them.`)) return;
    delete state.assessments[asmt.id];
    save();
    ui.assessmentId = null;
    renderAssessmentList();
    renderAssessmentEditor();
  }
});

// Marking
$("#markAssessment").addEventListener("change", (event) => { ui.markAssessmentId = event.target.value; ui.markClassKey = null; ui.markStudentId = null; renderMarking(); });
$("#markClass").addEventListener("change", (event) => {
  ui.markClassKey = event.target.value || null;
  ui.markStudentId = null;
  const asmt = markAssessment();
  if (asmt && ui.markClassKey) { asmt.lastClassKey = ui.markClassKey; save(); }
  renderMarking();
});
$("#studentList").addEventListener("click", (event) => {
  const item = event.target.closest("[data-student]");
  if (!item) return;
  ui.markStudentId = item.dataset.student;
  renderMarking();
});
$("#saveBox").addEventListener("click", (event) => {
  const t = event.target.closest("button");
  if (!t || t.disabled || !markAssessment()) return;
  if (!saveResult(markAssessment(), ui.markStudentId)) return;
  toast("Result saved. It is ready to export.");
  if (t.id === "saveNext") stepStudent(1);
  else renderMarking();
});
$("#exportBox").addEventListener("click", (event) => {
  const t = event.target.closest("button");
  if (!t || t.disabled || !markAssessment()) return;
  exportMarks(markAssessment(), t.dataset.export);
  renderMarking();
});

function stepStudent(dir) {
  const asmt = markAssessment();
  if (!asmt) return;
  const students = classStudents(ui.markClassKey);
  const i = students.findIndex((s) => s.student_id === ui.markStudentId);
  const next = students[i < 0 ? 0 : i + dir];
  if (next) { ui.markStudentId = next.student_id; renderMarking(); window.scrollTo(0, 0); }
}
$("#prevStudent").addEventListener("click", () => stepStudent(-1));
$("#nextStudent").addEventListener("click", () => stepStudent(1));

$("#markingList").addEventListener("click", (event) => {
  const t = event.target.closest("button");
  if (!t || t.disabled) return;
  if (t.dataset.level !== undefined) setMark(t.dataset.key, { level: t.dataset.level || null });
  else if (t.dataset.modifier) setMark(t.dataset.key, { modifier: t.dataset.modifier });
  else return;
  renderMarking();
});

$("#markingList").addEventListener("change", (event) => {
  const key = event.target.dataset.note;
  if (!key) return;
  const asmt = markAssessment();
  const entry = markEntry(asmt, ui.markStudentId, true);
  entry.criteria[key] = { ...(entry.criteria[key] || {}), note: event.target.value };
  if (!entry.criteria[key].level && !entry.criteria[key].note) delete entry.criteria[key];
  if (!entry.commentEdited) entry.comment = templateComment(asmt, ui.markStudentId);
  save();
  renderComment();
});

$("#taskContext").addEventListener("change", (event) => {
  const asmt = markAssessment();
  if (!asmt) return;
  asmt.taskContext = event.target.value.trim();
  Object.entries(asmt.marks).forEach(([id, entry]) => { if (!entry.commentEdited) entry.comment = templateComment(asmt, id); });
  save();
  renderComment();
});

$("#teacherNote").addEventListener("change", (event) => {
  const asmt = markAssessment();
  if (!asmt || !ui.markStudentId) return;
  const entry = markEntry(asmt, ui.markStudentId, true);
  entry.note = event.target.value;
  if (!entry.commentEdited) entry.comment = templateComment(asmt, ui.markStudentId);
  save();
  renderComment();
});

$("#commentTone").addEventListener("change", (event) => {
  state.settings.tone = event.target.value;
  const asmt = markAssessment();
  if (asmt) Object.entries(asmt.marks).forEach(([id, entry]) => { if (!entry.commentEdited) entry.comment = templateComment(asmt, id); });
  save();
  renderComment();
});

$("#commentOutput").addEventListener("change", (event) => {
  const asmt = markAssessment();
  if (!asmt || !ui.markStudentId) return;
  const entry = markEntry(asmt, ui.markStudentId, true);
  entry.comment = event.target.value;
  entry.commentEdited = true;
  save();
});

$("#regenerateComment").addEventListener("click", () => {
  const asmt = markAssessment();
  if (!asmt || !ui.markStudentId) return;
  const entry = markEntry(asmt, ui.markStudentId, true);
  entry.comment = templateComment(asmt, ui.markStudentId);
  entry.commentEdited = false;
  save();
  renderComment();
});

$("#copyComment").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("#commentOutput").value);
  toast("Comment copied");
});

$("#copyAiPrompt").addEventListener("click", async () => {
  const asmt = markAssessment();
  const prompt = asmt && ui.markStudentId ? aiPrompt(asmt, ui.markStudentId) : "";
  if (!prompt) return toast("Mark at least one criterion first");
  await navigator.clipboard.writeText(prompt);
  $("#aiStatus").textContent = "Prompt copied. Paste it into Copilot or another AI tool, then paste its reply into the comment box.";
});

$("#generateAi").addEventListener("click", async () => {
  const asmt = markAssessment();
  const studentId = ui.markStudentId;
  const prompt = asmt && studentId ? aiPrompt(asmt, studentId) : "";
  if (!prompt) return toast("Mark at least one criterion first");
  $("#aiStatus").textContent = "Writing...";
  try {
    const text = await callAi(prompt);
    const entry = markEntry(asmt, studentId, true);
    entry.comment = text;
    entry.commentEdited = true;
    save();
    if (ui.markStudentId === studentId) renderComment();
    $("#aiStatus").textContent = "Done. Read it over and edit as needed.";
  } catch (error) {
    $("#aiStatus").textContent = `The AI server could not be reached (${error.message}). Check Settings, or use Copy AI prompt.`;
  }
});

// Classes
$("#classFile").addEventListener("change", async (event) => {
  const results = [];
  for (const file of event.target.files) results.push(importClassCsv(await file.text(), file.name));
  event.target.value = "";
  renderClasses(results);
});

$("#classList").addEventListener("click", (event) => {
  const key = event.target.dataset.removeClass;
  if (!key) return;
  const used = Object.values(state.assessments).filter((a) => Object.values(a.marks).some((e) => e.classKey === key)).length;
  if (!confirm(`Remove ${classLabel(state.classes[key])}?${used ? ` ${used} assessment(s) have marks for it. The marks are kept and can still be exported.` : ""}`)) return;
  delete state.classes[key];
  save();
  renderClasses();
});

// Rubric sets
async function onLibraryFiles(event) {
  const report = await installFiles([...event.target.files]);
  event.target.value = "";
  renderRubrics(report);
}
$("#libraryFolder").addEventListener("change", onLibraryFiles);
$("#libraryFiles").addEventListener("change", onLibraryFiles);

$("#setList").addEventListener("click", (event) => {
  const id = event.target.dataset.removeSet;
  if (!id) return;
  const used = Object.values(state.assessments).filter((a) => a.criteria.some((c) => c.setId === id)).length;
  if (!confirm(`Remove ${state.sets[id].name}?${used ? ` ${used} assessment(s) use it; their marks are kept, and it comes back with Update rubrics.` : ""}`)) return;
  delete state.sets[id];
  save();
  renderRubrics();
});

// Settings
$("#downloadBackup").addEventListener("click", () => {
  downloadFile(`rubric-tool-suite-backup-${today()}.json`, JSON.stringify({ backup: "rubric-tool-suite", savedAt: new Date().toISOString(), state }, null, 1), "application/json");
});

$("#restoreBackup").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    if (data.backup !== "rubric-tool-suite" || !data.state) throw new Error("not a backup");
    if (!confirm(`Replace everything in this browser with the backup from ${data.savedAt || "an earlier date"}?`)) return;
    Object.keys(state).forEach((k) => delete state[k]);
    Object.assign(state, emptyState(), data.state);
    save();
    toast("Backup restored");
    showView("assessments");
  } catch {
    toast("That file is not a Rubric Tool Suite backup", "error");
  }
});

$("#aiEnabled").addEventListener("change", (e) => { state.settings.ai.enabled = e.target.checked; save(); });
$("#aiEndpoint").addEventListener("change", (e) => { state.settings.ai.endpoint = e.target.value.trim() || AI_DEFAULTS.endpoint; save(); renderSettings(); });
$("#aiModel").addEventListener("change", (e) => { state.settings.ai.model = e.target.value.trim() || AI_DEFAULTS.model; save(); renderSettings(); });
$("#testAi").addEventListener("click", async () => {
  $("#aiTestStatus").textContent = "Testing...";
  try {
    const reply = await callAi("Reply with the single word: ready");
    $("#aiTestStatus").textContent = `Connected. The server replied: ${reply.slice(0, 80)}`;
  } catch (error) {
    $("#aiTestStatus").textContent = `Could not connect (${error.message}). Is the server running, and does it allow browser requests (CORS)?`;
  }
});

$("#clearAll").addEventListener("click", () => {
  if (!confirm("Remove every assessment, mark, class and rubric set from this browser?")) return;
  if (!confirm("Last check: this cannot be undone. Remove everything?")) return;
  localStorage.removeItem(STORE_KEY);
  location.reload();
});

window.addEventListener("afterprint", () => { $("#printArea").innerHTML = ""; });

ui.assessmentId = assessmentsInOrder()[0] ? assessmentsInOrder()[0].id : null;
showView(Object.keys(state.sets).length ? "assessments" : "rubrics");
