"use strict";
// HA-EOS assistant UI. No framework, no build step. All texts that come from
// Home Assistant or EOS are inserted as text nodes, never as HTML.

const lang = (navigator.language || "en").toLowerCase().startsWith("de") ? "de" : "en";
let T = {};          // texts
let S = null;        // server state
let current = null;  // id of the step on screen
const drafts = {};   // unsaved form values per step
const FINISH = "finish";
const LINK = "integration";  // the page for the Home Assistant integration
let linkTimer = null;
const detected = new Set();  // fields that were already looked up once

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

function fill(text, params) {
  return String(text || "").replace(/\{(\w+)\}/g, (_, key) =>
    params && params[key] !== undefined && params[key] !== null ? params[key] : "");
}

function num(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return Number(value).toLocaleString(lang, { maximumFractionDigits: digits });
}

async function api(path, options) {
  const response = await fetch(path, options);
  let body = null;
  try { body = await response.json(); } catch (_) { /* empty body */ }
  return { status: response.status, ok: response.ok, body };
}

function post(path, body) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}) });
}

async function loadState() {
  S = (await api("api/state")).body;
  const status = document.getElementById("eos-status");
  status.textContent = S.eos.ok ? `${T.ui.eos_ok} (${S.eos.version || "?"})` : T.ui.eos_down;
  status.className = "pill" + (S.eos.ok ? " ok" : "");
  const notice = document.getElementById("notice");
  notice.hidden = S.ha.ok;
  notice.textContent = S.ha.ok ? "" : T.ui.ha_down;
}

function stepIds() { return [...S.steps.map((s) => s.id), FINISH, LINK]; }
function stepTexts(id) {
  return T.steps[id] || { title: id === LINK ? T.link.nav : T.ui.finish, fields: {} };
}

function renderNav() {
  const nav = document.getElementById("steps");
  nav.replaceChildren(...stepIds().map((id, index) => {
    const step = S.steps.find((s) => s.id === id);
    const status = step ? step.status
      : id === LINK ? (S.integration.step === "connected" ? "done" : "open")
      : (S.finished ? "done" : "open");
    const optional = step ? step.optional : id === LINK;
    const hint = optional && status === "open" ? T.ui.optional
      : status === "skipped" ? T.ui.skipped : "";
    return el("button", { type: "button", "aria-current": id === current ? "step" : null,
      onclick: () => show(id) },
      el("span", { class: "dot " + status }, status === "done" ? "✓" : index + 1),
      el("span", {}, stepTexts(id).title, hint && el("small", {}, hint)));
  }));
}

function show(id) {
  current = stepIds().includes(id) ? id : stepIds()[0];
  renderNav();
  const active = document.querySelector('#steps [aria-current="step"]');
  if (active) active.scrollIntoView({ block: "nearest", inline: "center" });
  const main = document.getElementById("main");
  clearInterval(linkTimer);
  main.replaceChildren(current === FINISH ? finishView() : current === LINK ? linkView() : stepView(current));
  main.querySelector("h2").focus({ preventScroll: true });
  window.scrollTo({ top: 0 });
}

// ---------------------------------------------------------------- step form

function defaults(step) {
  const values = {};
  for (const field of step.fields) {
    if (field.type === "planes") values[field.key] = [planeDefaults(field)];
    else if (field.type === "entities") values[field.key] = [];
    else values[field.key] = field.default !== undefined ? field.default : "";
  }
  if (step.id === "location" && S.ha.ok) {
    values.latitude = S.ha.latitude;
    values.longitude = S.ha.longitude;
  }
  return values;
}

function planeDefaults(field) {
  return Object.fromEntries(field.fields.map((f) => [f.key, f.default !== undefined ? f.default : ""]));
}

function valuesOf(step) {
  if (!drafts[step.id]) {
    drafts[step.id] = { ...defaults(step), ...structuredClone(S.answers[step.id] || {}) };
  }
  return drafts[step.id];
}

