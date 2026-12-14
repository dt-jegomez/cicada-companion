// Cicada Companion panel. No framework, no external requests: everything comes from this companion.
"use strict";

const TOKEN = document.querySelector('meta[name="companion-token"]').content;
const LANGS = ["es", "en"];
let strings = {};
let lang = "en";
let lastStatus = null;

// --- strings -------------------------------------------------------------------------------------------

function t(key, vars) {
  let s = strings[key] ?? key;
  for (const [k, v] of Object.entries(vars || {})) s = s.replaceAll(`{${k}}`, v);
  return s;
}

async function setLanguage(code) {
  lang = LANGS.includes(code) ? code : "en";
  strings = await (await fetch(`/panel/static/i18n/${lang}.json`)).json();
  document.documentElement.lang = lang;
  document.getElementById("lang").value = lang;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  for (const el of document.querySelectorAll("[data-i18n-placeholder]")) el.placeholder = t(el.dataset.i18nPlaceholder);
  if (lastStatus) renderStatus(lastStatus);
  if (settingsData) renderSettings(settingsData);
  loadVoices();
  loadGlossary();
}

function startLanguage() {
  const saved = localStorage.getItem("companion-lang");
  if (saved) return saved;
  return (navigator.language || "en").toLowerCase().startsWith("es") ? "es" : "en";
}

// --- helpers -------------------------------------------------------------------------------------------

const $ = (id) => document.getElementById(id);

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined) node.append(c);
  return node;
}

async function api(path, options = {}) {
  const opts = { ...options, headers: { ...(options.headers || {}) } };
  if (opts.method && opts.method !== "GET") opts.headers["X-Companion-Token"] = TOKEN;
  if (opts.json !== undefined) {
    opts.body = JSON.stringify(opts.json);
    opts.headers["Content-Type"] = "application/json";
    delete opts.json;
  }
  const r = await fetch(`/panel/api/${path}`, opts);
  const type = r.headers.get("content-type") || "";
  const data = type.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const err = new Error(r.status === 403 ? t("reload_page") : (data && data.error) || data.detail || `HTTP ${r.status}`);
    err.status = r.status;
    err.data = data;
    throw err;
  }
  return data;
}

function say(id, text, kind) {
  const node = $(id);
  node.textContent = text || "";
  node.className = "msg" + (kind ? " " + kind : "");
}

async function copy(text, button) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = el("textarea", {}, text);
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
  if (button) {
    const before = button.textContent;
    button.textContent = t("copied");
    setTimeout(() => (button.textContent = before), 1500);
  }
}

function copyButton(text) {
  const b = el("button", { class: "copy", type: "button" }, t("copy"));
  b.addEventListener("click", () => copy(text, b));
  return b;
}

// --- tabs ----------------------------------------------------------------------------------------------

function showTab(name) {
  for (const b of document.querySelectorAll(".tabs button")) b.classList.toggle("active", b.dataset.tab === name);
  for (const s of document.querySelectorAll(".tab")) s.hidden = s.id !== `tab-${name}`;
  location.hash = name;
  if (name === "log") loadLog();
  if (name === "settings") loadSettings();
}

// --- status --------------------------------------------------------------------------------------------

const COMPONENT_KEYS = { whisper: "comp_whisper", voice: "comp_voice", opus_mt: "comp_opus_mt", llm: "comp_llm" };
const STATE_KEYS = { off: "cstate_off", pending: "cstate_pending", loading: "cstate_loading",
                     ready: "cstate_ready", failed: "cstate_failed" };

function pillText(s) {
  if (s.level === "green") return t("state_ready");
  if (s.level === "red") return t("state_error");
  return s.state === "ready" ? t("state_warning") : t("state_loading");
}

