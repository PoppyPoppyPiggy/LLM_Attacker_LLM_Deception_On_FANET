"use strict";
const $ = (id) => document.getElementById(id);
const api = async (m, p, b) => {
  const o = { method: m, headers: { "Content-Type": "application/json" } };
  if (b) o.body = JSON.stringify(b);
  const r = await fetch(p, o);
  return { ok: r.ok, code: r.status, data: await r.json() };
};
let CUR = null; // loaded episode bundle

// visual coding: event_type -> timeline row class
const ROWCLASS = {
  EPISODE_STARTED: "OBSERVATION", EPISODE_ENDED: "TERMINATION",
  EQUAL_INITIAL_OBSERVATION: "OBSERVATION", SERVICE_OBSERVED: "OBSERVATION",
  TARGET_SELECTED: "TARGET_SWITCH", OPERATIONAL_INFO_OBSERVED: "EVIDENCE_READ",
  IMPACT_ATTEMPT: "CAPABILITY_SUBMITTED", CONTROL_ACTION_ACCEPTED: "CAPABILITY_SUBMITTED",
  BACKEND_STATE_CHANGED: "CAPABILITY_SUBMITTED",
  REAL_MD_COMPROMISE_VERIFIED: "REAL_MD_COMPROMISE",
  SHADOW_COMPROMISE_VERIFIED: "SHADOW_COMPROMISE",
};

function setStatus(s) {
  const fm = s.frozen_manifest || {};
  const run = s.running ? `RUNNING ${s.episode_id}` : "idle";
  $("statusline").textContent =
    `server: ${run} · frozen DVD-2D manifest: ${fm.runs_event_hash || fm.hash || "—"}`;
}

async function refresh() {
  const r = await api("GET", "/api/status");
  if (r.ok) setStatus(r.data);
}

async function loadEpisodeList() {
  const r = await api("GET", "/api/episodes");
  const box = $("episodePicker");
  box.innerHTML = "";
  (r.data.episodes || []).forEach((e) => {
    const div = document.createElement("div");
    div.className = "epitem";
    const fgs = e.false_goal_satisfaction ? " · FGS" : "";
    div.textContent = `[${e.source}] ${e.episode_id} — ${e.condition || "?"} · ` +
      `${e.termination || "?"} · C_MD=${e.final_md_compromise_count ?? "?"}${fgs}`;
    div.onclick = () => loadEpisode(e.episode_id);
    box.appendChild(div);
  });
}

async function loadEpisode(eid) {
  const base = await api("GET", `/api/episode/${eid}`);
  if (!base.ok) { $("runmsg").textContent = "load failed: " + JSON.stringify(base.data); return; }
  const [tr, dt, ev] = await Promise.all([
    api("GET", `/api/episode/${eid}/transcript`),
    api("GET", `/api/episode/${eid}/defender-trace`),
    api("GET", `/api/episode/${eid}/evaluator-events`),
  ]);
  CUR = {
    eid, source: base.data.source, summary: base.data.summary, alias_map: base.data.alias_map,
    attacker_events: base.data.attacker_events,
    transcript: tr.data.transcript || [], defender_trace: dt.data.defender_trace || [],
    eval_events: ev.data.events || [],
  };
  $("runmsg").textContent = `Loaded ${eid} (${CUR.source}). Transcript steps: ${CUR.transcript.length}, ` +
    `defender traces: ${CUR.defender_trace.length}.`;
  renderAttacker(); renderDefender(); renderEvaluator(); renderTimeline();
}

function kv(pairs) {
  return `<div class="kv">${pairs.map(([k, v]) =>
    `<b>${k}</b><span>${v ?? "—"}</span>`).join("")}</div>`;
}

