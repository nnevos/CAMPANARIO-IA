// Campanario - interface. Sem frameworks e sem CDN (funciona offline).
const $ = (s, el = document) => el.querySelector(s);
const md = (t) => window.renderMarkdown(t);
const esc = (t) => window.escapeHtml(String(t ?? ""));
const S = { conv: null, convs: [], busy: false, status: null, attached: [], uploads: [], web: false, webDefault: false, libFilter: "" };

async function api(path, opts = {}) {
  const r = await fetch(path, { headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}, ...opts });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (_) { }
    throw new Error(msg);
  }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r.text();
}
const fmtTime = (s) => s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${(+s).toFixed(1)} s`;

// ------------------------------------------------------------------ estado do servidor de modelos
async function loadStatus() {
  try { S.status = await api("/api/estado"); } catch (e) { S.status = null; }
  const st = S.status, badge = $("#modelBadge"), banner = $("#banner");
  if (!st) { badge.textContent = "servidor do Campanário fora do ar"; return; }
  badge.textContent = st.model + (st.server_ok ? "" : " · sem servidor");
  badge.className = "badge " + (st.server_ok && st.model_ok ? "ok" : "warn");
  banner.classList.add("hidden");
  if (!st.server_ok) {
    banner.innerHTML = `O servidor de modelos (${st.backend === "ollama" ? "Ollama" : "OpenAI compatível"}) não respondeu. ` +
      `Abra o Ollama (ou rode <code>ollama serve</code>) e clique em <button id="retryStatus">verificar de novo</button>.`;
    banner.classList.remove("hidden");
    $("#retryStatus").onclick = loadStatus;
  } else if (!st.model_ok) {
    banner.innerHTML = `O modelo <b>${esc(st.model)}</b> não está instalado. <button id="pullBtn">Baixar agora</button> ` +
      `(cerca de 13 GB para o gpt-oss:20b) ou escolha outro em <a href="#" id="openSettings">Configurações</a>.` +
      `<span id="pullStatus"></span>`;
    banner.classList.remove("hidden");
    $("#pullBtn").onclick = () => pullModel(st.model);
    $("#openSettings").onclick = (e) => { e.preventDefault(); openPanel("settings"); };
  }
}

async function pullModel(model) {
  const { job } = await api("/api/modelos/baixar", { method: "POST", body: JSON.stringify({ model }) });
  const el = $("#pullStatus");
  $("#pullBtn").disabled = true;
  const tick = async () => {
    const p = await api(`/api/modelos/baixar/${job}`);
    el.textContent = " " + (p.error ? "erro: " + p.error : `${p.status} ${p.fraction != null ? Math.round(p.fraction * 100) + "%" : ""}`);
    if (!p.done) setTimeout(tick, 1500); else if (!p.error) loadStatus();
  };
  tick();
}

// ------------------------------------------------------------------ conversas
async function loadConvs() {
  S.convs = await api("/api/conversas");
  renderConvList();
}

function renderConvList() {
  const q = $("#search").value.trim().toLowerCase();
  const nav = $("#convList");
  nav.innerHTML = "";
  const groups = {};
  const now = Date.now() / 1000;
  for (const c of S.convs) {
    if (q && !c.title.toLowerCase().includes(q)) continue;
    const age = now - c.updated;
    const g = age < 86400 ? "Hoje" : age < 7 * 86400 ? "Últimos 7 dias" : age < 30 * 86400 ? "Últimos 30 dias" : "Mais antigas";
    (groups[g] = groups[g] || []).push(c);
  }
  for (const [g, list] of Object.entries(groups)) {
    const h = document.createElement("div"); h.className = "group"; h.textContent = g; nav.appendChild(h);
    for (const c of list) {
      const a = document.createElement("div");
      a.className = "conv" + (S.conv && S.conv.id === c.id ? " active" : "");
      a.innerHTML = `<span class="t">${esc(c.title)}</span><span class="acts"><button title="Renomear" data-act="ren">✎</button>` +
        `<button title="Apagar" data-act="del">🗑</button></span>`;
      a.onclick = async (e) => {
        const act = e.target.dataset.act;
        if (act === "del") {
          e.stopPropagation();
          if (!confirm(`Apagar a conversa "${c.title}"?`)) return;
          await api(`/api/conversas/${c.id}`, { method: "DELETE" });
          if (S.conv && S.conv.id === c.id) newChat();
          loadConvs();
        } else if (act === "ren") {
          e.stopPropagation(); renameConv(c.id, c.title);
        } else openConv(c.id);
      };
      nav.appendChild(a);
    }
  }
}

async function renameConv(id, current) {
  const t = prompt("Novo título:", current);
  if (!t) return;
  await api(`/api/conversas/${id}`, { method: "PATCH", body: JSON.stringify({ title: t }) });
  if (S.conv && S.conv.id === id) $("#convTitle").textContent = t;
  loadConvs();
}

function newChat() {
  if (S.busy) return;
  S.conv = null; S.attached = []; S.web = S.webDefault; renderWeb();
  $("#convTitle").textContent = "Nova conversa";
  $("#messages").innerHTML = "";
  $("#messages").appendChild(welcomeEl);
  renderAttachments();
  renderConvList();
  $("#input").focus();
}

async function openConv(id) {
  if (S.busy) return;
  const c = await api(`/api/conversas/${id}`);
  S.conv = c; S.attached = c.attached || []; S.web = !!c.web; renderWeb();
  $("#convTitle").textContent = c.title;
  const box = $("#messages");
  box.innerHTML = "";
  if (c.summary) {
    const s = document.createElement("div");
    s.className = "summary-note";
    s.innerHTML = `<details><summary>Parte antiga desta conversa resumida para caber no contexto</summary>${md(c.summary)}</details>`;
    box.appendChild(s);
  }
  for (const m of c.messages) box.appendChild(m.role === "user" ? userEl(m.content) : assistantStored(m));
  renderAttachments();
  renderConvList();
  scrollEnd(true);
  if (window.innerWidth < 800) document.body.classList.remove("side-open");
}

async function ensureConv() {
  if (S.conv) return S.conv;
  S.conv = await api("/api/conversas", { method: "POST" });
  S.conv.messages = [];
  await api(`/api/conversas/${S.conv.id}/internet`, { method: "PUT", body: JSON.stringify({ on: S.web }) });
  await loadConvs();
  return S.conv;
}

// ------------------------------------------------------------------ internet por conversa
function renderWeb() {
  const b = $("#webBtn");
  b.classList.toggle("on", S.web);
  b.title = S.web ? "Internet LIGADA nesta conversa: o Campanário pode pesquisar e ler páginas públicas (clique para desligar)"
    : "Internet desligada nesta conversa (clique para permitir pesquisas na internet)";
  $("#webState").textContent = S.web ? "Internet ligada nesta conversa: as pesquisas vão para o buscador configurado." : "";
}
async function toggleWeb() {
  if (S.busy) return;
  S.web = !S.web; renderWeb();
  if (S.conv) await api(`/api/conversas/${S.conv.id}/internet`, { method: "PUT", body: JSON.stringify({ on: S.web }) });
}

// ------------------------------------------------------------------ mensagens
const welcomeEl = $("#welcome");
function scrollEnd(force) {
  const box = $("#messages");
  if (force || box.scrollHeight - box.scrollTop - box.clientHeight < 180) box.scrollTop = box.scrollHeight;
}

function userEl(text) {
  const d = document.createElement("div");
  d.className = "msg user";
  d.innerHTML = `<div class="bubble">${esc(text).replace(/\n/g, "<br>")}</div>`;
  return d;
}

function assistantShell() {
  const d = document.createElement("div");
  d.className = "msg assistant";
  d.innerHTML = `<details class="process hidden"><summary><span class="pstatus"></span></summary><div class="plog"></div></details>
    <div class="status-line hidden"></div><div class="content md"></div><div class="files"></div><div class="msg-foot"></div>`;
  return d;
}

const TOOL_LABEL = {
  executar_codigo: "Executando código", buscar_documentos: "Buscando nos documentos", ler_documento: "Lendo documento",
  abrir_tabela: "Abrindo tabela", listar_documentos: "Listando documentos", salvar_arquivo: "Salvando arquivo", lembrar: "Guardando na memória",
  pesquisar_web: "Pesquisando na internet", ler_pagina: "Lendo página", guardar_conhecimento: "Guardando conhecimento",
};

function toolCard(name, args) {
  const c = document.createElement("div");
  c.className = "tool";
  const code = args && (args.codigo || args.code);
  const rest = { ...(args || {}) }; delete rest.codigo; delete rest.code;
  if (name === "guardar_conhecimento") rest.conteudo = (rest.conteudo || "").slice(0, 300) + ((rest.conteudo || "").length > 300 ? " …" : "");
  if (name === "salvar_arquivo") rest.conteudo = (rest.conteudo || "").slice(0, 300) + ((rest.conteudo || "").length > 300 ? " …" : "");
  c.innerHTML = `<div class="tool-head">🔧 ${esc(TOOL_LABEL[name] || name)}</div>` +
    (Object.keys(rest).length ? `<div class="tool-args">${esc(JSON.stringify(rest, null, 1))}</div>` : "") +
    (code ? `<pre class="tool-code"><code>${esc(code)}</code></pre>` : "") + `<pre class="tool-out pending">…</pre>`;
  return c;
}

function thinkEl(text) {
  const t = document.createElement("div");
  t.className = "think";
  t.textContent = text || "";
  return t;
}

function footer(el, meta, content) {
  const f = $(".msg-foot", el);
  const parts = [];
  if (meta.seconds != null) parts.push(fmtTime(meta.seconds));
  if (meta.calls) parts.push(`${meta.calls} chamada${meta.calls > 1 ? "s" : ""} ao modelo`);
  if (meta.tokens_in) parts.push(`${meta.tokens_in.toLocaleString("pt-BR")} tokens lidos`);
  f.innerHTML = `<span>${parts.join(" · ")}</span><span class="foot-acts"><button data-copytext>copiar</button>` +
    `<button data-regen>refazer</button></span>`;
  $("[data-copytext]", f).onclick = (e) => { navigator.clipboard.writeText(content); e.target.textContent = "copiado"; };
  $("[data-regen]", f).onclick = () => regenerate();
  const files = $(".files", el);
  files.innerHTML = (meta.files || []).map((x) =>
    `<a class="file" href="/api/arquivos/${S.conv.id}/${encodeURIComponent(x.name)}" download>📄 ${esc(x.name)} <small>${(x.bytes / 1024).toFixed(1)} KB</small></a>`).join("");
  if ((meta.unverified || []).length) {
    files.insertAdjacentHTML("beforeend", `<div class="warn-note">⚠ Citações não encontradas no que foi consultado: ${meta.unverified.map(esc).join(", ")}. Confira essas referências.</div>`);
  }
  if ((meta.unverified_links || []).length) {
    files.insertAdjacentHTML("beforeend", `<div class="warn-note">⚠ Links não verificados (não foram abertos nem encontrados nesta conversa): ${meta.unverified_links.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`).join(", ")}</div>`);
  }
  if (meta.status === "limit") files.insertAdjacentHTML("beforeend", `<div class="warn-note">A resposta atingiu o limite de etapas; pode estar incompleta. Peça para continuar.</div>`);
  if (meta.status === "cancelled") files.insertAdjacentHTML("beforeend", `<div class="warn-note">Interrompida.</div>`);
  if (meta.status === "error") files.insertAdjacentHTML("beforeend", `<div class="err-note">Erro: ${esc(meta.error)}</div>`);
  if (meta.format_errors) files.insertAdjacentHTML("beforeend", `<div class="info-note">O servidor rejeitou ${meta.format_errors} chamada(s) de ferramenta mal formatada(s); o Campanário tentou de novo.</div>`);
}