function stepView(id, errors = {}, eosError = "") {
  const step = S.steps.find((s) => s.id === id);
  const texts = T.steps[id];
  const values = valuesOf(step);
  const rerender = (problems) => {
    document.getElementById("main").replaceChildren(stepView(id, problems || {}));
  };
  const index = stepIds().indexOf(id);

  const save = el("button", { type: "submit", class: "primary" }, T.ui.save);
  const form = el("form", { novalidate: true, onsubmit: async (event) => {
    event.preventDefault();
    save.disabled = true;
    save.textContent = T.ui.saving;
    const result = await post(`api/step/${id}`, { values });
    if (result.ok) {
      delete drafts[id];
      await loadState();
      show(stepIds()[stepIds().indexOf(id) + 1] || FINISH);
    } else if (result.status === 422) {
      rerender(result.body.errors);
      const first = document.querySelector(".invalid input, .invalid select, .invalid button");
      if (first) first.focus();
    } else {
      const message = (result.body && (result.body.eos_error || result.body.detail)) || result.status;
      document.getElementById("main").replaceChildren(stepView(id, {}, String(message)));
    }
  } },
    el("h2", { tabIndex: -1 }, texts.title),
    el("p", { class: "intro" }, texts.intro),
    eosError && el("div", { class: "msg error", role: "alert" }, `${T.ui.eos_error} ${eosError}`),
    id === "location" && S.ha.ok && el("p", {}, el("button", { type: "button", class: "linklike",
      onclick: () => { values.latitude = S.ha.latitude; values.longitude = S.ha.longitude; rerender(); } },
      T.ui.use_ha_location)),
    step.fields.filter((field) => shown(field, values)).map((field) =>
      fieldView(field, texts.fields[field.key] || {}, values, errors[field.key], rerender)),
    id === "control" && S.answers.control && controlStatus(),
    el("div", { class: "actions" },
      index > 0 && el("button", { type: "button", class: "secondary",
        onclick: () => show(stepIds()[index - 1]) }, T.ui.back),
      el("span", { class: "spacer" }),
      step.optional && el("button", { type: "button", class: "secondary", onclick: async () => {
        await post(`api/step/${id}/skip`);
        delete drafts[id];
        await loadState();
        show(stepIds()[index + 1]);
      } }, T.ui.skip),
      save));
  return form;
}

function shown(field, values) {
  return Object.entries(field.show_if || {}).every(([key, wanted]) => values[key] === wanted);
}

function explain(texts) {
  return [
    texts.help && el("p", { class: "help" }, texts.help),
    texts.more && el("details", { class: "more" }, el("summary", {}, T.ui.more), el("p", {}, texts.more)),
  ];
}

function errorText(field, problem) {
  if (!problem || typeof problem !== "string") return null;
  return el("p", { class: "error-text", role: "alert" }, fill(T.errors[problem] || problem, field));
}

function unitOf(field) {
  return field.currency ? `${S.ha.currency || "EUR"}${field.unit}` : field.unit;
}

