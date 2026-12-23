"use strict";
const $ = id => document.getElementById(id);
const LABEL = { jpg: "JPG", png: "PNG", webp: "WebP", pdf: "PDF", gif: "GIF", mp4: "MP4", webm: "WebM", mov: "MOV", mkv: "MKV",
  avi: "AVI", mp3: "MP3", wav: "WAV", m4a: "M4A", flac: "FLAC", ogg: "OGG", opus: "Opus" };
const AUDIO = ["mp3", "wav", "m4a", "flac", "ogg", "opus"], VIDEO = ["mp4", "webm", "mov", "mkv", "avi"];
const STOPPED = "Stopped. Nothing was saved.";
const ICON = { image: "image", gif: "video", pdf: "pdf", video: "video", audio: "audio" };

// Each setting appears only while a file in the list uses it.
const SETTINGS = [
  { key: "page", title: "PDF page size", choices: [["fit", "Fit image"], ["a4", "A4"], ["letter", "Letter"]], used: i => i.target === "pdf" },
  { key: "dpi", title: "Image detail", choices: [[72, "Screen"], [150, "Standard"], [300, "Print"]], used: i => i.kind === "pdf" },
  { key: "quality", title: "Quality", choices: [["small", "Small file"], ["balanced", "Balanced"], ["high", "High"]],
    used: i => VIDEO.includes(i.target) || ["jpg", "webp"].includes(i.target) },
  { key: "height", title: "Video size", choices: [[0, "Original"], [1080, "1080p"], [720, "720p"], [480, "480p"]], used: i => VIDEO.includes(i.target) },
  { key: "gif_width", title: "GIF width", choices: [[320, "320"], [480, "480"], [720, "720"], [0, "Original"]], used: i => i.target === "gif",
    note: "Long or wide GIFs get very large." },
  { key: "gif_fps", title: "GIF frames per second", choices: [[10, "10"], [15, "15"], [24, "24"]], used: i => i.target === "gif" },
  { key: "bitrate", title: "Sound quality (kbps)", choices: [[128, "128"], [192, "192"], [256, "256"], [320, "320"]],
    used: i => ["mp3", "m4a", "ogg", "opus"].includes(i.target) },
];

let targets = {}, items = [], jobs = new Map(), nextJob = 1;
let options = { page: "fit", dpi: 150, quality: "balanced", height: 0, gif_width: 480, gif_fps: 15, bitrate: 192 };
let last = {}, combine = false, outDir = null;

