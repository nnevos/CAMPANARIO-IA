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
    // M16.3: a exportação é a evidência do uso real. Antes todo agente saía como "Campanário" (o que levou a uma
    // hipótese errada de versão na M16.2) e o que foi consultado se perdia. Agora: autor real, estado das falas sem
    // texto e um registro compacto das ferramentas usadas (o mesmo que o histórico já leva ao modelo).
    const quem = (m) => m.role === "user" ? "Você" : (m.meta && m.meta.persona && m.meta.persona.nome) ? `${m.meta.persona.nome} (agente)` : "Campanário";
    const registro = (meta) => {
      const steps = ((meta && meta.steps) || []).filter((s) => s.type === "tool");
      const partes = steps.slice(0, 12).map((s) => {
        const ids = String(s.output || "").match(/^\[(d\d+:c\d+)\]/gm) || [];
        const res = s.error ? "ERRO" : ids.length ? ids.slice(0, 6).join(", ") + (ids.length > 6 ? ` (+${ids.length - 6})` : "") : "ok";
        return `${s.name} ${JSON.stringify(s.args || {}).slice(0, 90)} → ${res}`;
      });
      const extra = [];
      if (meta && meta.unverified && meta.unverified.length) extra.push(`citou sem ter lido: ${meta.unverified.join(", ")}`);
      if (meta && meta.sem_sustentacao && meta.sem_sustentacao.length) extra.push(`trecho citado não contém o afirmado: ${meta.sem_sustentacao.map((x) => `${(x.ids || []).join(", ")} (${x.motivo}${(x.sugestao || []).length ? `; aparece em ${x.sugestao.join(", ")}` : ""})`).join("; ")}`);
      if (meta && meta.revisao_citacoes && meta.revisao_citacoes.length) extra.push(`revisão de proveniência pedida por: ${meta.revisao_citacoes.join(", ")}`);
      if (meta && meta.tokens_por_chamada && meta.tokens_por_chamada.length) extra.push(`tokens por chamada: ${meta.tokens_por_chamada.join(", ")}${meta.contexto_max ? ` (contexto ${meta.contexto_max})` : ""}`);
      if (meta && meta.files && meta.files.length) extra.push(`arquivos gerados: ${meta.files.map((f) => f.name).join(", ")}`);
      if (!partes.length && !extra.length) return meta && meta.status ? "_Registro: nenhuma ferramenta consultada._" : "";
      return `_Registro: ${[...partes, ...extra].join("; ")}._`;
    };
    for (const m of c.messages) {
      const meta = m.meta || {};
      let texto = m.content;
      if (m.role !== "user" && !String(texto || "").trim())
        texto = meta.status === "cancelled" ? "_(fala interrompida, sem texto)_" : meta.status === "error" ? `_(erro: ${meta.error || "sem detalhe"})_` : "_(sem texto)_";
      lines.push(`## ${quem(m)} · ${fmt.datetime(m.created)}`, "", texto, "");
      if (m.role !== "user") { const r = registro(meta); if (r) lines.push(r, ""); }
    }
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
      ? `<div class="notice notice--warn" style="text-align:left;margin-top:14px">${icon("alert")}<div><strong>Servidor de modelos não encontrado.</strong> Abra o Ollama (ou rode o START.bat) para os agentes responderem. Ferramentas, biblioteca e memória continuam disponíveis.</div></div>`
      : !st.model_ok ? `<div class="notice notice--warn" style="text-align:left;margin-top:14px">${icon("alert")}<div><strong>O modelo ${esc(st.model)} não está instalado.</strong> <a href="#" data-goto-model>Baixar ou escolher outro modelo</a>.</div></div>` : "";
    // Sessão 14: sem agentes existe um ambiente funcional, mas não existe interlocutor conversacional.
    if (S.personasOk && !S.personas.length) {
      return `<div class="welcome welcome--empty">
        <div class="sigil-halo" data-state="idle">${sigil(118, "offline")}</div>
        <h1>Seu Campanário está vazio</h1>
        <p>Crie seu primeiro agente para começar a conversar. O Campanário é o sistema — competências, ferramentas, memória e documentos —; quem conversa com você são os agentes que moram nele.</p>
        <form class="quick-agent" id="quickAgent" autocomplete="off">
          <input class="input" id="qaNome" maxlength="60" placeholder="Nome do agente" required aria-label="Nome do agente">
          <input class="input" id="qaResumo" maxlength="300" placeholder="Quem ele é, em poucas palavras (opcional)" aria-label="Resumo do agente">
          <button class="btn btn--primary" type="submit">${icon("plus", "ic--sm")}Criar agente</button>
        </form>
        <div class="welcome-links"><a href="#" data-goto-personas>Criação detalhada ou em branco (orgânico)…</a></div>
        ${offlineNote}
        <p class="welcome-note">Biblioteca, Memória, Ferramentas e Ajustes continuam disponíveis sem agentes.</p>
      </div>`;
    }
    // Sessão 15: tela limpa — marca, título, integrantes e o campo de mensagem. Estado do sistema fica na lateral
    // (ponto de status) e em Configurações › Central do Sistema; Reconhecimento fica em Sobre você e no menu do perfil.
    return `<div class="welcome">
      <div class="sigil-halo" data-state="idle">${sigil(118, ready ? "idle" : "offline")}</div>
      <h1>${S.conv ? "Conversa sem mensagens" : "Nova conversa"}</h1>
      ${S.conv ? "" : pickerHTML()}
      ${offlineNote}
    </div>`;
  }
  // Seletor "quem participa" da conversa nova: todos os habilitados vêm marcados; nenhum é obrigado a responder.
  function pickHTML(p, on) {
    const off = !habil(p);
    return `<button type="button" class="pick" data-pick="${esc(p.slug)}" data-accent="${esc(p.acento || "ciano")}" aria-pressed="${on}"${off ? ' data-off="1"' : ""} title="${esc(p.nome)}${p.resumo ? " — " + esc(p.resumo) : ""}${off ? " (desabilitado: não fala)" : ""}">
      <span class="part-av">${initials(p)}</span><span class="pick-name">${esc(p.nome)}</span>${off ? '<span class="badge">desabilitado</span>' : ""}<span class="pick-check">${icon("check", "ic--sm")}</span></button>`;
  }
  function pickerHTML() {
    if (!S.personasOk) return "";
    const sel = new Set(S.pendingParts);
    return `<div class="picker" id="picker" role="group" aria-label="Quem participa desta conversa">
      <div class="picker-head"><span class="eyebrow">Integrantes · ${sel.size} de ${S.personas.length}</span><span class="grow"></span>
        <button type="button" class="btn btn--ghost btn--sm" data-pick-all>Todos</button><button type="button" class="btn btn--ghost btn--sm" data-pick-none>Nenhum</button></div>
      <div class="picker-list">${S.personas.map((p) => pickHTML(p, sel.has(p.slug))).join("")}
        <button type="button" class="pick pick--new" data-pick-new title="Criar um agente novo"><span class="part-av">${icon("plus", "ic--sm")}</span><span class="pick-name">Criar agente</span></button></div>
      <div class="picker-foot">Selecionado não quer dizer obrigado a responder: cada agente decide pelo contexto se tem algo a dizer. <a href="#" data-pick-ident>Ver identidades</a></div>
    </div>`;
  }
  function bindPicker(root) {
    const pk = $("#picker", root || document); if (!pk) return;
    const set = (list) => { S.pendingParts = list; S.pickTouched = true; renderParts(); };
    $$("[data-pick]", pk).forEach((b) => (b.onclick = () => {
      const slug = b.dataset.pick;
      set(S.pendingParts.includes(slug) ? S.pendingParts.filter((x) => x !== slug) : [...S.pendingParts, slug]);
    }));
    $("[data-pick-all]", pk).onclick = () => set(S.personas.map((p) => p.slug));
    $("[data-pick-none]", pk).onclick = () => set([]);
    $("[data-pick-new]", pk).onclick = () => quickAgentSheet();
    $("[data-pick-ident]", pk).onclick = (e) => { e.preventDefault(); window.App.go("agents"); };
  }
  function refreshPicker() {
    const pk = $("#picker"); if (!pk) return;
    pk.outerHTML = pickerHTML();
    bindPicker();
  }
  // Criação rápida de agente (nome + resumo): a mesma rota do criador completo (Ajustes › Agentes).
  async function createAgent(nome, resumo) {
    const p = await api("/api/personas", { json: { nome, resumo } });
    toast(`${p.nome} chegou ao Campanário.`, "ok", 2400);
    await loadPersonas();
    if (!S.conv && !S.pendingParts.includes(p.slug)) { S.pendingParts = [...S.pendingParts, p.slug]; renderParts(); }
    if (!S.conv && $(".welcome")) { $("#messages").innerHTML = welcomeHTML(); bindWelcome(); }
    return p;
  }
  function quickAgentSheet() {
    const sh = sheet("Criar agente");
    sh.body.innerHTML = `<form class="quick-agent quick-agent--sheet" id="qaSheet" autocomplete="off">
      <label class="field"><span class="label">Nome</span><input class="input" name="nome" maxlength="60" required></label>
      <label class="field"><span class="label">Quem ele é, em poucas palavras (opcional)</span><textarea class="input" name="resumo" rows="3" maxlength="300"></textarea></label>
      <p class="muted">Todos os agentes usam a mesma inteligência, as mesmas ferramentas e o mesmo modelo. A identidade completa (valores, voz, traços) pode ser editada depois em Ajustes › Agentes.</p></form>`;
    sh.foot.hidden = false;
    sh.foot.innerHTML = `<button class="btn btn--ghost" data-full>Criação detalhada…</button><span class="grow"></span><button class="btn btn--primary" data-ok>Criar</button>`;
    const f = $("#qaSheet", sh.body);
    const go = async () => {
      const nome = f.nome.value.trim(); if (!nome) { f.nome.focus(); return; }
      try { await createAgent(nome, f.resumo.value.trim()); sh.close(); } catch (e) { toast(e.message, "error"); }
    };
    f.onsubmit = (e) => { e.preventDefault(); go(); };
    $("[data-ok]", sh.foot).onclick = go;
    $("[data-full]", sh.foot).onclick = () => { sh.close(); window.App.go("agents"); };
    setTimeout(() => f.nome.focus(), 80);
  }

  // ================================================================== integrantes (agentes opcionais) e grupo
  // O Campanário é o sistema, não um agente nem um interlocutor (sessão 14: não existe conversa neutra). Sem agente
  // disponível, o campo de mensagem fica bloqueado e o sistema mostra um aviso operacional com a ação certa.
  // A pessoa escolhe QUEM INTEGRA a conversa (composição persistente, no painel "Integrantes da conversa"), nunca quem
  // precisa responder a cada mensagem. Com dois ou mais integrantes, a vez de falar é decidida pelo modelo (coordenação
  // do núcleo) conforme o contexto. Uma @menção só dá prioridade ao agente; "só ele responde" é opcional e explícito.
  S.personas = []; S.personasOk = false; S.pendingParts = []; S.pickTouched = false; S.para = []; S.somente = false; S.partState = {};
  const habil = (p) => !!p && p.habilitado !== 0 && p.habilitado !== false;
  const defaultParts = () => S.personas.filter(habil).map((p) => p.slug);
  const personaOf = (slug) => S.personas.find((p) => p.slug === slug) || null;
  const parts = () => (S.conv ? S.conv.participantes || [] : S.pendingParts.map((slug) => {
    const p = personaOf(slug) || { slug, nome: slug, acento: "ciano" };
    return { agente: p.slug, nome: p.nome, acento: p.acento, simbolo: p.simbolo || "", silenciado: false, habilitado: habil(p) };
  }));
  async function loadPersonas() {
    try { S.personas = await api("/api/personas"); S.personasOk = true; } catch (_) { return renderParts(); }
    const slugs = new Set(S.personas.map((p) => p.slug));
    if (!S.conv) S.pendingParts = S.pickTouched ? S.pendingParts.filter((s) => slugs.has(s)) : defaultParts();
    const w = !S.conv && $(".welcome");
    if (w && (!S.personas.length) !== w.classList.contains("welcome--empty")) { $("#messages").innerHTML = welcomeHTML(); bindWelcome(); }
    renderParts();
  }
  // ------------------------------------------------------------ situação do interlocutor (espelha o núcleo)
  // Mensagens OPERACIONAIS e determinísticas, sem inferência. O núcleo confere de novo (HTTP 409) em todo envio.
  const SITU = {
    sem_agentes: { text: "Seu Campanário está vazio. Crie seu primeiro agente para começar a conversar.", act: "Criar agente", run: () => quickAgentSheet() },
    sem_selecao: { text: "Nenhum agente selecionado. Escolha quem participa desta conversa.", act: "Selecionar todos", run: () => { S.pendingParts = S.personas.map((p) => p.slug); S.pickTouched = true; renderParts(); } },
    sem_integrantes: { text: "Nenhum agente nesta conversa. Adicione um integrante para continuar.", act: "Integrantes", run: () => membersPanel() },
    agentes_indisponiveis: { text: "Os integrantes desta conversa estão desabilitados. Habilite um agente ou adicione outro.", act: "Integrantes", run: () => membersPanel() },
    todos_silenciados: { text: "Todos os integrantes estão silenciados. Reative um agente para continuar.", act: "Reativar", run: () => {
      const m = parts().filter((p) => p.silenciado && habil(p));
      if (m.length === 1) setMuted(m[0].agente, false); else membersPanel();
    } },
  };
  // V4 (M17, decisão D8): sem habitante disponível o sistema responde em modo neutro; só "todos silenciados"
  // (escolha da pessoa) continua sem resposta. O V3 mantém a regra da sessão 14.
  const motorV4 = () => !window.App || !window.App.status || (window.App.status.motor || "v4") === "v4";
  function situacao() {
    const code = situacaoV3();
    return motorV4() && code !== "todos_silenciados" ? "ok" : code;
  }
  function situacaoV3() {
    if (!S.personasOk) return "ok";                     // ainda carregando: o núcleo decide (409)
    if (!S.personas.length) return "sem_agentes";
    const ps = parts();
    if (!ps.length) return S.conv ? "sem_integrantes" : "sem_selecao";
    if (!ps.some(habil)) return "agentes_indisponiveis";
    if (!ps.some((p) => habil(p) && !p.silenciado)) return "todos_silenciados";
    return "ok";
  }
  function sysHTML(text, act) {
    return `<div class="sys-notice" role="status"><span class="sys-tag">${icon("info", "ic--sm")}Sistema</span><span class="sys-text">${esc(text)}</span>${act ? `<button type="button" class="btn btn--sm" data-sys-act>${esc(act)}</button>` : ""}</div>`;
  }
  // Aviso do sistema dentro da conversa: visualmente distinto, sem personalidade, nunca uma "resposta".
  function sysMessage(text, codigo) {
    const d = SITU[codigo];
    const el = document.createElement("div");
    el.className = "msg msg-sys";
    el.innerHTML = sysHTML(d ? d.text : text, d ? d.act : "");
    const b = $("[data-sys-act]", el); if (b) b.onclick = () => d.run();
    $("#messages").appendChild(el);
    scrollEnd(true);
    return el;
  }
  function renderGate() {
    const code = situacao();
    S.situ = code;
    const blocked = code !== "ok";
    $("#composer").classList.toggle("composer--blocked", blocked);
    $("#input").disabled = blocked;
    for (const id of ["sendBtn", "micBtn", "voiceBtn"]) { const b = $("#" + id); if (b) b.disabled = blocked; }
    const g = $("#gateBar");
    g.hidden = !blocked;
    g.innerHTML = blocked ? sysHTML(SITU[code].text, SITU[code].act) : "";
    const b = $("[data-sys-act]", g); if (b) b.onclick = () => SITU[code].run();
    if (blocked && window.Voz && window.Voz.ativo && window.Voz.ativo()) window.Voz.parar();
  }
  function initials(p) { return esc((p.simbolo || p.nome || "?").slice(0, p.simbolo ? 2 : 1).toUpperCase()); }
  const STATE_LABEL = { pensando: "pensando", falando: "falando", ouvindo: "ouvindo", silenciado: "silenciado" };
  function setPartState(slug, st) {
    if (st) S.partState[slug] = st; else delete S.partState[slug];
    $$(`[data-part-slug="${CSS.escape(slug)}"]`).forEach((el) => {
      el.dataset.state = st || (el.dataset.muted === "1" ? "silenciado" : "idle");
      const lb = $(".part-state", el); if (lb) lb.textContent = STATE_LABEL[el.dataset.state] || (el.dataset.muted === "1" ? "" : "ativo");
    });
  }
  const membersLabel = (n) => (n ? `${n} ${n === 1 ? "agente" : "agentes"}` : "Sem agentes");
  function renderParts() {
    const ps = parts();
    // cabeçalho: sempre visível (também com 0 agentes), abre o painel de integrantes
    const mb = $("#membersBtn");
    if (mb) {
      $("#membersAvs").innerHTML = ps.slice(0, 4).map((p) => `<span class="part-av" data-accent="${esc(p.acento || "ciano")}" data-part-slug="${esc(p.agente)}" data-muted="${p.silenciado ? 1 : 0}" data-state="${S.partState[p.agente] || (p.silenciado ? "silenciado" : "idle")}" title="${esc(p.nome)}${p.silenciado ? " (silenciado)" : ""}">${initials(p)}</span>`).join("")
        + (ps.length > 4 ? `<span class="part-av part-av--more">+${ps.length - 4}</span>` : "");
      $("#membersLabel").textContent = membersLabel(ps.length);
      mb.title = ps.length ? `Integrantes da conversa: ${ps.map((p) => p.nome + (p.silenciado ? " (silenciado)" : "")).join(", ")}` : "Integrantes da conversa: nenhum agente — sem integrantes não há conversa. Clique para adicionar.";
    }
    // faixa de estados ao vivo (só quando há integrantes)
    const bar = $("#partBar");
    bar.hidden = !ps.length;
    bar.innerHTML = ps.map((p) => {
      const st = S.partState[p.agente] || (p.silenciado ? "silenciado" : "idle");
      return `<button class="part" data-part-slug="${esc(p.agente)}" data-slug="${esc(p.agente)}" data-accent="${esc(p.acento || "ciano")}" data-state="${st}" data-muted="${p.silenciado ? 1 : 0}" title="${esc(p.nome)}${p.silenciado ? " (silenciado)" : ""}">
        <span class="part-av">${initials(p)}</span><span class="part-name">${esc(p.nome)}</span><span class="part-state">${STATE_LABEL[st] || ""}</span></button>`;
    }).join("") + `<button class="icon-btn icon-btn--sm" id="partAdd" title="Integrantes da conversa" aria-label="Integrantes da conversa">${icon("plus", "ic--sm")}</button>`;
    $$(".part", bar).forEach((b) => (b.onclick = (e) => { e.stopPropagation(); partMenu(b, b.dataset.slug); }));
    $("#partAdd").onclick = () => membersPanel();
    S.para = S.para.filter((s) => ps.some((p) => p.agente === s));
    renderPara();
    if (S.membersSheet && S.membersSheet.el.isConnected) fillMembers(S.membersSheet);
    if (!S.conv) refreshPicker();
    renderGate();
  }
  function renderPara() {
    const row = $("#paraRow");
    const names = S.para.map((s) => (parts().find((p) => p.agente === s) || {}).nome).filter(Boolean);
    if (!names.length) S.somente = false;
    row.hidden = !names.length;
    row.innerHTML = names.length ? `<span class="chip chip--accent" title="A menção dá prioridade; os outros integrantes ainda podem contribuir se tiverem algo a acrescentar.">${icon("send", "ic--sm")}<span>Mencionado: ${esc(names.join(", "))}</span><button id="paraClear" aria-label="Tirar a menção">${icon("x", "ic--sm")}</button></span>
      <label class="chip para-only" title="Opcional: nesta mensagem, só ${esc(names.join(" e "))} responde(m)"><input type="checkbox" id="paraOnly" ${S.somente ? "checked" : ""}> só ${names.length > 1 ? "eles respondem" : "ele(a) responde"}</label>` : "";
    const c = $("#paraClear"); if (c) c.onclick = () => { stripMentions(); S.para = []; S.somente = false; renderPara(); };
    const o = $("#paraOnly"); if (o) o.onchange = () => { S.somente = o.checked; };
    const ativos = parts().filter((p) => !p.silenciado && habil(p));
    $("#input").placeholder = ativos.length > 1 ? "Mensagem para a conversa… (@ para mencionar)" : ativos.length === 1 ? `Mensagem para ${ativos[0].nome}…` : (motorV4() ? "Mensagem para o Campanário (modo neutro: sem agentes nesta conversa)…" : "Sem agente disponível para conversar");
  }
  function stripMentions() {
    const inp = $("#input");
    for (const s of S.para) { const p = parts().find((x) => x.agente === s); if (p) inp.value = inp.value.split("@" + p.nome + " ").join("").split("@" + p.nome).join(""); }
  }
  // Menção pela interface: insere "@Nome " no texto e dá prioridade ao agente nesta mensagem (sem mudar a composição).
  function mention(slug, only = false) {
    const p = parts().find((x) => x.agente === slug); if (!p) return;
    const inp = $("#input");
    if (!inp.value.includes("@" + p.nome)) inp.value = `@${p.nome} ` + inp.value;
    if (!S.para.includes(slug)) S.para = [...S.para, slug];
    if (only) S.somente = true;
    renderPara(); autosize(); inp.focus();
  }
  async function setMember(slug, present) {
    const was = parts().some((p) => p.agente === slug);
    if (was === present) return;
    if (S.conv) {
      try {
        S.conv.participantes = present
          ? await api(`/api/conversas/${S.conv.id}/participantes`, { json: { agente: slug } })
          : await api(`/api/conversas/${S.conv.id}/participantes/${encodeURIComponent(slug)}`, { method: "DELETE" });
      } catch (e) { toast(memberError(e), "error", 6000); return; }
    } else { S.pendingParts = present ? [...S.pendingParts, slug] : S.pendingParts.filter((x) => x !== slug); S.pickTouched = true; }
    if (!present) { S.para = S.para.filter((x) => x !== slug); delete S.partState[slug]; }
    renderParts();
    const p = personaOf(slug);
    if (p) toast(present ? `${p.nome} entrou na conversa.` : `${p.nome} saiu da conversa (as mensagens dele(a) continuam no histórico).`, "", 2400);
  }
  const toggleAgent = (slug) => setMember(slug, !parts().some((p) => p.agente === slug));
  function memberError(e) {
    return /not found/i.test(e.message || "")
      ? "O servidor em execução não reconhece esta função (versão anterior aberta). Feche todas as janelas do Campanário e abra de novo."
      : e.message;
  }
  async function setMuted(slug, muted) {
    if (!S.conv) return;
    try { S.conv.participantes = await api(`/api/conversas/${S.conv.id}/participantes/${encodeURIComponent(slug)}`, { method: "PATCH", json: { agente: slug, silenciado: muted } }); }
    catch (e) { toast(memberError(e), "error", 6000); return; }
    if (window.Voz && window.Voz.muteAgent) window.Voz.muteAgent(slug, muted);
    renderParts();
  }
  // Painel "Integrantes da conversa": ver, adicionar, remover, silenciar e abrir a identidade dos agentes.
  async function membersPanel() {
    await loadPersonas();
    const sh = sheet("Integrantes da conversa", { onClose: () => { S.membersSheet = null; } });
    S.membersSheet = sh;
    fillMembers(sh);
  }
  function fillMembers(sh) {
    const ps = parts();
    const present = new Set(ps.map((p) => p.agente));
    const avail = S.personas.filter((p) => !present.has(p.slug));
    const row = (p, inConv) => {
      const per = personaOf(p.agente || p.slug) || p;
      const slug = p.agente || p.slug;
      const st = inConv ? (S.partState[slug] || (p.silenciado ? "silenciado" : "ativo")) : "";
      const vm = inConv && window.Voz && window.Voz.voiceMuted ? window.Voz.voiceMuted(slug) : false;
      return `<div class="member" data-part-slug="${esc(slug)}" data-muted="${p.silenciado ? 1 : 0}" data-state="${esc(st || "idle")}" data-accent="${esc(per.acento || "ciano")}">
        <span class="part-av">${initials(per)}</span>
        <div class="grow member-main"><div class="member-name">${esc(per.nome)}${per.modo === "organico" ? ' <span class="badge">em formação</span>' : ""}${habil(per) ? "" : ' <span class="badge">desabilitado</span>'}${inConv ? ` <span class="part-state">${esc(st)}</span>` : ""}${vm ? ' <span class="badge">sem voz</span>' : ""}</div>
          <div class="member-sub muted">${esc(per.resumo || "")}</div></div>
        <div class="member-actions">${inConv
          ? (S.conv ? `<button class="btn btn--ghost btn--sm" data-act="mute">${p.silenciado ? "Reativar" : "Silenciar"}</button>` : "")
            + `<button class="icon-btn icon-btn--sm" data-act="more" aria-label="Mais opções de ${esc(per.nome)}">${icon("more", "ic--sm")}</button>`
          : `<button class="btn btn--sm" data-act="add">${icon("plus", "ic--sm")}Adicionar</button>`}</div></div>`;
    };
    sh.body.innerHTML = `
      <p class="muted" style="margin:0 0 14px">O Campanário é o sistema que hospeda a conversa e fornece as competências — não é um agente, não conta como integrante e não conversa no lugar deles. Sem integrantes não há conversa. Escolha quem participa; você não precisa escolher quem responde a cada mensagem: cada agente decide pelo contexto se tem algo a dizer. Para chamar alguém, escreva o nome naturalmente ou use @.</p>
      <div class="eyebrow" style="margin-bottom:8px">Nesta conversa · ${esc(membersLabel(ps.length))}</div>
      <div class="member-list">${ps.length ? ps.map((p) => row(p, true)).join("") : `<div class="muted member-empty">Nenhum agente nesta conversa. Adicione um integrante para continuar — o histórico continua legível.</div>`}</div>
      <div class="eyebrow" style="margin:18px 0 8px">Disponíveis</div>
      <div class="member-list">${avail.length ? avail.map((p) => row(p, false)).join("") : (S.personas.length ? `<div class="muted member-empty">Todos os agentes existentes já estão na conversa.</div>` : `<div class="muted member-empty">Seu Campanário ainda não tem agentes.</div>`)}</div>`;
    sh.foot.hidden = false;
    sh.foot.innerHTML = `<button class="btn btn--ghost" data-act="quick">${icon("plus", "ic--sm")}Criar agente</button><button class="btn btn--ghost" data-act="create">${icon("edit", "ic--sm")}Editar agentes…</button>`;
    $$(".member", sh.body).forEach((el) => {
      const slug = el.dataset.partSlug;
      const b = (a) => $(`[data-act="${a}"]`, el);
      if (b("add")) b("add").onclick = () => setMember(slug, true);
      if (b("mute")) b("mute").onclick = () => setMuted(slug, el.dataset.muted !== "1");
      if (b("more")) b("more").onclick = (e) => { e.stopPropagation(); partMenu(e.currentTarget, slug); };
    });
    $('[data-act="create"]', sh.foot).onclick = () => { sh.close(); window.App.go("agents"); };
    $('[data-act="quick"]', sh.foot).onclick = () => quickAgentSheet();
  }
  function partMenu(anchor, slug) {
    const p = parts().find((x) => x.agente === slug); if (!p) return;
    const muted = p.silenciado;
    const items = [];
    if (!muted) items.push(
      { label: `Mencionar ${p.nome}`, icon: "send", action: () => mention(slug) },
      { label: `Só ${p.nome} responde à próxima mensagem`, icon: "user", action: () => mention(slug, true) });
    if (S.conv) items.push({ label: muted ? "Reativar" : "Silenciar (continua acompanhando)", icon: muted ? "volume" : "x", action: () => setMuted(slug, !muted) });
    if (window.Voz && window.Voz.muteAgent) {
      const vm = window.Voz.voiceMuted(slug);
      items.push({ label: vm ? "Voltar a falar em voz alta" : "Sem voz (só texto)", icon: "volume", action: () => { window.Voz.muteAgent(slug, !vm); renderParts(); toast(vm ? `${p.nome} volta a falar em voz alta.` : `${p.nome} continua na conversa, só por texto.`, "", 2000); } });
    }
    items.push("-", { label: "Ver e editar identidade…", icon: "edit", action: () => window.App.go("agents") },
      { label: "Remover da conversa", icon: "trash", action: () => setMember(slug, false) });
    menu(anchor, items);
  }
  // Autocompletar de @menção (só integrantes ativos). É marcação explícita da interface, não interpretação do texto.
  function mentionQuery() {
    const inp = $("#input");
    const upto = inp.value.slice(0, inp.selectionStart);
    const at = upto.lastIndexOf("@");
    if (at < 0 || (at > 0 && !/\s/.test(upto[at - 1]))) return null;
    const q = upto.slice(at + 1);
    return /\s/.test(q) ? null : { at, q };
  }
  function renderMentionPop() {
    const pop = $("#mentionPop");
    const m = mentionQuery();
    const opts = m ? parts().filter((p) => !p.silenciado && p.nome.toLowerCase().startsWith(m.q.toLowerCase())) : [];
    pop.hidden = !opts.length;
    pop.innerHTML = opts.map((p, i) => `<button type="button" class="mention-opt" role="option" data-slug="${esc(p.agente)}" aria-selected="${i === 0}"><span class="part-av" data-accent="${esc(p.acento || "ciano")}">${initials(p)}</span>${esc(p.nome)}</button>`).join("");
    $$(".mention-opt", pop).forEach((b) => (b.onmousedown = (e) => { e.preventDefault(); pickMention(b.dataset.slug); }));
  }
  function pickMention(slug) {
    const m = mentionQuery(); const p = parts().find((x) => x.agente === slug);
    const inp = $("#input");
    if (m && p) {
      const end = m.at + 1 + m.q.length;
      inp.value = inp.value.slice(0, m.at) + "@" + p.nome + " " + inp.value.slice(end);
      const pos = m.at + p.nome.length + 2; inp.setSelectionRange(pos, pos);
      if (!S.para.includes(slug)) S.para = [...S.para, slug];
    }
    $("#mentionPop").hidden = true;
    renderPara(); autosize(); inp.focus();
  }
  function mentionKey(e) {
    const pop = $("#mentionPop");
    if (pop.hidden) return false;
    const opts = $$(".mention-opt", pop); let i = opts.findIndex((o) => o.getAttribute("aria-selected") === "true");
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); i = (i + (e.key === "ArrowDown" ? 1 : opts.length - 1)) % opts.length;
      opts.forEach((o, k) => o.setAttribute("aria-selected", String(k === i))); return true;
    }
    if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); pickMention(opts[Math.max(i, 0)].dataset.slug); return true; }
    if (e.key === "Escape") { pop.hidden = true; return true; }
    return false;
  }
  const renderPersona = renderParts;

  // ================================================================== perfis (quem está usando)
  // Cada pessoa tem um perfil; as memórias pessoais e as conversas são do perfil. Sessão anônima: nada pessoal é
  // usado nem guardado. O Campanário nunca presume quem está digitando além do perfil escolhido aqui.
  S.profiles = []; S.profile = null;
  async function loadProfiles() {
    try { const r = await api("/api/usuarios"); S.profiles = r.perfis; S.profile = r.atual; } catch (_) { return; }
    const p = S.profiles.find((x) => x.id === S.profile);
    // sessão 15: um perfil local; "Perfil principal" é identificador interno, nunca identidade exibida
    const nome = p ? ((p.tratamento || "").trim() || (p.nome !== "Perfil principal" ? p.nome : "Você")) : "Sessão anônima";
    $("#profileName").textContent = nome;
    $("#profileAv").textContent = p ? nome.slice(0, 1).toUpperCase() : "∅";
    $("#profileChip").dataset.anon = p ? "0" : "1";
  }
  async function setProfile(id) {
    if (S.busy) { toast("Aguarde a resposta atual terminar."); return; }
    try { await api("/api/usuarios/atual", { method: "PUT", json: { id } }); } catch (e) { toast(e.message, "error"); return; }
    await loadProfiles();
    S.limit = PAGE; newChat(); loadConvs();
    const p = S.profiles.find((x) => x.id === id);
    toast(p ? `Agora usando o perfil ${p.nome}.` : "Sessão anônima: nada pessoal é usado nem guardado.", "", 2600);
  }
  async function profileMenu(anchor) {
    await loadProfiles();
    const varios = S.profiles.length > 1;
    menu(anchor, [
      { label: "Sobre você", icon: "user", action: () => window.App.go("about") },
      { label: "Reconhecimento…", icon: "spark", action: () => reconhecimento() },
      "-",
      ...(varios ? S.profiles.map((p) => ({ label: (p.id === S.profile ? "✓ " : "") + ((p.tratamento || "").trim() || p.nome) + (p.criador ? " (criador)" : ""), icon: "user", action: () => setProfile(p.id) })) : []),
      { label: (S.profile ? "" : "✓ ") + "Sessão anônima", icon: "x", action: () => setProfile(null) },
      "-",
      { label: "Novo perfil…", icon: "plus", action: async () => {
        const nome = await dialog({ title: "Novo perfil", text: "Nome da pessoa (pode ser um apelido).", input: "", confirm: "Criar" });
        if (!nome || typeof nome !== "string") return;
        try { const u = await api("/api/usuarios", { json: { nome } }); await setProfile(u.id); } catch (e) { toast(e.message, "error"); }
      } },
      { label: "Gerenciar perfis…", icon: "edit", action: () => window.App.go("settings", "perfis") },
    ]);
  }
  async function continueGroup() {
    if (S.busy || !S.conv) return;
    if (situacao() !== "ok") { sysMessage("", situacao()); return; }
    const box = $("#messages"); if ($(".welcome", box)) box.innerHTML = "";
    await stream(`/api/conversas/${S.conv.id}/continuar`, null);
  }
  // Reconhecimento (sessão 14): conversa em que os AGENTES se apresentam, aprendem como a pessoa prefere ser chamada
  // e se conhecem entre si. O sistema só abre a conversa no modo certo; nada é roteirizado.
  async function reconhecimento() {
    if (S.busy) { toast("Aguarde a resposta atual terminar."); return; }
    window.App.go("chat");
    await loadPersonas();
    if (!S.personas.length) { newChat(); quickAgentSheet(); return; }
    const sel = new Set(defaultParts().length ? defaultParts() : S.personas.map((p) => p.slug));
    const sh = sheet("Reconhecimento");
    const draw = () => {
      sh.body.innerHTML = `<p class="muted" style="margin:0 0 14px">Uma conversa para vocês se conhecerem: os agentes se apresentam, perguntam como você prefere ser chamado(a) e se conhecem entre si. O que você confirmar vai para o seu perfil e para a memória. A conversa é conduzida pelos próprios agentes — não há roteiro.</p>
        ${S.profile ? "" : `<div class="notice notice--warn" style="margin-bottom:12px">${icon("alert", "ic--sm")}<div>Sessão anônima: nada pessoal é guardado. Escolha um perfil para o Reconhecimento ficar registrado.</div></div>`}
        <div class="eyebrow" style="margin-bottom:8px">Quem participa · ${sel.size}</div>
        <div class="picker-list">${S.personas.map((p) => pickHTML(p, sel.has(p.slug))).join("")}</div>`;
      $$("[data-pick]", sh.body).forEach((b) => (b.onclick = () => { const s2 = b.dataset.pick; if (sel.has(s2)) sel.delete(s2); else sel.add(s2); draw(); }));
    };
    draw();
    sh.foot.hidden = false;
    sh.foot.innerHTML = `<span class="grow"></span><button class="btn btn--primary" data-ok>${icon("spark", "ic--sm")}Começar</button>`;
    $("[data-ok]", sh.foot).onclick = async () => {
      if (!sel.size) { toast("Escolha ao menos um agente."); return; }
      let c;
      try { c = await api("/api/conversas", { json: { reconhecimento: true, participantes: [...sel] } }); }
      catch (e) { toast(memberError(e), "error", 6000); return; }
      sh.close();
      await openConv(c.id);
      loadConvs();
      await continueGroup();
    };
  }

  function newChat() {
    stopTitleWatch();
    S.conv = null;
    S.execAtivas = null; refreshExec();
    S.pendingParts = defaultParts(); S.pickTouched = false; S.para = []; S.somente = false; S.partState = {};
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
    const gm = $("[data-goto-model]"); if (gm) gm.onclick = (e) => { e.preventDefault(); window.App.go("settings", "modelo"); };
    const gp = $("[data-goto-personas]"); if (gp) gp.onclick = (e) => { e.preventDefault(); window.App.go("agents"); };
    const rc = $("[data-reconhecimento]"); if (rc) rc.onclick = () => reconhecimento();
    const qa = $("#quickAgent");
    if (qa) qa.onsubmit = async (e) => {
      e.preventDefault();
      const nome = $("#qaNome").value.trim(); if (!nome) return;
      try { await createAgent(nome, $("#qaResumo").value.trim()); } catch (err) { toast(err.message, "error"); }
    };
    bindPicker();
  }

  async function openConv(id) {
    if (S.busy && S.conv && S.conv.id !== id) { toast("Aguarde a resposta atual terminar (ou pare-a) antes de trocar de conversa."); return; }
    let c;
    try { c = await api(`/api/conversas/${id}`); } catch (e) { toast("Não foi possível abrir: " + e.message, "error"); return; }
    S.conv = c;
    S.web = !!c.web;
    S.uploads = []; S.para = []; S.somente = false; S.partState = {};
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
    S.execAtivas = null;
    refreshExec();
  }

  // ================================================================== M17: Cerebro Executor
  // Aprovacoes pendentes (so a pessoa aprova, aqui) e tarefas em segundo plano desta conversa, com Pausar/Cancelar/
  // Retomar. Atualiza por consulta enquanto ha algo ativo; quando uma tarefa termina, recarrega o aviso do sistema.
  const EXEC_ATIVAS = ["planejada", "aguardando_autorizacao", "em_execucao", "pausada", "interrompida"];
  const EXEC_NOMES = { planejada: "planejada", aguardando_autorizacao: "aguardando sua aprovação", em_execucao: "em execução",
    pausada: "pausada", interrompida: "interrompida", concluida: "concluída", concluida_com_ressalvas: "concluída com ressalvas",
    falhou: "falhou", cancelada: "cancelada" };
  const NIVEL_NOMES = { 3: "sensível", 4: "crítica" };
  async function refreshExec() {
    const bar = $("#execBar");
    if (!bar) return;
    const id = S.conv && S.conv.id;
    if (!id) { bar.hidden = true; bar.innerHTML = ""; bar._html = ""; stopExecWatch(); return; }
    let d;
    try { d = await api(`/api/execucao?conv_id=${id}`); } catch { return; }
    if (!S.conv || S.conv.id !== id) return;
    const ativas = d.tarefas.filter((t) => EXEC_ATIVAS.includes(t.estado));
    const antes = S.execAtivas || [];
    S.execAtivas = ativas.map((t) => t.id);
    const terminou = antes.some((x) => !S.execAtivas.includes(x));
    const aprov = d.aprovacoes;
    let html = "";
    for (const a of aprov) {
      html += `<div class="exec-card exec-card--aprov" data-aprov="${a.id}"><div class="exec-head"><span class="sys-tag">${icon("alert", "ic--sm")}Aprovação #${a.id} · ${NIVEL_NOMES[a.nivel] || "nível " + a.nivel}</span>${a.tarefa ? `<span class="exec-meta">tarefa #${a.tarefa}</span>` : ""}</div>
        <div class="exec-text">${esc(a.explicacao)}</div>
        <div class="exec-acts"><button type="button" class="btn btn--sm btn--primary" data-aprovar="1">Aprovar</button><button type="button" class="btn btn--sm" data-aprovar="0">Recusar</button></div></div>`;
    }
    for (const t of ativas) {
      const pr = t.progresso || { total: 0, concluidas: 0 };
      const pct = pr.total ? Math.round(100 * pr.concluidas / pr.total) : 0;
      const atual = t.etapas.find((e) => e.estado === "em_execucao") || t.etapas.find((e) => e.estado !== "concluida");
      const podeRetomar = ["pausada", "interrompida"].includes(t.estado);
      html += `<div class="exec-card" data-tarefa="${t.id}"><div class="exec-head"><span class="sys-tag">${icon("info", "ic--sm")}Tarefa #${t.id} · ${EXEC_NOMES[t.estado] || t.estado}</span><span class="exec-meta">${pr.concluidas}/${pr.total} etapas</span></div>
        <div class="exec-text">${esc(t.objetivo)}${atual ? `<br><span class="muted">Etapa ${atual.ordem}: ${esc(atual.titulo)}${atual.estado === "incerta" ? " — estava rodando quando o Campanário fechou; confira antes de refazer" : ""}</span>` : ""}${t.erro ? `<br><span class="muted">${esc(t.erro)}</span>` : ""}</div>
        <div class="exec-prog"><i style="width:${pct}%"></i></div>
        <div class="exec-acts">${t.estado === "em_execucao" ? `<button type="button" class="btn btn--sm" data-tacao="pausar">Pausar</button>` : ""}${podeRetomar ? `<button type="button" class="btn btn--sm btn--primary" data-tacao="retomar">Retomar</button>` : ""}${t.etapas.some((e) => e.estado === "incerta") ? `<button type="button" class="btn btn--sm" data-tacao="refazer">Refazer a etapa incerta</button>` : ""}<button type="button" class="btn btn--sm" data-tacao="cancelar">Cancelar</button></div></div>`;
    }
    // so redesenha quando algo mudou: redesenhar a cada consulta trocava o botao sob o cursor (clique perdido)
    if (bar._html !== html) { bar.innerHTML = html; bar._html = html; }
    bar.hidden = !html;
    if (html) watchExec(); else stopExecWatch();
    if (terminou && !S.busy) openConv(id);
  }
  function stopExecWatch() { if (S.execTimer) { clearInterval(S.execTimer); S.execTimer = null; } }
  function watchExec() { if (!S.execTimer) S.execTimer = setInterval(refreshExec, 2500); }
  function bindExec() {
    const bar = $("#execBar");
    if (!bar) return;
    bar.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      b.disabled = true;
      try {
        const card = b.closest("[data-aprov],[data-tarefa]");
        if (b.dataset.aprovar !== undefined) {
          await api(`/api/execucao/aprovacoes/${card.dataset.aprov}`, { json: { aprovar: b.dataset.aprovar === "1" } });
          toast(b.dataset.aprovar === "1" ? "Aprovado: executando." : "Recusado: nada foi feito.");
          setTimeout(() => S.conv && openConv(S.conv.id), 2500);
        } else if (b.dataset.tacao) {
          const acao = b.dataset.tacao === "refazer" ? "retomar" : b.dataset.tacao;
          await api(`/api/execucao/tarefas/${card.dataset.tarefa}/${acao}`, { json: { refazer_incertas: b.dataset.tacao === "refazer" } });
        }
      } catch (err) { toast(err.message, "error"); }
      refreshExec();
    });
  }

  async function ensureConv() {
    if (S.conv) return S.conv;
    const c = await api("/api/conversas", { json: { participantes: S.pendingParts } });
    if (S.web) await api(`/api/conversas/${c.id}/internet`, { method: "PUT", json: { on: true } });
    S.conv = { ...c, messages: [], attached: [], media: [], web: S.web, persona: c.persona || "", participantes: c.participantes || [] };
    S.pendingParts = [];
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

  // Agrupamento (sessão 15): respostas seguidas do mesmo agente não repetem avatar e nome.
  function agrupar(box) {
    let prev = null;
    for (const el of box.children) {
      const ag = el.dataset ? el.dataset.agent : undefined;
      el.classList.toggle("msg-cont", !!ag && !!prev && prev.dataset.agent === ag);
      prev = el.classList.contains("msg") ? el : null;
    }
  }
  let agrupador = null;
  function observarAgrupamento() {
    const box = $("#messages");
    if (!box || agrupador) return;
    agrupador = new MutationObserver(() => agrupar(box));
    agrupador.observe(box, { childList: true });
  }
  document.addEventListener("DOMContentLoaded", observarAgrupamento);

  // Toda resposta tem um agente responsável. Sem agente, só aparecem registros ANTIGOS do Campanário (anteriores à
  // sessão 14), mantidos como histórico e nunca reatribuídos a um agente.
  // V4 (M17): sem habitantes o sistema responde em modo neutro (autor "sistema"): rótulo "Campanário · sistema",
  // sem avatar de agente, sem voz e sem personalidade.
  function aiShell(agent, accent, simbolo, kind) {
    const neutro = kind === "sistema";
    if (neutro) agent = null;
    const el = document.createElement("div");
    el.className = "msg msg-ai" + (agent ? " msg-agent" : neutro ? " msg-legacy msg-neutro" : " msg-legacy");
    if (agent && accent) el.dataset.accent = accent;
    if (agent) el.dataset.agent = agent;
    const av = agent ? `<span class="agent-av" aria-hidden="true">${esc((simbolo || agent).slice(0, simbolo ? 2 : 1).toUpperCase())}</span>` : sigil(26, "idle");
    el.innerHTML = `<div class="avatar">${av}</div><div class="body">
      <div class="who"><span class="who-name">${esc(agent || "Campanário")}</span>${agent ? "" : `<span class="who-kind">${neutro ? "sistema · modo neutro" : "registro antigo"}</span>`}</div>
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
    if ((meta.sem_sustentacao || []).length) notes.push(["warn", `O trecho citado não contém o que a frase afirma: ${meta.sem_sustentacao.slice(0, 6).map((x) => `«${esc(x.afirmacao)}» [${(x.ids || []).map(esc).join(", ")}] — ${esc(x.motivo)}${(x.sugestao || []).length ? `; o conteúdo aparece em ${x.sugestao.map(esc).join(", ")}` : ""}`).join("; ")}. Confira essas afirmações no documento.`]);
    if ((meta.unverified_links || []).length) notes.push(["warn", `Links não verificados (não foram abertos nem encontrados nesta conversa): ${meta.unverified_links.map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>`).join(", ")}`]);
    if (meta.status === "limit") notes.push(["warn", "A resposta atingiu o limite de etapas e pode estar incompleta. Peça para continuar."]);
    if (meta.status === "cortada") notes.push(["warn", "A resposta foi cortada: a janela de contexto do modelo acabou durante a escrita. Peça para continuar."]);
    if (meta.status === "interrompida") notes.push(["warn", "A resposta foi interrompida: o texto começou a se repetir e a parte repetida foi descartada. O que ficou está incompleto."]);
    if (meta.status === "limitada") notes.push(["warn", "A resposta parou no limite de tamanho e está incompleta. Peça para continuar ou para resumir."]);
    if (meta.status === "cancelled") notes.push(["", "Resposta interrompida."]);
    const falha = meta.status === "error" ? `<div class="sys-notice" role="status"><span class="sys-tag">${icon("alert", "ic--sm")}Sistema</span><span class="sys-text">Falha técnica neste turno: ${esc(meta.error || "erro desconhecido")}</span></div>` : "";
    const v4 = meta.v4;
    if (v4) {                                     // V4: o procedimento que o SISTEMA conduziu (não é texto do modelo)
      const c = v4.compreensao || {}, ev = v4.evidencia || {}, ver = v4.verificacao || {};
      const partes = [];
      if ((c.estrategias || []).length) partes.push(`estratégia: ${c.estrategias.join(", ")}${c.valida === false ? " (compreensão indisponível; caminho padrão)" : ""}`);
      if ((ev.consultas || []).length && ev.ids) partes.push(ev.ids.length ? `evidência: ${ev.ids.length} trecho${ev.ids.length > 1 ? "s" : ""} buscado${ev.ids.length > 1 ? "s" : ""} pelo sistema` : "evidência: nada encontrado na biblioteca");
      if (ver.status) partes.push(`conferência: ${ver.status === "ok" ? "sem pendências" : (ver.problemas || []).map((x) => x.tipo.replace(/_/g, " ")).join(", ") || ver.status}${v4.correcao ? (v4.correcao.adotada ? " (revisada uma vez)" : " (revisão não adotada)") : ""}`);
      // M17 §36.3: estado REAL das operações (lido do executor pelo sistema), separado do texto do habitante
      if ((v4.estado_operacoes || []).length) html += `<div class="sys-notice" role="status"><span class="sys-tag">${icon("info", "ic--sm")}Estado registrado</span><span class="sys-text">${v4.estado_operacoes.map((o) => esc(o.texto)).join("<br>")}</span></div>`;
      const pc = v4.percepcao;              // M18: o que o sistema de percepção observou antes da fala
      if (pc && (pc.observadas || []).length) partes.push(`percepção: ${pc.observadas.length} ${pc.observadas.length > 1 ? "imagens observadas" : "imagem observada"} por ${pc.observadas[0].modelo}`);
      if (pc && (pc.erros || []).length) notes.push(["warn", `Não foi possível observar: ${pc.erros.map(esc).join("; ")}`]);
      if (partes.length) html += `<div class="v4-proc muted small" title="Procedimento conduzido pelo Campanário">${icon("info", "ic--sm")}<span>${esc(partes.join(" · "))}</span></div>`;
      const pend = (ver.problemas || []).filter((x) => x.tipo === "numero_sem_origem" || x.tipo === "documental_sem_citacao");
      if (pend.length) notes.push(["warn", pend.map((x) => x.tipo === "numero_sem_origem" ? `Números sem origem na evidência ou na conversa: ${(x.numeros || []).map(esc).join(", ")}. Confira.` : "A resposta usa a biblioteca sem citar os trechos.").join(" ")]);
      // rc9: relações e atribuições que a conferência não conseguiu confirmar na fonte
      for (const x of (ver.problemas || [])) {
        if (x.tipo === "relacao_numerica") notes.push(["warn", `Número ligado a outro item da fonte: ${(x.itens || []).slice(0, 3).map((i) => `«${esc(i.frase.slice(0, 90))}» — na fonte ${esc((i.juntos || [i.numero]).join(", "))} ${i.onde ? `está em ${esc(i.onde)}` : ""}${i.tipo === "coluna_trocada" ? ` (coluna «${esc(i.coluna_certa)}»)` : ""}`).join("; ")}. Confira na fonte.`]);
        if (x.tipo === "atribuicao") notes.push(["warn", `Número atribuído a quem a fonte não indica: ${(x.itens || []).slice(0, 3).map((i) => `«${esc(i.frase.slice(0, 90))}» (${esc(i.numero)} está em ${esc((i.esta_em || []).join(", "))})`).join("; ")}.`]);
        if (x.tipo === "fonte_nao_lida") notes.push(["warn", `Fontes vistas só no resultado da busca (página não lida): ${(x.ids || []).map(esc).join(", ")}. O que vem delas é pista.`]);
      }
      const fracas = (v4.afirmacoes || []).filter((a) => ["sem_fonte", "sem_origem", "pista", "relacao", "sem_sustentacao"].includes(a.status));
      if (fracas.length) notes.push(["", `${fracas.length} afirmação(ões) sem fonte conferida nesta resposta.`]);
    }
    if (meta.format_errors) notes.push(["", `O servidor rejeitou ${meta.format_errors} chamada(s) de ferramenta mal formatada(s); o Campanário tentou de novo.`]);
    html += notes.map(([k, t]) => `<div class="notice ${k ? "notice--" + k : ""}">${icon(k === "danger" ? "alert" : "info", "ic--sm")}<div>${t}</div></div>`).join("") + falha;
    box.innerHTML = html;
  }

  // agent: slug do agente responsável (a fala usa a voz dele); sem agente = registro antigo: só copiar.
  function footer(el, meta, content, agent) {
    const f = $(".msg-foot", el);
    const parts = [];
    if (meta.seconds != null) parts.push(fmt.secs(meta.seconds));
    if (meta.calls) parts.push(`${meta.calls} chamada${meta.calls > 1 ? "s" : ""}`);
    // tokens_in é a SOMA de todas as chamadas (cada uma reenvia o contexto); o limite vale para a maior chamada
    const porChamada = meta.tokens_por_chamada || [];
    if (porChamada.length) {
      const maior = Math.max(...porChamada);
      parts.push(`maior chamada ${maior.toLocaleString("pt-BR")}${meta.contexto_max ? ` de ${meta.contexto_max.toLocaleString("pt-BR")}` : ""} tokens de contexto`);
      if (porChamada.length > 1) parts.push(`${meta.tokens_in.toLocaleString("pt-BR")} tokens processados no total`);
    } else if (meta.tokens_in) parts.push(`${meta.tokens_in.toLocaleString("pt-BR")} tokens processados no total`);
    if (meta.model) parts.push(meta.model);
    const speak = "speechSynthesis" in window;
    f.innerHTML = `<span class="metrics">${esc(parts.join(" · "))}</span>
      <button class="icon-btn icon-btn--sm" data-copy-msg title="Copiar resposta" aria-label="Copiar resposta">${icon("copy", "ic--sm")}</button>
      ${speak && agent ? `<button class="icon-btn icon-btn--sm" data-speak title="Ouvir com a voz do agente" aria-label="Ouvir">${icon("volume", "ic--sm")}</button>` : ""}
      ${agent ? `<button class="icon-btn icon-btn--sm" data-regen title="Gerar outra resposta" aria-label="Refazer">${icon("refresh", "ic--sm")}</button>` : ""}`;
    $("[data-copy-msg]", f).onclick = (e) => copyText(content, e.currentTarget);
    const rg = $("[data-regen]", f); if (rg) rg.onclick = () => regenerate();
    const sp = $("[data-speak]", f);
    if (sp) sp.onclick = () => speakText(content, sp, agent);
  }

  async function speakText(text, btn, agent) {
    const synth = window.speechSynthesis;
    if (S.ouvindo) { S.ouvindo.pause(); S.ouvindo = null; btn.setAttribute("aria-pressed", "false"); return; }
    if (synth.speaking) { synth.cancel(); btn.setAttribute("aria-pressed", "false"); return; }
    const a = agent && window.Voz && window.Voz.ouvir ? await window.Voz.ouvir(agent, text) : null;   // voz própria do agente
    if (a) { S.ouvindo = a; btn.setAttribute("aria-pressed", "true"); a.onended = () => { S.ouvindo = null; btn.setAttribute("aria-pressed", "false"); }; return; }
    const plain = text.replace(/```[\s\S]*?```/g, " (bloco de código) ").replace(/\[((?:d\d+:c|w)\d+[^\]]*)\]/g, "").replace(/[#*_`>|]/g, " ").replace(/\]\([^)]*\)/g, "]");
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
    const pm = meta.persona || {};
    const slug = (m.author || "").startsWith("agente:") ? m.author.slice(7) : (pm.slug || "");
    const per = slug ? personaOf(slug) : null;
    const el = aiShell(meta.agente || pm.nome || (per && per.nome) || (slug || null), pm.acento || (per && per.acento), pm.simbolo || (per && per.simbolo), m.author === "sistema" ? "sistema" : "");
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
    else footer(el, meta, m.content, slug || (per && per.slug) || "");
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
    if (situacao() !== "ok") { renderGate(); toast(SITU[situacao()].text, "", 3200); return; }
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
    // menção = prioridade (os outros podem contribuir); "somente" só quando a pessoa marcou explicitamente
    const para = S.para.filter((s) => { const p = parts().find((x) => x.agente === s); return p && text.includes("@" + p.nome); });
    const somente = S.somente && para.length > 0;
    S.para = []; S.somente = false; renderPara();
    const userNode = box.lastElementChild;
    const r = await stream(`/api/conversas/${conv.id}/mensagens`, para.length ? { content: text, para, somente } : { content: text });
    if (r.blocked) {                       // o núcleo recusou (nada foi gravado): a mensagem volta para o campo
      userNode.classList.add("msg-unsent");
      S.conv.messages = S.conv.messages.slice(0, -1);
      if (!input.value) { input.value = text; autosize(); }
    }
  }

  async function regenerate() {
    if (S.busy || !S.conv) return;
    if (situacao() !== "ok") { sysMessage("", situacao()); return; }
    const msgs = $$("#messages .msg");
    while (msgs.length && msgs[msgs.length - 1].classList.contains("msg-ai")) msgs.pop().remove();
    await stream(`/api/conversas/${S.conv.id}/refazer`, null);
  }

  async function stop() {
    if (!S.conv) return;
    await api(`/api/conversas/${S.conv.id}/parar`, { method: "POST" }).catch(() => {});
  }

  function bubble(name, accent, simbolo, kind) {
    const el = aiShell(name, accent, simbolo, kind);
    $("#messages").appendChild(el);
    const B = { el, av: $(".avatar .sigil", el), det: $(".activity", el), log: $(".act-log", el), label: $(".act-label", el),
      content: $(".content", el), statusLine: $(".status-line", el), stText: $(".st-text", el),
      draft: "", think: null, cards: {}, pending: false, t0: Date.now(), steps: 0, finished: false, agente: "" };
    B.setLabel = (t) => { B.det.hidden = false; $(".act-icon", B.det).innerHTML = '<span class="spinner"></span>'; B.label.textContent = t; };
    B.paint = () => {
      if (B.pending) return; B.pending = true;
      requestAnimationFrame(() => { B.pending = false; if (B.finished) return; B.content.innerHTML = md(B.draft) + '<span class="caret"></span>'; scrollEnd(); });
    };
    if (B.av) B.av.dataset.state = "thinking";
    B.setLabel("Pensando…");
    scrollEnd(true);
    return B;
  }

  async function stream(url, body) {
    const ativos = parts().filter((p) => !p.silenciado && habil(p));
    const rodada = ativos.length >= 2 || !!(body && body.para) || url.endsWith("/continuar");
    let B = null, hadError = false, blocked = false;
    const all = [];
    const open = (name, accent, simbolo, kind) => { B = bubble(name, accent, simbolo, kind); all.push(B); return B; };
    // conversa individual: a bolha já é do único agente disponível; em rodada, cada turno abre a sua (turn_start)
    if (!rodada && ativos.length === 1) { const p = ativos[0]; open(p.nome, p.acento, p.simbolo).agente = p.agente; setPartState(p.agente, "pensando"); }
    const dropEmpty = () => { for (const x of [...all]) if (!x.finished && !x.draft && !x.steps) { x.el.remove(); all.splice(all.indexOf(x), 1); if (x === B) B = null; } };
    S.stickBottom = true;
    setBusy(true);
    const timer = setInterval(() => {
      if (B && !B.draft && !B.finished) { const s = Math.round((Date.now() - B.t0) / 1000); B.label.textContent = B.label.textContent.replace(/ · \d+ s$/, "") + ` · ${s} s`; }
    }, 1000);
    try {
      const resp = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : "{}" });
      if (!resp.ok) {
        const j = await UI.readJSON(resp);
        if (j && j.sistema) { blocked = true; dropEmpty(); sysMessage(j.detail, j.codigo); refreshSituation(); return { blocked }; }
        throw new Error(UI.errorText(j, resp));
      }
      await readSSE(resp, (ev, d) => {
        if (S.onEvent) S.onEvent(ev, d);                 // conversa por voz: fala a resposta enquanto ela chega
        if (ev === "sistema") { blocked = true; dropEmpty(); sysMessage(d.message, d.codigo); refreshSituation(); return; }
        if (ev === "turn_start") {
          const reuse = B && !B.finished && !B.draft && !B.steps && B.agente === d.agente;
          if (!reuse) { if (B && !B.finished && !B.draft && !B.steps) { B.el.remove(); all.pop(); } open(d.nome, d.acento, d.simbolo, d.neutro ? "sistema" : "").agente = d.agente; }
          if (d.funcao && d.funcao !== "responder") B.setLabel(`${d.funcao[0].toUpperCase()}${d.funcao.slice(1)}…`);
          setPartState(d.agente, "pensando");
          return;
        }
        if (ev === "round_end") {
          if (B && !B.finished && !B.draft) { B.el.remove(); all.pop(); }
          if (!(d.falas || []).length) toast("Ninguém tinha algo a acrescentar agora.", "", 2200);
          return;
        }
        if (ev === "rotina") {                       // sessão 15: rotina acionada (indicador real do backend)
          const st = $("#composerStatus");
          if (d.fase === "fim") {
            st.textContent = "";
            if (d.status === "parcial") toast(`Rotina ${d.nome}: alguns passos não foram obtidos (veja em Rotinas).`, "", 4000);
            else if (d.status === "erro") sysMessage(`Rotina ${d.nome} não concluiu: ${d.erro || "erro"}`);
          } else {
            st.textContent = `Rotina ${d.nome} em execução${d.passo ? " · " + d.passo : ""}`;
            if (B && !B.draft) B.setLabel(`Rotina ${d.nome}${d.passo ? ": " + d.passo : ""}…`);
          }
          return;
        }
        const b = B;
        if (!b) { if (ev === "error") { hadError = true; sysMessage(d.message); } return; }
        if (ev === "thinking") {
          if (!b.think) { b.think = document.createElement("div"); b.think.className = "act-think"; b.log.appendChild(b.think); }
          b.think.textContent += d.delta;
          if (!b.draft) b.setLabel(b.steps ? "Analisando o resultado…" : "Pensando…");
        } else if (ev === "text") {
          if (!b.draft) { if (b.av) b.av.dataset.state = "speaking"; window.App.setActivity("speaking"); if (b.agente) setPartState(b.agente, "falando"); }
          b.draft += d.delta; b.statusLine.hidden = true; b.paint();
        } else if (ev === "step") {
          if (b.draft.trim()) b.log.insertAdjacentHTML("beforeend", `<div class="act-note">${esc(b.draft)}</div>`);
          b.draft = ""; b.content.innerHTML = ""; b.think = null; if (b.av) b.av.dataset.state = "thinking"; window.App.setActivity("thinking");
        } else if (ev === "tool_start") {
          b.steps++;
          const t = toolEl(d.name, d.args); b.cards[d.id] = t; b.log.appendChild(t);
          b.setLabel(`${TOOL_LABEL[d.name] || d.name}…`);
        } else if (ev === "tool_end") {
          const t = b.cards[d.id]; if (t) finishTool(t, d.output, d.error);
          b.setLabel("Pensando…"); b.think = null;
        } else if (ev === "retry") {
          b.draft = ""; b.content.innerHTML = "";
          b.log.insertAdjacentHTML("beforeend", `<div class="act-note">↻ nova tentativa: ${esc(d.reason)}</div>`);
        } else if (ev === "status") {
          b.stText.textContent = d.text || ""; b.statusLine.hidden = !d.text;
        } else if (ev === "memorias_propostas") {     // V4: memórias extraídas ficam "a confirmar" (Sobre você)
          const n = (d.memorias || []).length;
          if (n) toast(`${n} lembrança${n > 1 ? "s" : ""} proposta${n > 1 ? "s" : ""} para você confirmar em Sobre você.`, "", 3500);
        } else if (ev === "aprendizado") {           // M16.11: instruções/correções aprendidas (Sobre você › Aprendido com você)
          const n = (d.novos || []).length + (d.substituidos || []).length;
          if (n) toast(`Aprendido para as próximas vezes: ${n} instrução${n > 1 ? "ões" : ""} (veja em Sobre você).`, "", 3500);
        } else if (ev === "user_saved") {
          loadConvs();
        } else if (ev === "done") {
          b.finished = true;                   // um quadro pendente do rascunho nao pode sobrescrever a resposta final
          b.content.innerHTML = md(d.content);
          activitySummary(b.el, d.meta, false);
          extras(b.el, d.meta);
          footer(b.el, d.meta, d.content, b.agente || ((d.author || "").startsWith("agente:") ? d.author.slice(7) : ""));
          b.statusLine.hidden = true;
          if (b.av) b.av.dataset.state = "idle";
          if (b.agente) setPartState(b.agente, null);
          if (S.conv) S.conv.messages = [...(S.conv.messages || []), { role: "assistant", content: d.content, meta: d.meta, author: d.author }];
        } else if (ev === "error") {
          // falha técnica (modelo, servidor): aviso do sistema, nunca uma fala do agente
          hadError = true;
          if (!b.draft && !b.steps) dropEmpty(); else { b.finished = true; b.content.innerHTML = md(b.draft); }
          sysMessage(d.message);
        }
      });
    } catch (e) {
      hadError = true;
      dropEmpty();
      sysMessage(e.message);
    } finally {
      clearInterval(timer);
      for (const x of all) { if (x.av) x.av.dataset.state = "idle"; if (!x.finished && !x.draft && !hadError) x.det.hidden = !x.log.children.length; }
      for (const k of Object.keys(S.partState)) if (S.partState[k] === "pensando" || S.partState[k] === "falando") setPartState(k, null);
      setBusy(false);
      for (const x of all) if (!$(".msg-foot", x.el).innerHTML && hadError) { x.det.hidden = !x.log.children.length; }
      if (S.conv) {
        const c = await api(`/api/conversas/${S.conv.id}`).catch(() => null);
        if (c) { S.conv = { ...S.conv, ...c }; renderHeader(); renderContext(); renderParts(); if (c.title_source === "provisorio") watchTitle(); }
        refreshExec();
      }
      loadConvs();
      scrollEnd();
    }
    return { blocked };
  }
  // o núcleo recusou por composição/agentes: atualiza o que a interface sabe (outra janela pode ter mudado algo)
  async function refreshSituation() {
    await loadPersonas();
    if (S.conv) { const c = await api(`/api/conversas/${S.conv.id}`).catch(() => null); if (c) { S.conv.participantes = c.participantes; renderParts(); } }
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
    row.innerHTML = media.map((m) => `<span class="chip chip--accent chip--media" title="${m.kind === "imagem" ? "Imagem anexada" : "Áudio anexado"}: ${m.kind === "imagem" ? "o sistema de percepção observa a imagem e os habitantes perguntam detalhes quando precisam" : "o Campanário ouve quando precisar"}">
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
      const j = await UI.readJSON(r);
      if (!r.ok) throw new Error(UI.errorText(j, r));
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
        const j = await UI.readJSON(r);
        if (!r.ok) throw new Error(UI.errorText(j, r));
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
    if (/^w\d+/.test(id)) {   // rc9: fonte ou passagem da internet desta conversa, como foi lida
      try {
        const f = await api(`/api/conversas/${S.conv ? S.conv.id : 0}/evidencias/${encodeURIComponent(id)}`);
        sh.title.textContent = f.titulo || f.url;
        sh.body.innerHTML = `<dl class="viewer-meta"><dt>Fonte</dt><dd class="mono">${esc(f.id)}</dd><dt>Endereço</dt><dd><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.url)}</a></dd>${f.publicado ? `<dt>Publicado</dt><dd>${esc(f.publicado)}</dd>` : ""}<dt>Leitura</dt><dd>${f.lida ? "página lida" : "só resultado de busca (pista)"}</dd></dl><div class="viewer-text"></div>`;
        $(".viewer-text", sh.body).textContent = f.texto;
      } catch (e) { sh.body.innerHTML = `<div class="notice notice--warn">${icon("alert", "ic--sm")}<div>Fonte não encontrada nesta conversa (${esc(e.message)}).</div></div>`; }
      return;
    }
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
        const j = await UI.readJSON(r);
        if (!r.ok) throw new Error(UI.errorText(j, r));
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
    bindExec();
    $$("[data-ic]").forEach((e) => { if (!e.innerHTML) e.innerHTML = icon(e.dataset.ic); });
    $("#newChat").onclick = newChat;
    $("#reconBtn").onclick = () => reconhecimento();
    $("#composer").onsubmit = (e) => { e.preventDefault(); send(); };
    $("#stopBtn").onclick = stop;
    $("#input").addEventListener("input", autosize);
    $("#input").addEventListener("keydown", (e) => {
      if (mentionKey(e)) return;
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && S.busy && document.activeElement === $("#input")) stop();
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); window.App.go("chat"); newChat(); }
    });
    $("#attachBtn").onclick = () => $("#fileInput").click();
    $("#fileInput").onchange = (e) => { uploadFiles([...e.target.files]); e.target.value = ""; };
    // M18: captura de tela colada (Ctrl+V) vira imagem anexada; texto colado segue normal
    $("#input").addEventListener("paste", (e) => {
      const imgs = [...(e.clipboardData?.items || [])].filter((i) => i.kind === "file" && i.type.startsWith("image/")).map((i) => i.getAsFile()).filter(Boolean);
      if (!imgs.length) return;
      e.preventDefault();
      const d = new Date(), p2 = (n) => String(n).padStart(2, "0"), quando = `${d.getFullYear()}${p2(d.getMonth() + 1)}${p2(d.getDate())}-${p2(d.getHours())}${p2(d.getMinutes())}${p2(d.getSeconds())}`;   // hora local
      imgs.forEach((f, k) => uploadMedia(new File([f], `captura-${quando}${imgs.length > 1 ? "-" + (k + 1) : ""}.${(f.type.split("/")[1] || "png").replace("jpeg", "jpg")}`, { type: f.type })));
    });
    $("#webBtn").onclick = toggleWeb;
    $("#membersBtn").onclick = () => membersPanel();
    $("#input").addEventListener("input", () => { renderMentionPop(); if (S.para.length) { const keep = S.para.filter((s) => { const p = parts().find((x) => x.agente === s); return p && $("#input").value.includes("@" + p.nome); }); if (keep.length !== S.para.length) { S.para = keep; renderPara(); } } });
    $("#input").addEventListener("blur", () => setTimeout(() => { $("#mentionPop").hidden = true; }, 120));
    $("#profileChip").onclick = (e) => { e.stopPropagation(); profileMenu(e.currentTarget); };
    loadProfiles();
    window.addEventListener("voz:falando", (e) => { const a = e.detail && e.detail.agente; if (a) setPartState(a, e.detail.on ? "falando" : null); });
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
    parts, personaOf, setPartState, continueGroup, loadProfiles, membersPanel, mention, setMember, setMuted,
    situacao, sysMessage, reconhecimento, quickAgentSheet, renderGate,
    setStatus(st) {
      const muda = !S.status || S.status.agentes !== st.agentes || S.status.server_ok !== st.server_ok || S.status.model_ok !== st.model_ok;
      S.status = st;
      if (st.agentes !== undefined && st.agentes !== S.personas.length) loadPersonas();      // outra janela criou/removeu agentes
      if (muda && !S.conv && $(".welcome")) { $("#messages").innerHTML = welcomeHTML(); bindWelcome(); }
    },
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