function renderStatus(s) {
  lastStatus = s;
  $("offline").hidden = true;
  const pill = $("pill");
  pill.className = `pill ${s.level}`;
  $("pill-text").textContent = pillText(s);

  const banner = $("state-banner");
  banner.hidden = s.level === "green";
  banner.className = `banner ${s.level === "red" ? "red" : "yellow"}`;
  if (s.problem === "problem_loading") banner.textContent = t("problem_loading");
  else if (s.problem_component) banner.textContent = t(`problem_${s.problem_component}`);

  const rows = [];
  for (const [name, c] of Object.entries(s.components)) {
    const details = [];
    if (c.model) details.push(c.model);
    if (c.device) details.push(c.device);
    if (c.seconds !== null && c.seconds !== undefined) details.push(`${c.seconds} s`);
    if (c.detail) details.push(t(`llm_${c.detail}`));
    rows.push(el("tr", {},
      el("td", { class: "label" }, t(COMPONENT_KEYS[name])),
      el("td", {},
        el("span", { class: `state ${c.state}` }, t(STATE_KEYS[c.state] || c.state)),
        el("div", { class: "small" }, details.join(" · ")),
        c.cpu_fallback ? el("div", { class: "warn" }, t("whisper_cpu_warning")) : null,
        c.error ? el("div", { class: "err" }, c.error) : null)));
  }
  $("components").replaceChildren(...rows);

  const g = s.gpu || {};
  if (g.found) {
    const pct = Math.round((100 * g.used_mb) / Math.max(1, g.total_mb));
    $("gpu").replaceChildren(
      el("div", {}, el("strong", {}, g.name)),
      el("div", { class: "bar" }, el("div", { style: `width:${pct}%` })),
      el("div", { class: "small" }, t("gpu_vram", { used: (g.used_mb / 1024).toFixed(1), total: (g.total_mb / 1024).toFixed(1), pct })),
      el("div", { class: "small" }, t("gpu_driver", { driver: g.driver })));
  } else {
    $("gpu").replaceChildren(el("p", { class: "hint" }, t("gpu_none")));
  }
  if (s.hardware === "cpu") $("gpu").append(el("p", { class: "hint" }, t("hardware_cpu")));

  const c = s.cicada;
  $("exposed").hidden = !c.exposed;
  const values = [[t("cicada_url"), c.url]];
  if (c.lan_url) values.push([t("cicada_lan_url"), c.lan_url]);
  values.push([t("cicada_api_key"), null]);
  values.push([t("cicada_translate_model"), c.translate_model]);
  values.push([t("cicada_hear_model"), c.hear_model]);
  if (c.voice_model) values.push([t("cicada_voice_model"), c.voice_model]);
  for (const v of c.voices) values.push([t("cicada_voice_name"), v]);
  $("cicada").replaceChildren(...values.map(([label, value]) => el("tr", {},
    el("td", { class: "label" }, label),
    el("td", {}, value === null ? el("span", { class: "small" }, t("cicada_api_key_value"))
                                : el("span", {}, el("code", {}, value), " ", copyButton(value))))));
}

let statusTimer = null;
async function pollStatus() {
  clearTimeout(statusTimer);
  let wait = 10000;
  try {
    const s = await api("status");
    renderStatus(s);
    if (s.state !== "ready") wait = 2000;
  } catch (e) {
    $("offline").hidden = false;
    $("pill").className = "pill red";
    $("pill-text").textContent = t("state_offline");
    wait = 2000;
  }
  statusTimer = setTimeout(pollStatus, wait);
}

// --- voices --------------------------------------------------------------------------------------------

let voicesData = null;

