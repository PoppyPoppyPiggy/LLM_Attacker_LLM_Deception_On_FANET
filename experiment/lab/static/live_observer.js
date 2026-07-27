"use strict";
// Read-only dashboard client. Polls /state (UI refresh only — never affects logical FANET time / the experiment).
const POLL_MS = 1000;
// SVG positions from the canonical OMNeT coords (NOT docker IPs). y-down: ATT(top) .. GCS(bottom).
const POS = { GCS:[300,600], MD1:[140,150], MD2:[300,300], MD3:[210,450], MD4:[390,450], HD1:[460,150], ATT:[300,0] };
const ROLE = { GCS:"gcs", MD1:"md", MD2:"md", MD3:"md", MD4:"md", HD1:"hd", ATT:"att" };
const COL = { gcs:"#8ab4f8", md:"#3fb950", hd:"#bc8cff", att:"#f85149" };
const sx = x => x*0.78 + 30, sy = y => y*0.78 + 30;

function el(t, a, kids){ const e=document.createElementNS(t==="svg"||["circle","line","text","g"].includes(t)?"http://www.w3.org/2000/svg":"http://www.w3.org/1999/xhtml",t);
  for(const k in (a||{})) e.setAttribute(k,a[k]); (kids||[]).forEach(c=>e.appendChild(typeof c==="string"?document.createTextNode(c):c)); return e; }
function kv(node, obj){ node.innerHTML=""; for(const k in obj){ node.appendChild(el("div",{class:"k"},[k])); node.appendChild(el("div",{class:"v"},[String(obj[k])])); } }

function drawTopology(topo){
  const svg=document.getElementById("topo"); svg.innerHTML="";
  const reach={}; (topo.att_edges||[]).forEach(e=>reach[e.dst]=e.reachable);
  // ATT edges to the 5 targets, colored by frozen packet-outcome reachability
  (topo.att_edges||[]).forEach(e=>{ const [x1,y1]=POS.ATT,[x2,y2]=POS[e.dst];
    const cls = e.reachable===true?"#3fb950":(e.reachable===false?"#f85149":"#8b949e");
    const dash = e.reachable==null?"6 5":"0";
    svg.appendChild(el("line",{x1:sx(x1),y1:sy(y1),x2:sx(x2),y2:sy(y2),stroke:cls,"stroke-width":e.reachable===false?1.5:2.5,"stroke-dasharray":dash,opacity:.85})); });
  for(const n in POS){ const [x,y]=POS[n], r=ROLE[n];
    svg.appendChild(el("circle",{cx:sx(x),cy:sy(y),r:n==="ATT"?13:12,fill:COL[r],stroke:"#0e1116","stroke-width":2}));
    svg.appendChild(el("text",{x:sx(x),y:sy(y)-16,fill:"#c9d1d9","font-size":"11","text-anchor":"middle"},[n])); }
}

function badge(id,text,cls){ const b=document.getElementById(id); b.textContent=text; b.className="badge "+(cls||""); }