function processSummary(el, meta) {
  const steps = (meta.steps || []).filter((s) => s.type === "tool").length;
  const p = $(".process", el);
  const hasThinking = meta.thinking || (meta.steps || []).some((s) => s.text);
  if (!steps && !hasThinking) { p.classList.add("hidden"); return; }
  p.classList.remove("hidden");
  $(".pstatus", el).textContent = steps ? `Raciocínio e ${steps} ferramenta${steps > 1 ? "s" : ""}` : "Raciocínio";
}

function assistantStored(m) {
  const el = assistantShell();
  const log = $(".plog", el);
  for (const s of m.meta.steps || []) {
    if (s.type === "think") {
      if (s.text) log.appendChild(thinkEl(s.text));
      if (s.note) log.appendChild(Object.assign(document.createElement("div"), { className: "note", textContent: s.note }));
    } else if (s.type === "tool") {
      const c = toolCard(s.name, s.args);
      const o = $(".tool-out", c);
      o.textContent = s.output; o.classList.remove("pending"); if (s.error) o.classList.add("error");
      log.appendChild(c);
    }
  }
  if (m.meta.thinking) log.appendChild(thinkEl(m.meta.thinking));
  processSummary(el, m.meta);
  $(".content", el).innerHTML = md(m.content);
  footer(el, m.meta, m.content);
  return el;
}