async function loadVoices() {
  try {
    voicesData = await api("voices");
  } catch {
    return;
  }
  const v = voicesData;
  $("voices-empty").hidden = v.voices.length > 0;
  $("voice-list").replaceChildren(...v.voices.map((x) => el("tr", {},
    el("td", {}, el("strong", {}, x.name), el("div", { class: "small" }, x.file)),
    el("td", {}, x.seconds === null ? t("length_unknown") : `${x.seconds} s`,
      x.warning === "short" ? el("div", { class: "warn" }, t("voice_too_short")) : null,
      x.warning === "long" ? el("div", { class: "warn" }, t("voice_too_long")) : null,
      x.valid_name ? null : el("div", { class: "warn" }, t("voice_bad_name"))),
    el("td", {}, x.valid_name ? el("audio", { controls: true, preload: "none",
      src: `/panel/api/voices/${encodeURIComponent(x.name)}/audio?ts=${Date.now()}` }) : null),
    el("td", {}, x.valid_name ? el("button", { class: "danger", type: "button", onclick: () => deleteVoice(x.name) }, t("delete")) : null))));

  const select = $("try-voice");
  const before = select.value;
  select.replaceChildren(el("option", { value: "" }, t("default_voice")),
    ...v.voices.filter((x) => x.valid_name).map((x) => el("option", { value: x.name }, x.name)));
  const named = [...select.options].map((o) => o.value).filter(Boolean);
  select.value = named.includes(before) ? before : named[0] || "";
  const off = $("try-off");
  off.hidden = v.ready;
  off.textContent = !v.enabled ? t("try_voice_off") : v.voice_state === "failed" ? t("try_voice_failed", { error: v.voice_error || "" })
    : t("try_voice_loading");
  $("try-go").disabled = !v.ready;
}

async function deleteVoice(name) {
  if (!confirm(t("delete_confirm", { name }))) return;
  try {
    await api(`voices/${encodeURIComponent(name)}`, { method: "DELETE" });
  } catch (e) {
    alert(e.message);
  }
  loadVoices();
}

function validName(name) {
  return /^[A-Za-z0-9_-]{1,40}$/.test(name);
}

async function saveVoice(name, blob, filename, msgId) {
  if (!validName(name)) return say(msgId, t("voice_name_rule"), "bad");
  const send = (replace) => api(`voices/${encodeURIComponent(name)}${replace ? "?replace=1" : ""}`, {
    method: "PUT", body: blob, headers: { "Content-Type": "application/octet-stream", "X-Filename": filename } });
  try {
    try {
      await send(false);
    } catch (e) {
      if (e.status !== 409 || !confirm(t("replace_confirm", { name }))) throw e;
      await send(true);
    }
    say(msgId, t("voice_saved", { name }), "ok");
    loadVoices();
  } catch (e) {
    say(msgId, e.status === 413 ? t("too_large") : e.status === 415 ? t("wrong_type") : e.message, "bad");
  }
}

// Recording: raw samples through an AudioContext, written as a 16-bit mono WAV here, so the companion needs no decoder.
const rec = { stream: null, ctx: null, node: null, chunks: [], rate: 48000, started: 0, timer: null, blob: null };
const MAX_SECONDS = 30;

async function startRecording() {
  say("rec-msg", "");
  try {
    rec.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
  } catch {
    return say("rec-msg", t("mic_denied"), "bad");
  }
  rec.ctx = new AudioContext();
  rec.rate = rec.ctx.sampleRate;
  rec.chunks = [];
  const source = rec.ctx.createMediaStreamSource(rec.stream);
  rec.node = rec.ctx.createScriptProcessor(4096, 1, 1);
  rec.node.onaudioprocess = (ev) => {
    const data = ev.inputBuffer.getChannelData(0);
    rec.chunks.push(new Float32Array(data));
    let peak = 0;
    for (const x of data) peak = Math.max(peak, Math.abs(x));
    $("rec-level").value = peak;
  };
  source.connect(rec.node);
  rec.node.connect(rec.ctx.destination);
  rec.started = performance.now();
  $("rec-start").hidden = true;
  $("rec-stop").hidden = false;
  $("rec-save").disabled = true;
  rec.timer = setInterval(() => {
    const s = (performance.now() - rec.started) / 1000;
    $("rec-time").textContent = `${s.toFixed(1)} s`;
    if (s >= MAX_SECONDS) stopRecording();
  }, 100);
}

