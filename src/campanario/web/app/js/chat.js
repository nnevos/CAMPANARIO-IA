// Campanário · conversas: histórico, envio com streaming, atividade, anexos, internet, contexto da conversa.
"use strict";
(function () {
  const { $, $$, esc, api, readSSE, icon, sigil, toast, menu, sheet, dialog, fmt, copyText } = UI;
  const md = (s) => window.renderMarkdown(s || "");

  const TOOL_LABEL = {
    executar_codigo: "Cálculo / código", buscar_documentos: "Busca nos documentos", ler_documento: "Leitura de documento",
    abrir_tabela: "Tabela", listar_documentos: "Lista de documentos", salvar_arquivo: "Arquivo gerado", lembrar: "Memória", corrigir_memoria: "Memória corrigida", esquecer_memoria: "Memória apagada", recordar: "Lembranças", ler_conversa_anterior: "Conversa anterior", ver_imagem: "Visão", transcrever_audio: "Audição",
    pesquisar_web: "Pesquisa na internet", ler_pagina: "Leitura de página", guardar_conhecimento: "Conhecimento guardado",
  };
  const TOOL_ICON = {
    executar_codigo: "calc", buscar_documentos: "search", ler_documento: "file", abrir_tabela: "file", listar_documentos: "library",
    salvar_arquivo: "download", lembrar: "memory", corrigir_memoria: "memory", esquecer_memoria: "trash", recordar: "history", ler_conversa_anterior: "history", ver_imagem: "image", transcrever_audio: "wave", pesquisar_web: "globe", ler_pagina: "link", guardar_conhecimento: "note",
  };
  const SUGGESTIONS = [
    ["Cálculo", "Quanto rende R$ 10.000 a 1% ao mês por 3 anos, com aportes mensais de R$ 500?"],
    ["Planejamento", "Monte um plano de estudos de 4 semanas para aprender estatística básica."],
    ["Explicação", "Explique a diferença entre juros simples e compostos com um exemplo."],
    ["Documento", "Resuma os pontos principais do documento que vou anexar e liste os prazos."],
  ];
  const PAGE = 80;

  const S = {
    conv: null, convs: [], archived: false, query: "", limit: PAGE, total: 0,
    busy: false, uploads: [], webDefault: false, web: false, status: null, product: null,
    stickBottom: true, titleTimer: null,
  };
  window.ChatState = S;

  // ================================================================== histórico
  async function loadConvs() {
    const q = encodeURIComponent(S.query);
    try {
      S.convs = await api(`/api/conversas?q=${q}&arquivadas=${S.archived}&limite=${S.limit + 1}`);
    } catch (e) { $("#convList").innerHTML = `<div class="history-empty">Não foi possível carregar as conversas.<br><small>${esc(e.message)}</small></div>`; return; }
    $("#moreConvs").hidden = S.convs.length <= S.limit;
    if (S.convs.length > S.limit) S.convs = S.convs.slice(0, S.limit);
    renderConvs();
    api("/api/conversas-contagem").then((c) => { $("#archCount").textContent = c.arquivadas ? ` ${c.arquivadas}` : ""; }).catch(() => {});
  }

  function renderConvs() {
    const box = $("#convList");
    if (!S.convs.length) {
      box.innerHTML = `<div class="history-empty">${S.query ? "Nada encontrado para essa busca." : S.archived ? "Nenhuma conversa arquivada." : "Suas conversas aparecerão aqui."}</div>`;
      return;
    }
    let html = "", group = "";
    for (const c of S.convs) {
      const g = S.query ? "Resultados" : fmt.group(c.updated);
      if (g !== group) { group = g; html += `<div class="conv-group">${esc(g)}</div>`; }
      const current = S.conv && S.conv.id === c.id;
      const prov = c.title_source === "provisorio";
      html += `<div class="conv" role="listitem" data-id="${c.id}" aria-current="${current}" tabindex="0">
        <div class="conv-main"><span class="conv-name ${prov ? "provisional" : ""}" title="${esc(c.title)}">${esc(c.title || "Conversa")}</span>
        ${c.snippet ? `<span class="conv-snippet">${esc(c.snippet)}</span>` : ""}</div>
        ${current && S.busy ? '<span class="spinner busy"></span>' : `<span class="conv-when">${esc(fmt.relative(c.updated))}</span>`}
        <button class="icon-btn icon-btn--sm conv-act" data-act aria-label="Opções">${icon("more", "ic--sm")}</button></div>`;
    }
    box.innerHTML = html;
    $$(".conv", box).forEach((el) => {
      const id = +el.dataset.id;
      el.onclick = (e) => { if (!e.target.closest("[data-act]")) openConv(id); };
      el.onkeydown = (e) => { if (e.key === "Enter") openConv(id); };
      $("[data-act]", el).onclick = (e) => { e.stopPropagation(); convMenu(e.currentTarget, S.convs.find((c) => c.id === id)); };
    });
  }

  function convMenu(anchor, c) {
    if (!c) return;
    menu(anchor, [
      { label: "Renomear", icon: "edit", action: () => renameConv(c) },
      { label: "Gerar título automático", icon: "spark", action: () => retitle(c) },
      { label: "Exportar como Markdown", icon: "download", action: () => exportConv(c.id) },
      c.archived ? { label: "Restaurar do arquivo", icon: "restore", action: () => archiveConv(c, false) }
        : { label: "Arquivar", icon: "archive", action: () => archiveConv(c, true) },
      "-",
      { label: "Excluir", icon: "trash", danger: true, action: () => deleteConv(c) },
    ]);
  }

  async function renameConv(c) {
    const t = await dialog({ title: "Renomear conversa", input: c.title, confirm: "Salvar" });
    if (!t) return;
    await api(`/api/conversas/${c.id}`, { method: "PATCH", json: { title: t } });
    if (S.conv && S.conv.id === c.id) { S.conv.title = t; S.conv.title_source = "usuario"; renderHeader(); }
    loadConvs();
  }
  async function retitle(c) {
    const r = await api(`/api/conversas/${c.id}/titulo`, { method: "POST" });
    toast(r.queued ? "O título será gerado assim que o modelo estiver livre." : "Não há modelo disponível para gerar o título agora.");
    if (S.conv && S.conv.id === c.id) { S.conv.title_source = "provisorio"; watchTitle(); }
  }
  async function archiveConv(c, on) {
    await api(`/api/conversas/${c.id}`, { method: "PATCH", json: { archived: on } });
    toast(on ? "Conversa arquivada." : "Conversa restaurada.", "ok");
    if (on && S.conv && S.conv.id === c.id) newChat();
    loadConvs();
  }
  async function deleteConv(c) {
    if (!(await dialog({ title: "Excluir conversa?", text: `“${c.title}” e as mensagens dela serão apagadas. Arquivos gerados e a memória não são afetados.`, confirm: "Excluir", danger: true }))) return;
    await api(`/api/conversas/${c.id}`, { method: "DELETE" });
    if (S.conv && S.conv.id === c.id) newChat();
    loadConvs();
  }
  async function exportConv(id) {
    const c = await api(`/api/conversas/${id}`);
    const lines = [`# ${c.title}`, "", `_Exportado do Campanário em ${new Date().toLocaleString("pt-BR")}_`, ""];
    for (const m of c.messages) lines.push(`## ${m.role === "user" ? "Você" : "Campanário"} · ${fmt.datetime(m.created)}`, "", m.content, "");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/markdown" }));
    a.download = (c.title || "conversa").replace(/[\\/:*?"<>|]+/g, "_").slice(0, 80) + ".md";
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  // ================================================================== abrir / nova conversa
  function welcomeHTML() {
    const st = S.status;
    const ready = st && st.server_ok && st.model_ok;
    const offlineNote = !st ? "" : !st.server_ok
      ? `<div class="notice notice--warn" style="text-align:left;margin-top:14px">${icon("alert")}<div><strong>Servidor de modelos não encontrado.</strong> Abra o Ollama (ou rode o START.bat) para o Campanário responder. Ferramentas, biblioteca e memória continuam disponíveis.</div></div>`
      : !st.model_ok ? `<div class="notice notice--warn" style="text-align:left;margin-top:14px">${icon("alert")}<div><strong>O modelo ${esc(st.model)} não está instalado.</strong> <a href="#" data-goto-model>Baixar ou escolher outro modelo</a>.</div></div>` : "";
    return `<div class="welcome">
      <div class="telemetry"><span>CORE / LOCAL NODE</span><i></i><span>${ready ? "ONLINE" : st ? "PARCIAL" : "…"}</span></div>
      <div class="sigil-halo" data-state="idle">${sigil(118, ready ? "idle" : "offline")}</div>
      <h1>Como posso ajudar?</h1>
      <p>Converse normalmente. O Campanário usa o próprio conhecimento, faz cálculos executando código, lê os seus documentos${S.web ? ", pesquisa na internet" : ""} e prepara entregas completas — escolhendo sozinho o que usar.</p>
      ${offlineNote}
      <div class="suggestions">${SUGGESTIONS.map(([k, t]) => `<button class="suggestion" data-suggest="${esc(t)}"><span class="eyebrow">${esc(k)}</span>${esc(t)}</button>`).join("")}</div>
    </div>`;
  }

  // ================================================================== personas (opcionais)
  S.personas = []; S.persona = "";
  const personaOf = (slug) => S.personas.find((p) => p.slug === slug) || null;
  async function loadPersonas() { try { S.personas = await api("/api/personas"); } catch (_) { S.personas = []; } renderPersona(); }
  function renderPersona() {
    const p = personaOf(S.conv ? S.conv.persona || "" : S.persona);
    $("#personaLabel").textContent = p ? p.nome : "Campanário";
    $("#personaBtn").setAttribute("aria-pressed", String(!!p));
    if (p && p.acento && p.acento !== "ciano") document.documentElement.dataset.accent = p.acento;
    else delete document.documentElement.dataset.accent;
  }
  async function choosePersona(slug) {
    if (S.busy) { toast("Aguarde a resposta atual terminar."); return; }
    if (S.conv) {
      try { await api(`/api/conversas/${S.conv.id}/persona`, { method: "PUT", json: { persona: slug } }); S.conv.persona = slug; }
      catch (e) { toast(e.message, "error"); return; }
    } else S.persona = slug;
    renderPersona();
    const p = personaOf(slug);
    toast(p ? `${p.nome} conversa a partir de agora. Fatos, cálculos e permissões continuam os mesmos.` : "Sem persona: Campanário neutro.", "", 2600);
  }
  async function personaMenu() {
    await loadPersonas();
    const cur = S.conv ? S.conv.persona || "" : S.persona;
    menu($("#personaBtn"), [
      { label: (cur ? "" : "✓ ") + "Campanário (sem persona)", icon: "chat", action: () => choosePersona("") },
      ...S.personas.map((p) => ({ label: (cur === p.slug ? "✓ " : "") + p.nome, icon: "spark", action: () => choosePersona(p.slug) })),
      "-",
      { label: "Criar e editar personas…", icon: "edit", action: () => window.App.go("settings", "personas") },
    ]);
  }

  function newChat() {
    stopTitleWatch();
    S.conv = null;
    S.persona = "";
    S.web = S.webDefault;
    S.uploads = [];
    $("#messages").innerHTML = welcomeHTML();
    bindWelcome();
    renderHeader(); renderAttachments(); renderWeb(); renderContext(); renderPersona();
    $$(".conv[aria-current=true]").forEach((e) => e.setAttribute("aria-current", "false"));
    closeHistory();
    $("#input").focus();
  }
  function bindWelcome() {
    $$("[data-suggest]").forEach((b) => (b.onclick = () => { $("#input").value = b.dataset.suggest; autosize(); $("#input").focus(); }));
    const gm = $("[data-goto-model]"); if (gm) gm.onclick = (e) => { e.preventDefault(); window.App.go("settings", "modelo"); };
  }

  async function openConv(id) {
    if (S.busy && S.conv && S.conv.id !== id) { toast("Aguarde a resposta atual terminar (ou pare-a) antes de trocar de conversa."); return; }
    let c;
    try { c = await api(`/api/conversas/${id}`); } catch (e) { toast("Não foi possível abrir: " + e.message, "error"); return; }
    S.conv = c;
    S.web = !!c.web;
    S.uploads = [];
    const box = $("#messages");
    box.innerHTML = "";
    for (const m of c.messages) box.appendChild(m.role === "user" ? userEl(m.content, m.created) : storedAI(m));
    if (!c.messages.length) { box.innerHTML = welcomeHTML(); bindWelcome(); }
    renderHeader(); renderAttachments(); renderWeb(); renderContext(); renderPersona();
    $$(".conv").forEach((e) => e.setAttribute("aria-current", String(+e.dataset.id === id)));
    closeHistory();
    scrollEnd(true);
    if (c.title_source === "provisorio" && c.messages.some((m) => m.role === "assistant")) watchTitle();
    else stopTitleWatch();
    if (c.busy) toast("Esta conversa ainda está gerando uma resposta em segundo plano.");
  }

  async function ensureConv() {
    if (S.conv) return S.conv;
    const c = await api("/api/conversas", { method: "POST" });
    if (S.web) await api(`/api/conversas/${c.id}/internet`, { method: "PUT", json: { on: true } });
    S.conv = { ...c, messages: [], attached: [], media: [], web: S.web, persona: "" };
    if (S.persona) { await api(`/api/conversas/${c.id}/persona`, { method: "PUT", json: { persona: S.persona } }); S.conv.persona = S.persona; }
    for (const u of S.uploads) if (u.doc_id) await api(`/api/conversas/${c.id}/anexos/${u.doc_id}`, { method: "POST" });
    return S.conv;
  }

  function renderHeader() {
    const c = S.conv;
    $("#convTitle").textContent = c ? c.title : "Nova conversa";
    $("#convTitle").classList.toggle("muted", !!c && c.title_source === "provisorio");
    const n = c && c.messages ? c.messages.length : 0;
    $("#convSub").textContent = c ? `${fmt.datetime(c.created)}${c.origin === "legado" ? " · importada" : ""}${n ? ` · ${n} mensagens` : ""}` : "";
    $("#convMenuBtn").disabled = !c;
    document.title = c ? `${c.title} · Campanário` : "Campanário";
  }

  // título automático: aguarda o segundo plano gerar (sem bloquear a conversa)
  function stopTitleWatch() { if (S.titleTimer) { clearInterval(S.titleTimer); S.titleTimer = null; } }
  function watchTitle() {
    stopTitleWatch();
    let tries = 0;
    const id = S.conv && S.conv.id;
    if (!id) return;
    S.titleTimer = setInterval(async () => {
      tries++;
      if (!S.conv || S.conv.id !== id || tries > 40) return stopTitleWatch();
      const c = await api(`/api/conversas/${id}`).catch(() => null);
      if (c && c.title_source !== "provisorio") {
        S.conv.title = c.title; S.conv.title_source = c.title_source;
        renderHeader(); loadConvs(); stopTitleWatch();
      }
    }, 3000);
  }

  // ================================================================== mensagens
  function userEl(text, ts) {
    const el = document.createElement("div");
    el.className = "msg msg-user";
    el.innerHTML = `<div><div class="bubble"></div>${ts ? `<span class="msg-time">${esc(fmt.time(ts))}</span>` : ""}</div>`;
    $(".bubble", el).textContent = text;
    return el;
  }

  function aiShell(agent) {
    const el = document.createElement("div");
    el.className = "msg msg-ai";
    el.innerHTML = `<div class="avatar">${sigil(26, "idle")}</div><div class="body">
      <div class="who"><span>Campanário</span>${agent ? `<span class="agent">· ${esc(agent)}</span>` : ""}</div>
      <details class="activity" hidden><summary><span class="act-icon"></span><span class="act-label"></span>${icon("down", "ic--sm chev")}</summary><div class="act-log"></div></details>
      <div class="status-line" hidden><span class="spinner"></span><span class="st-text"></span></div>
      <div class="prose content"></div><div class="msg-extras"></div><div class="msg-foot"></div></div>`;
    return el;
  }

  function toolEl(name, args) {
    const t = document.createElement("div");
    t.className = "act-tool";
    const a = { ...(args || {}) };
    const code = a.codigo || a.code; delete a.codigo; delete a.code;
    for (const k of ["conteudo"]) if (typeof a[k] === "string" && a[k].length > 400) a[k] = a[k].slice(0, 400) + " …";
    const argText = Object.keys(a).length ? Object.entries(a).map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join("\n") : "";
    t.innerHTML = `<div class="act-tool-head">${icon(TOOL_ICON[name] || "tools", "ic--sm")}<span>${esc(TOOL_LABEL[name] || name)}</span><span class="state"><span class="spinner"></span></span></div>` +
      (argText ? `<pre>${esc(argText)}</pre>` : "") + (code ? `<pre>${esc(code)}</pre>` : "") + `<pre class="out" hidden></pre>`;
    return t;
  }
  function finishTool(t, output, error) {
    const o = $(".out", t);
    o.hidden = false; o.textContent = (output || "").length > 6000 ? output.slice(0, 6000) + "\n…" : output || "";
    o.classList.toggle("err", !!error);
    $(".state", t).innerHTML = error ? `<span class="badge badge--danger">erro</span>` : icon("check", "ic--sm");
  }

  function activitySummary(el, meta, live) {
    const steps = (meta && meta.steps) || [];
    const tools = steps.filter((s) => s.type === "tool");
    const det = $(".activity", el);
    const hasThink = (meta && meta.thinking) || steps.some((s) => s.text);
    if (!live && !tools.length && !hasThink) { det.hidden = true; return; }
    det.hidden = false;
    if (live) return;
    const names = [...new Set(tools.map((s) => TOOL_LABEL[s.name] || s.name))];
    $(".act-icon", det).innerHTML = icon("activity", "ic--sm");
    $(".act-label", det).textContent = tools.length
      ? `${tools.length} ${tools.length > 1 ? "etapas" : "etapa"}: ${names.join(", ")}${meta.seconds ? ` · ${fmt.secs(meta.seconds)}` : ""}`
      : `Raciocínio${meta.seconds ? ` · ${fmt.secs(meta.seconds)}` : ""}`;
  }

  function extras(el, meta) {
    const box = $(".msg-extras", el);
    const conv = S.conv;
    let html = "";
    if ((meta.files || []).length && conv) {
      const furl = (f) => `/api/arquivos/${conv.id}/${encodeURIComponent(f.name)}`;
      const pics = meta.files.filter((f) => /\.(png|jpe?g|svg)$/i.test(f.name));
      if (pics.length) html += `<div class="figs">${pics.map((f) => `<figure class="fig"><a href="${furl(f)}" target="_blank" rel="noopener"><img src="${furl(f)}" alt="${esc(f.name)}" loading="lazy"></a><figcaption>${esc(f.name)}</figcaption></figure>`).join("")}</div>`;
      html += `<div class="files">${meta.files.map((f) => `<a class="file-card" href="${furl(f)}" download>${icon(/\.(png|jpe?g|svg)$/i.test(f.name) ? "image" : "file")}<span>${esc(f.name)}</span><small>${fmt.bytes(f.bytes)}</small></a>`).join("")}</div>`;
    }
    const links = (meta.links || []).filter((u) => !(meta.unverified_links || []).includes(u));
    if (links.length) {
      html += `<div class="sources"><span class="eyebrow">Fontes</span>${links.slice(0, 8).map((u) => {
        let host = u; try { host = new URL(u).hostname.replace(/^www\./, ""); } catch (_) { /* url inválida */ }
        return `<a class="chip" href="${esc(u)}" target="_blank" rel="noopener" title="${esc(u)}">${icon("link", "ic--sm")}<span>${esc(host)}</span></a>`;
      }).join("")}${links.length > 8 ? `<span class="muted small">+${links.length - 8}</span>` : ""}</div>`;
    }
    const notes = [];
    if ((meta.unverified || []).length) notes.push(["warn", `Citações não encontradas no que foi consultado: ${meta.unverified.map(esc).join(", ")}. Confira essas referências.`]);
    if ((meta.unverified_links || []).length) notes.push(["warn", `Links não verificados (não foram abertos nem encontrados nesta conversa): ${meta.unverified_links.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`).join(", ")}`]);
    if (meta.status === "limit") notes.push(["warn", "A resposta atingiu o limite de etapas e pode estar incompleta. Peça para continuar."]);
    if (meta.status === "cancelled") notes.push(["", "Resposta interrompida."]);
    if (meta.status === "error") notes.push(["danger", `Erro: ${esc(meta.error || "")}`]);
    if (meta.format_errors) notes.push(["", `O servidor rejeitou ${meta.format_errors} chamada(s) de ferramenta mal formatada(s); o Campanário tentou de novo.`]);
    html += notes.map(([k, t]) => `<div class="notice ${k ? "notice--" + k : ""}">${icon(k === "danger" ? "alert" : "info", "ic--sm")}<div>${t}</div></div>`).join("");
    box.innerHTML = html;
  }

  function footer(el, meta, content) {
    const f = $(".msg-foot", el);
    const parts = [];
    if (meta.seconds != null) parts.push(fmt.secs(meta.seconds));
    if (meta.calls) parts.push(`${meta.calls} chamada${meta.calls > 1 ? "s" : ""}`);
    if (meta.tokens_in) parts.push(`${meta.tokens_in.toLocaleString("pt-BR")} tokens lidos`);
    if (meta.model) parts.push(meta.model);
    const speak = "speechSynthesis" in window;
    f.innerHTML = `<span class="metrics">${esc(parts.join(" · "))}</span>
      <button class="icon-btn icon-btn--sm" data-copy-msg title="Copiar resposta" aria-label="Copiar resposta">${icon("copy", "ic--sm")}</button>
      ${speak ? `<button class="icon-btn icon-btn--sm" data-speak title="Ouvir (voz do sistema)" aria-label="Ouvir">${icon("volume", "ic--sm")}</button>` : ""}
      <button class="icon-btn icon-btn--sm" data-regen title="Gerar outra resposta" aria-label="Refazer">${icon("refresh", "ic--sm")}</button>`;
    $("[data-copy-msg]", f).onclick = (e) => copyText(content, e.currentTarget);
    $("[data-regen]", f).onclick = () => regenerate();
    const sp = $("[data-speak]", f);
    if (sp) sp.onclick = () => speakText(content, sp);
  }

  function speakText(text, btn) {
    const synth = window.speechSynthesis;
    if (synth.speaking) { synth.cancel(); btn.setAttribute("aria-pressed", "false"); return; }
    const plain = text.replace(/```[\s\S]*?```/g, " (bloco de código) ").replace(/\[(d\d+:c\d+[^\]]*)\]/g, "").replace(/[#*_`>|]/g, " ").replace(/\]\([^)]*\)/g, "]");
    const u = new SpeechSynthesisUtterance(plain.slice(0, 6000));
    u.lang = "pt-BR";
    const v = synth.getVoices().find((x) => x.lang && x.lang.toLowerCase().startsWith("pt"));
    if (v) u.voice = v;
    u.onend = () => btn.setAttribute("aria-pressed", "false");
    btn.setAttribute("aria-pressed", "true");
    synth.speak(u);
  }

  function storedAI(m) {
    const meta = m.meta || {};
    const el = aiShell(meta.agente || (meta.persona && meta.persona.nome));
    const log = $(".act-log", el);
    for (const s of meta.steps || []) {
      if (s.type === "think") {
        if (s.text) log.insertAdjacentHTML("beforeend", `<div class="act-think">${esc(s.text)}</div>`);
        if (s.note) log.insertAdjacentHTML("beforeend", `<div class="act-note">${esc(s.note)}</div>`);
      } else if (s.type === "tool") {
        const t = toolEl(s.name, s.args); finishTool(t, s.output, s.error); log.appendChild(t);
      }
    }
    if (meta.thinking) log.insertAdjacentHTML("beforeend", `<div class="act-think">${esc(meta.thinking)}</div>`);
    activitySummary(el, meta, false);
    $(".content", el).innerHTML = md(m.content);
    extras(el, meta);
    if (meta.importado) $(".msg-foot", el).innerHTML = `<span class="badge">importada do Campanário anterior</span>`;
    else footer(el, meta, m.content);
    return el;
  }

  // ================================================================== envio e streaming
  function setBusy(b) {
    S.busy = b;
    $("#sendBtn").hidden = b; $("#stopBtn").hidden = !b;
    $("#composerStatus").innerHTML = b ? `<span class="spinner"></span><span>Respondendo…</span>` : "";
    window.App && window.App.setActivity(b ? "thinking" : "idle");
    const cur = S.conv && $(`.conv[data-id="${S.conv.id}"]`);
    if (cur) renderConvs();
  }

  async function send(textOverride) {
    const input = $("#input");
    const text = (textOverride ?? input.value).trim();
    if (!text || S.busy) return;
    if (S.uploads.some((u) => u.status === "processing")) {
      if (!(await dialog({ title: "Documentos ainda em processamento", text: "Eles ainda não estarão disponíveis para esta mensagem. Enviar assim mesmo?", confirm: "Enviar" }))) return;
    }
    let conv;
    try { conv = await ensureConv(); } catch (e) { toast("Não foi possível criar a conversa: " + e.message, "error"); return; }
    const box = $("#messages");
    if ($(".welcome", box)) box.innerHTML = "";
    input.value = ""; autosize();
    box.appendChild(userEl(text, Date.now() / 1000));
    S.conv.messages = [...(S.conv.messages || []), { role: "user", content: text }];
    await stream(`/api/conversas/${conv.id}/mensagens`, { content: text });
  }

  async function regenerate() {
    if (S.busy || !S.conv) return;
    const msgs = $$("#messages .msg");
    while (msgs.length && msgs[msgs.length - 1].classList.contains("msg-ai")) msgs.pop().remove();
    await stream(`/api/conversas/${S.conv.id}/refazer`, null);
  }

  async function stop() {
    if (!S.conv) return;
    await api(`/api/conversas/${S.conv.id}/parar`, { method: "POST" }).catch(() => {});
  }

  async function stream(url, body) {
    const el = aiShell((personaOf(S.conv && S.conv.persona) || {}).nome);
    $("#messages").appendChild(el);
    S.stickBottom = true; scrollEnd(true);
    setBusy(true);
    const av = $(".avatar .sigil", el);
    av.dataset.state = "thinking";
    const det = $(".activity", el), log = $(".act-log", el), label = $(".act-label", el), content = $(".content", el);
    const statusLine = $(".status-line", el), stText = $(".st-text", el);
    let draft = "", think = null, cards = {}, pending = false, t0 = Date.now(), hadError = false, steps = 0, finished = false;
    const setLabel = (t) => { det.hidden = false; $(".act-icon", det).innerHTML = '<span class="spinner"></span>'; label.textContent = t; };
    const paint = () => {
      if (pending) return; pending = true;
      requestAnimationFrame(() => { pending = false; if (finished) return; content.innerHTML = md(draft) + '<span class="caret"></span>'; scrollEnd(); });
    };
    setLabel("Pensando…");
    const timer = setInterval(() => {
      if (!draft) { const s = Math.round((Date.now() - t0) / 1000); label.textContent = label.textContent.replace(/ · \d+ s$/, "") + ` · ${s} s`; }
    }, 1000);
    try {
      const resp = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : "{}" });
      if (!resp.ok) { let m = resp.statusText; try { m = (await resp.json()).detail; } catch (_) { /* sem JSON */ } throw new Error(m); }
      await readSSE(resp, (ev, d) => {
        if (S.onEvent) S.onEvent(ev, d);                 // conversa por voz: fala a resposta enquanto ela chega
        if (ev === "thinking") {
          if (!think) { think = document.createElement("div"); think.className = "act-think"; log.appendChild(think); }
          think.textContent += d.delta;
          if (!draft) setLabel(steps ? "Analisando o resultado…" : "Pensando…");
        } else if (ev === "text") {
          if (!draft) { av.dataset.state = "speaking"; window.App.setActivity("speaking"); }
          draft += d.delta; statusLine.hidden = true; paint();
        } else if (ev === "step") {
          if (draft.trim()) log.insertAdjacentHTML("beforeend", `<div class="act-note">${esc(draft)}</div>`);
          draft = ""; content.innerHTML = ""; think = null; av.dataset.state = "thinking"; window.App.setActivity("thinking");
        } else if (ev === "tool_start") {
          steps++;
          const t = toolEl(d.name, d.args); cards[d.id] = t; log.appendChild(t);
          setLabel(`${TOOL_LABEL[d.name] || d.name}…`);
        } else if (ev === "tool_end") {
          const t = cards[d.id]; if (t) finishTool(t, d.output, d.error);
          setLabel("Pensando…"); think = null;
        } else if (ev === "retry") {
          draft = ""; content.innerHTML = "";
          log.insertAdjacentHTML("beforeend", `<div class="act-note">↻ nova tentativa: ${esc(d.reason)}</div>`);
        } else if (ev === "status") {
          stText.textContent = d.text || ""; statusLine.hidden = !d.text;
        } else if (ev === "user_saved") {
          loadConvs();
        } else if (ev === "done") {
          finished = true;                     // um quadro pendente do rascunho nao pode sobrescrever a resposta final
          content.innerHTML = md(d.content);
          activitySummary(el, d.meta, false);
          extras(el, d.meta);
          footer(el, d.meta, d.content);
          statusLine.hidden = true;
          if (S.conv) S.conv.messages = [...(S.conv.messages || []), { role: "assistant", content: d.content, meta: d.meta }];
        } else if (ev === "error") {
          hadError = true; finished = true;
          content.innerHTML = `<div class="notice notice--danger">${icon("alert", "ic--sm")}<div>${esc(d.message)}</div></div>`;
        }
      });
    } catch (e) {
      hadError = true;
      content.insertAdjacentHTML("beforeend", `<div class="notice notice--danger">${icon("alert", "ic--sm")}<div>${esc(e.message)}</div></div>`);
    } finally {
      clearInterval(timer);
      av.dataset.state = "idle";
      setBusy(false);
      if (!$(".msg-foot", el).innerHTML && hadError) { det.hidden = !log.children.length; }
      if (S.conv) {
        const c = await api(`/api/conversas/${S.conv.id}`).catch(() => null);
        if (c) { S.conv = { ...S.conv, ...c }; renderHeader(); renderContext(); if (c.title_source === "provisorio") watchTitle(); }
      }
      loadConvs();
      scrollEnd();
    }
  }

  // ================================================================== anexos e internet
  function renderAttachments() {
    const row = $("#attachRow");
    const attached = (S.conv && S.conv.attached) || [];
    const ids = new Set(attached.map((a) => a.id));
    const items = attached.map((a) => ({ name: a.name, doc_id: a.id, status: "ready" }))
      .concat(S.uploads.filter((u) => !u.doc_id || !ids.has(u.doc_id)));
    const media = (S.conv && S.conv.media) || [];
    row.hidden = !items.length && !media.length;
    row.innerHTML = media.map((m) => `<span class="chip chip--accent chip--media" title="${m.kind === "imagem" ? "Imagem" : "Áudio"} anexado: o Campanário ${m.kind === "imagem" ? "olha" : "ouve"} quando precisar">
      ${m.kind === "imagem" ? `<img src="${m.url}" alt="" loading="lazy">` : icon("wave", "ic--sm")}<span>${esc(m.name)}</span>
      <button data-unmedia="${m.id}" aria-label="Remover ${esc(m.name)}">${icon("x", "ic--sm")}</button></span>`).join("") + items.map((u, i) => `<span class="chip ${u.status === "error" ? "chip--warn" : u.status === "ready" ? "chip--accent" : ""}" title="${esc(u.error || u.stage || "")}">
      ${u.status === "processing" ? '<span class="spinner" style="width:12px;height:12px"></span>' : icon(u.status === "error" ? "alert" : "file", "ic--sm")}
      <span>${esc(u.name)}${u.status === "processing" ? ` · ${esc(u.stage || "processando")}${u.fraction ? " " + Math.round(u.fraction * 100) + "%" : ""}` : u.status === "error" ? " · falhou" : ""}</span>
      ${u.doc_id ? `<button data-detach="${u.doc_id}" aria-label="Remover anexo">${icon("x", "ic--sm")}</button>` : u.status === "error" ? `<button data-drop="${i}" aria-label="Dispensar">${icon("x", "ic--sm")}</button>` : ""}</span>`).join("");
    $$("[data-detach]", row).forEach((b) => (b.onclick = async () => {
      const id = +b.dataset.detach;
      if (S.conv) { await api(`/api/conversas/${S.conv.id}/anexos/${id}`, { method: "DELETE" }); S.conv.attached = S.conv.attached.filter((a) => a.id !== id); }
      S.uploads = S.uploads.filter((u) => u.doc_id !== id);
      renderAttachments(); renderContext();
    }));
    $$("[data-unmedia]", row).forEach((b) => (b.onclick = async () => {
      const id = +b.dataset.unmedia;
      try { await api(`/api/midia/${id}`, { method: "DELETE" }); } catch (e) { toast(e.message, "error"); return; }
      S.conv.media = S.conv.media.filter((m) => m.id !== id);
      renderAttachments(); renderContext();
    }));
    $$("[data-drop]", row).forEach((b) => (b.onclick = () => { S.uploads = S.uploads.filter((u) => u.status !== "error"); renderAttachments(); }));
  }

  const MEDIA_RE = /\.(png|jpe?g|webp|gif|bmp|mp3|wav|m4a|ogg|oga|opus|flac|webm|aac)$/i;
  async function uploadMedia(f) {
    let conv; try { conv = await ensureConv(); } catch (e) { toast(e.message, "error"); return; }
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await fetch(`/api/documentos?conversa=${conv.id}`, { method: "POST", body: fd });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.statusText);
      S.conv.media = [...(S.conv.media || []), j.media];
      renderAttachments(); renderContext(); loadConvs();
    } catch (e) { toast(`${f.name}: ${e.message}`, "error"); }
  }
  async function uploadFiles(files, attach = true) {
    for (const f of files) {
      if (attach && MEDIA_RE.test(f.name)) { await uploadMedia(f); continue; }
      const fd = new FormData(); fd.append("file", f);
      const conv = attach ? S.conv : null;
      const u = { name: f.name, status: "processing", stage: "enviando" };
      if (attach) S.uploads.push(u);
      renderAttachments();
      try {
        const r = await fetch(`/api/documentos${conv ? `?conversa=${conv.id}` : ""}`, { method: "POST", body: fd });
        const j = await r.json();
        if (!r.ok) throw new Error(j.detail || r.statusText);
        Object.assign(u, j);
        pollUpload(u, conv ? conv.id : null, attach);
      } catch (e) { Object.assign(u, { status: "error", error: e.message }); renderAttachments(); toast(`${f.name}: ${e.message}`, "error"); }
    }
  }
  async function pollUpload(u, convId, attach) {
    for (;;) {
      await new Promise((r) => setTimeout(r, 900));
      let j; try { j = await api(`/api/documentos/importacoes/${u.job}`); } catch (_) { break; }
      Object.assign(u, j);
      if (attach) renderAttachments();
      if (j.status !== "processing") {
        if (j.status === "ready") {
          if (attach && S.conv && !convId) await api(`/api/conversas/${S.conv.id}/anexos/${j.doc_id}`, { method: "POST" });
          if (attach && S.conv) { const c = await api(`/api/conversas/${S.conv.id}`); S.conv.attached = c.attached; }
          toast(`${u.name} ${j.already ? "já estava na biblioteca" : "está disponível"}.`, "ok");
        } else toast(`${u.name}: ${j.error}`, "error");
        if (attach) { renderAttachments(); renderContext(); }
        window.Views && window.Views.refreshLibraryIfOpen();
        break;
      }
    }
  }

  function renderWeb() {
    const b = $("#webBtn");
    b.setAttribute("aria-pressed", String(S.web));
    $("#webLabel").textContent = S.web ? "Internet" : "Offline";
    b.title = S.web ? "Internet ligada nesta conversa: o Campanário pode pesquisar e ler páginas públicas. Clique para desligar."
      : "Sem internet nesta conversa (tudo fica no computador). Clique para permitir pesquisas.";
  }
  async function toggleWeb() {
    S.web = !S.web;
    renderWeb();
    if (S.conv) {
      try { await api(`/api/conversas/${S.conv.id}/internet`, { method: "PUT", json: { on: S.web } }); S.conv.web = S.web; }
      catch (e) { S.web = !S.web; renderWeb(); toast(e.message, "error"); return; }
    }
    toast(S.web ? "Internet ligada nesta conversa. Pesquisas vão para o buscador configurado." : "Internet desligada nesta conversa.", "", 2600);
  }

  // ================================================================== contexto da conversa (painel lateral)
  function renderContext() {
    const body = $("#contextBody");
    const c = S.conv;
    if (!c) { body.innerHTML = `<div class="ctx-empty" style="margin-top:12px">Comece uma conversa. Aqui aparecem os documentos anexados, as fontes consultadas, os arquivos gerados e as etapas realizadas.</div>`; return; }
    const msgs = c.messages || [];
    const files = [], links = new Map(), cites = new Set(), tools = {};
    for (const m of msgs) {
      const meta = m.meta || {};
      for (const f of meta.files || []) files.push(f);
      for (const u of meta.links || []) links.set(u, !(meta.unverified_links || []).includes(u));
      for (const x of meta.citations || []) cites.add(x);
      for (const s of meta.steps || []) if (s.type === "tool") tools[s.name] = (tools[s.name] || 0) + 1;
    }
    const sec = (title, inner, count) => `<div class="ctx-section"><div class="eyebrow"><span>${title}</span><span>${count ?? ""}</span></div>${inner}</div>`;
    body.innerHTML =
      ((c.media || []).length ? sec("Imagens e áudios", c.media.map((m) => `<div class="ctx-item">${icon(m.kind === "imagem" ? "image" : "wave", "ic--sm")}<span>${esc(m.name)}</span></div>`).join(""), c.media.length) : "") +
      sec("Documentos anexados", (c.attached || []).map((a) => `<div class="ctx-item">${icon("file", "ic--sm")}<span>${esc(a.name)}</span></div>`).join("") || `<div class="ctx-empty">Nenhum. Use ${icon("clip", "ic--sm")} ou arraste arquivos.</div>`, (c.attached || []).length || "") +
      sec("Fontes consultadas", [...links.entries()].map(([u, ok]) => `<a class="ctx-item" href="${esc(u)}" target="_blank" rel="noopener" title="${esc(u)}">${icon(ok ? "link" : "alert", "ic--sm")}<span>${esc(u.replace(/^https?:\/\//, ""))}</span></a>`).join("") +
        (cites.size ? `<div class="ctx-item">${icon("library", "ic--sm")}<span>${cites.size} trecho(s) de documentos citados</span></div>` : "") || `<div class="ctx-empty">Nenhuma fonte externa nesta conversa.</div>`, links.size || "") +
      sec("Arquivos gerados", files.map((f) => `<a class="ctx-item" href="/api/arquivos/${c.id}/${encodeURIComponent(f.name)}" download>${icon("download", "ic--sm")}<span>${esc(f.name)}</span><small>${fmt.bytes(f.bytes)}</small></a>`).join("") || `<div class="ctx-empty">Nenhum arquivo gerado.</div>`, files.length || "") +
      sec("Atividade", Object.entries(tools).map(([n, k]) => `<div class="ctx-item">${icon(TOOL_ICON[n] || "tools", "ic--sm")}<span>${esc(TOOL_LABEL[n] || n)}</span><small>${k}×</small></div>`).join("") || `<div class="ctx-empty">Nenhuma ferramenta usada ainda.</div>`) +
      sec("Internet", `<div class="ctx-item">${icon("globe", "ic--sm")}<span>${S.web ? "Ligada nesta conversa" : "Desligada (offline)"}</span></div>`);
  }
  function toggleContext(force) {
    const v = $("#view-chat");
    const on = force ?? !v.classList.contains("with-context");
    v.classList.toggle("with-context", on);
    $("#contextBtn").setAttribute("aria-pressed", String(on));
    if (on) renderContext();
  }

  // ================================================================== citações
  async function showCitation(id) {
    const sh = sheet(`Trecho ${id}`);
    sh.body.innerHTML = '<div class="skeleton" style="height:120px"></div>';
    try {
      const h = await api(`/api/trechos/${encodeURIComponent(id)}`);
      sh.title.textContent = h.doc;
      sh.body.innerHTML = `<dl class="viewer-meta"><dt>Trecho</dt><dd class="mono">${esc(h.id)}</dd>${h.page ? `<dt>Página</dt><dd>${esc(h.page)}</dd>` : ""}${h.section ? `<dt>Seção</dt><dd>${esc(h.section)}</dd>` : ""}</dl><div class="viewer-text"></div>`;
      $(".viewer-text", sh.body).textContent = h.text;
    } catch (e) { sh.body.innerHTML = `<div class="notice notice--warn">${icon("alert", "ic--sm")}<div>Trecho não encontrado nos documentos atuais (${esc(e.message)}).</div></div>`; }
  }

  // ================================================================== voz (ditado local, se instalado)
  let rec = null;
  async function toggleMic() {
    const b = $("#micBtn");
    if (rec) { rec.stop(); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { toast("Microfone indisponível ou não autorizado.", "error"); return; }
    const chunks = [];
    rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      b.classList.remove("recording"); rec = null;
      $("#composerStatus").innerHTML = `<span class="spinner"></span><span>Transcrevendo…</span>`;
      try {
        const blob = new Blob(chunks, { type: chunks[0]?.type || "audio/webm" });
        const r = await fetch("/api/voz/transcrever?idioma=pt", { method: "POST", headers: { "Content-Type": blob.type }, body: blob });
        const j = await r.json();
        if (!r.ok) throw new Error(j.detail || r.statusText);
        const inp = $("#input"); inp.value = (inp.value ? inp.value + " " : "") + (j.text || ""); autosize(); inp.focus();
      } catch (e) { toast("Transcrição falhou: " + e.message, "error"); }
      $("#composerStatus").innerHTML = "";
    };
    rec.start();
    b.classList.add("recording");
    $("#composerStatus").innerHTML = `<span class="dot dot--danger"></span><span>Gravando — clique no microfone para terminar</span>`;
  }

  // ================================================================== rolagem, campo, eventos
  function scrollEnd(force) {
    const m = $("#messages");
    if (force || S.stickBottom) m.scrollTop = m.scrollHeight;
  }
  function autosize() { const t = $("#input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, innerHeight * 0.4) + "px"; }
  function openHistory() { $("#view-chat").classList.add("history-open"); }
  function closeHistory() { $("#view-chat").classList.remove("history-open"); }

  function init() {
    $$("[data-ic]").forEach((e) => { if (!e.innerHTML) e.innerHTML = icon(e.dataset.ic); });
    $("#newChat").onclick = newChat;
    $("#composer").onsubmit = (e) => { e.preventDefault(); send(); };
    $("#stopBtn").onclick = stop;
    $("#input").addEventListener("input", autosize);
    $("#input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && S.busy && document.activeElement === $("#input")) stop();
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); window.App.go("chat"); newChat(); }
    });
    $("#attachBtn").onclick = () => $("#fileInput").click();
    $("#fileInput").onchange = (e) => { uploadFiles([...e.target.files]); e.target.value = ""; };
    $("#webBtn").onclick = toggleWeb;
    $("#personaBtn").onclick = (e) => { e.stopPropagation(); personaMenu(); };
    loadPersonas();
    $("#micBtn").onclick = toggleMic;
    $("#contextBtn").onclick = () => toggleContext();
    $("#contextClose").onclick = () => toggleContext(false);
    $("#openHistory").onclick = openHistory;
    $("#historyScrim").onclick = closeHistory;
    $("#convTitle").onclick = () => S.conv && renameConv(S.conv);
    $("#convMenuBtn").onclick = (e) => S.conv && convMenu(e.currentTarget, S.conv);
    $("#moreConvs").onclick = () => { S.limit += PAGE; loadConvs(); };
    let qt = null;
    $("#convSearch").addEventListener("input", (e) => { clearTimeout(qt); qt = setTimeout(() => { S.query = e.target.value.trim(); S.limit = PAGE; loadConvs(); }, 220); });
    $$("[data-arch]").forEach((b) => (b.onclick = () => {
      S.archived = b.dataset.arch === "1"; S.limit = PAGE;
      $$("[data-arch]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      loadConvs();
    }));
    const msgs = $("#messages");
    msgs.addEventListener("scroll", () => {
      S.stickBottom = msgs.scrollHeight - msgs.scrollTop - msgs.clientHeight < 80;
      $("#jumpEnd").hidden = S.stickBottom;
    });
    $("#jumpEnd").onclick = () => { S.stickBottom = true; scrollEnd(true); };
    msgs.addEventListener("click", (e) => {
      const c = e.target.closest(".cite");
      if (c) { e.preventDefault(); showCitation(c.dataset.id); return; }
      const cp = e.target.closest("[data-copy]");
      if (cp) copyText(cp.closest(".code").querySelector("code").textContent, cp);
    });
    // arrastar e soltar documentos na conversa
    let dragDepth = 0;
    window.addEventListener("dragenter", (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files") && $("#shell").dataset.view === "chat") { dragDepth++; $("#dropzone").hidden = false; } });
    window.addEventListener("dragleave", () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) $("#dropzone").hidden = true; });
    window.addEventListener("dragover", (e) => e.preventDefault());
    window.addEventListener("drop", (e) => { e.preventDefault(); dragDepth = 0; $("#dropzone").hidden = true; if (e.dataTransfer.files.length && $("#shell").dataset.view === "chat") uploadFiles([...e.dataTransfer.files]); });
  }

  window.Chat = {
    init, loadConvs, newChat, openConv, loadPersonas, renderWeb, renderHeader, welcomeHTML, bindWelcome, S, uploadFiles,
    setStatus(st) { S.status = st; if (!S.conv && $(".welcome")) { $("#messages").innerHTML = welcomeHTML(); bindWelcome(); } },
    send, stop,
    setVoice(v) { $("#micBtn").hidden = !(v && v.stt && window.MediaRecorder); window.Voz && window.Voz.available(v); },
    attachDoc: async (id, name) => {
      window.App.go("chat");
      const conv = await ensureConv();
      await api(`/api/conversas/${conv.id}/anexos/${id}`, { method: "POST" });
      S.conv.attached = [...(S.conv.attached || []).filter((a) => a.id !== id), { id, name }];
      renderAttachments(); renderContext();
      toast(`${name} anexado a esta conversa.`, "ok");
    },
  };
})();