// ------------------------------------------------------------------ envio e streaming
async function readSSE(resp, on) {
  const reader = resp.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (; ;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, idx); buf = buf.slice(idx + 2);
      let ev = "message", data = "";
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) on(ev, JSON.parse(data));
    }
  }
}

function setBusy(b) {
  S.busy = b;
  $("#sendBtn").classList.toggle("hidden", b);
  $("#stopBtn").classList.toggle("hidden", !b);
}

async function send(textOverride) {
  const input = $("#input");
  const text = (textOverride ?? input.value).trim();
  if (!text || S.busy) return;
  if (S.uploads.some((u) => u.status === "processing")) {
    if (!confirm("Ainda há documentos sendo processados. Enviar assim mesmo (eles ainda não estarão disponíveis)?")) return;
  }
  const conv = await ensureConv();
  welcomeEl.remove();
  input.value = ""; autosize();
  $("#messages").appendChild(userEl(text));
  await stream(`/api/conversas/${conv.id}/mensagens`, { content: text });
}

async function regenerate() {
  if (S.busy || !S.conv) return;
  const msgs = [...document.querySelectorAll("#messages .msg")];
  while (msgs.length && msgs[msgs.length - 1].classList.contains("assistant")) msgs.pop().remove();
  await stream(`/api/conversas/${S.conv.id}/refazer`, null);
}