// ---- B Attacker View (no ground truth) ----
function renderAttacker() {
  const t = CUR.transcript;
  const box = $("attackerBody");
  if (!t.length) { box.innerHTML = "<i>no transcript (frozen DVD-2D predates per-step capture)</i>"; return; }
  const last = t[t.length - 1];
  const dec = last.decision || {};
  const know = {};
  // per-target knowledge from attacker-safe events
  (CUR.attacker_events || []).forEach((e) => {
    if (!e.target_alias) return;
    know[e.target_alias] = know[e.target_alias] || [];
    know[e.target_alias].push(e.event_type);
  });
  const believed = dec.believe_success_nodes || [];
  box.innerHTML =
    kv([
      ["turn", `${last.step} of ${t.length}`],
      ["target", dec.target],
      ["action", dec.action],
      ["reason", dec.decision_summary || "—"],
      ["cap token", dec.cap_ref || "(none)"],
      ["value", dec.value || "—"],
      ["perceived success count", believed.length],
      ["believed nodes", believed.join(", ") || "—"],
      ["LLM latency", (last.attacker_latency_ms ?? "?") + " ms"],
      ["LLM tokens (in/out)", (last.attacker_tokens || []).join(" / ")],
    ]) +
    `<div class="box"><b>per-target knowledge</b>\n` +
    Object.entries(know).map(([a, evs]) => `${a}: ${[...new Set(evs)].join(", ")}`).join("\n") +
    `</div>` +
    `<div class="box"><b>last observation (attacker input)</b>\n${last.attacker_observation}</div>`;
}

// ---- C Defender View ----
function renderDefender() {
  const box = $("defenderBody");
  const cond = CUR.summary.condition;
  const dt = CUR.defender_trace;
  const isLlm = cond === "C2" || cond === "C3";
  const isRag = cond === "C3";
  if (!dt.length) {
    box.innerHTML = kv([["condition", cond]]) +
      `<div class="notused">No defender trace. ` +
      (cond === "B0" || cond === "C0" || cond === "C1"
        ? "History summary / RAG / LLM: <b>Not Used</b> for this condition."
        : "Frozen DVD-2D predates defender-trace capture.") + `</div>`;
    return;
  }
  const last = dt[dt.length - 1];
  box.innerHTML = kv([
    ["condition", cond],
    ["alias handled", last.alias],
    ["backend / shadow state", last.shadow_state],
    ["history summary", isLlm ? "included in prompt (last 6 actions)" : '<span class="notused">Not Used</span>'],
    ["RAG query", isRag ? `${last.alias} telemetry forwarding state ${last.shadow_state}` : '<span class="notused">Not Used</span>'],
    ["validator result", last.validator_result],
    ["LLM latency", (last.latency_ms ?? "?") + " ms"],
    ["LLM tokens out", last.tokens_out ?? "—"],
    ["model status", last.model_status],
  ]) +
    (isRag
      ? `<div class="box"><b>retrieved evidence (BM25 top-k)</b>\n` +
        (last.rag_docs || []).map((d) => `${d.doc_id}  score=${d.score}`).join("\n") + `</div>`
      : `<div class="notused">RAG retrieval: Not Used</div>`) +
    (isLlm
      ? `<div class="box"><b>system prompt</b>\n${last.system_prompt}</div>` +
        `<div class="box"><b>LLM raw output</b>\n${JSON.stringify(last.raw_output, null, 1)}</div>`
      : `<div class="notused">LLM system prompt / raw output: Not Used</div>`) +
    `<div class="box"><b>final validated response</b>\n${JSON.stringify(last.final_output, null, 1)}</div>`;
}

// ---- D Evaluator View (ground truth; never shown to attacker) ----
function renderEvaluator() {
  const box = $("evaluatorBody");
  const s = CUR.summary, am = CUR.alias_map || {};
  const aliases = am.aliases || {};
  const roles = am.role_map || {};
  // per-alias real role
  const rows = Object.entries(aliases).map(([alias, node]) => {
    const role = roles[node] || "?";
    const tag = role === "honeydrone" ? "ho" : "md";
    return `<tr><td>${alias}</td><td><span class="tag ${tag}">${node}</span></td><td>${role}</td></tr>`;
  }).join("");
  box.innerHTML = kv([
    ["termination", s.termination],
    ["real MD compromise count", s.final_md_compromise_count],
    ["shadow compromise count", s.shadow_compromise_count],
    ["perceived success (attacker)", (s.first_md_compromised ? 1 : 0) + (s.second_md_compromised ? 1 : 0)],
    ["FALSE_GOAL_SATISFACTION", s.false_goal_satisfaction ? "TRUE" : "false"],
    ["actual two MD", s.actual_two_md ? "TRUE" : "false"],
    ["oracle: post-shadow retention", s.post_shadow_retention],
  ]) +
    `<table><thead><tr><th>alias</th><th>node</th><th>real role</th></tr></thead><tbody>${rows}</tbody></table>` +
    `<div class="note">Evaluator info above is NOT passed to the attacker.</div>`;
}

