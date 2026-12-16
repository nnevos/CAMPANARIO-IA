// Campanário · ambientes secundários: Biblioteca, Memória, Ferramentas (com mapa) e Configurações.
"use strict";
(function () {
  const { $, $$, esc, api, icon, toast, menu, sheet, dialog, fmt } = UI;

  // ================================================================== BIBLIOTECA
  const KIND = { arquivo: ["Arquivo", "file"], web: ["Página web", "globe"], nota: ["Nota", "note"], gerado: ["Gerado", "download"] };
  const L = { filter: "todos", query: "", docs: [], files: [], imports: [], open: false };
  const nivelIni = (v) => { v = v ?? 50; return v < 40 ? 25 : v <= 65 ? 50 : 80; };

  async function loadLibrary() {
    L.open = true;
    $("#libList").innerHTML = '<div class="skeleton" style="height:240px"></div>';
    try {
      const [d, f] = await Promise.all([api("/api/documentos"), api("/api/arquivos").catch(() => [])]);
      L.docs = d.documents; L.imports = d.imports || []; L.files = f;
    } catch (e) { $("#libList").innerHTML = `<div class="notice notice--danger">${icon("alert")}<div>Não foi possível carregar a biblioteca: ${esc(e.message)}</div></div>`; return; }
    renderLibrary();
  }

  function renderLibrary() {
    const counts = { todos: L.docs.length, arquivo: 0, web: 0, nota: 0, gerado: L.files.length };
    for (const d of L.docs) counts[d.kind] = (counts[d.kind] || 0) + 1;
    const tabs = [["todos", "Tudo"], ["arquivo", "Arquivos"], ["web", "Páginas web"], ["nota", "Notas"], ["gerado", "Gerados nas conversas"]];
    $("#libFilter").innerHTML = tabs.map(([k, t]) => `<button type="button" data-f="${k}" aria-pressed="${L.filter === k}">${t}<span class="count">${counts[k] || 0}</span></button>`).join("");
    $$("#libFilter [data-f]").forEach((b) => (b.onclick = () => { L.filter = b.dataset.f; renderLibrary(); }));
    const running = L.imports.filter((i) => i.status === "processing");
    $("#libImports").innerHTML = running.map((i) => `<div class="import-row"><div class="top"><span>${esc(i.name)}</span><span class="muted">${esc(i.stage || "")}${i.fraction ? " · " + Math.round(i.fraction * 100) + "%" : ""}</span></div>
      <div class="progress ${i.fraction ? "" : "progress--indeterminate"}"><i style="width:${Math.round((i.fraction || 0) * 100)}%"></i></div></div>`).join("");
    if (running.length) setTimeout(() => L.open && $("#shell").dataset.view === "library" && loadLibrary(), 1500);
    else if (L.docs.some((d) => (d.estudo || {}).em_andamento)) setTimeout(() => L.open && $("#shell").dataset.view === "library" && loadLibrary(), 8000);
    const q = L.query.toLowerCase();
    const box = $("#libList");
    if (L.filter === "gerado") {
      const files = L.files.filter((f) => !q || f.name.toLowerCase().includes(q) || (f.titulo || "").toLowerCase().includes(q));
      box.innerHTML = files.length ? `<div class="list">${files.map((f) => `<div class="row"><div class="row-icon">${icon("download")}</div>
        <div class="row-main"><span class="row-title">${esc(f.name)}</span><span class="row-sub">Conversa: ${esc(f.titulo || "#" + f.conversa)} · ${fmt.datetime(f.modified)} · ${fmt.bytes(f.size)}</span></div>
        <div class="row-actions"><button class="btn btn--ghost btn--sm" data-openconv="${f.conversa}">Abrir conversa</button><a class="icon-btn" href="${esc(f.url)}" download aria-label="Baixar">${icon("download")}</a></div></div>`).join("")}</div>`
        : empty("Nenhum arquivo gerado ainda", "Quando o Campanário cria um arquivo numa conversa (planilha, texto, código), ele aparece aqui para baixar.");
      $$("[data-openconv]", box).forEach((b) => (b.onclick = () => { window.App.go("chat"); window.Chat.openConv(+b.dataset.openconv); }));
      return;
    }
    let docs = L.docs.filter((d) => L.filter === "todos" || d.kind === L.filter);
    if (q) docs = docs.filter((d) => (d.name || "").toLowerCase().includes(q) || (d.source_url || "").toLowerCase().includes(q));
    docs.sort((a, b) => (b.retrieved_at || 0) - (a.retrieved_at || 0) || b.id - a.id);
    if (!docs.length) {
      box.innerHTML = L.docs.length ? empty("Nada encontrado", "Ajuste o filtro ou a busca.")
        : empty("A biblioteca está vazia", "Importe PDFs, planilhas e textos, salve páginas da web ou peça ao Campanário para guardar o que aprender numa conversa.", true);
      const b = $("[data-empty-import]", box); if (b) b.onclick = () => $("#libFileInput").click();
      return;
    }
    box.innerHTML = `<div class="list">${docs.map((d) => {
      const [label, ic] = KIND[d.kind] || KIND.arquivo;
      let origin = "";
      if (d.kind === "web" && d.source_url) { try { origin = new URL(d.source_url).hostname.replace(/^www\./, ""); } catch (_) { origin = d.source_url; } }
      else if (d.kind === "nota") origin = `${((d.meta || {}).fontes || []).length} fonte(s)`;
      else origin = [d.pages ? `${d.pages} pág.` : "", d.n_tables ? `${d.n_tables} tabela(s)` : "", `${d.n_chunks} trechos`,
        (d.estudo || {}).em_andamento ? "estudando…" : (d.estudo || {}).fichadas ? `estudado (${d.estudo.fichadas} partes)` : ""].filter(Boolean).join(" · ");
      return `<div class="row" data-doc="${d.id}"><div class="row-icon">${icon(ic)}</div>
        <div class="row-main"><span class="row-title">${esc(d.name)}</span><span class="row-sub"><span class="lib-kind">${label}</span> · ${esc(origin)}${d.retrieved_at ? " · " + fmt.date(d.retrieved_at) : ""}${(d.warnings || []).length ? " · ⚠ " + esc(d.warnings[0]) : ""}</span></div>
        <div class="row-actions"><button class="btn btn--ghost btn--sm" data-attach title="Anexar à conversa atual">Usar na conversa</button>
        <button class="icon-btn" data-more aria-label="Mais opções">${icon("more")}</button></div></div>`;
    }).join("")}</div>`;
    $$(".row[data-doc]", box).forEach((row) => {
      const d = L.docs.find((x) => x.id === +row.dataset.doc);
      row.onclick = (e) => { if (!e.target.closest("button,a")) openItem(d); };
      $("[data-attach]", row).onclick = () => window.Chat.attachDoc(d.id, d.name);
      $("[data-more]", row).onclick = (e) => menu(e.currentTarget, [
        { label: "Ver conteúdo e origem", icon: "file", action: () => openItem(d) },
        { label: "Usar na conversa atual", icon: "clip", action: () => window.Chat.attachDoc(d.id, d.name) },
        ...(d.source_url ? [{ label: "Abrir original", icon: "external", action: () => window.open(d.source_url, "_blank", "noopener") }] : []),
        ...(d.kind === "arquivo" ? [(d.estudo || {}).em_andamento
          ? { label: "Interromper estudo", icon: "stop", action: () => study(d, "DELETE") }
          : { label: (d.estudo || {}).fichadas ? "Continuar ou atualizar estudo" : "Estudar documento", icon: "library", action: () => study(d, "POST") }] : []),
        "-",
        { label: "Excluir da biblioteca", icon: "trash", danger: true, action: () => deleteDoc(d) },
      ]);
    });
  }

  async function study(d, method) {
    // M16.6: o sistema le o documento inteiro em segundo plano e guarda um fichamento por parte, ligado aos trechos
    try {
      const e = await api(`/api/documentos/${d.id}/estudo`, { method });
      toast(method === "POST" ? `Estudo de “${d.name}” em segundo plano: ${e.estudadas} de ${e.unidades} partes prontas. As conversas continuam funcionando enquanto isso.` : "Estudo interrompido; o que já foi fichado fica guardado.", "ok");
      loadLibrary();
      if (method === "POST") setTimeout(() => L.open && $("#shell").dataset.view === "library" && loadLibrary(), 5000);
    } catch (err) { toast(err.message, "error"); }
  }

  function empty(title, text, withImport) {
    return `<div class="empty">${icon("library", "ic--lg")}<h3>${esc(title)}</h3><p>${esc(text)}</p>${withImport ? '<button class="btn btn--primary" data-empty-import>Importar arquivos</button>' : ""}</div>`;
  }

  async function openItem(d) {
    const sh = sheet(d.name, { wide: true });
    sh.body.innerHTML = '<div class="skeleton" style="height:300px"></div>';
    let it;
    try { it = await api(`/api/conhecimento/${d.id}`); } catch (e) { sh.body.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    const meta = it.meta || {};
    const rows = [["Tipo", (KIND[it.kind] || KIND.arquivo)[0]]];
    if (it.source_url) rows.push(["Endereço", `<a href="${esc(it.source_url)}" target="_blank" rel="noopener">${esc(it.source_url)}</a>`]);
    if (it.retrieved_at) rows.push([it.kind === "web" ? "Acessada em" : "Guardada em", fmt.datetime(it.retrieved_at)]);
    if (meta.publicado) rows.push(["Publicada em", esc(meta.publicado)]);
    if (meta.autor) rows.push(["Autor", esc(meta.autor)]);
    if (meta.site) rows.push(["Site", esc(meta.site)]);
    if ((meta.fontes || []).length) rows.push(["Fontes", meta.fontes.map((u) => /^https?:/.test(u) ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u)}</a>` : esc(u)).join("<br>")]);
    if (meta.editado_pelo_usuario) rows.push(["Editada por você", fmt.datetime(meta.editado_pelo_usuario)]);
    if (it.pages) rows.push(["Páginas", it.pages]);
    rows.push(["Trechos indexados", it.n_chunks]);
    sh.body.innerHTML = `<dl class="viewer-meta">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl><div class="viewer-text"></div>`;
    $(".viewer-text", sh.body).textContent = it.text || "(sem texto extraído)";
    sh.foot.hidden = false;
    sh.foot.innerHTML = `<button class="btn btn--primary" data-use>${icon("clip", "ic--sm")}Usar na conversa</button>
      ${it.kind === "nota" ? `<button class="btn" data-edit>${icon("edit", "ic--sm")}Editar nota</button>` : ""}<span class="grow"></span>
      <button class="btn btn--danger" data-del>${icon("trash", "ic--sm")}Excluir</button>`;
    $("[data-use]", sh.foot).onclick = () => { sh.close(); window.Chat.attachDoc(it.id, it.name); };
    $("[data-del]", sh.foot).onclick = async () => { if (await deleteDoc(it)) sh.close(); };
    const ed = $("[data-edit]", sh.foot);
    if (ed) ed.onclick = () => {
      sh.body.innerHTML = `<div class="field"><label>Título</label><input class="input" id="noteTitle"></div><div class="field"><label>Texto (Markdown)</label><textarea class="textarea" id="noteText" style="min-height:52vh"></textarea>
        <span class="hint">A procedência (fontes e data) é mantida e a edição fica registrada.</span></div>`;
      $("#noteTitle").value = it.name; $("#noteText").value = it.text;
      sh.foot.innerHTML = `<button class="btn btn--primary" data-save>Salvar</button><button class="btn btn--ghost" data-cancel>Cancelar</button>`;
      $("[data-cancel]", sh.foot).onclick = () => { sh.close(); openItem(d); };
      $("[data-save]", sh.foot).onclick = async () => {
        try { await api(`/api/conhecimento/${it.id}`, { method: "PUT", json: { title: $("#noteTitle").value, text: $("#noteText").value } }); toast("Nota atualizada.", "ok"); sh.close(); loadLibrary(); }
        catch (e) { toast(e.message, "error"); }
      };
    };
  }

  async function deleteDoc(d) {
    if (!(await dialog({ title: "Excluir da biblioteca?", text: `“${d.name}” deixará de ser consultado em todas as conversas. As conversas antigas não são alteradas.`, confirm: "Excluir", danger: true }))) return false;
    await api(`/api/documentos/${d.id}`, { method: "DELETE" });
    toast("Item excluído.", "ok");
    loadLibrary();
    return true;
  }

  async function savePage() {
    const url = await dialog({ title: "Salvar página da internet", text: "O Campanário baixa a página agora (uma única vez), extrai o texto principal e guarda com endereço e data. Depois ela pode ser consultada offline.", input: "https://", confirm: "Salvar" });
    if (!url || url === "https://") return;
    toast("Baixando a página…", "", 2000);
    try { const r = await api("/api/conhecimento/pagina", { json: { url } }); toast(r.status === "ja_existia" ? "Essa página já estava salva, igual." : "Página salva na biblioteca.", "ok"); loadLibrary(); }
    catch (e) { toast(e.message, "error", 6000); }
  }

  // ================================================================== MEMÓRIA
  const MEM_KIND = { usuario: ["Sobre você", "memory"], fato: ["Conhecimento", "library"], procedimento: ["Procedimento", "task"],
    episodio: ["Acontecimento", "history"], persona: ["De um agente", "spark"], relacao: ["Relação", "user"] };
  const AUTHOR = (a) => !a ? "" : a === "usuario" ? "por você" : a === "importado" ? "importada do Campanário anterior — não confirmada, não é usada automaticamente" : a === "anterior" ? "antes dos perfis — não confirmada, não é usada automaticamente"
    : a === "extraido" ? "proposta pelo sistema a partir do que você disse — a confirmar, não é usada automaticamente" : a === "sistema" ? "pelo Campanário (sistema)"
    : a === "campanario" ? "pelo Campanário" : a.startsWith("agente:") ? "por " + a.slice(7) : a.startsWith("reflexao:") ? "reflexão de " + a.slice(9) : a;
  const M = { list: [], filter: "todos", query: "" };
  async function loadMemory() {
    const box = $("#memList");
    try { [M.list, M.users] = await Promise.all([api("/api/memorias"), api("/api/usuarios").then((r) => r.perfis).catch(() => [])]); } catch (e) { box.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    renderMemory();
  }
  function renderMemory() {
    const box = $("#memList");
    const counts = { todos: M.list.length };
    for (const m of M.list) counts[m.kind] = (counts[m.kind] || 0) + 1;
    const tabs = [["todos", "Tudo"], ...Object.entries(MEM_KIND).filter(([k]) => counts[k]).map(([k, v]) => [k, v[0]])];
    $("#memFilter").innerHTML = tabs.map(([k, t]) => `<button type="button" data-f="${k}" aria-pressed="${M.filter === k}">${t}<span class="count">${counts[k] || 0}</span></button>`).join("");
    $$("#memFilter [data-f]").forEach((b) => (b.onclick = () => { M.filter = b.dataset.f; renderMemory(); }));
    if (!M.list.length) { box.innerHTML = `<div class="empty">${icon("memory", "ic--lg")}<h3>Nada guardado ainda</h3><p>Diga “lembre que…” numa conversa ou acrescente acima. O Campanário também guarda sozinho o que for útil no futuro: preferências, métodos que funcionaram e lições de correções. Memórias do Campanário anterior podem ser trazidas em Ajustes › Dados.</p></div>`; return; }
    const q = M.query.toLowerCase();
    const list = M.list.filter((m) => (M.filter === "todos" || m.kind === M.filter) && (!q || m.text.toLowerCase().includes(q)))
      .sort((a, b) => (b.updated || b.created) - (a.updated || a.created));
    if (!list.length) { box.innerHTML = `<div class="empty"><h3>Nada encontrado</h3><p>Ajuste o filtro ou a busca.</p></div>`; return; }
    box.innerHTML = `<div class="list">${list.map((m) => {
      const [label, ic] = MEM_KIND[m.kind] || MEM_KIND.usuario;
      const dono = m.user_id ? ((M.users || []).find((u) => u.id === m.user_id) || {}).nome || `perfil ${m.user_id}` : "";
      const sobre = m.about ? (m.about.startsWith("usuario:") ? "sobre " + (((M.users || []).find((u) => "usuario:" + u.id === m.about) || {}).nome || "uma pessoa") : "sobre " + m.about.slice(7)) : "";
      const sub = [label + (m.persona ? " · " + esc(m.persona) : ""), dono ? "de " + esc(dono) : "", esc(sobre), esc(AUTHOR(m.author)),
        m.source_conv ? `conversa ${m.source_conv}` : "", fmt.datetime(m.updated || m.created), m.supersedes ? "corrigida" : "", m.uses ? `usada ${m.uses}×` : ""].filter(Boolean).join(" · ");
      return `<div class="row" data-mem="${m.id}"><div class="row-icon">${icon(ic, "ic--sm")}</div>
      <div class="row-main"><span class="row-title" style="white-space:normal">${esc(m.text)}</span><span class="row-sub">${sub}</span></div>
      <div class="row-actions">${m.author === "importado" || m.author === "anterior" ? `<button class="btn btn--sm" data-confirm title="Confirmar que isto é verdade sobre você. Memórias não confirmadas não são usadas automaticamente nas conversas.">${icon("check", "ic--sm")}Confirmar</button>` : ""}<button class="icon-btn" data-edit aria-label="Corrigir">${icon("edit")}</button>${m.supersedes ? `<button class="icon-btn" data-hist aria-label="Histórico">${icon("history")}</button>` : ""}<button class="icon-btn" data-del aria-label="Apagar">${icon("trash")}</button></div></div>`;
    }).join("")}</div>`;
    $$(".row[data-mem]", box).forEach((row) => {
      const m = M.list.find((x) => x.id === +row.dataset.mem);
      $("[data-del]", row).onclick = async () => {
        if (!(await dialog({ title: "Apagar esta memória?", text: "Ela e as versões anteriores são apagadas de verdade.", confirm: "Apagar", danger: true }))) return;
        await api(`/api/memorias/${m.id}`, { method: "DELETE" }); loadMemory();
      };
      const cf = $("[data-confirm]", row);
      if (cf) cf.onclick = async () => {
        try { await api(`/api/memorias/${m.id}/confirmar`, { method: "POST" }); toast("Memória confirmada: volta a ser usada nas conversas deste perfil.", "ok"); loadMemory(); } catch (e) { toast(e.message, "error"); }
      };
      $("[data-edit]", row).onclick = async () => {
        const t = await dialog({ title: "Corrigir memória", text: "A versão anterior fica no histórico e deixa de ser usada.", input: m.text, confirm: "Salvar" });
        if (!t || t.trim() === m.text) return;
        try { await api(`/api/memorias/${m.id}`, { method: "PUT", json: { text: t } }); toast("Memória corrigida.", "ok"); loadMemory(); } catch (e) { toast(e.message, "error"); }
      };
      const h = $("[data-hist]", row);
      if (h) h.onclick = async () => {
        const hist = await api(`/api/memorias/${m.id}/historico`);
        const sh = sheet("Histórico da memória");
        sh.body.innerHTML = `<div class="list">${hist.map((x, i) => `<div class="row"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(x.text)}</span><span class="row-sub">${i ? "versão anterior" : "atual"} · ${fmt.datetime(x.created)}</span></div></div>`).join("")}</div>`;
      };
    });
  }

  // ================================================================== SOBRE VOCÊ (sessão 15)
  // Perfil local único na interface (os perfis internos continuam para autoria e escopos). Nada aqui é gerado pela IA:
  // é a leitura direta do que está guardado (/api/sobre), com edição e exclusão reais.
  async function loadAbout() {
    const box = $("#aboutBody");
    let s, ap;
    try { [s, ap] = await Promise.all([api("/api/sobre"), api("/api/aprendizado").catch(() => ({ procedimentos: [] }))]); } catch (e) { box.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    // M16.11: o que o Campanário aprendeu com você, por atividade (itens com origem; você revoga ou reescreve)
    const AP_TIPO = { passo: "passo", estrutura: "estrutura", criterio: "conferir", erro: "evitar", preferencia: "preferência", regra: "regra", conceito: "conceito" };
    const apItem = (p, i) => {
      const convs = [...new Set((i.origens || []).map((o) => o.conv))];
      const alc = i.aplica_a === "sistema" ? `só em ${esc(i.contexto || "um sistema")}` : i.aplica_a === "projeto" ? "só neste projeto" : "geral";
      const est = i.estado === "ativo" ? "" : `<span class="tag tag--warn">revogado</span>`;
      return `<div class="row" data-ap="${p.id}" data-it="${i.id}"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(i.texto)}</span>
        <span class="row-sub">${est}<span class="tag">${AP_TIPO[i.tipo] || esc(i.tipo)}</span> ${alc} · ${i.natureza === "correcao" ? "correção sua" : "instrução sua"} · ${convs.length > 1 ? `repetida em ${convs.length} conversas` : fmt.datetime(i.criado)}${(i.origens || [])[0] ? ` · “${esc((i.origens[0].citacao || "").slice(0, 90))}”` : ""}</span></div>
        <div class="row-actions"><button class="icon-btn" data-apedit aria-label="Reescrever">${icon("edit")}</button><button class="btn btn--sm btn--ghost" data-aptoggle>${i.estado === "ativo" ? "Revogar" : "Reativar"}</button></div></div>`;
    };
    const apHtml = (ap.procedimentos || []).map((p) => `<div class="eyebrow tool-section">${esc(p.atividade)} · versão ${p.versao}${p.episodios.length ? ` · feita em ${p.episodios.length} conversa(s)` : ""}</div><div class="list">${p.itens.filter((i) => i.estado !== "substituido").map((i) => apItem(p, i)).join("")}</div>`
      + (p.historico.some((h) => h.antes) ? `<details class="plan-rev"><summary>Mudanças (${p.historico.filter((h) => h.antes).length})</summary>${p.historico.filter((h) => h.antes).map((h) => `<div class="muted">${fmt.datetime(h.quando)}: “${esc(h.antes)}” → “${esc(h.depois)}”</div>`).join("")}</details>` : "")).join("");
    if (!s.perfil) { box.innerHTML = `<div class="empty"><h3>Sem perfil local</h3><p>Abra uma conversa para começar.</p></div>`; return; }
    const p = s.perfil;
    $("#aboutTitle").textContent = p.tratamento ? `O que o Campanário sabe sobre ${p.tratamento}` : "O que o Campanário sabe sobre você";
    const tag = (m) => m.tipo === "pendencia" ? "" : m.natureza === "inferida" ? `<span class="tag tag--warn" title="Um agente deduziu isto; não foi dito por você">inferência</span>`
      : (m.autor === "importado" || m.autor === "anterior") ? `<span class="tag tag--warn">não confirmada</span>` : `<span class="tag">declarado</span>`;
    const sub = (m) => [m.topico && esc(m.topico), m.agente && "de " + esc(m.agente), "registrado por " + esc(m.origem),
      fmt.datetime(m.atualizada || m.criada), m.conversa && `conversa “${esc(m.conversa.titulo || String(m.conversa.id))}”`].filter(Boolean).join(" · ");
    const row = (m) => `<div class="row" data-mem="${m.id}"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(m.texto)}</span>
      <span class="row-sub">${tag(m)} ${sub(m)}</span></div>
      <div class="row-actions">${!m.confirmada ? `<button class="btn btn--sm" data-ok title="Confirmar que é verdade">${icon("check", "ic--sm")}Confirmar</button>` : ""}<button class="icon-btn" data-edit aria-label="Corrigir">${icon("edit")}</button><button class="icon-btn" data-del aria-label="Apagar">${icon("trash")}</button></div></div>`;
    const agrupar = (lista, chave, padrao) => {
      const g = {};
      for (const m of lista) { const k = m[chave] || padrao; if (!g[k]) g[k] = []; g[k].push(m); }
      return Object.entries(g);
    };
    const grupos = agrupar(s.memorias, "topico", "outros assuntos");
    const porAgente = agrupar(s.relacoes, "agente", "agente");
    const bloco = (pares) => pares.map(([t, ms]) => `<div class="eyebrow tool-section">${esc(t)}</div><div class="list">${ms.map(row).join("")}</div>`).join("");
    const nota = [s.ultima_interacao ? "Última mensagem sua: " + fmt.datetime(s.ultima_interacao) + "." : "",
      p.criador ? "Este é o perfil do criador deste Campanário." : "",
      s.perfis > 1 ? `Há ${s.perfis} perfis internos (Ajustes › Pessoas e perfis).` : ""].filter(Boolean).join(" ");
    box.innerHTML = `
      <div class="card about-card"><div class="field"><label for="aboutTrat">Como prefere ser chamado(a)</label>
        <div class="mem-add"><input class="input" id="aboutTrat" value="${esc(p.tratamento)}" placeholder="Ainda não definido — os agentes perguntam na conversa"><button class="btn" id="aboutTratSave">Salvar</button></div>
        <span class="hint">${nota}</span></div></div>
      <h2 class="section-title">Conhecimento sobre você <span class="count">${s.memorias.length}</span></h2>
      ${s.memorias.length ? bloco(grupos) : `<div class="muted">Nada guardado ainda. Converse normalmente ou abra um Reconhecimento: os agentes registram o que você disser sobre si.</div>`}
      <h2 class="section-title">Em aberto <span class="count">${s.pendencias.length}</span></h2>
      <p class="muted">Perguntas, compromissos e próximos passos combinados com os agentes. Não são tarefas agendadas nem trabalho feito.</p>
      ${s.pendencias.length ? `<div class="list">${s.pendencias.map(row).join("")}</div>` : `<div class="muted">Nada em aberto.</div>`}
      <h2 class="section-title">Aprendido com você <span class="count">${(ap.procedimentos || []).length}</span></h2>
      <p class="muted">Como você quer que as atividades sejam feitas, tirado das suas instruções e correções nas conversas. Morgana e Todd usam isto quando a atividade se repete; uma instrução nova sua prevalece.</p>
      ${apHtml || `<div class="muted">Nada aprendido ainda. Quando você ensinar ou corrigir como quer algo feito, aparece aqui.</div>`}
      <h2 class="section-title">Relação com os agentes</h2>
      ${porAgente.length ? bloco(porAgente) : `<div class="muted">Os agentes ainda não registraram nada sobre a relação com você.</div>`}
      <h2 class="section-title">Conversas de reconhecimento</h2>
      ${s.reconhecimento.length ? `<div class="list">${s.reconhecimento.map((c) => `<button class="row" data-conv="${c.id}"><div class="row-main"><span class="row-title">${esc(c.title || "Reconhecimento")}</span><span class="row-sub">${fmt.datetime(c.updated)}</span></div></button>`).join("")}</div>` : `<div class="muted">Nenhuma ainda. O botão Reconhecimento abre uma, que continua até você encerrar.</div>`}`;
    $("#aboutTratSave").onclick = async () => {
      try { await api("/api/sobre", { method: "PUT", json: { tratamento: $("#aboutTrat").value.trim() } }); toast("Salvo.", "ok"); loadAbout(); if (window.Chat.loadProfiles) window.Chat.loadProfiles(); }
      catch (e) { toast(e.message, "error"); }
    };
    const all = [...s.memorias, ...s.pendencias, ...s.relacoes];
    $$(".row[data-mem]", box).forEach((r) => {
      const m = all.find((x) => x.id === +r.dataset.mem);
      $("[data-del]", r).onclick = async () => {
        if (!(await dialog({ title: "Apagar?", text: "Apagado de verdade, com as versões anteriores.", confirm: "Apagar", danger: true }))) return;
        await api(`/api/memorias/${m.id}`, { method: "DELETE" }); loadAbout();
      };
      $("[data-edit]", r).onclick = async () => {
        const t = await dialog({ title: "Corrigir", text: "A versão anterior fica no histórico e deixa de ser usada. A correção conta como dita por você.", input: m.texto, confirm: "Salvar" });
        if (!t || t.trim() === m.texto) return;
        try { await api(`/api/memorias/${m.id}`, { method: "PUT", json: { text: t } }); loadAbout(); } catch (e) { toast(e.message, "error"); }
      };
      const ok = $("[data-ok]", r);
      if (ok) ok.onclick = async () => { await api(`/api/memorias/${m.id}/confirmar`, { method: "POST" }); loadAbout(); };
    });
    $$("[data-conv]", box).forEach((b) => (b.onclick = () => { window.App.go("chat"); window.Chat.openConv(+b.dataset.conv); }));
    $$(".row[data-ap]", box).forEach((r) => {
      const p = (ap.procedimentos || []).find((x) => x.id === +r.dataset.ap), it = p && p.itens.find((x) => x.id === +r.dataset.it);
      const url = `/api/aprendizado/${r.dataset.ap}/itens/${r.dataset.it}`;
      $("[data-aptoggle]", r).onclick = async () => { try { await api(url, { method: "PUT", json: { estado: it.estado === "ativo" ? "revogado" : "ativo" } }); loadAbout(); } catch (e) { toast(e.message, "error"); } };
      $("[data-apedit]", r).onclick = async () => {
        const t = await dialog({ title: "Reescrever", text: "O texto anterior fica nas mudanças.", input: it.texto, confirm: "Salvar" });
        if (!t || t.trim() === it.texto) return;
        try { await api(url, { method: "PUT", json: { texto: t } }); loadAbout(); } catch (e) { toast(e.message, "error"); }
      };
    });
  }

  // ================================================================== FERRAMENTAS
  const TOOLS = [
    { group: "Uso diário", items: [
      { id: "mapa", icon: "map", title: "Mapa e navegação", text: "Mapa CARTO Dark Matter, localização autorizada, rotas e trilhas recebidas do celular." },
      { id: "notas", icon: "note", title: "Notas", text: "Anotações pessoais que ficam salvas no computador." },
      { id: "tarefas", icon: "task", title: "Tarefas", text: "Prioridades, prazos e andamento." },
      { id: "calculos", icon: "calc", title: "Calculadoras", text: "Cálculos determinísticos, sem suposições da IA." },
      { id: "arquivos", icon: "folder", title: "Arquivos do computador", text: "Navegue e organize a pasta autorizada com segurança." },
      { id: "emergencia", icon: "shield", title: "Emergência", text: "Contatos, planos e suprimentos — disponível offline." },
    ] },
    { group: "Manutenção", items: [
      { id: "backups", icon: "backup", title: "Backups", text: "Proteja e recupere os dados das ferramentas." },
      { id: "diagnostico", icon: "pulse", title: "Diagnóstico da máquina", text: "Informações reais deste computador." },
      { id: "historico", icon: "history", title: "Histórico de operações", text: "Auditoria das operações realizadas pelas ferramentas." },
    ] },
  ];

  function renderToolsHome() {
    $("#toolFrame").hidden = true; $("#toolsHome").hidden = false;
    $("#toolBody").innerHTML = "";
    $("#toolGrid").outerHTML; // mantém a referência
    const grid = $("#toolGrid");
    grid.style.display = "block";
    grid.innerHTML = TOOLS.map((g) => `<div class="eyebrow tool-section">${esc(g.group)}</div><div class="tool-grid">${g.items.map((t) => `
      <button class="card card--interactive tool-card" data-tool="${t.id}"><span class="tool-ic">${icon(t.icon)}</span><div><h3>${esc(t.title)}</h3><p>${esc(t.text)}</p></div></button>`).join("")}</div>`).join("") +
      `<div class="notice" style="margin-top:28px">${icon("info", "ic--sm")}<div>Pesquisa na internet, documentos, cálculos com código e memória não ficam aqui: são competências que o Campanário usa sozinho durante a conversa. Personas opcionais ficam no botão ao lado de Internet/Offline e em Ajustes › Personas. A Central de Cérebros e a Forja de Agentes antigas continuam em Ajustes › Sistema.</div></div>`;
    $$("[data-tool]", grid).forEach((b) => (b.onclick = () => openTool(b.dataset.tool)));
  }

  function openTool(id) {
    const t = TOOLS.flatMap((g) => g.items).find((x) => x.id === id);
    if (!t) return renderToolsHome();
    $("#toolsHome").hidden = true; $("#toolFrame").hidden = false;
    $("#toolTitle").textContent = t.title;
    history.replaceState(null, "", `#ferramentas/${id}`);
    const body = $("#toolBody");
    if (id === "mapa") {
      $("#toolExternal").hidden = true;
      mountMap(body);
      return;
    }
    $("#toolExternal").hidden = false;
    $("#toolExternal").href = `/ferramentas#${id}`;
    body.innerHTML = `<iframe src="/ferramentas/embutido?embed=1#${encodeURIComponent(id)}" title="${esc(t.title)}"></iframe>`;
  }

  // Recursos locais como páginas próprias (sessão 15): mapa nativo; arquivos/emergência pela central de utilidades.
  const frameHTML = (id, title) => `<iframe src="/ferramentas/embutido?embed=1#${encodeURIComponent(id)}" title="${esc(title)}"></iframe>`;
  function mountFrame(body, id, title) { if (!body.dataset.tool) { body.innerHTML = frameHTML(id, title); body.dataset.tool = id; } }
  function mountMapView() { const b = $("#mapBody"); if (!b.dataset.tool) { b.dataset.tool = "mapa"; mountMap(b); } }
  async function loadAgents() { await secPersonas($("#agentsBody")); }

  let mapScripts = null;
  function loadScript(src) { return new Promise((res, rej) => { const s = document.createElement("script"); s.src = src; s.onload = res; s.onerror = rej; document.body.appendChild(s); }); }
  async function mountMap(body) {
    body.innerHTML = `<div class="map-view"><div class="metric-grid"><div class="metric"><small>Localização</small><strong id="gpsState" style="font-size:14px">Não solicitada</strong></div>
      <div class="metric"><small>Fonte do mapa</small><strong style="font-size:13px" id="mapSourceShort">CARTO Dark Matter</strong></div><div class="metric"><small>Rota</small><strong style="font-size:13px" id="routeShort">Nenhuma</strong></div></div>
      <div class="patrol-grid"><div class="workspace-card">
        <div class="smallcap" style="margin-top:0">Navegação</div>
        <div class="workspace-toolbar"><input class="workspace-input" id="navDestination" placeholder="Buscar destino ou coordenadas" aria-label="Destino"><button class="ui-btn" id="navSearch">Buscar</button></div>
        <div id="navResults" class="inline-status" aria-live="polite"></div>
        <div class="workspace-toolbar"><label>Destino lat.</label><input id="navLat" class="workspace-input" type="number" step="any" placeholder="Latitude"><label>lon.</label><input id="navLon" class="workspace-input" type="number" step="any" placeholder="Longitude"></div>
        <div class="patrol-actions"><button class="ui-btn gold" id="navCalculate">Calcular rota</button><button class="ui-btn" id="navStart" disabled>Iniciar guia</button><button class="ui-btn" id="navStop" disabled>Parar</button></div>
        <div class="workspace-toolbar"><label for="mapsV2Mode">Transporte</label><select class="workspace-select" id="mapsV2Mode" style="width:auto"><option value="driving">Carro</option><option value="walking">Caminhada</option></select>
          <label><input type="checkbox" id="navVoice"> Instruções faladas</label><select class="workspace-select" id="navAgent" hidden><option value="morgana">voz</option></select></div>
        <div id="navSummary" class="inline-status" role="status">Informe o destino. O roteamento usa OSRM local ou público quando disponível.</div>
        <div id="navInstruction" class="inline-status" aria-live="polite"></div>
        <div id="mapsV2Status" class="inline-status" aria-live="polite"></div><div id="mapsV2Trip" class="inline-status" aria-live="polite"></div>
        <div class="workspace-toolbar" hidden><button class="ui-btn" id="mapsV2Pause" type="button">Pausar</button><button class="ui-btn" id="mapsV2Resume" type="button">Retomar</button><button class="ui-btn" id="mapsV2Repeat" type="button">Repetir</button><input id="mapsV2Volume" type="range" min="0" max="1" step="0.1" value="0.8"></div>
        <div class="smallcap">Posição</div>
        <div class="workspace-toolbar"><input class="workspace-input" id="gpsLat" type="number" step="any" min="-85" max="85" placeholder="Latitude" aria-label="Latitude"><input class="workspace-input" id="gpsLon" type="number" step="any" min="-180" max="180" placeholder="Longitude" aria-label="Longitude"></div>
        <div class="patrol-actions"><button class="ui-btn" id="gpsManual">Ir às coordenadas</button><button class="ui-btn" id="gpsLocate">Minha localização</button><button class="ui-btn" id="gpsTracks">Trilhas recebidas</button></div>
        <div id="gpsInfo" class="inline-status" role="status">Nenhuma posição adquirida.</div><div id="gpsTrackList" class="inline-status"></div>
        <div class="notice">Privacidade: com os mapas online ligados, as áreas exibidas são pedidas ao provedor (CARTO/OpenStreetMap). Buscas e rotas usam servidores locais quando instalados; senão, serviços OSM públicos. A localização só é lida com a sua autorização.</div>
      </div>
      <div class="workspace-card"><div class="workspace-header"><h2>Mapa</h2>
        <div class="workspace-toolbar"><label for="mapStyleSelect">Estilo</label><select class="workspace-select" id="mapStyleSelect" style="width:auto"><option value="carto">CARTO Dark Matter</option><option value="dark">OpenStreetMap escurecido</option></select>
          <input class="workspace-input" id="mapCartoKey" type="password" autocomplete="off" placeholder="Chave CARTO (opcional)" style="max-width:200px"><button class="ui-btn" id="mapApplyKey">Aplicar</button>
          <label><input id="mapsOnlineTiles" type="checkbox"> Mapas online</label></div><p id="mapSource">Verificando pacote offline…</p></div>
        <div class="gps-map-frame" id="gpsMap" role="application" aria-label="Mapa interativo"><canvas id="gpsCanvas"></canvas><div class="gps-map-controls"><button id="gpsZoomIn" aria-label="Aproximar">+</button><button id="gpsZoomOut" aria-label="Afastar">−</button></div><div class="gps-attribution" id="mapAttribution">© OpenStreetMap contributors · © CARTO</div></div>
        <div class="inline-status" id="mapMessage" role="status">Arraste para mover; use + e − para zoom.</div></div></div></div>`;
    try {
      mapScripts = mapScripts || Promise.all([loadScript("/static/navigation-v2.js?v=3.20.0")]).then(() => loadScript("/static/gps-map.js?v=3.21.0"));
      await mapScripts;
      window.CampanarioMap?.mount();
      const ms = $("#mapSource"); if (ms) new MutationObserver(() => { $("#mapSourceShort").textContent = ms.textContent.replace(/^Mapa online:\s*/, "").slice(0, 60); }).observe(ms, { childList: true, characterData: true, subtree: true });
      const sum = $("#navSummary"); if (sum) new MutationObserver(() => { $("#routeShort").textContent = sum.textContent.slice(0, 50); }).observe(sum, { childList: true, subtree: true });
    } catch (e) { body.insertAdjacentHTML("afterbegin", `<div class="notice notice--danger" style="margin:16px">Não foi possível carregar o mapa: ${esc(String(e))}</div>`); }
  }

  // ================================================================== CONFIGURAÇÕES
  const SECTIONS = [
    ["geral", "Geral", "settings"], ["modelo", "Modelo de IA", "spark"], ["internet", "Internet", "globe"], ["documentos", "Documentos", "library"],
    ["voz", "Voz", "mic"], ["perfis", "Pessoas e perfis", "user"], ["dados", "Dados e histórico", "folder"], "-", ["central", "Central do Sistema", "pulse"], ["cognicao", "Cognição", "spark"], ["atividade", "Atividade e auditoria", "history"], ["emergencia", "Emergência", "shield"], ["sistema", "Avançado", "settings"],
  ];
  const C = { section: "geral", cfg: null, status: null, product: null };

  async function loadSettings(section) {
    if (section) C.section = section;
    $("#settingsNav").innerHTML = `<div class="eyebrow">Configurações</div>` + SECTIONS.map((s) => s === "-" ? '<div class="sep"></div>'
      : `<button data-sec="${s[0]}" aria-current="${C.section === s[0]}">${icon(s[2], "ic--sm")}${esc(s[1])}</button>`).join("");
    $$("#settingsNav [data-sec]").forEach((b) => (b.onclick = () => { C.section = b.dataset.sec; history.replaceState(null, "", `#ajustes/${C.section}`); loadSettings(); }));
    const body = $("#settingsBody");
    body.innerHTML = '<div class="skeleton" style="height:260px"></div>';
    try {
      [C.cfg, C.product] = await Promise.all([api("/api/config"), api("/api/produto")]);
      C.status = window.App.status;
    } catch (e) { body.innerHTML = `<div class="notice notice--danger">${icon("alert")}<div>Configurações indisponíveis: ${esc(e.message)}</div></div>`; return; }
    ({ geral: secGeral, modelo: secModelo, internet: secInternet, documentos: secDocs, voz: secVoz, perfis: secPerfis, dados: secDados, sistema: secSistema,
      central: (b) => window.Atividades.secCentral(b), cognicao: (b) => window.Atividades.secCognicao(b), atividade: (b) => window.Atividades.secAtividade(b),
      emergencia: (b) => { b.innerHTML = `<h2>Emergência</h2><p class="muted">Contatos, planos e suprimentos — disponível offline. O Campanário nunca aciona serviços de emergência sozinho.</p><div class="frame-inline">${frameHTML("emergencia", "Emergência")}</div>`; } }[C.section] || secGeral)(body);
  }

  const row = (label, hint, ctl) => `<div class="set-row"><div class="lbl"><span>${label}</span>${hint ? `<small>${hint}</small>` : ""}</div><div class="ctl">${ctl}</div></div>`;
  const sw = (key, label, hint) => `<label class="set-row switch"><div class="lbl"><span>${label}</span>${hint ? `<small>${hint}</small>` : ""}</div><input type="checkbox" data-k="${key}" ${C.cfg[key] ? "checked" : ""}></label>`;
  const info = (label, value) => `<div class="set-row"><div class="lbl"><span>${label}</span></div><div class="val">${value}</div></div>`;
  const saveBar = () => `<div class="save-bar"><button class="btn btn--primary" data-save>Salvar alterações</button></div>`;

  function bindSave(body, extra) {
    const btn = $("[data-save]", body);
    // interruptores salvam na hora; campos salvam pelo botão
    $$('input[type=checkbox][data-k]', body).forEach((c) => (c.onchange = async () => {
      await save({ [c.dataset.k]: c.checked }, true);
    }));
    if (btn) btn.onclick = async () => {
      const vals = {};
      $$("[data-k]", body).forEach((el) => { if (el.type !== "checkbox") vals[el.dataset.k] = el.dataset.num ? (el.value === "" ? null : Number(el.value)) : el.value; });
      Object.assign(vals, extra ? extra() : {});
      await save(vals);
    };
  }
  async function save(vals, quiet) {
    try { C.cfg = await api("/api/config", { method: "PUT", json: vals }); if (!quiet) toast("Configurações salvas.", "ok"); else toast("Salvo.", "ok", 1400); window.App.refreshStatus(); }
    catch (e) { toast(e.message, "error"); }
  }

  function secGeral(body) {
    body.innerHTML = `<h2>Geral</h2><p class="muted">Como o Campanário conversa com você.</p>
      <div class="set-group"><h3>Preferências pessoais</h3>
        <div class="field" style="margin-top:12px"><label for="ui_instr">Instruções para todas as conversas</label>
        <textarea class="textarea" id="ui_instr" data-k="user_instructions" placeholder="Ex.: Responda em português, de forma objetiva. Sou engenheiro civil. Prefiro tabelas para comparações.">${esc(C.cfg.user_instructions || "")}</textarea>
        <span class="hint">Tom, formato e contexto sobre você. Isto não é uma persona: o Campanário continua o mesmo.</span></div></div>
      <div class="set-group"><h3>Conversas</h3>
        ${sw("auto_titles", "Títulos automáticos", "Depois da primeira resposta, o modelo dá um título curto à conversa, em segundo plano e só quando estiver livre. Títulos que você define nunca são trocados.")}
      </div>
      <div class="set-group"><h3>Motor de conversa</h3>
        ${row("Motor", "V4: o sistema entende o pedido, busca na biblioteca, entrega a evidência ao agente e confere a resposta. V3: o motor anterior, mantido para comparação e reversão.", `<select class="select" data-k="motor">${[["v4", "V4 (padrão)"], ["v3", "V3 (anterior)"]].map(([v, t]) => `<option value="${v}" ${(C.cfg.motor || "v4") === v ? "selected" : ""}>${t}</option>`).join("")}</select>`)}
        ${row("Quem responde por padrão", "Identificador do agente que responde quando ninguém é chamado (só no V4). Sem agentes na conversa, o Campanário responde em modo neutro.", `<input class="input" data-k="respondente_padrao" value="${esc(C.cfg.respondente_padrao || "morgana")}">`)}
        ${row("Falas num debate", "Só quando você pede que os agentes debatam. Entre 2 e 10.", `<input class="input" type="number" data-num="1" data-k="debate_falas" min="2" max="10" value="${C.cfg.debate_falas ?? 4}">`)}
        ${sw("memoria_automatica", "Propor lembranças automaticamente", "Depois de cada resposta, o sistema pode propor lembranças tiradas literalmente do que você disse. Ficam “a confirmar” e não são usadas até você confirmar.")}
        ${sw("estudo_automatico", "Estudar documento quando preciso", "Quando um pedido exige visão geral de um documento ainda não estudado, o estudo começa em segundo plano.")}
        ${sw("conferencia_semantica", "Conferência semântica (experimental)", "Desligada por padrão. Depois da conferência normal, um modelo compara cada afirmação que cita uma fonte com o texto dessa fonte e registra o julgamento (sustentada, inferência, acréscimo, contradita) e a confiança. Não muda a resposta; deixa a resposta mais lenta. Em avaliação.")}
        ${sw("backup_v4", "Backup antes do primeiro uso do V4", "Guarda uma cópia verificada dos bancos na primeira abertura com o V4. Nunca sobrescreve backups.")}
      </div>
      <div class="set-group"><h3>Data e hora</h3>
        ${row("Fuso horário", `Nome IANA, ex.: America/Sao_Paulo. Vazio = fuso do sistema. Este navegador está em: ${esc(Intl.DateTimeFormat().resolvedOptions().timeZone || "?")}. Define o “hoje” das notícias, as saudações e as rotinas.`, `<input class="input" data-k="fuso" value="${esc(C.cfg.fuso || "")}" placeholder="America/Sao_Paulo">`)}
      </div>${saveBar()}`;
    bindSave(body);
  }

  function secModelo(body) {
    const st = C.status || {};
    const models = st.models || [];
    const ok = st.server_ok;
    body.innerHTML = `<h2>Modelo de IA</h2><p class="muted">O modelo local que pensa e responde. Recomendado: gpt-oss:20b.</p>
      <div class="set-group"><h3>Estado</h3>
        ${info("Servidor de modelos", ok ? `<span class="badge badge--ok">conectado</span> ${esc(st.server || "")}` : `<span class="badge badge--danger">não encontrado</span>`)}
        ${info("Modelo em uso", `${esc(st.model || C.cfg.model)} ${st.model_ok ? '<span class="badge badge--ok">instalado</span>' : '<span class="badge badge--warn">não instalado</span>'}`)}
        ${info("Busca semântica", st.embeddings ? esc(st.embeddings) : '<span class="muted">só por palavras (instale um modelo de embedding, ex.: embeddinggemma)</span>')}
      </div>
      <div class="set-group"><h3>Escolha</h3>
        ${row("Modelo", "Instalados no servidor; ou digite o nome de outro.", `<input class="input" list="modelList" data-k="model" value="${esc(C.cfg.model)}"><datalist id="modelList">${models.map((m) => `<option value="${esc(m)}">`).join("")}</datalist>`)}
        ${row("Esforço de raciocínio", "Mais esforço: respostas mais cuidadosas, porém mais lentas.", `<select class="select" data-k="reasoning">${[["baixo", "Baixo"], ["medio", "Médio"], ["alto", "Alto"], ["desligado", "Desligado (modelos que permitem)"]].map(([v, t]) => `<option value="${v}" ${C.cfg.reasoning === v ? "selected" : ""}>${t}</option>`).join("")}</select>`)}
        ${row("Baixar modelo", "Usa o Ollama. Pode levar bastante tempo (o gpt-oss:20b tem ~13 GB).", `<div style="display:flex;gap:8px"><input class="input" id="pullName" value="${esc(C.cfg.model)}"><button class="btn" id="pullBtn">Baixar</button></div><div id="pullState" class="small muted" style="margin-top:6px"></div>`)}
      </div>
      <div class="set-group"><h3>Visão e audição</h3>
        ${info("Ver imagens", st.vision_model ? `<span class="badge badge--ok">${esc(st.vision_model)}</span>` : '<span class="muted">nenhum modelo de visão instalado (ex.: qwen2.5vl:7b ou gemma3:12b; baixe acima)</span>')}
        ${info("Ouvir áudios", st.stt ? '<span class="badge badge--ok">faster-whisper</span>' : '<span class="muted">reconhecimento de fala não instalado (pip install faster-whisper)</span>')}
        ${row("Modelo de visão", "Automático: o modelo principal, se ele enxerga; senão, o primeiro modelo de visão instalado. É carregado só quando uma imagem é vista e liberado em seguida.", `<input class="input" list="visionList" data-k="vision_model" value="${esc(C.cfg.vision_model || "auto")}" placeholder="auto | off | nome"><datalist id="visionList"><option value="auto"><option value="off">${(st.vision_models || []).map((m) => `<option value="${esc(m)}">`).join("")}</datalist>`)}
        ${row("Modelo de fala", "Tamanho do Whisper local: tiny, base, small (padrão), medium, large-v3. Maior: mais preciso e mais lento.", `<select class="select" data-k="stt_model">${["tiny", "base", "small", "medium", "large-v3"].map((v) => `<option value="${v}" ${(C.cfg.stt_model || "small") === v ? "selected" : ""}>${v}</option>`).join("")}</select>`)}
      </div>
      <details class="adv"><summary>${icon("down", "ic--sm")}Avançado: servidor, contexto e limites</summary>
      <div class="set-group">
        ${row("Tipo de servidor", "Ollama, ou compatível com OpenAI (llama.cpp, LM Studio, vLLM).", `<select class="select" data-k="backend"><option value="ollama" ${C.cfg.backend === "ollama" ? "selected" : ""}>Ollama</option><option value="openai" ${C.cfg.backend === "openai" ? "selected" : ""}>Compatível com OpenAI</option></select>`)}
        ${row("Endereço do servidor", "Vazio: padrão (http://127.0.0.1:11434 no Ollama).", `<input class="input" data-k="url" value="${esc(C.cfg.url || "")}" placeholder="padrão">`)}
        ${row("Janela de contexto (tokens)", "Quanto o modelo enxerga de uma vez. Maior exige mais memória de vídeo.", `<input class="input" type="number" data-num="1" data-k="num_ctx" min="4096" step="1024" value="${C.cfg.num_ctx}">`)}
        ${row("Etapas por resposta", "Limite de chamadas ao modelo numa resposta (proteção contra laços).", `<input class="input" type="number" data-num="1" data-k="max_steps" min="2" max="60" value="${C.cfg.max_steps}">`)}
        ${row("Temperatura", "Vazio: padrão do modelo.", `<input class="input" type="number" data-num="1" data-k="temperature" min="0" max="2" step="0.1" value="${C.cfg.temperature ?? ""}" placeholder="padrão">`)}
      </div></details>${saveBar()}`;
    bindSave(body);
    $("#pullBtn").onclick = async () => {
      const model = $("#pullName").value.trim(); if (!model) return;
      try {
        const j = await api("/api/modelos/baixar", { json: { model } });
        const poll = async () => {
          const s = await api(`/api/modelos/baixar/${j.job}`).catch(() => null);
          if (!s) return;
          $("#pullState").textContent = s.error ? `Erro: ${s.error}` : `${s.status}${s.fraction ? " · " + Math.round(s.fraction * 100) + "%" : ""}`;
          if (!s.done) setTimeout(poll, 1500); else if (!s.error) { toast(`${model} instalado.`, "ok"); window.App.refreshStatus(); }
        };
        poll();
      } catch (e) { toast(e.message, "error"); }
    };
  }

  const ACCENTS = [["ciano", "Ciano (padrão)"], ["ambar", "Âmbar"], ["rubi", "Rubi"], ["violeta", "Violeta"], ["verde", "Verde"]];
  async function secPersonas(body) {
    let list = [];
    try { list = await api("/api/personas"); } catch (e) { body.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    body.innerHTML = `<h2>Agentes</h2><p class="muted">O Campanário é o sistema; os agentes são quem conversa com você — cada um com identidade, memória e jeito próprios. Sem agentes, o Campanário continua funcional (biblioteca, memória, ferramentas), mas não há interlocutor. Todos usam a mesma inteligência, as mesmas ferramentas e o mesmo modelo: a personalidade muda o jeito de conversar, os gostos e as opiniões — nunca os fatos, os cálculos, as fontes ou as permissões. Eles sabem que são artificiais e evoluem com experiências reais (Memória › De um agente / Relação). Toda conversa nova começa com todos os agentes habilitados; ajuste quem participa no início da conversa ou em Integrantes. Desabilitar um agente o tira do padrão sem apagar nada.</p>
      <div class="set-group"><h3>Agentes</h3><div class="list" id="personaList">${list.length ? list.map((p) => `<div class="row" data-slug="${esc(p.slug)}">
        <div class="row-icon"><span class="agent-av" data-accent="${esc(p.acento)}">${esc((p.simbolo || p.nome).slice(0, p.simbolo ? 2 : 1).toUpperCase())}</span></div>
        <div class="row-main"><span class="row-title">${esc(p.nome)}${p.modo === "organico" ? ' <span class="badge">em formação</span>' : ""}${p.habilitado === 0 || p.habilitado === false ? ' <span class="badge">desabilitado</span>' : ""}</span><span class="row-sub">${esc(p.resumo || (p.modo === "organico" ? "Identidade construída pelas experiências." : ""))}</span></div>
        <div class="row-actions"><label class="switch" title="Habilitado: entra por padrão nas conversas novas e pode falar"><input type="checkbox" data-hab ${p.habilitado === 0 || p.habilitado === false ? "" : "checked"} aria-label="Habilitar ${esc(p.nome)}"><span></span></label><button class="btn btn--sm" data-try title="Abrir uma conversa nova só com este agente">${icon("chat", "ic--sm")}Experimentar</button><button class="icon-btn" data-edit aria-label="Editar">${icon("edit")}</button><button class="icon-btn" data-del aria-label="Remover">${icon("trash")}</button></div></div>`).join("")
        : `<div class="empty"><h3>Nenhum agente</h3><p>Seu Campanário está vazio: crie o primeiro agente para começar a conversar.</p></div>`}</div>
        <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
          <button class="btn btn--primary" data-new="rapido">${icon("plus", "ic--sm")}Criação rápida</button>
          <button class="btn" data-new="detalhado">${icon("edit", "ic--sm")}Criação detalhada</button>
          <button class="btn" data-new="organico" title="Sem personalidade pronta: a identidade se forma pelas conversas">${icon("spark", "ic--sm")}Em branco (orgânico)</button></div></div>`;
    $$("[data-new]", body).forEach((b) => (b.onclick = () => personaSheet(null, b.dataset.new)));
    $$("#personaList .row[data-slug]").forEach((row) => {
      const p = list.find((x) => x.slug === row.dataset.slug);
      $("[data-edit]", row).onclick = () => personaSheet(p, p.modo === "organico" ? "organico" : "detalhado");
      $("[data-try]", row).onclick = () => tryAgent(p);
      $("[data-hab]", row).onchange = async (e) => {
        try { await api(`/api/personas/${encodeURIComponent(p.slug)}`, { method: "PUT", json: { habilitado: e.target.checked } }); }
        catch (err) { toast(err.message, "error"); e.target.checked = !e.target.checked; return; }
        toast(e.target.checked ? `${p.nome} habilitado.` : `${p.nome} desabilitado: não entra nas conversas novas nem fala (nada foi apagado).`, "", 2600);
        window.Chat && window.Chat.loadPersonas(); secPersonas(body);
      };
      $("[data-del]", row).onclick = async () => {
        if (!(await dialog({ title: `Remover ${p.nome}?`, text: "O agente e as memórias dele (individuais e relacionais) são apagados. As conversas continuam; ele sai delas.", confirm: "Remover", danger: true }))) return;
        await api(`/api/personas/${encodeURIComponent(p.slug)}`, { method: "DELETE" });
        toast(`${p.nome} removido.`, "ok"); window.Chat && window.Chat.loadPersonas(); secPersonas(body);
      };
    });
  }
  async function tryAgent(p) {
    window.App.go("chat");
    window.Chat.newChat();
    window.Chat.S.pendingParts = [p.slug]; window.Chat.S.pickTouched = true;
    await window.Chat.loadPersonas();
    toast(`Conversa de experimentação com ${p.nome}. Escreva para começar.`, "", 2600);
  }
  const TRAITS = [["abertura", "Abertura a ideias"], ["extroversao", "Extroversão"], ["amabilidade", "Amabilidade"], ["conscienciosidade", "Organização"],
    ["estabilidade", "Estabilidade emocional"], ["humor", "Humor"], ["ceticismo", "Ceticismo"]];
  function personaSheet(p, mode = "detalhado") {
    const v = p || { nome: "", resumo: "", identidade: "", fala: "", acento: "ciano", valores: "", motivacoes: "", interesses: "", desgostos: "", inspiracao: "", exemplos: "", simbolo: "", tracos: {}, iniciativa: 50, voz: {}, modo: mode === "organico" ? "organico" : "definido" };
    const titles = { rapido: "Novo agente · rápido", detalhado: p ? `Editar ${p.nome}` : "Novo agente · detalhado", organico: p ? `Editar ${p.nome}` : "Novo agente em branco" };
    const sh = sheet(titles[mode] || titles.detalhado);
    const f = (id, label, val, ph, rows = 0, hint = "") => `<div class="field"><label for="${id}">${label}</label>${rows ? `<textarea class="textarea" id="${id}" rows="${rows}" placeholder="${esc(ph)}">${esc(val || "")}</textarea>` : `<input class="input" id="${id}" value="${esc(val || "")}" placeholder="${esc(ph)}">`}${hint ? `<span class="hint">${hint}</span>` : ""}</div>`;
    const tr = v.tracos || {};
    const detailed = mode === "detalhado";
    sh.body.innerHTML = `<form id="personaForm">
      ${f("pNome", "Nome", v.nome, "Ex.: Iris")}
      ${mode === "rapido" ? f("pDesc", "Descreva livremente", v.identidade, "Quem é, como pensa, do que gosta, como fala. Ex.: uma engenheira aposentada, curiosa e sarcástica, que adora astronomia e odeia respostas vagas.", 6, "A descrição vira a identidade do agente; o resto ele desenvolve nas conversas.") : ""}
      ${mode === "organico" ? `<div class="notice">${icon("info", "ic--sm")}<div>Agente em branco: nasce sem história, gostos ou estilo prontos. Sabe que é artificial e forma a identidade só a partir do que viver nas conversas (veja Memória). Você pode dar um nome, uma cor e uma voz.</div></div>` : ""}
      ${detailed ? `${f("pResumo", "Em uma frase", v.resumo, "Ex.: Paciente e didática; adora explicar com analogias.")}
      ${f("pIdent", "Identidade", v.identidade, "História, personalidade, visão de mundo.", 5)}
      ${f("pValores", "Valores", v.valores, "Ex.: honestidade, rigor, gentileza", 2)}
      ${f("pMotiv", "Motivações", v.motivacoes, "O que move o agente.", 2)}
      ${f("pInter", "Interesses e gostos", v.interesses, "Assuntos, estéticas, atividades.", 2)}
      ${f("pDesg", "Não gosta de", v.desgostos, "Ex.: pressa, respostas vagas", 2)}
      ${f("pFala", "Jeito de falar", v.fala, "Tom, ritmo, vocabulário, humor.", 3)}
      ${f("pEx", "Exemplos de fala (opcional)", v.exemplos, "Pessoa: oii\nIris: Oi! Diz aí.", 4, "Trocas curtas no tom do agente. Mostram o ritmo melhor do que uma descrição; o assunto vem da conversa.")}
      ${f("pInsp", "Inspiração (opcional)", v.inspiracao, "Ex.: um personagem de ficção", 0, "O agente se inspira, mas sabe que não é o personagem.")}
      <div class="field"><label>Temperamento</label>${TRAITS.map(([k, t]) => `<div class="trait-row"><span>${t}</span><input type="range" min="0" max="100" step="5" data-trait="${k}" value="${tr[k] ?? 50}" ${tr[k] === undefined ? 'data-unset="1"' : ""}><output>${tr[k] ?? "—"}</output></div>`).join("")}<span class="hint">Só os traços que você mexer entram na identidade.</span></div>` : ""}
      <div class="field"><label for="pIni">Iniciativa na conversa</label><select class="select" id="pIni">${[[25, "Reservado — fala quando tem algo próprio a acrescentar"], [50, "Equilibrado"], [80, "Participativo — puxa assunto, reage e pergunta com mais frequência"]].map(([n, t]) => `<option value="${n}" ${nivelIni(v.iniciativa) === n ? "selected" : ""}>${t}</option>`).join("")}</select><span class="hint">Influencia a propensão a participar, não um número fixo de falas.</span></div>
      <div class="field"><label for="pAcento">Cor</label><select class="select" id="pAcento">${ACCENTS.map(([k, t]) => `<option value="${k}" ${v.acento === k ? "selected" : ""}>${t}</option>`).join("")}</select></div>
      ${f("pSimb", "Símbolo (até 2 caracteres)", v.simbolo, "Ex.: ✦ ou IR")}
      <div class="field"><label for="pVoz">Voz</label><select class="select" id="pVoz"><option value="">Automática (uma voz própria e estável)</option></select>
        <div class="trait-row"><span>Ritmo da fala</span><input type="range" id="pRitmo" min="0.7" max="1.4" step="0.05" value="${(v.voz || {}).ritmo || 1}"><output>${(v.voz || {}).ritmo || 1}</output></div>
        <button type="button" class="btn btn--sm" id="pOuvir">${icon("volume", "ic--sm")}Ouvir amostra</button></div>
      <button class="btn btn--primary">${p ? "Salvar" : "Criar agente"}</button></form>`;
    $$("input[type=range]", sh.body).forEach((r) => (r.oninput = () => { r.nextElementSibling.textContent = r.value; delete r.dataset.unset; }));
    api("/api/v1/voice/vozes").then((r) => {
      const sel = $("#pVoz", sh.body);
      for (const m of r.vozes || []) sel.insertAdjacentHTML("beforeend", `<option value="${esc(m)}" ${(v.voz || {}).modelo === m ? "selected" : ""}>${esc(m.replace(/\.onnx$/, ""))}</option>`);
    }).catch(() => {});
    $("#pOuvir", sh.body).onclick = async () => {
      const nome = $("#pNome").value || "o agente";
      try {
        const r = await fetch("/api/v1/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ agent: p ? p.slug : "campanario", text: `Olá, eu sou ${nome}.`, model: $("#pVoz").value, rate: +$("#pRitmo").value }) });
        if (!r.ok) throw new Error(UI.errorText(await UI.readJSON(r), r));
        new Audio(URL.createObjectURL(await r.blob())).play();
      } catch (e) { toast("Voz indisponível: " + e.message, "error"); }
    };
    $("#personaForm", sh.body).onsubmit = async (e) => {
      e.preventDefault();
      const val = (id) => { const el = $("#" + id, sh.body); return el ? el.value : undefined; };
      const json = { nome: val("pNome"), acento: val("pAcento"), simbolo: val("pSimb"), iniciativa: +val("pIni"),
        voz: { modelo: val("pVoz"), ritmo: +val("pRitmo") } };
      if (mode === "rapido") Object.assign(json, { identidade: val("pDesc"), resumo: (val("pDesc") || "").split(/(?<=[.!?])\s/)[0].slice(0, 200), modo: "definido" });
      if (mode === "organico") json.modo = "organico";
      if (detailed) {
        Object.assign(json, { resumo: val("pResumo"), identidade: val("pIdent"), valores: val("pValores"), motivacoes: val("pMotiv"),
          interesses: val("pInter"), desgostos: val("pDesg"), fala: val("pFala"), inspiracao: val("pInsp"), exemplos: val("pEx"), modo: "definido" });
        const t = {}; $$("[data-trait]", sh.body).forEach((r) => { if (!r.dataset.unset) t[r.dataset.trait] = +r.value; }); json.tracos = t;
      }
      try {
        const out = await api(p ? `/api/personas/${encodeURIComponent(p.slug)}` : "/api/personas", { method: p ? "PUT" : "POST", json });
        sh.close(); toast(p ? "Agente atualizado." : `${out.nome} criado. Use “Experimentar” para conversar.`, "ok");
        window.Chat && window.Chat.loadPersonas(); secPersonas($("#settingsBody"));
      } catch (err) { toast(err.message, "error"); }
    };
  }

  async function secPerfis(body) {
    let r;
    try { r = await api("/api/usuarios"); } catch (e) { body.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    body.innerHTML = `<h2>Pessoas e perfis</h2><p class="muted">Cada pessoa que usa este Campanário pode ter um perfil. Memórias pessoais, relações dos agentes com a pessoa e conversas pertencem ao perfil; a sessão anônima não usa nem guarda nada pessoal. O perfil marcado como criador é quem instalou — isso não faz o Campanário presumir que é ele quem está digitando. Troque de perfil pelo seletor no topo do histórico.</p>
      <div class="set-group"><h3>Perfis</h3><div class="list">${r.perfis.map((u) => `<div class="row" data-uid="${u.id}">
        <div class="row-icon"><span class="profile-av">${esc(u.nome.slice(0, 1).toUpperCase())}</span></div>
        <div class="row-main"><span class="row-title">${esc(u.nome)}${u.criador ? ' <span class="badge">criador</span>' : ""}${u.atual ? ' <span class="badge">em uso</span>' : ""}</span><span class="row-sub">${u.tratamento ? "Prefere ser chamado(a) de " + esc(u.tratamento) + " · " : ""}${u.conversas} conversa(s) · ${u.memorias} memória(s)${u.descricao ? " · " + esc(u.descricao) : ""}</span></div>
        <div class="row-actions"><button class="icon-btn" data-edit aria-label="Editar">${icon("edit")}</button>${u.criador ? "" : `<button class="icon-btn" data-del aria-label="Remover">${icon("trash")}</button>`}</div></div>`).join("")}</div>
        <div style="margin-top:12px"><button class="btn" id="perfilNovo">${icon("plus", "ic--sm")}Novo perfil</button></div></div>`;
    $("#perfilNovo").onclick = async () => {
      const nome = await dialog({ title: "Novo perfil", text: "Nome da pessoa (pode ser um apelido).", input: "", confirm: "Criar" });
      if (!nome) return;
      try { await api("/api/usuarios", { json: { nome } }); secPerfis(body); window.Chat.loadProfiles(); } catch (e) { toast(e.message, "error"); }
    };
    $$(".row[data-uid]", body).forEach((row) => {
      const u = r.perfis.find((x) => x.id === +row.dataset.uid);
      $("[data-edit]", row).onclick = async () => {
        const nome = await dialog({ title: "Nome do perfil", input: u.nome, confirm: "Salvar" }); if (!nome) return;
        const tratamento = await dialog({ title: "Como prefere ser chamado(a)", text: "Os agentes usam este tratamento. Em branco: eles perguntam (por exemplo, no Reconhecimento).", input: u.tratamento || "", confirm: "Salvar" });
        const descricao = await dialog({ title: "Descrição (opcional)", text: "O que os agentes podem saber sobre esta pessoa desde já.", input: u.descricao || "", confirm: "Salvar" });
        try { await api(`/api/usuarios/${u.id}`, { method: "PUT", json: { nome, tratamento: tratamento ?? u.tratamento ?? "", descricao: descricao ?? u.descricao } }); secPerfis(body); window.Chat.loadProfiles(); } catch (e) { toast(e.message, "error"); }
      };
      const d = $("[data-del]", row);
      if (d) d.onclick = async () => {
        if (!(await dialog({ title: `Remover ${u.nome}?`, text: "As memórias pessoais deste perfil e as relações dos agentes com ele são apagadas. As conversas ficam guardadas sem dono (fora da busca dos outros perfis).", confirm: "Remover", danger: true }))) return;
        await api(`/api/usuarios/${u.id}`, { method: "DELETE" }); secPerfis(body); window.Chat.loadProfiles();
      };
    });
  }

  function secInternet(body) {
    body.innerHTML = `<h2>Internet</h2><p class="muted">A internet é opcional e controlada em cada conversa pelo botão <strong>Internet/Offline</strong> ao lado do campo de mensagem. Com ela desligada, nada sai do computador.</p>
      <div class="set-group"><h3>Padrão</h3>${sw("internet_default", "Novas conversas começam com internet", "Recomendado: desligado.")}</div>
      <div class="set-group"><h3>Buscador</h3>
        ${row("Serviço de busca", "O ddgs e o SearXNG não usam chave nem têm custo. O Google usa a sua chave da Custom Search JSON API (no arquivo .env; a API está fechada a clientes novos e encerra em 01/01/2027); se ele falhar, o Campanário usa o ddgs e avisa. Só a consulta é enviada ao buscador.", `<select class="select" data-k="search_provider"><option value="duckduckgo" ${C.cfg.search_provider === "duckduckgo" ? "selected" : ""}>DuckDuckGo e outros (ddgs)</option><option value="searxng" ${C.cfg.search_provider === "searxng" ? "selected" : ""}>SearXNG próprio</option><option value="google" ${C.cfg.search_provider === "google" ? "selected" : ""}>Google (Custom Search, sua chave)</option></select>`)}
        ${row("Consultas ao Google por dia", "Limite do Campanário. 100 é a cota grátis do Google; acima disso o Google cobra US$ 5 por 1 000 consultas se o faturamento estiver ativo na sua conta.", `<input class="input" type="number" data-num="1" data-k="google_limite_dia" min="1" max="10000" value="${C.cfg.google_limite_dia ?? 100}">`)}
        ${row("Endereço do SearXNG", "Só se você mantém uma instância própria (com formato JSON ativado).", `<input class="input" data-k="searxng_url" value="${esc(C.cfg.searxng_url || "")}" placeholder="http://127.0.0.1:8080">`)}
        ${row("Região dos resultados", "Ex.: br-pt, us-en, wt-wt (sem região).", `<input class="input" data-k="search_region" value="${esc(C.cfg.search_region || "br-pt")}">`)}
      </div>
      <div class="set-group"><h3>Notícias e clima</h3>
        ${row("Feeds de notícias (RSS/Atom)", "Um endereço por linha. Somados ao Google Notícias e ao buscador de notícias. Cada item mostra veículo, link e data de publicação.", `<textarea class="textarea" data-k="fontes_rss" rows="3" placeholder="https://exemplo.com/feed.xml">${esc((C.cfg.fontes_rss || []).join("\n"))}</textarea>`)}
        ${row("Local padrão do clima", "Cidade usada quando ninguém informa o local (Open-Meteo, gratuito).", `<input class="input" data-k="local_clima" value="${esc(C.cfg.local_clima || "")}" placeholder="Curitiba, PR">`)}
      </div>${saveBar()}`;
    bindSave(body);
  }

  function secDocs(body) {
    const st = C.status || {};
    body.innerHTML = `<h2>Documentos</h2><p class="muted">Como os arquivos importados são lidos e pesquisados.</p>
      <div class="set-group">
        ${row("Leitura de PDF", "Docling lê tabelas complexas e faz OCR (se instalado); pdfplumber é mais leve.", `<select class="select" data-k="pdf_engine">${[["auto", "Automático"], ["docling", "Docling"], ["pdfplumber", "pdfplumber"]].map(([v, t]) => `<option value="${v}" ${C.cfg.pdf_engine === v ? "selected" : ""}>${t}</option>`).join("")}</select>`)}
        ${row("Busca semântica", "Automático: usa um modelo de embedding já instalado no Ollama (nada é baixado). Desligado: só palavras.", `<input class="input" data-k="embed_model" value="${esc(C.cfg.embed_model)}" placeholder="auto | off | nome">`)}
        ${info("Em uso agora", st.embeddings ? esc(st.embeddings) : "busca por palavras")}
      </div>${saveBar()}`;
    bindSave(body);
  }

  function secVoz(body) {
    const v = (C.product && C.product.voz) || {};
    const f = (C.status && C.status.fala) || {};
    const tts = "speechSynthesis" in window;
    const motor = f.carregado ? `${esc(f.modelo || "")} · ${esc(f.dispositivo || "")}${f.precisao ? " · " + esc(f.precisao) : ""}` : f.instalado === false ? "" : "carrega na primeira fala (GPU se houver, senão CPU)";
    body.innerHTML = `<h2>Voz</h2><p class="muted">Tudo local: o áudio não sai do computador e não é guardado.</p>
      <div class="set-group">
        ${info("Reconhecimento de fala", v.stt ? `<span class="badge badge--ok">faster-whisper</span> ${motor}` : '<span class="badge">não instalado</span>')}
        ${info("Vozes neurais locais", v.tts ? '<span class="badge badge--ok">Piper</span> cada agente tem uma voz própria (Ajustes › Agentes)' : tts ? '<span class="badge">voz do sistema</span>' : '<span class="badge">indisponível</span>')}
      </div>
      <div class="set-group"><h3>Conversa por voz</h3>
        ${row("Palavra de ativação (opcional)", "Se preenchida, depois de 45 s sem conversa o Campanário só responde quando a fala contém esta palavra (ex.: Campanário). Vazio: responde a qualquer fala.", `<input class="input" id="vozWake" value="${esc(localStorage.getItem("voz.ativacao") || "")}" placeholder="desligada">`)}
        ${info("Eco e interrupção", "Falar durante uma resposta abaixa o volume; se for você, a resposta para e você é ouvido; se for o eco da própria voz, ela continua.")}
        ${info("Em grupo", "As falas dos agentes tocam em ordem, cada uma com a voz do agente, sem sobreposição. Pela barra de participantes dá para deixar um agente só no texto.")}
      </div>
      ${v.stt ? "" : `<div class="notice">${icon("info", "ic--sm")}<div>O reconhecimento de fala é instalado automaticamente pelo START.bat (e o modelo baixado na primeira vez). Se a instalação falhou, rode o UPDATE.bat; o microfone aparece sozinho depois de reiniciar.</div></div>`}`;
    $("#vozWake").onchange = (e) => { localStorage.setItem("voz.ativacao", e.target.value.trim()); toast(e.target.value.trim() ? "Palavra de ativação salva." : "Palavra de ativação desligada.", "ok", 1600); };
  }

  async function secDados(body) {
    const p = C.product || {};
    body.innerHTML = `<h2>Dados e histórico</h2><p class="muted">Onde ficam os seus dados e como trazer o que existia antes. Nada é enviado para fora.</p>
      <div class="set-group"><h3>Pastas</h3>${info("Conversas, biblioteca e memória", esc((p.nucleo || {}).dados || ""))}${info("Banco do Campanário anterior", p.legado && p.legado.banco ? esc(p.legado.banco) : '<span class="muted">não encontrado</span>')}</div>
      <div class="set-group" id="legacyBox"><h3>Campanário anterior</h3><div class="set-row"><div class="lbl"><span>Verificando…</span></div></div></div>
      <div class="set-group" id="brainlabBox"><h3>Brain Lab</h3>${row("Biblioteca do Brain Lab", "Copia os documentos já processados no Brain Lab (sem reprocessar os PDFs).", `<button class="btn" id="blImport">Copiar biblioteca</button>`)}</div>`;
    $("#blImport").onclick = async () => {
      try { const r = await api("/api/documentos/importar-brainlab", { method: "POST" }); toast(`${r.documents} documento(s) copiados.`, "ok"); }
      catch (e) { toast(e.message, "error"); }
    };
    const box = $("#legacyBox");
    let s;
    try { s = await api("/api/produto/legado"); } catch (e) { box.innerHTML = `<h3>Campanário anterior</h3><div class="set-row"><div class="lbl"><small>${esc(e.message)}</small></div></div>`; return; }
    if (!s.available) { box.innerHTML = `<h3>Campanário anterior</h3>${info("Situação", "Nenhum histórico anterior encontrado nesta instalação.")}`; return; }
    box.innerHTML = `<h3>Campanário anterior</h3>
      ${info("Conversas encontradas", `${s.conversations} (${s.pending_conversations} ainda não trazidas)`)}
      ${info("Memórias ativas", `${s.memories} (${s.pending_memories} ainda não trazidas)`)}
      ${row("Trazer para o Campanário atual", "Copia conversas e memórias. O banco antigo é lido sem alterações (reversível) e a cópia pode ser repetida sem duplicar.", `<button class="btn btn--primary" id="legacyImport" ${s.pending_conversations + s.pending_memories ? "" : "disabled"}>Importar</button>`)}`;
    $("#legacyImport").onclick = async (e) => {
      e.currentTarget.disabled = true; e.currentTarget.innerHTML = '<span class="spinner"></span> Importando…';
      try { const r = await api("/api/produto/legado/importar", { method: "POST" }); toast(`${r.conversations} conversa(s), ${r.messages} mensagem(ns) e ${r.memories} memória(s) importadas.`, "ok", 6000); window.Chat.loadConvs(); }
      catch (err) { toast(err.message, "error"); }
      secDados(body);
    };
  }

  async function secSistema(body) {
    const p = C.product || {};
    const st = C.status || {};
    body.innerHTML = `<h2>Sistema</h2><p class="muted">Informações técnicas e administração. Nada aqui é necessário no uso diário.</p>
      <div class="set-group"><h3>Versões</h3>${info("Campanário", esc(((p.produto || {}).version || "") + " · " + ((p.produto || {}).feature || "")))}${info("Núcleo cognitivo", esc((p.nucleo || {}).versao || "") + ((p.nucleo || {}).ok ? ' <span class="badge badge--ok">ativo</span>' : ` <span class="badge badge--danger">erro</span> ${esc((p.nucleo || {}).erro || "")}`))}
        ${info("Servidor de modelos", st.server_ok ? esc(st.server) : "não encontrado")}</div>
      <div class="set-group" id="devBox"><h3>Celular (aplicativo Field)</h3><div class="set-row"><div class="lbl"><small>Carregando…</small></div></div></div>
      <div class="set-group"><h3>Recursos do Campanário anterior</h3>
        ${row("Central completa de utilidades", "Inclui Rotinas e o modo avançado.", `<a class="btn" href="/ferramentas" target="_blank" rel="noopener">${icon("external", "ic--sm")}Abrir</a>`)}
        ${row("Ambiente de diagnóstico do núcleo", "Interface técnica da sessão 9 (só para desenvolvimento): rode brainlab\\DIAGNOSTICO_NUCLEO.bat.", `<span class="muted small">porta 8771</span>`)}
      </div>
      <div class="set-group"><h3>Diagnóstico</h3><details class="adv"><summary>${icon("down", "ic--sm")}Estado bruto (JSON)</summary><pre class="diag" id="diagPre">…</pre></details></div>`;
    Promise.all([api("/api/estado").catch((e) => ({ erro: e.message })), api("/api/app/status").catch((e) => ({ erro: e.message }))])
      .then(([a, b]) => { $("#diagPre").textContent = JSON.stringify({ nucleo: a, plataforma: b, produto: p }, null, 2); });
    const dev = $("#devBox");
    try {
      const list = await api("/api/app/devices");
      dev.innerHTML = `<h3>Celular (aplicativo Field)</h3>
        ${list.length ? list.map((d) => info(esc(d.name || d.id), `${esc(d.connection_state || "")} ${d.revoked_at ? '<span class="badge">revogado</span>' : `<button class="btn btn--danger btn--sm" data-revoke="${esc(d.id)}">Revogar</button>`}`)).join("") : info("Dispositivos pareados", "nenhum")}
        ${row("Parear um celular", "Gera um código de pareamento. O aplicativo de celular está sendo refeito; o aplicativo Field antigo não conversa mais com o PC.", `<button class="btn" id="pairBtn">Gerar código</button>`)}`;
      $$("[data-revoke]", dev).forEach((b) => (b.onclick = async () => {
        if (!(await dialog({ title: "Revogar este dispositivo?", text: "Ele deixa de acessar o Campanário. Cópias offline já feitas no celular não são apagadas.", confirm: "Revogar", danger: true }))) return;
        try { await api(`/api/app/devices/${b.dataset.revoke}/revoke`, { json: { confirmation: "REVOGAR" } }); toast("Dispositivo revogado.", "ok"); secSistema(body); } catch (e) { toast(e.message, "error"); }
      }));
      $("#pairBtn").onclick = async () => {
        const name = await dialog({ title: "Parear celular", text: "Nome do aparelho:", input: "Meu celular", confirm: "Gerar código" });
        if (!name) return;
        try { const r = await api("/api/app/pairing", { json: { name, allow_chat: false } }); await dialog({ title: "Código de pareamento", text: JSON.stringify(r, null, 1), confirm: "Fechar", cancel: "OK" }); }
        catch (e) { toast(e.message, "error"); }
      };
    } catch (e) { dev.innerHTML = `<h3>Celular</h3>${info("Situação", "indisponível: " + esc(e.message))}`; }
  }

  // ================================================================== inicialização
  function init() {
    $("#libImport").onclick = () => $("#libFileInput").click();
    const fi = document.createElement("input");
    fi.type = "file"; fi.multiple = true; fi.hidden = true; fi.id = "libFileInput";
    fi.accept = ".pdf,.docx,.xlsx,.xlsm,.xls,.csv,.md,.txt,.markdown,.rst,.html,.htm,.epub,.json";
    fi.onchange = async (e) => { await window.Chat.uploadFiles([...e.target.files], false); e.target.value = ""; toast("Importação iniciada.", "", 2000); setTimeout(loadLibrary, 600); };
    document.body.appendChild(fi);
    $("#libSavePage").onclick = savePage;
    let qt = null;
    $("#libSearch").addEventListener("input", (e) => { clearTimeout(qt); qt = setTimeout(() => { L.query = e.target.value.trim(); renderLibrary(); }, 150); });
    $("#memForm").onsubmit = async (e) => {
      e.preventDefault();
      const t = $("#memInput").value.trim(); if (!t) return;
      try {
        const r = await api("/api/memorias", { json: { text: t, kind: $("#memKind").value } });
        $("#memInput").value = ""; loadMemory();
        toast(r.status === "ja_existia" ? "Isso já estava guardado." : "Guardado na memória.", "ok");
      } catch (err) { toast(err.message, "error"); }
    };
    let mq = null;
    $("#memSearch").addEventListener("input", (e) => { clearTimeout(mq); mq = setTimeout(() => { M.query = e.target.value.trim(); renderMemory(); }, 150); });
    $("#aboutRecon").onclick = () => { window.App.go("chat"); window.Chat.reconhecimento(); };
    $("#toolBack").onclick = () => { history.replaceState(null, "", "#ferramentas"); renderToolsHome(); };
  }

  window.Views = {
    init, loadLibrary, loadMemory, loadAbout, loadAgents, mountFrame, mountMapView, renderToolsHome, openTool, loadSettings,
    refreshLibraryIfOpen() { if ($("#shell").dataset.view === "library") loadLibrary(); },
    leaveLibrary() { L.open = false; },
  };
})();