const api = () => window.pywebview.api;
const busy = i => i.state === "queued" || i.state === "running";
const ready = i => !i.error && i.target && !busy(i) && i.state !== "done";
const joins = i => combine && i.target === "pdf" && !i.error;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
function icon(name) {
  const t = document.createElement("template");
  t.innerHTML = `<svg aria-hidden="true"><use href="#i-${name}"/></svg>`;
  return t.content.firstChild;
}
const iconButton = (name, label, onclick) => {
  const b = el("button", { type: "button", className: "icon", title: label, onclick }, icon(name));
  b.setAttribute("aria-label", label);
  return b;
};
const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const bytes = n => n < 1000 ? `${n} B` : n < 999500 ? `${Math.round(n / 1000)} KB` : n < 1e9 ? `${(n / 1e6).toFixed(1)} MB` : `${(n / 1e9).toFixed(2)} GB`;
function clock(s) {
  s = Math.max(1, Math.round(s));
  const two = n => String(n).padStart(2, "0");
  return s >= 3600 ? `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
}

function choicesFor(i) {
  const all = targets[i.kind] || [];
  return i.has_audio === false ? all.filter(t => !AUDIO.includes(t)) : all;
}
function defaultTarget(i) {
  const all = choicesFor(i), ext = i.name.split(".").pop().toLowerCase();
  if (all.includes(last[i.kind]) && last[i.kind] !== ext) return last[i.kind];
  return (i.kind === "video" && ext !== "mp4" ? "mp4" : null) || all.find(t => t !== ext) || null;
}
function facts(i) {
  const f = [i.name.split(".").pop().toUpperCase()];
  if (i.size != null) f.push(bytes(i.size));
  if (i.pages) f.push(count(i.pages, "page"));
  if (i.width) f.push(`${i.width} × ${i.height}`);
  if (i.duration) f.push(clock(i.duration));
  return f.join("  ·  ");
}

function setTarget(i, target) {
  i.target = target;
  last[i.kind] = target;
  i.state = i.problem = null;
  i.outputs = [];
}

function row(i) {
  const li = el("li", { className: "row" });
  li.dataset.path = i.path;
  const thumb = el("div", { className: "thumb" }, i.thumb ? el("img", { src: i.thumb, alt: "" }) : icon(ICON[i.kind] || "pdf"));
  const meta = el("div", { className: "meta", textContent: facts(i) });
  const body = el("div", {}, el("div", { className: "name", textContent: i.name, title: i.path }), meta);
  const side = el("div", { className: "side" });

  if (i.error || i.problem) {
    meta.textContent = i.error || i.problem;
    if (i.problem !== STOPPED) meta.classList.add("bad");
  } else if (i.state === "done") {
    const n = i.outputs.length;
    meta.textContent = n > 1 ? `Saved ${n} images` : `Saved as ${i.outputs[0].split("\\").pop()}`;
    meta.classList.add("good");
  }
  if (busy(i)) {
    body.append(el("div", { className: "bar" }, el("i")));
    side.append(el("span", { className: "pct" }), iconButton("x", `Stop converting ${i.name}`, () => api().cancel(i.job)));
  } else {
    if (i.state === "done") {
      if (i.outputs.length === 1) side.append(el("button", { type: "button", className: "quiet", textContent: "Open", onclick: () => use("open", i) }));
      side.append(iconButton("folder", "Show in folder", () => use("reveal", i)));
    }
    if (joins(i) && i.state !== "done") {
      const peers = items.filter(joins), at = peers.indexOf(i);
      if (peers.length > 1) {
        const up = iconButton("up", `Move ${i.name} up`, () => move(i, peers[at - 1])), down = iconButton("down", `Move ${i.name} down`, () => move(i, peers[at + 1]));
        up.disabled = at === 0;
        down.disabled = at === peers.length - 1;
        side.append(up, down);
      }
    }
    if (!i.error && i.kind) {
      const select = el("select", { onchange: e => { setTarget(i, e.target.value); render(); save(); } });
      select.setAttribute("aria-label", `Convert ${i.name} to`);
      for (const t of choicesFor(i)) select.append(new Option(LABEL[t], t, false, t === i.target));
      side.append(el("span", { className: "to" }, icon("arrow"), select));
    }
    side.append(iconButton("x", `Remove ${i.name}`, () => { items = items.filter(o => o !== i); render(); }));
  }
  li.append(thumb, body, side);
  return li;
}

async function use(action, i) {
  if (!await api()[action](i.outputs[0])) {
    i.state = null;
    i.problem = "The converted file has been moved or deleted.";
    render();
  }
}
function move(a, b) {
  const x = items.indexOf(a), y = items.indexOf(b);
  [items[x], items[y]] = [items[y], items[x]];
  render();
}

function drawProgress(i) {
  const li = [...$("list").children].find(n => n.dataset.path === i.path), bar = li?.querySelector(".bar i");
  if (!bar) return;
  bar.style.transform = `scaleX(${i.progress || 0})`;
  li.querySelector(".pct").textContent = i.state === "queued" ? "Waiting" : `${Math.floor((i.progress || 0) * 100)}%`;
}

function renderSettings() {
  const box = $("settings"), active = items.filter(i => !i.error && i.target), focus = document.activeElement?.dataset?.focus;
  box.replaceChildren();
  if (active.filter(i => i.target === "pdf").length > 1) {
    const input = el("input", { type: "checkbox", checked: combine, onchange: e => {
      combine = e.target.checked;
      items.filter(i => i.target === "pdf" && !busy(i)).forEach(i => { i.state = i.problem = null; });
      render(); save();
    } });
    input.dataset.focus = "combine";
    box.append(el("label", { className: "check" }, input, el("span", {}, el("b", { textContent: "Combine into one PDF" }),
      el("small", { textContent: "Pages follow the order of the list." }))));
  }
  for (const s of SETTINGS.filter(s => active.some(s.used))) {
    const seg = el("div", { className: "seg" });
    for (const [value, label] of s.choices) {
      const input = el("input", { type: "radio", name: s.key, checked: options[s.key] === value, onchange: () => {
        options[s.key] = value;
        // A finished file can be converted again with the new setting.
        items.filter(i => i.state === "done" && s.used(i)).forEach(i => { i.state = null; });
        render(); save();
      } });
      input.dataset.focus = s.key + value;
      seg.append(el("label", {}, input, el("span", { textContent: label })));
    }
    box.append(el("fieldset", {}, el("legend", { textContent: s.title }), seg, ...(s.note ? [el("p", { className: "note", textContent: s.note })] : [])));
  }
  if (focus) box.querySelector(`[data-focus="${focus}"]`)?.focus();
}

function renderFooter() {
  const waiting = items.filter(ready).length, running = items.filter(busy).length, done = items.filter(i => i.state === "done").length;
  $("where").textContent = outDir ? outDir.split("\\").filter(Boolean).pop() : "original folder";
  $("where").title = outDir || "Each converted file is saved next to its original";
  $("same").hidden = !outDir;
  $("stop").hidden = !running;
  $("clear").disabled = !!running;
  $("go").disabled = !waiting;
  $("go").textContent = waiting ? `Convert ${count(waiting, "file")}` : running ? "Converting" : done ? "All done" : "Convert";
  $("summary").textContent = running ? `${count(running, "file")} left` : "";
}

function render() {
  document.body.classList.toggle("empty", !items.length);
  $("count").textContent = count(items.length, "file");
  const top = $("list").scrollTop;
  $("list").replaceChildren(...items.map(row));
  $("list").scrollTop = top;
  items.filter(busy).forEach(drawProgress);

  const idle = items.filter(i => !i.error && i.kind && !busy(i));
  const shared = idle.length > 1 ? choicesFor(idle[0]).filter(t => idle.every(i => choicesFor(i).includes(t))) : [];
  $("all-wrap").hidden = !shared.length;
  const same = idle.every(i => i.target === idle[0].target) ? idle[0]?.target : null;
  $("all").replaceChildren(...(same ? [] : [new Option("Choose", "", true, true)]), ...shared.map(t => new Option(LABEL[t], t, false, t === same)));
  renderSettings();
  renderFooter();
}

function save() { api().save_settings({ options, last, combine, outDir }); }

function convert() {
  const todo = items.filter(ready), joined = todo.filter(joins);
  const groups = joined.length > 1 ? [joined, ...todo.filter(i => !joined.includes(i)).map(i => [i])] : todo.map(i => [i]);
  for (const group of groups) {
    const id = `job-${nextJob++}`;
    jobs.set(id, group);
    for (const i of group) Object.assign(i, { job: id, state: "queued", progress: 0, problem: null, outputs: [] });
    api().start({ id, inputs: group.map(i => i.path), target: group[0].target, options, out_dir: outDir });
  }
  render();
}

const receive = {
  add({ items: added }) {
    for (const a of added) {
      const old = items.find(i => i.path === a.path);
      if (old) continue;
      const i = { ...a, outputs: [], error: a.kind ? null : "This file type isn't supported." };
      i.target = i.kind ? defaultTarget(i) : null;
      items.push(i);
    }
    render();
  },
  probe({ type, ...info }) {
    const i = items.find(i => i.path === info.path);
    if (!i) return;
    Object.assign(i, info);
    if (i.target && !choicesFor(i).includes(i.target)) i.target = defaultTarget(i);
    render();
  },
  job({ id, state, progress, outputs, error }) {
    const group = (jobs.get(id) || []).filter(i => i.job === id);
    const changed = group.some(i => i.state !== state);
    for (const i of group) Object.assign(i, { state: state === "error" || state === "cancelled" ? null : state, progress, outputs,
      problem: state === "error" ? error : state === "cancelled" ? STOPPED : null });
    if (changed) render(); else group.forEach(drawProgress);
    if (["done", "error", "cancelled"].includes(state)) jobs.delete(id);
  },
};
window.recast = { receive: event => receive[event.type](event) };

const pick = () => api().pick_files();
$("drop").onclick = pick;
$("add").onclick = pick;
$("go").onclick = convert;
$("clear").onclick = () => { items = []; render(); };
$("stop").onclick = () => [...jobs.keys()].reverse().forEach(id => api().cancel(id));
$("all").onchange = e => { items.filter(i => !i.error && i.kind && !busy(i)).forEach(i => setTarget(i, e.target.value)); render(); save(); };
$("choose").onclick = async () => { const dir = await api().pick_folder(); if (dir) { outDir = dir; renderFooter(); save(); } };
$("same").onclick = () => { outDir = null; renderFooter(); save(); };

// Python receives the drop itself; this only shows where files will land.
let depth = 0;
const over = on => document.body.classList.toggle("over", on);
addEventListener("dragenter", e => { e.preventDefault(); depth++; over(true); });
addEventListener("dragover", e => e.preventDefault());
addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; over(false); } });
addEventListener("drop", e => { e.preventDefault(); depth = 0; over(false); }, true);
addEventListener("contextmenu", e => e.preventDefault());

async function boot() {
  const { targets: t, settings: s } = await api().boot();
  targets = t;
  for (const { key, choices } of SETTINGS) if (choices.some(([v]) => v === s.options?.[key])) options[key] = s.options[key];
  last = s.last || {}; combine = !!s.combine; outDir = s.outDir || null;
  render();
}
if (window.pywebview?.api?.boot) boot(); else addEventListener("pywebviewready", boot, { once: true });