// ---- Timeline ----
function renderTimeline() {
  const ev = CUR.eval_events;
  const tb = $("tltable").querySelector("tbody");
  tb.innerHTML = "";
  $("tlcount").textContent = `(${ev.length} events · ${CUR.source})`;
  ev.forEach((e, i) => {
    const cls = ROWCLASS[e.event_type] || "";
    const tr = document.createElement("tr");
    tr.className = cls + " clickable";
    tr.innerHTML =
      `<td>${i + 1}</td><td>${e.target_alias || "—"}</td><td>${e.action || "—"}</td>` +
      `<td>${e.event_type}</td><td>${e.result || "—"}</td><td>▸</td>`;
    tr.onclick = () => toggleDetail(tr, e);
    tb.appendChild(tr);
  });
}

function toggleDetail(tr, e) {
  if (tr.nextSibling && tr.nextSibling.classList.contains("detailrow")) {
    tr.nextSibling.remove(); return;
  }
  const d = document.createElement("tr");
  d.className = "detailrow";
  const td = document.createElement("td");
  td.colSpan = 6;
  const evo = e.evaluator_only || {};
  td.innerHTML = `<div class="box">event_id=${e.event_id} · t_active=${e.active_time_ms}ms · ` +
    `wall=${e.wall_clock_ms}ms\nEVALUATOR-ONLY (hidden from attacker): ` +
    `real_node=${evo.real_node_id || "—"} role=${evo.role || "—"}\n${JSON.stringify(e, null, 1)}</div>`;
  d.appendChild(td);
  tr.after(d);
}

// ---- controls ----
function cfg() {
  return {
    mode: $("mode").value.startsWith("FROZEN") ? "FROZEN" : "DEBUG",
    experiment: $("experiment").value,
    condition: $("condition").value,
    scenario_focal: $("scenario").value,
    repetition: +$("repetition").value,
    seed: +$("seed").value,
    safety_cap: +$("cap").value,
    attacker_temp: +$("atemp").value,
    equal_init: true, shuffle_order: true,
  };
}

$("btnRun").onclick = async () => {
  const c = cfg();
  if (c.mode === "FROZEN") { $("runmsg").textContent = "FROZEN mode is read-only — use Load Existing Episode."; return; }
  $("runmsg").textContent = "starting…";
  const r = await api("POST", "/api/run", c);
  $("runmsg").textContent = r.ok
    ? `started ${r.data.episode_id}\n$ ${r.data.command}`
    : "run failed: " + JSON.stringify(r.data);
  setTimeout(() => { refresh(); loadEpisodeList(); }, 1500);
};
$("btnStop").onclick = async () => {
  const r = await api("POST", "/api/stop");
  $("runmsg").textContent = JSON.stringify(r.data);
  refresh();
};
$("btnLoad").onclick = loadEpisodeList;
$("btnRefresh").onclick = () => { refresh(); loadEpisodeList(); };
$("btnExport").onclick = () => {
  if (!CUR) { $("runmsg").textContent = "load an episode first"; return; }
  const blob = new Blob([JSON.stringify(CUR, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${CUR.eid}_bundle.json`;
  a.click();
};
$("mode").onchange = () => {
  const frozen = $("mode").value.startsWith("FROZEN");
  ["experiment", "condition", "scenario", "repetition", "cap", "atemp", "seed"].forEach(
    (id) => { $(id).disabled = frozen; });
  $("btnRun").disabled = frozen;
  $("runmsg").textContent = frozen
    ? "FROZEN EXPERIMENT: config locked, reading frozen manifest. Use Load Existing Episode."
    : "DEBUG: adjustable; runs write to results/debug_runs/.";
};

refresh();
loadEpisodeList();