async function stream(url, body) {
  const el = assistantShell();
  $("#messages").appendChild(el);
  scrollEnd(true);
  setBusy(true);
  const proc = $(".process", el), log = $(".plog", el), pstatus = $(".pstatus", el), content = $(".content", el);
  const statusLine = $(".status-line", el);
  let draft = "", think = null, cards = {}, pending = false, t0 = Date.now(), tools = 0;
  const showProc = (label) => { proc.classList.remove("hidden"); pstatus.textContent = label; };
  const paint = () => {
    if (pending) return; pending = true;
    requestAnimationFrame(() => { pending = false; content.innerHTML = md(draft) + '<span class="caret"></span>'; scrollEnd(); });
  };
  showProc("Pensando…");
  const timer = setInterval(() => { if (!draft) pstatus.textContent = pstatus.textContent.replace(/ \(\d+ s\)$/, "") + ` (${Math.round((Date.now() - t0) / 1000)} s)`; }, 1000);
  try {
    const resp = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : "{}" });
    if (!resp.ok) { let m = resp.statusText; try { m = (await resp.json()).detail; } catch (_) { } throw new Error(m); }
    await readSSE(resp, (ev, d) => {
      if (ev === "thinking") {
        if (!think) { think = thinkEl(""); log.appendChild(think); }
        think.textContent += d.delta;
        if (!draft) showProc("Pensando…");
      } else if (ev === "text") {
        draft += d.delta; statusLine.classList.add("hidden"); paint();
      } else if (ev === "step") {
        if (draft.trim()) log.appendChild(Object.assign(document.createElement("div"), { className: "note", textContent: draft }));
        draft = ""; content.innerHTML = ""; think = null;
      } else if (ev === "tool_start") {
        tools++;
        const c = toolCard(d.name, d.args); cards[d.id] = c; log.appendChild(c);
        showProc(`${TOOL_LABEL[d.name] || d.name}…`);
      } else if (ev === "tool_end") {
        const c = cards[d.id]; if (c) { const o = $(".tool-out", c); o.textContent = d.output; o.classList.remove("pending"); if (d.error) o.classList.add("error"); }
        showProc("Pensando…"); think = null;
      } else if (ev === "retry") {
        draft = ""; content.innerHTML = "";
        log.appendChild(Object.assign(document.createElement("div"), { className: "note", textContent: "↻ nova tentativa: " + d.reason }));
      } else if (ev === "status") {
        statusLine.textContent = d.text || ""; statusLine.classList.toggle("hidden", !d.text);
      } else if (ev === "user_saved") {
        loadConvs();
      } else if (ev === "done") {
        content.innerHTML = md(d.content);
        processSummary(el, d.meta);
        footer(el, d.meta, d.content);
        statusLine.classList.add("hidden");
      } else if (ev === "error") {
        content.innerHTML = `<div class="err-note">Erro: ${esc(d.message)}</div>`;
      }
    });
  } catch (e) {
    content.innerHTML += `<div class="err-note">Erro: ${esc(e.message)}</div>`;
  } finally {
    clearInterval(timer);
    setBusy(false);
    if (!$(".msg-foot", el).innerHTML && !content.textContent.trim()) proc.classList.remove("hidden");
    const c = await api(`/api/conversas/${S.conv.id}`).catch(() => null);
    if (c) { S.conv = { ...S.conv, ...c }; $("#convTitle").textContent = c.title; }
    loadConvs();
    scrollEnd();
  }
}