function stopRecording() {
  clearInterval(rec.timer);
  rec.node.disconnect();
  rec.stream.getTracks().forEach((tr) => tr.stop());
  rec.ctx.close();
  $("rec-level").value = 0;
  $("rec-start").hidden = false;
  $("rec-stop").hidden = true;
  const length = rec.chunks.reduce((n, c) => n + c.length, 0);
  const samples = new Float32Array(length);
  let at = 0;
  for (const c of rec.chunks) { samples.set(c, at); at += c.length; }
  rec.blob = wavBlob(samples, rec.rate);
  const seconds = length / rec.rate;
  const preview = $("rec-preview");
  preview.src = URL.createObjectURL(rec.blob);
  preview.hidden = false;
  $("rec-save").disabled = false;
  say("rec-msg", seconds < 10 ? t("voice_too_short") : t("record_done", { s: seconds.toFixed(1) }), seconds < 10 ? "bad" : "ok");
}

function wavBlob(samples, rate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buffer);
  const text = (o, s) => [...s].forEach((ch, i) => v.setUint8(o + i, ch.charCodeAt(0)));
  text(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE"); text(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  text(36, "data"); v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const x = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

async function tryVoice() {
  const text = $("try-text").value.trim();
  if (!text) return;
  say("try-msg", t("try_working"));
  $("try-go").disabled = true;
  try {
    const r = await fetch("/v1/audio/speech", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: voicesData.model, input: text, voice: $("try-voice").value || undefined,
                             response_format: "wav", language: "en" }) });
    if (!r.ok) throw new Error((await r.json()).error?.message || `HTTP ${r.status}`);
    const audio = $("try-audio");
    audio.src = URL.createObjectURL(await r.blob());
    audio.hidden = false;
    audio.play();
    say("try-msg", "");
  } catch (e) {
    say("try-msg", e.message, "bad");
  } finally {
    $("try-go").disabled = !voicesData.ready;
  }
}

// --- glossary ------------------------------------------------------------------------------------------

async function loadGlossary() {
  let g;
  try {
    g = await api("glossary");
  } catch {
    return;
  }
  const area = $("glossary-text");
  if (!g.enabled) {
    area.value = "";
    area.readOnly = true;
    $("glossary-save").disabled = true;
    $("glossary-info").textContent = t("glossary_off");
    return;
  }
  area.readOnly = false;
  $("glossary-save").disabled = false;
  area.value = g.text;
  $("glossary-info").textContent = g.exists ? t("glossary_file", { path: g.path }) : t("glossary_new", { path: g.path });
  showGlossaryResult(g, false);
}

function showGlossaryResult(g, saved) {
  const parts = Object.entries(g.entries).map(([dir, n]) => `${dir}: ${n}`);
  let text = parts.length ? t("glossary_entries", { list: parts.join(", ") }) : t("glossary_no_entries");
  if (g.skipped_lines.length) text += " " + t("glossary_skipped", { lines: g.skipped_lines.join(", ") });
  say("glossary-msg", (saved ? t("saved") + " " : "") + text, g.skipped_lines.length ? "bad" : saved ? "ok" : "");
}

async function saveGlossary() {
  try {
    const r = await api("glossary", { method: "PUT", json: { text: $("glossary-text").value } });
    showGlossaryResult(r, true);
  } catch (e) {
    say("glossary-msg", e.message, "bad");
  }
}

// --- settings ------------------------------------------------------------------------------------------

let settingsData = null;

async function loadSettings() {
  try {
    settingsData = await api("settings");
  } catch (e) {
    return say("settings-msg", e.message, "bad");
  }
  renderSettings(settingsData);
}

function input(f) {
  if (f.kind === "readonly") return el("code", {}, f.value);
  if (f.kind === "choice") {
    return el("select", { name: f.key }, ...f.choices.map((c) => el("option", { value: c, selected: c === f.value }, c)));
  }
  if (f.kind === "bool") {
    return el("select", { name: f.key },
      el("option", { value: "true", selected: f.value.toLowerCase() === "true" }, t("yes")),
      el("option", { value: "false", selected: f.value.toLowerCase() !== "true" }, t("no")));
  }
  const type = f.kind === "int" || f.kind === "float" ? "number" : "text";
  return el("input", { type, name: f.key, value: f.value, step: f.kind === "float" ? "0.05" : undefined,
                       placeholder: f.default || undefined });
}