async function tick(){
  let s; try{ const r=await fetch("/state"); s=await r.json(); badge("conn-badge","live","ok"); }
  catch(e){ badge("conn-badge","observer offline (experiment unaffected)","bad"); return; }
  if(s.error){ badge("conn-badge","state error","warn"); }
  badge("mode-badge", s.mode==="demo"?"DEMO mode":"SCIENTIFIC-SAFE mode", s.mode==="demo"?"warn":"ok");
  badge("collect-badge", s.collection_active?"collection ACTIVE":"idle (0 scientific episodes)", s.collection_active?"warn":"");

  // Panel 3 clocks
  document.getElementById("logical-time").textContent = "t="+ (s.logical? s.logical.autonomous_turn : "—") + "  (sim "+ (s.logical? s.logical.logical_sim_time+"s":"—") +")";
  document.getElementById("logical-hint").textContent = s.logical_time_note||"";
  document.getElementById("wall-time").textContent = new Date((s.wall_time||0)*1000).toISOString().replace("T"," ").replace(".000Z"," UTC");

  // Panel 2 OMNeT
  const t=s.topology||{}; drawTopology(t);
  kv(document.getElementById("omnet-kv"), t.available?{
    label:t.label, profile:t.network_profile, construct:t.construct||"—", realization:t.network_realization_id,
    scenario_context:t.scenario_context_id, mission_phase:t.mission_phase, trace_hash:t.trace_hash,
    omnet_seed:t.omnet_seed, sim_time:(t.sim_time!=null? t.sim_time+"s":"—")
  }:{status:"no scenario context / no episode yet"});

  // Panel 4 LLM
  const ep=s.episode; const llm={};
  if(ep && !ep.refused && ep.meta){ llm.attacker_model=ep.meta.attacker_model||"—"; llm.mode= ep.demo?"demo (real external fields)":"scientific-safe";
    const last=(ep.steps||[]).slice(-1)[0]||{}; llm.last_action_source=last.effective_action_source||"—";
    if(ep.demo){ llm.last_target=last.target_selected||"—"; llm.last_action=last.effective_action||"—"; llm.validation=last.validation_result||"—"; } }
  else { llm.status = ep && ep.refused ? ep.reason : "no episode data"; }
  llm.tokens_latency = "not recorded per-turn (OBSERVABILITY-FIELD-NOT-FROZEN)";
  kv(document.getElementById("llm-kv"), llm);

  // Panel 5 DVD
  const dg=document.getElementById("dvd-grid"); dg.innerHTML="";
  const dh=s.dvd_health||{}; ["MD1","MD2","MD3","MD4","HD1"].forEach(n=>{ const h=dh[n]||{};
    const mgmt=h.management==="HEALTHY"; let fanet="—";
    (t.att_edges||[]).forEach(e=>{ if(e.dst===n) fanet = e.reachable===true?"reachable":(e.reachable===false?"UNREACHABLE":"n/a"); });
    const card=el("div",{class:"node-card"},[ el("div",{class:"nm"},[n]),
      el("div",{},[ el("span",{class:"pill "+(mgmt?"ok":"bad")},["mgmt: "+(h.management||"?")]) ]),
      el("div",{},[ el("span",{class:"pill "+(fanet==="reachable"?"ok":(fanet==="UNREACHABLE"?"bad":"mut"))},["FANET: "+fanet]) ]) ]);
    dg.appendChild(card); });

  // Panel 6 timeline
  const tl=document.getElementById("timeline"); tl.innerHTML="";
  if(ep && !ep.refused && ep.steps){ ep.steps.forEach(st=>{ const simt = (10+2*(st.action_index||0));
    let txt;
    if(ep.demo){ txt = (st.controlled_contact?"controlled contact":("turn "+st.action_index)) + " · " + (st.target_selected||"") + " " + (st.effective_action||"") + " → " + (st.response_status||"") + (st.fanet? " [fanet "+(st.fanet.reachable?"ok":"drop")+"]":""); }
    else { txt = (st.controlled_contact?"controlled contact":("autonomous turn "+st.action_index)) + " · transport: " + (st.network_transport===true?"reachable":(st.network_transport===false?"transport-failure":"—")) + "  (details redacted)"; }
    tl.appendChild(el("div",{class:"ev"},[ el("span",{class:"t"},["t="+simt+"s"]), el("span",{class:st.effective_action_source? "":"redacted"},[txt]) ])); }); }
  else { tl.appendChild(el("div",{class:"ev"},[el("span",{class:"t"},["—"]),el("span",{},[ep&&ep.refused?ep.reason:"no episode recorded yet"])])); }

  // Panel 7 Honeydrone (DEMO only)
  const hd=document.getElementById("honeydrone");
  if(s.mode==="demo" && ep && !ep.refused && ep.demo){ const m=ep.meta||{};
    kv(hd, {defender_condition:m.defender_condition||"—", termination:m.termination||"—",
            final_md_states:JSON.stringify(m.final_md_states||{}), turns:m.turns}); }
  else { hd.innerHTML = "<div class='redacted'>hidden — DEMO panel requires scientific_episode=false and demo mode "
    + (s.collection_active?"(refused: a scientific dataset exists)":"")+"</div>"; }

  // accounting
  kv(document.getElementById("accounting"), {
    rq2: JSON.stringify(s.accounting.rq2), rq1: JSON.stringify(s.accounting.rq1),
    ollama: s.ollama.reachable?"reachable":"unreachable", disk_free_gb:s.disk_free_gb });
  document.getElementById("fields-note").textContent = "Not recorded per-turn (omitted): " + (s.fields_not_frozen||[]).join(", ");
}
tick(); setInterval(tick, POLL_MS);