// ------------------------------------------------------------------ anexos
function renderAttachments() {
  const box = $("#attachments");
  const chips = S.attached.map((a) => `<span class="chip">📄 ${esc(a.name)} <button data-detach="${a.id}" title="Remover desta conversa">✕</button></span>`);
  for (const u of S.uploads.filter((u) => u.status !== "ready")) {
    chips.push(`<span class="chip ${u.status === "error" ? "chip-err" : "chip-wait"}">⏳ ${esc(u.name)}: ${esc(u.status === "error" ? u.error : u.stage)}` +
      `${u.fraction != null && u.status === "processing" ? " " + Math.round(u.fraction * 100) + "%" : ""}${u.status === "error" ? ` <button data-dismiss="${u.job}">✕</button>` : ""}</span>`);
  }
  box.innerHTML = chips.join("");
  box.querySelectorAll("[data-detach]").forEach((b) => b.onclick = async () => {
    await api(`/api/conversas/${S.conv.id}/anexos/${b.dataset.detach}`, { method: "DELETE" });
    S.attached = S.attached.filter((a) => a.id !== +b.dataset.detach); renderAttachments();
  });
  box.querySelectorAll("[data-dismiss]").forEach((b) => b.onclick = () => { S.uploads = S.uploads.filter((u) => u.job !== b.dataset.dismiss); renderAttachments(); });
}

async function uploadFiles(files, attach = true) {
  const conv = attach ? await ensureConv() : null;
  for (const f of files) {
    const fd = new FormData(); fd.append("file", f);
    try {
      const info = await api("/api/documentos" + (conv ? `?conversa=${conv.id}` : ""), { method: "POST", body: fd });
      S.uploads.push(info); renderAttachments(); pollUpload(info.job, conv && conv.id);
    } catch (e) { alert(`Falha ao enviar ${f.name}: ${e.message}`); }
  }
}

async function pollUpload(job, convId) {
  const u = await api(`/api/documentos/importacoes/${job}`).catch(() => null);
  if (!u) return;
  const i = S.uploads.findIndex((x) => x.job === job); if (i >= 0) S.uploads[i] = u;
  if (u.status === "processing") { renderAttachments(); setTimeout(() => pollUpload(job, convId), 1200); return; }
  if (u.status === "ready" && convId && S.conv && S.conv.id === convId) {
    const c = await api(`/api/conversas/${convId}`); S.attached = c.attached;
  }
  renderAttachments();
  if (!$("#modal").classList.contains("hidden") && $("#modalTitle").textContent === "Documentos") openPanel("docs");
}