function renderSettings(s) {
  const form = $("settings-form");
  const groups = s.groups.map((g) => {
    const fields = s.fields.filter((f) => f.group === g).map((f) => el("div", { class: "field", "data-key": f.key },
      el("label", { class: "key" }, f.key), input(f),
      el("div", { class: "help" }, t(`set_${f.key}`)),
      el("div", { class: "error", hidden: true })));
    return el("fieldset", {}, el("legend", {}, t(`group_${g}`)), ...fields);
  });
  form.replaceChildren(...groups);
  $("secrets").hidden = !s.secrets.length;
  $("secret-list").replaceChildren(...s.secrets.map((x) => el("div", { class: "field" },
    el("label", { class: "key" }, x.key),
    el("input", { type: "password", name: x.key, "data-secret": "1", placeholder: x.set ? t("secret_set") : t("secret_empty"),
                  autocomplete: "new-password" }))));
  $("restart").hidden = !s.restart_supported;
}

// The server's field errors, in the panel's language when they are the usual ones.
const FIELD_ERRORS = [[/^must be a whole number/, "err_int"], [/^must be a number/, "err_number"],
  [/^must be one of (.*)/, "err_choice"], [/^must be between (\S+) and (\S+)/, "err_range"],
  [/^must be true or false/, "err_bool"], [/^one line only/, "err_line"], [/is not a file|not a \.gguf/, "err_file"],
  [/is not a llama-server executable/, "err_exe"]];

function fieldError(message) {
  for (const [re, key] of FIELD_ERRORS) {
    const m = message.match(re);
    if (m) return t(key, { a: m[1] || "", b: m[2] || "" });
  }
  return message;
}

async function saveSettings() {
  const values = {};
  for (const f of settingsData.fields) {
    if (f.kind === "readonly") continue;
    const node = $("settings-form").querySelector(`[name="${f.key}"]`);
    if (node && node.value !== f.value) values[f.key] = node.value;
  }
  const secrets = {};
  for (const node of $("secret-list").querySelectorAll("input[data-secret]")) if (node.value) secrets[node.name] = node.value;
  for (const e of document.querySelectorAll(".field .error")) e.hidden = true;
  if (!Object.keys(values).length && !Object.keys(secrets).length) return say("settings-msg", t("nothing_changed"));
  try {
    await api("settings", { method: "PUT", json: { values, secrets, mtime: settingsData.mtime } });
    say("settings-msg", settingsData.restart_supported ? t("settings_saved_restart") : t("settings_saved_by_hand"), "ok");
    await loadSettings();
  } catch (e) {
    const fields = (e.data && e.data.fields) || {};
    for (const [key, message] of Object.entries(fields)) {
      const box = document.querySelector(`.field[data-key="${key}"] .error`);
      if (box) { box.textContent = fieldError(message); box.hidden = false; }
    }
    const general = fields._ || Object.entries(fields).filter(([k]) => !document.querySelector(`.field[data-key="${k}"]`))
      .map(([k, m]) => `${k}: ${m}`).join("; ");
    const text = e.status === 409 ? t("settings_conflict") : e.status === 400 ? `${t("nothing_saved")} ${general}` : e.message;
    say("settings-msg", text, "bad");
  }
}

async function restart() {
  if (!confirm(t("restart_confirm"))) return;
  try {
    await api("restart", { method: "POST" });
  } catch (e) {
    return say("settings-msg", e.message, "bad");
  }
  say("settings-msg", t("restarting"));
  await new Promise((r) => setTimeout(r, 2500));
  // The new server has a new token: once it answers, load the page again.
  const started = Date.now();
  const wait = async () => {
    try {
      const r = await fetch("/health", { cache: "no-store" });
      if (r.ok) return location.reload();
    } catch { /* still starting */ }
    if (Date.now() - started > 180000) return say("settings-msg", t("restart_failed"), "bad");
    setTimeout(wait, 1000);
  };
  wait();
}