function fieldView(field, texts, values, problem, rerender, idPrefix = "f") {
  const id = `${idPrefix}-${field.key}`;
  const wrap = (...content) => el("div", { class: "field" + (problem ? " invalid" : "") }, content);

  if (field.type === "bool") {
    return el("div", { class: "field check" },
      el("label", {}, el("input", { type: "checkbox", checked: !!values[field.key],
        onchange: (e) => { values[field.key] = e.target.checked; } }), texts.label),
      explain(texts));
  }
  if (field.type === "select" && !field.plain_options) {
    return wrap(el("span", { class: "label" }, texts.label),
      field.options.map((option) => {
        const optionTexts = (T.options[field.key] || {})[option] || { label: option };
        return el("div", { class: "radio" },
          el("label", {}, el("input", { type: "radio", name: id, checked: values[field.key] === option,
            onchange: () => { values[field.key] = option; rerender(); } }), optionTexts.label),
          optionTexts.help && el("p", { class: "help" }, optionTexts.help));
      }), errorText(field, problem));
  }
  if (field.type === "select") {
    return wrap(el("label", { htmlFor: id }, texts.label), explain(texts),
      el("select", { id, onchange: (e) => { values[field.key] = e.target.value; } },
        field.options.map((o) => el("option", { value: o, selected: values[field.key] === o }, o))),
      errorText(field, problem));
  }
  if (field.type === "planes") return planesView(field, values, problem, rerender);
  if (field.type === "entity" || field.type === "entities") {
    return entityField(field, texts, values, problem, rerender);
  }

  const plain = ["text", "time", "url"].includes(field.type);
  const input = el("input", {
    id, type: field.type === "time" ? "time" : plain ? "text" : "number",
    step: plain ? null : "any", inputMode: field.type === "url" ? "url" : plain ? null : "decimal",
    placeholder: texts.placeholder || null, spellcheck: field.type === "url" ? false : null,
    value: values[field.key] === null || values[field.key] === undefined ? "" : values[field.key],
    maxLength: field.max_len || null, "aria-invalid": problem ? "true" : null,
    oninput: (e) => { values[field.key] = e.target.value; },
  });
  // Fields that can be looked up: once by themselves while empty, later on request.
  const found = el("p", { class: "help", "aria-live": "polite" });
  const detect = field.detect && (async () => {
    found.textContent = T.ui.detecting;
    const result = await api(field.detect);
    const value = result.ok && result.body.value;
    if (value) { values[field.key] = value; input.value = value; }
    found.textContent = value ? (texts.detected || "") : (texts.not_detected || "");
  });
  if (detect && !values[field.key] && !detected.has(field.key)) { detected.add(field.key); detect(); }
  return wrap(el("label", { htmlFor: id }, texts.label), explain(texts),
    el("div", { class: "input-row" }, input, field.unit && el("span", { class: "unit" }, unitOf(field)),
      detect && el("button", { type: "button", class: "secondary", onclick: detect }, T.ui.detect)),
    detect && found,
    field.type === "azimuth" && el("div", { class: "compass" },
      [["east", 90], ["south", 180], ["west", 270], ["north", 0]].map(([name, degrees]) =>
        el("button", { type: "button", onclick: () => { values[field.key] = degrees; input.value = degrees; } },
          `${T.ui[name]} ${degrees}°`))),
    errorText(field, problem));
}

function planesView(field, values, problems, rerender) {
  const planes = values[field.key];
  const texts = T.steps.pv.fields;
  return el("div", {},
    planes.map((plane, index) => el("div", { class: "plane" },
      el("div", { class: "plane-head" }, el("span", {}, `${T.ui.plane} ${index + 1}`),
        planes.length > 1 && el("button", { type: "button", class: "linklike",
          onclick: () => { planes.splice(index, 1); rerender(); } }, T.ui.remove)),
      field.fields.map((sub) => fieldView(sub, texts[sub.key] || {}, plane,
        Array.isArray(problems) ? (problems[index] || {})[sub.key] : null, rerender, `p${index}`)))),
    el("button", { type: "button", class: "secondary",
      onclick: () => { planes.push(planeDefaults(field)); rerender(); } }, `+ ${T.ui.add_plane}`));
}

// ------------------------------------------------------------ entity picker

function checkLine(check) {
  return el("div", { class: `msg ${check.level}` }, fill(T.checks[check.code] || check.code, check.params));
}

function chosenCard(fieldKey, entityId, onRemove) {
  const body = el("div", {}, T.ui.loading);
  const card = el("div", { class: "chosen" },
    el("div", { class: "chosen-head" }, el("code", {}, entityId),
      el("button", { type: "button", class: "linklike", onclick: onRemove }, T.ui.remove)),
    body);
  api(`api/entity?field=${encodeURIComponent(fieldKey)}&entity_id=${encodeURIComponent(entityId)}`)
    .then((result) => {
      if (!result.ok) { body.replaceChildren(el("div", { class: "msg warn" }, T.ui.ha_down)); return; }
      const e = result.body;
      const where = [e.device, e.area].filter(Boolean).join(" · ");
      // el() drops empty children; replaceChildren() alone would print "null".
      body.replaceChildren(...el("div", {},
        el("strong", {}, e.name), where && el("small", {}, ` · ${where}`),
        checkLine(e.check)).childNodes);
    });
  return card;
}