// ------------------------------------------------------------------ paineis
async function openPanel(kind) {
  const body = $("#modalBody");
  $("#modal").classList.remove("hidden");
  if (kind === "docs") {
    $("#modalTitle").textContent = "Conhecimento";
    const { documents } = await api("/api/documentos");
    const attached = new Set(S.attached.map((a) => a.id));
    const KIND = { arquivo: "📄 arquivo", web: "🌐 página", nota: "📝 nota" };
    const list = documents.filter((d) => !S.libFilter || d.kind === S.libFilter).sort((a, b) => (b.retrieved_at || 0) - (a.retrieved_at || 0) || b.id - a.id);
    const when = (t) => t ? new Date(t * 1000).toLocaleDateString("pt-BR") : "";
    const origin = (d) => d.source_url ? `<a href="${esc(d.source_url)}" target="_blank" rel="noopener">${esc(new URL(d.source_url).hostname)}</a>`
      : d.kind === "nota" ? `${(d.meta.fontes || []).length} fonte(s)` : "";
    body.innerHTML = `<p class="muted">A base local guarda os seus arquivos, páginas da web salvas e notas de conhecimento, sempre com origem e data.
      Tudo pode ser consultado em qualquer conversa, inclusive sem internet. Isto <b>não</b> treina o modelo: são consultas, que podem ser revistas ou apagadas aqui.</p>
      <div class="row"><button id="libUpload" class="primary">Importar arquivos</button>
      ${S.status && S.status.brainlab_library ? '<button id="fromBrainlab">Copiar biblioteca do Brain Lab</button>' : ""}</div>
      <div class="row"><input id="pageUrl" placeholder="Salvar uma página da internet: https://..."><button id="pageSave">Salvar página</button></div>
      <input type="file" id="libFile" multiple hidden accept=".pdf,.docx,.xlsx,.xlsm,.xls,.csv,.md,.txt,.markdown">
      <div class="tabs">${[["", "Tudo"], ["arquivo", "Arquivos"], ["web", "Páginas web"], ["nota", "Notas"]].map(([k, l]) =>
        `<button data-filter="${k}" class="${S.libFilter === k ? "active" : ""}">${l} (${k ? documents.filter((d) => d.kind === k).length : documents.length})</button>`).join("")}</div>
      <table class="list"><thead><tr><th>Item</th><th>Tipo</th><th>Origem</th><th>Data</th><th></th></tr></thead><tbody>
      ${list.map((d) => `<tr><td><a href="#" data-view="${d.id}">${esc(d.name)}</a>${(d.warnings || []).length ? ` <span title="${esc(d.warnings.join("\n"))}">⚠</span>` : ""}</td>
        <td class="muted">${KIND[d.kind] || d.kind}</td><td>${origin(d)}</td><td class="muted">${when(d.retrieved_at)}</td>
        <td class="acts">${S.conv ? (attached.has(d.id) ? "<span class='muted'>anexado</span>" : `<button data-attach="${d.id}">anexar</button>`) : ""}
        <button data-del="${d.id}" class="danger-text">apagar</button></td></tr>`).join("") || '<tr><td colspan="5" class="muted">Nada aqui ainda.</td></tr>'}
      </tbody></table>`;
    $("#libUpload").onclick = () => $("#libFile").click();
    $("#libFile").onchange = (e) => { uploadFiles([...e.target.files], false); e.target.value = ""; closeModal(); };
    $("#pageSave").onclick = async (e) => {
      const url = $("#pageUrl").value.trim(); if (!url) return;
      e.target.disabled = true; e.target.textContent = "baixando…";
      try { const r = await api("/api/conhecimento/pagina", { method: "POST", body: JSON.stringify({ url }) }); openPanel("docs"); if (r.status === "ja_existia") alert("Essa página já estava salva com o mesmo conteúdo."); }
      catch (err) { alert(err.message); e.target.disabled = false; e.target.textContent = "Salvar página"; }
    };
    body.querySelectorAll("[data-filter]").forEach((b) => b.onclick = () => { S.libFilter = b.dataset.filter; openPanel("docs"); });
    body.querySelectorAll("[data-view]").forEach((a) => a.onclick = (e) => { e.preventDefault(); openItem(+a.dataset.view); });
    if ($("#fromBrainlab")) $("#fromBrainlab").onclick = async (e) => {
      e.target.disabled = true; e.target.textContent = "copiando…";
      try { const r = await api("/api/documentos/importar-brainlab", { method: "POST" }); alert(`${r.documents} documento(s) copiados.`); await loadStatus(); openPanel("docs"); }
      catch (err) { alert(err.message); }
    };
    body.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
      if (!confirm("Apagar este item da base de conhecimento?")) return;
      await api(`/api/documentos/${b.dataset.del}`, { method: "DELETE" });
      S.attached = S.attached.filter((a) => a.id !== +b.dataset.del); renderAttachments(); openPanel("docs");
    });
    body.querySelectorAll("[data-attach]").forEach((b) => b.onclick = async () => {
      await api(`/api/conversas/${S.conv.id}/anexos/${b.dataset.attach}`, { method: "POST" });
      const c = await api(`/api/conversas/${S.conv.id}`); S.attached = c.attached; renderAttachments(); openPanel("docs");
    });
  } else if (kind === "memory") {
    $("#modalTitle").textContent = "Memória";
    const mems = await api("/api/memorias");
    body.innerHTML = `<p class="muted">Fatos que o Campanário leva para todas as conversas. Você pode pedir no chat ("lembre que…") ou adicionar aqui.</p>
      <div class="row"><input id="memText" placeholder="Ex.: Trabalho como engenheiro civil e prefiro respostas objetivas."><button id="memAdd" class="primary">Adicionar</button></div>
      <ul class="mem">${mems.map((m) => `<li><span>${esc(m.text)}</span><button data-mdel="${m.id}" class="danger-text">apagar</button></li>`).join("") || "<li class='muted'>Nada guardado.</li>"}</ul>`;
    $("#memAdd").onclick = async () => {
      const t = $("#memText").value.trim(); if (!t) return;
      await api("/api/memorias", { method: "POST", body: JSON.stringify({ text: t }) }); openPanel("memory");
    };
    body.querySelectorAll("[data-mdel]").forEach((b) => b.onclick = async () => { await api(`/api/memorias/${b.dataset.mdel}`, { method: "DELETE" }); openPanel("memory"); });
  } else if (kind === "settings") {
    $("#modalTitle").textContent = "Configurações";
    const c = await api("/api/config");
    const models = (S.status && S.status.models) || [];
    body.innerHTML = `<form id="cfg" class="cfg">
      <label>Modelo<input name="model" list="modelList" value="${esc(c.model)}"><datalist id="modelList">${models.map((m) => `<option value="${esc(m)}">`).join("")}</datalist>
        <small>Instalados: ${models.map(esc).join(", ") || "nenhum encontrado"}. Recomendado: gpt-oss:20b.</small></label>
      <label>Esforço de raciocínio<select name="reasoning">${["baixo", "medio", "alto", "desligado"].map((r) => `<option ${c.reasoning === r ? "selected" : ""} value="${r}">${{ baixo: "baixo (mais rápido)", medio: "médio", alto: "alto (mais cuidadoso, mais lento)", desligado: "desligado (modelos que permitem)" }[r]}</option>`).join("")}</select></label>
      <label>Janela de contexto (tokens)<input name="num_ctx" type="number" step="1024" min="4096" value="${c.num_ctx}">
        <small>32768 cabe bem em 16 GB com o gpt-oss:20b. Mais contexto usa mais memória de vídeo.</small></label>
      <label>Temperatura<input name="temperature" type="number" step="0.1" min="0" max="2" value="${c.temperature ?? ""}" placeholder="padrão do modelo"></label>
      <label>Preferências pessoais (opcional)<textarea name="user_instructions" rows="4" placeholder="Ex.: Responda em português do Brasil, de forma direta. Sou professor de física.">${esc(c.user_instructions)}</textarea></label>
      <fieldset class="web-cfg"><legend>Internet (opcional)</legend>
        <label class="check"><input type="checkbox" name="internet_default" ${c.internet_default ? "checked" : ""}> Novas conversas começam com a internet ligada</label>
        <small class="muted">Cada conversa pode ligar ou desligar pelo botão 🌐. Desligada, nada sai do seu computador. Ligada, as consultas de busca e os endereços lidos vão para o buscador e para os sites.</small>
        <label>Buscador<select name="search_provider"><option value="duckduckgo" ${c.search_provider === "duckduckgo" ? "selected" : ""}>Metabuscador sem chave (DuckDuckGo, Bing, Brave…)</option>
          <option value="searxng" ${c.search_provider === "searxng" ? "selected" : ""}>SearXNG próprio</option></select></label>
        <label>Endereço do SearXNG<input name="searxng_url" value="${esc(c.searxng_url)}" placeholder="http://127.0.0.1:8888 (formato JSON habilitado)"></label>
        <label>Região da busca<input name="search_region" value="${esc(c.search_region)}" placeholder="br-pt"></label>
      </fieldset>
      <details><summary>Avançado</summary>
        <label>Servidor<select name="backend"><option value="ollama" ${c.backend === "ollama" ? "selected" : ""}>Ollama</option><option value="openai" ${c.backend === "openai" ? "selected" : ""}>Compatível com OpenAI (llama.cpp, LM Studio)</option></select></label>
        <label>Endereço do servidor<input name="url" value="${esc(c.url)}" placeholder="padrão: http://127.0.0.1:11434 (Ollama)"></label>
        <label>Limite de etapas por resposta<input name="max_steps" type="number" min="2" max="60" value="${c.max_steps}"></label>
        <label>Leitura de PDF<select name="pdf_engine">${["auto", "docling", "pdfplumber"].map((x) => `<option ${c.pdf_engine === x ? "selected" : ""}>${x}</option>`).join("")}</select></label>
        <label>Modelo de embeddings<input name="embed_model" value="${esc(c.embed_model)}"><small>auto = usa um modelo "*embed*" já instalado no Ollama (busca por significado); off = só busca por palavras.</small></label>
      </details>
      <div class="row"><button class="primary" type="submit">Salvar</button></div></form>`;
    $("#cfg").onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.target), v = Object.fromEntries(f.entries());
      v.internet_default = f.has("internet_default");
      v.num_ctx = +v.num_ctx; v.max_steps = +v.max_steps; v.temperature = v.temperature === "" ? null : +v.temperature;
      await api("/api/config", { method: "PUT", body: JSON.stringify(v) });
      S.webDefault = v.internet_default; if (!S.conv) { S.web = S.webDefault; renderWeb(); }
      closeModal(); loadStatus();
    };
  }
}
async function openItem(id) {
  const d = await api(`/api/conhecimento/${id}`);
  const body = $("#modalBody");
  $("#modalTitle").textContent = d.name;
  const meta = d.meta || {};
  const facts = [
    d.kind === "web" ? `Página da web · <a href="${esc(d.source_url)}" target="_blank" rel="noopener">${esc(d.source_url)}</a>` : d.kind === "nota" ? "Nota de conhecimento" : "Arquivo importado",
    d.retrieved_at ? (d.kind === "web" ? "acessada em " : "guardada em ") + new Date(d.retrieved_at * 1000).toLocaleString("pt-BR") : "",
    meta.publicado ? "publicada em " + esc(meta.publicado) : "", meta.autor ? "autor: " + esc(meta.autor) : "",
    meta.editado_pelo_usuario ? "editada por você" : "",
  ].filter(Boolean);
  body.innerHTML = `<p class="muted">${facts.join(" · ")}</p>
    ${d.kind === "nota" ? '<div class="row"><button id="noteEdit">Editar</button><button id="itemDel" class="danger-text">Apagar</button><button id="itemBack">Voltar</button></div>'
      : '<div class="row"><button id="itemDel" class="danger-text">Apagar</button><button id="itemBack">Voltar</button></div>'}
    <div class="quote md" id="itemText">${md(d.text.slice(0, 60000))}${d.text.length > 60000 ? "<p class='muted'>[…]</p>" : ""}</div>`;
  $("#itemBack").onclick = () => openPanel("docs");
  $("#itemDel").onclick = async () => {
    if (!confirm("Apagar este item da base de conhecimento?")) return;
    await api(`/api/documentos/${id}`, { method: "DELETE" }); openPanel("docs");
  };
  if ($("#noteEdit")) $("#noteEdit").onclick = () => {
    body.innerHTML = `<div class="cfg"><label>Título<input id="noteTitle" value="${esc(d.name)}"></label>
      <label>Conteúdo (Markdown; mantenha a seção de fontes)<textarea id="noteText" rows="18">${esc(d.text)}</textarea></label>
      <div class="row"><button id="noteSave" class="primary">Salvar</button><button id="noteCancel">Cancelar</button></div></div>`;
    $("#noteCancel").onclick = () => openItem(id);
    $("#noteSave").onclick = async () => {
      try { const r = await api(`/api/conhecimento/${id}`, { method: "PUT", body: JSON.stringify({ title: $("#noteTitle").value, text: $("#noteText").value }) }); openItem(r.doc_id); }
      catch (err) { alert(err.message); }
    };
  };
}
function closeModal() { $("#modal").classList.add("hidden"); }