// --- log and checks ------------------------------------------------------------------------------------

let logTimer = null;

async function loadLog() {
  clearTimeout(logTimer);
  if ($("tab-log").hidden) return;
  let data;
  try {
    data = await api(`log?lines=500&problems=${$("log-problems").checked}`);
  } catch {
    return;
  }
  const pre = $("log");
  $("log-none").hidden = data.lines !== null;
  pre.hidden = data.lines === null;
  if (data.lines) {
    const atBottom = pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 20;
    pre.replaceChildren(...data.lines.map((line) => {
      const cls = /\b(ERROR|CRITICAL)\b|Traceback/.test(line) ? "e" : /\bWARNING\b/.test(line) ? "w" : null;
      return el("span", cls ? { class: cls } : {}, line + "\n");
    }));
    if (atBottom || !pre.dataset.loaded) pre.scrollTop = pre.scrollHeight;
    pre.dataset.loaded = "1";
  }
  if ($("log-follow").checked) logTimer = setTimeout(loadLog, 2000);
}

async function runChecks() {
  say("check-msg", t("check_running"));
  $("check-go").disabled = true;
  try {
    const r = await api("check", { method: "POST" });
    $("checks").replaceChildren(...r.checks.map((c) => el("tr", {},
      el("td", { class: "label" }, el("span", { class: `state ${c.ok ? "ready" : "failed"}` }, c.ok ? t("check_ok") : t("check_fail")),
        " ", t(`check_${c.name}`)),
      el("td", {}, c.detail, el("div", { class: "small" }, `${c.ms} ms`)))));
    const failed = r.checks.filter((c) => !c.ok).length;
    say("check-msg", failed ? t("check_failed_count", { n: failed }) : t("check_all_ok"), failed ? "bad" : "ok");
  } catch (e) {
    say("check-msg", e.status === 409 ? t("check_wait") : e.message, "bad");
  } finally {
    $("check-go").disabled = false;
  }
}

async function copyReport() {
  try {
    const text = await api("report");
    await copy(text);
    say("check-msg", t("report_copied"), "ok");
  } catch (e) {
    say("check-msg", e.message, "bad");
  }
}

// --- start ---------------------------------------------------------------------------------------------

document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
$("lang").addEventListener("change", (e) => { localStorage.setItem("companion-lang", e.target.value); setLanguage(e.target.value); });
$("rec-start").addEventListener("click", startRecording);
$("rec-stop").addEventListener("click", stopRecording);
$("rec-save").addEventListener("click", () => saveVoice($("rec-name").value.trim(), rec.blob, "recording.wav", "rec-msg"));
$("up-save").addEventListener("click", () => {
  const file = $("up-file").files[0];
  if (!file) return say("up-msg", t("choose_file"), "bad");
  if (file.size > 20 * 1024 * 1024) return say("up-msg", t("too_large"), "bad");
  saveVoice($("up-name").value.trim() || file.name.replace(/\.[^.]+$/, ""), file, file.name, "up-msg");
});
$("try-go").addEventListener("click", tryVoice);
$("glossary-save").addEventListener("click", saveGlossary);
$("settings-save").addEventListener("click", saveSettings);
$("restart").addEventListener("click", restart);
$("log-refresh").addEventListener("click", loadLog);
$("log-problems").addEventListener("change", loadLog);
$("log-follow").addEventListener("change", loadLog);
$("check-go").addEventListener("click", runChecks);
$("report-copy").addEventListener("click", copyReport);

window.addEventListener("hashchange", () => {
  const tab = location.hash.slice(1);
  if (["status", "voices", "settings", "log"].includes(tab)) showTab(tab);
});

setLanguage(startLanguage()).then(() => {
  pollStatus();
  const tab = location.hash.slice(1);
  if (["status", "voices", "settings", "log"].includes(tab)) showTab(tab);
});