function entityField(field, texts, values, problem, rerender) {
  const many = field.type === "entities";
  const chosen = many ? values[field.key] : (values[field.key] ? [values[field.key]] : []);
  const pick = (entityId) => {
    if (many) { if (!chosen.includes(entityId)) values[field.key].push(entityId); }
    else values[field.key] = entityId;
    rerender();
  };
  return el("div", { class: "field" + (problem ? " invalid" : "") },
    el("span", { class: "label" }, texts.label), explain(texts),
    chosen.map((entityId) => chosenCard(field.key, entityId, () => {
      if (many) values[field.key] = values[field.key].filter((e) => e !== entityId);
      else values[field.key] = "";
      rerender();
    })),
    (many || !chosen.length) && el("button", { type: "button", class: "secondary",
      onclick: () => openPicker(field.key, texts.label, pick) },
      many ? `+ ${T.ui.add_entity}` : (texts.choose || T.ui.choose)),
    !many && chosen.length > 0 && el("button", { type: "button", class: "linklike",
      onclick: () => openPicker(field.key, texts.label, pick) }, T.ui.choose_other),
    errorText(field, problem));
}

function openPicker(fieldKey, title, onPick) {
  const dialog = document.getElementById("picker");
  const list = el("div", { class: "picker-list", "aria-live": "polite" });
  const search = el("input", { type: "search", placeholder: T.ui.search, "aria-label": T.ui.search });
  const all = el("input", { type: "checkbox" });
  let timer = null;
  let request = 0;

  async function load() {
    const mine = ++request;
    list.replaceChildren(el("p", { class: "help" }, T.ui.loading));
    const result = await api(`api/entities?field=${encodeURIComponent(fieldKey)}` +
      `&q=${encodeURIComponent(search.value)}&all=${all.checked}`);
    if (mine !== request) return;
    if (!result.ok) { list.replaceChildren(el("div", { class: "msg warn" }, T.ui.ha_down)); return; }
    const rows = result.body.entities;
    if (!rows.length) { list.replaceChildren(el("p", { class: "help" }, T.ui.none_found)); return; }
    list.replaceChildren(...rows.map((e) => el("button", { type: "button", class: "entity",
      onclick: () => { dialog.close(); onPick(e.entity_id); } },
      el("span", { class: "entity-top" },
        el("span", {}, el("strong", {}, e.name),
          e.suggested && el("span", { class: "tag" }, T.ui.suggested)),
        el("span", { class: "entity-value" }, `${e.state ?? ""} ${e.unit}`)),
      el("small", {}, [e.device, e.area].filter(Boolean).join(" · ")),
      el("code", {}, e.entity_id),
      e.check.level !== "ok" && el("small", { class: `level-${e.check.level}` },
        fill(T.checks[e.check.code] || e.check.code, e.check.params)))));
  }

  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 250); });
  all.addEventListener("change", load);
  dialog.replaceChildren(el("div", { class: "picker" },
    el("div", { class: "picker-head" },
      el("h3", {}, title, el("button", { type: "button", class: "linklike", onclick: () => dialog.close() }, T.ui.close)),
      search, el("label", {}, all, T.ui.show_all)),
    list));
  dialog.showModal();
  search.focus();
  load();
}

// ------------------------------------------------------------------- finish

function finishView(result) {
  const index = stepIds().indexOf(FINISH);
  const run = el("button", { type: "button", class: "primary", disabled: S.missing.length > 0 || !S.eos.ok,
    onclick: async () => {
      run.disabled = true;
      run.textContent = T.ui.running;
      const answer = await post("api/finish");
      await loadState();
      renderNav();
      document.getElementById("main").replaceChildren(finishView(answer.body || { ok: false, error: answer.status }));
    } }, T.ui.run);

  return el("div", {},
    el("h2", { tabIndex: -1 }, T.ui.finish),
    el("p", { class: "intro" }, T.ui.finish_intro),
    S.missing.length > 0 && el("div", { class: "msg warn" }, T.ui.finish_missing, " ",
      S.missing.map((id, i) => [i > 0 && ", ", el("button", { type: "button", class: "linklike",
        onclick: () => show(id) }, T.steps[id].title)])),
    result && resultView(result),
    el("div", { class: "actions" },
      el("button", { type: "button", class: "secondary", onclick: () => show(stepIds()[index - 1]) }, T.ui.back),
      el("span", { class: "spacer" }), run));
}