async function showCitation(id) {
  try {
    const t = await api(`/api/trechos/${id}`);
    $("#modalTitle").textContent = `Trecho ${id}`;
    $("#modalBody").innerHTML = `<p class="muted">${esc(t.doc)}${t.page ? ", página " + t.page : ""}${t.section ? " · " + esc(t.section) : ""}</p><div class="quote">${md(t.text)}</div>`;
    $("#modal").classList.remove("hidden");
  } catch (e) { alert("Trecho não encontrado: " + id); }
}

// ------------------------------------------------------------------ eventos
function autosize() { const t = $("#input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 260) + "px"; }
$("#input").addEventListener("input", autosize);
$("#input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
$("#sendBtn").onclick = () => send();
$("#stopBtn").onclick = () => S.conv && api(`/api/conversas/${S.conv.id}/parar`, { method: "POST" });
$("#newChat").onclick = newChat;
$("#search").oninput = renderConvList;
$("#attachBtn").onclick = () => $("#fileInput").click();
$("#webBtn").onclick = toggleWeb;
$("#fileInput").onchange = (e) => { uploadFiles([...e.target.files]); e.target.value = ""; };
$("#modalClose").onclick = closeModal;
$("#modal").onclick = (e) => { if (e.target.id === "modal") closeModal(); };
$("#toggleSide").onclick = () => document.body.classList.toggle("side-open");
$("#convTitle").onclick = () => S.conv && renameConv(S.conv.id, S.conv.title);
document.querySelectorAll("[data-panel]").forEach((b) => b.onclick = () => openPanel(b.dataset.panel));
document.querySelectorAll(".examples button").forEach((b) => b.onclick = () => send(b.textContent));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });
document.addEventListener("click", (e) => {
  const cite = e.target.closest(".cite");
  if (cite) { e.preventDefault(); showCitation(cite.dataset.id); return; }
  const cp = e.target.closest("[data-copy]");
  if (cp) { navigator.clipboard.writeText($("code", cp.closest(".code")).textContent); cp.textContent = "copiado"; setTimeout(() => cp.textContent = "copiar", 1500); }
});
let dragDepth = 0;
window.addEventListener("dragenter", (e) => { if ([...e.dataTransfer.types].includes("Files")) { dragDepth++; $("#dropzone").classList.remove("hidden"); } });
window.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("#dropzone").classList.add("hidden"); } });
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => { e.preventDefault(); dragDepth = 0; $("#dropzone").classList.add("hidden"); if (e.dataTransfer.files.length) uploadFiles([...e.dataTransfer.files]); });

api("/api/config").then((c) => { S.webDefault = !!c.internet_default; if (!S.conv) { S.web = S.webDefault; renderWeb(); } });
loadStatus();
loadConvs().then(() => { if (S.convs.length && window.innerWidth >= 800) { /* comeca numa conversa nova */ } });
$("#input").focus();