function modeName(mode) { return T.modes[mode] || mode || "–"; }

function resultView(r) {
  const measurements = r.measurements && r.measurements.length > 0 && [
    el("h3", {}, T.ui.measurements),
    el("table", {}, r.measurements.map((m) => el("tr", {},
      el("td", {}, el("code", {}, m.entity_id)),
      el("td", { class: m.sent ? "level-ok" : "level-error" },
        m.sent ? `${T.ui.sent}: ${num(m.value, 3)}` : (m.error || T.ui.not_sent))))),
  ];
  if (!r.ok) {
    return [el("div", { class: "msg error", role: "alert" }, `${T.ui.run_failed} ${r.error || ""}`), measurements];
  }
  const currency = S.ha.currency || "EUR";
  const tiles = [["pv_kwh", "kWh"], ["load_kwh", "kWh"], ["grid_import_kwh", "kWh"],
    ["grid_export_kwh", "kWh"], ["costs", currency], ["revenue", currency]];
  return [
    el("div", { class: "msg ok", role: "status" }, T.ui.run_ok),
    el("p", {}, el("button", { type: "button", class: "primary", onclick: async () => { await loadState(); view("dash"); } }, T.ui.open_dash)),
    measurements,
    el("h3", {}, T.ui.totals),
    el("div", { class: "tiles" }, tiles.map(([key, unit]) => el("div", { class: "tile" },
      el("b", {}, `${num(r.totals[key], unit === "kWh" ? 1 : 2)} ${unit}`), el("span", {}, T.ui[key])))),
    r.devices.length > 0 && [el("h3", {}, T.ui.devices),
      el("table", {}, r.devices.map((d) => el("tr", {},
        el("td", {}, el("code", {}, d.id)),
        el("td", {}, el("strong", {}, modeName(d.mode)),
          d.next_mode && ` · ${T.ui.then} ${modeName(d.next_mode)} ${T.ui.from} ` +
            new Date(d.next_change).toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" })))))],
    r.rows.length > 1 && [el("h3", {}, T.ui.chart), chart(r.rows)],
    el("h3", {}, T.ui.next_steps),
    el("p", {}, T.ui.next_steps_text),
    S.integration.step !== "connected" && el("p", {}, el("button", { type: "button",
      class: "secondary", onclick: () => show(LINK) }, T.link.open)),
  ];
}

function chart(rows) {
  const NS = "http://www.w3.org/2000/svg";
  const W = 700, H = 240, PAD = 8, AXIS = 22;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "chart");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", T.ui.chart);
  const maxEnergy = Math.max(1, ...rows.map((r) => Math.max(r.pv_wh || 0, r.load_wh || 0)));
  const line = (key, max, color) => {
    const points = rows.map((r, i) => r[key] === null || r[key] === undefined ? null
      : `${(PAD + (i / (rows.length - 1)) * (W - 2 * PAD)).toFixed(1)},${(H - AXIS - (r[key] / max) * (H - AXIS - 2 * PAD)).toFixed(1)}`)
      .filter(Boolean);
    if (points.length < 2) return;
    const path = document.createElementNS(NS, "polyline");
    path.setAttribute("points", points.join(" "));
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", color);
    path.setAttribute("stroke-width", "2");
    svg.append(path);
  };
  const colors = { pv: "#e3a008", load: "#0b6bcb", soc: "#1a7f37" };
  const base = document.createElementNS(NS, "line");
  for (const [k, v] of Object.entries({ x1: PAD, x2: W - PAD, y1: H - AXIS, y2: H - AXIS, stroke: "currentColor", "stroke-opacity": ".25" })) base.setAttribute(k, v);
  svg.append(base);
  // Five time labels along the bottom, so "when" is readable without hovering.
  for (let tick = 0; tick < 5; tick++) {
    const i = Math.round((tick / 4) * (rows.length - 1));
    const when = new Date(rows[i].time);
    if (Number.isNaN(when.getTime())) continue;
    const label = document.createElementNS(NS, "text");
    label.setAttribute("x", (PAD + (i / (rows.length - 1)) * (W - 2 * PAD)).toFixed(1));
    label.setAttribute("y", H - 5);
    label.setAttribute("text-anchor", tick === 0 ? "start" : tick === 4 ? "end" : "middle");
    label.setAttribute("class", "tick");
    label.textContent = when.toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" });
    svg.append(label);
  }
  line("pv_wh", maxEnergy, colors.pv);
  line("load_wh", maxEnergy, colors.load);
  line("soc_percent", 100, colors.soc);
  const legend = el("div", { class: "legend" },
    [["pv", T.ui.legend_pv], ["load", T.ui.legend_load], ["soc", T.ui.legend_soc]].map(([key, label]) =>
      el("span", {}, el("i", { style: `background:${colors[key]}` }), label)));
  return el("div", {}, svg, legend, el("p", { class: "help" }, fill(T.ui.chart_help, { max: num(maxEnergy / 1000, 2) })));
}

// ------------------------------------------------------------------ control

function when(stamp) {
  return stamp ? new Date(stamp).toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" }) : "";
}

// What the control is doing right now, and what it did or would have done.
function controlStatus() {
  const box = el("div", { class: "status" }, T.ui.loading);
  api("api/control").then((result) => {
    if (!result.ok) { box.replaceChildren(); return; }
    const c = result.body;
    const why = c.reason ? T.control.reasons[c.reason] : fill(T.control.from_mode, { mode: modeName(c.mode) });
    const unlinked = c.route === "ha" && S.integration.step !== "connected";
    const what = c.stage === "off" ? T.control.stage_off
      : c.stage === "dry_run" ? T.control.stage_dry_run
      : unlinked ? T.control.ha_needs_integration
      : c.route === "ha" ? T.control.active_ha
      : c.applied === false ? `${T.control.active_failed} ${c.error || ""}`
      : T.control.active_evcc;
    box.replaceChildren(...el("div", {},
      el("h3", {}, T.control.now),
      el("p", {}, el("strong", {}, T.actions[c.action] || c.action), ` · ${why}`),
      el("div", { class: "msg " + (c.applied === false || (unlinked && c.stage === "active") ? "error"
        : c.stage === "active" ? "ok" : "warn") }, what,
        unlinked && c.stage === "active" && el("p", {}, el("button", { type: "button", class: "secondary",
          onclick: () => show(LINK) }, T.link.open))),
      c.log.length > 0 && [el("h3", {}, c.stage === "active" ? T.control.log_active : T.control.log_dry),
        el("table", {}, c.log.map((entry) => el("tr", {},
          el("td", {}, when(entry.at)),
          el("td", {}, el("strong", {}, T.actions[entry.action] || entry.action)),
          el("td", {}, entry.reason ? T.control.reasons[entry.reason] : modeName(entry.mode)),
          el("td", {}, T.options.stage[entry.stage].label))))]).childNodes);
  });
  return box;
}

// -------------------------------------------- Home Assistant integration page

function linkView(message) {
  const main = document.getElementById("main");
  const redraw = (text) => { if (current === LINK) main.replaceChildren(linkView(text)); };
  const call = (path, body) => async (event) => {
    event.target.disabled = true;
    const result = await post(path, body);
    await loadState();
    renderNav();
    redraw(result.ok ? "" : (T.link.errors[(result.body || {}).code] || (result.body || {}).detail || result.status));
  };
  clearInterval(linkTimer);
  // Home Assistant restarts and the user confirms there, so keep looking.
  linkTimer = setInterval(async () => {
    const before = S;
    // While Home Assistant restarts there is no answer, or one that is not ours.
    try { await loadState(); } catch (_) { S = before; return; }
    if (S.integration.step !== before.integration.step) { renderNav(); redraw(""); }
  }, 5000);

  const i = S.integration;
  const order = ["install", "restart", "confirm", "connected"];
  const at = order.indexOf(i.step);
  const item = (index, title, ...content) => el("li", { class: at > index ? "done" : at === index ? "now" : "later" },
    el("strong", {}, title), at === index && content);
  const restart = el("button", { type: "button", class: "primary", onclick: call("api/integration/restart") }, T.link.restart);

  return el("div", {},
    el("h2", { tabIndex: -1 }, T.link.title),
    el("p", { class: "intro" }, T.link.intro),
    message && el("div", { class: "msg error", role: "alert" }, message),
    !i.possible && el("div", { class: "msg warn" }, i.addon ? T.link.not_mapped : T.link.standalone,
      i.token && [el("br"), el("code", {}, i.token)]),
    i.step === "connected" && el("div", { class: "msg ok", role: "status" },
      fill(T.link.connected, { version: i.running || i.installed || "" })),
    i.connected && i.step === "restart" && el("div", { class: "msg warn" }, T.link.update, el("p", {}, restart)),
    i.possible && !(i.connected && i.step === "restart") && el("ol", { class: "todo" },
      item(0, T.link.step_install,
        el("p", { class: "help" }, i.foreign ? T.link.foreign : T.link.install_help),
        el("button", { type: "button", class: "primary",
          onclick: call("api/integration/install", { force: i.foreign }) },
          i.foreign ? T.link.replace : T.link.install)),
      item(1, T.link.step_restart,
        el("p", { class: "help" }, T.link.restart_help),
        restart, " ",
        el("button", { type: "button", class: "linklike", onclick: call("api/integration/restarted") }, T.link.restarted)),
      item(2, T.link.step_confirm,
        el("p", { class: "help" }, T.link.confirm_help),
        i.addon && el("a", { class: "button", href: "/config/integrations/dashboard", target: "_top" }, T.link.open_ha)),
      item(3, T.link.step_done)),
    el("h3", {}, T.link.what),
    el("ul", {}, T.link.features.map((text) => el("li", {}, text))),
    i.installed && !i.foreign && el("p", { class: "help" }, T.link.remove_help, " ",
      el("button", { type: "button", class: "linklike", onclick: (event) => {
        if (window.confirm(T.link.remove_confirm)) call("api/integration/remove")(event);
      } }, T.link.remove)),
    el("div", { class: "actions" },
      el("button", { type: "button", class: "secondary", onclick: () => show(FINISH) }, T.ui.back)));
}

// ------------------------------------------------- start page: EOSdash or setup

// Once the setup is finished, EOSdash is the start page. The setup stays one
// click away, with all answers filled in, so it can be changed at any time.
function view(which) {
  const dash = document.getElementById("dash");
  const toggle = document.getElementById("toggle");
  const showDash = which === "dash" && S.finished;
  if (showDash) dash.setAttribute("src", "expert/");  // reload: shows changed settings
  dash.hidden = !showDash;
  document.getElementById("setup").hidden = showDash;
  document.getElementById("expert").hidden = showDash;
  toggle.hidden = !S.finished;
  toggle.textContent = showDash ? T.ui.edit_setup : T.ui.to_dash;
  toggle.onclick = () => view(showDash ? "setup" : "dash");
}

// --------------------------------------------------------------------- boot

(async function boot() {
  document.documentElement.lang = lang;
  T = (await api(`api/texts/${lang}`)).body;
  document.getElementById("subtitle").textContent = T.ui.subtitle;
  const expert = document.getElementById("expert");
  expert.textContent = T.ui.expert;
  expert.title = T.ui.expert_hint;
  await loadState();
  const firstOpen = S.steps.find((s) => s.status === "open" && !s.optional);
  show(S.finished ? stepIds()[0] : firstOpen ? firstOpen.id : (S.missing.length ? S.missing[0] : FINISH));
  view(S.finished ? "dash" : "setup");
})();
