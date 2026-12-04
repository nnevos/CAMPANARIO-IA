// Campanário · navegação entre ambientes, estado do sistema e inicialização.
"use strict";
(function () {
  const { $, $$, api, esc, icon, sigil, toast } = UI;
  // Sessão 15: Ambiente (Conversas, Agentes, Conhecimento, Sobre você) · Atividades (Tarefas, Rotinas, Navegação,
  // Arquivos) · Sistema (Novidades, Configurações). "memory" é subpágina do Conhecimento; "tools" só hospeda recursos
  // antigos abertos a partir das Configurações (emergência, backups, histórico de operações).
  const VIEWS = { chat: "conversas", agents: "agentes", library: "conhecimento", memory: "memoria", about: "sobre",
    tasks: "tarefas", routines: "rotinas", map: "navegacao", files: "arquivos", news: "novidades", tools: "ferramentas",
    settings: "configuracoes" };
  const FROM_HASH = { ...Object.fromEntries(Object.entries(VIEWS).map(([k, v]) => [v, k])), biblioteca: "library", ajustes: "settings" };
  const RAIL_OF = { memory: "library", tools: "settings" };

  function go(view, section) {
    if (view === "settings" && section === "personas") { view = "agents"; section = undefined; }
    if (view === "tools" && ({ mapa: "map", arquivos: "files", tarefas: "tasks" })[section]) { view = { mapa: "map", arquivos: "files", tarefas: "tasks" }[section]; section = undefined; }
    if (!VIEWS[view]) view = "chat";
    const shell = $("#shell");
    const prev = shell.dataset.view;
    shell.dataset.view = view;
    for (const v of Object.keys(VIEWS)) $(`#view-${v}`).hidden = v !== view;
    $$(".rail-item").forEach((b) => b.setAttribute("aria-current", b.dataset.nav === (RAIL_OF[view] || view) ? "page" : "false"));
    if (prev === "library" && view !== "library") Views.leaveLibrary();
    const hash = "#" + VIEWS[view] + (section ? "/" + section : "");
    if (location.hash !== hash && !(view === "chat" && !location.hash)) history.replaceState(null, "", hash);
    if (view === "library") Views.loadLibrary();
    else if (view === "memory") Views.loadMemory();
    else if (view === "about") Views.loadAbout();
    else if (view === "agents") Views.loadAgents();
    else if (view === "tasks") Atividades.loadTasks();
    else if (view === "routines") Atividades.loadRoutines();
    else if (view === "news") Atividades.loadNews();
    else if (view === "map") Views.mountMapView();
    else if (view === "files") Views.mountFrame($("#filesBody"), "arquivos", "Arquivos do computador");
    else if (view === "tools") { if (section) Views.openTool(section); else Views.renderToolsHome(); }
    else if (view === "settings") Views.loadSettings(section);
    else if (view === "chat") setTimeout(() => $("#input").focus(), 0);
  }

  function routeFromHash() {
    const [v, s] = location.hash.replace(/^#/, "").split("/");
    go(FROM_HASH[v] || "chat", s);
  }

  function setActivity(state) {
    $$(".rail-brand .sigil").forEach((e) => (e.dataset.state = state));
    const dot = $("#statusDot");
    if (dot) dot.classList.toggle("dot--busy", state !== "idle");
  }

  const API_VERSION = 17;          // contrato esperado do núcleo (campanario_nucleo/web.py: API_VERSION)
  async function refreshStatus() {
    let st;
    try { st = await api("/api/estado"); } catch (_) { st = { server_ok: false, model_ok: false, model: "?" }; }
    App.status = st;
    if (st.server_ok !== undefined && st.api !== API_VERSION && !App.versionWarned) {
      // Sessão 13: interface nova servida por um servidor antigo ainda aberto (as rotas novas não existem nele).
      App.versionWarned = true;
      banner(`O servidor do Campanário em execução é de uma versão anterior (contrato ${st.api || "antigo"}; esta interface: ${API_VERSION}). Feche todas as janelas do Campanário e abra de novo pelo START.bat — sem isso, integrantes, perfis e outras funções novas não funcionam.`, "danger");
    }
    const ok = st.server_ok && st.model_ok;
    const cls = ok ? "dot--ok" : st.server_ok ? "dot--warn" : "dot--danger";
    for (const d of [$("#statusDot"), $("#modelDot")]) { d.classList.remove("dot--ok", "dot--warn", "dot--danger"); d.classList.add(cls); }
    $("#modelName").textContent = st.model || "sem modelo";
    $("#modelChip").title = ok ? `Modelo em uso: ${st.model}` : st.server_ok ? `${st.model} não está instalado` : "Servidor de modelos não encontrado";
    $("#railStatus").title = ok ? "Sistema pronto" : "Atenção: " + $("#modelChip").title;
    if (window.Atividades) Atividades.setRunning(st.rotinas || []);
    Chat.setStatus(st);
    return st;
  }

  function banner(html, kind) {
    const b = $("#banner");
    b.innerHTML = `<div class="notice ${kind ? "notice--" + kind : ""}">${icon(kind === "danger" ? "alert" : "info", "ic--sm")}<div class="grow">${html}</div><button class="icon-btn icon-btn--sm" data-close aria-label="Fechar">${icon("x")}</button></div>`;
    b.hidden = false;
    $("[data-close]", b).onclick = () => { b.hidden = true; };
    return b;
  }

  async function offerLegacyImport() {
    if (localStorage.getItem("campanario.legado.dispensado")) return;
    let s; try { s = await api("/api/produto/legado"); } catch (_) { return; }
    if (!s.available || !(s.pending_conversations + s.pending_memories)) return;
    const b = banner(`Encontrei ${s.pending_conversations} conversa(s) e ${s.pending_memories} memória(s) do Campanário anterior.
      <a href="#" data-imp>Trazer agora</a> · <a href="#" data-later>Agora não</a> <span class="muted">(também em Ajustes › Dados)</span>`);
    $("[data-later]", b).onclick = (e) => { e.preventDefault(); localStorage.setItem("campanario.legado.dispensado", "1"); b.hidden = true; };
    $("[data-imp]", b).onclick = async (e) => {
      e.preventDefault(); b.hidden = true;
      try { const r = await api("/api/produto/legado/importar", { method: "POST" }); toast(`${r.conversations} conversa(s) e ${r.memories} memória(s) importadas.`, "ok", 6000); Chat.loadConvs(); }
      catch (err) { toast(err.message, "error"); }
    };
  }

  async function init() {
    $$("[data-ic]").forEach((e) => { if (!e.innerHTML) e.innerHTML = icon(e.dataset.ic); });
    $(".rail-brand").innerHTML = sigil(36, "idle");
    $("#boot .boot-mark").innerHTML = sigil(92, "thinking");
    $$("[data-nav]").forEach((b) => (b.onclick = () => go(b.dataset.nav, b.dataset.section)));
    window.addEventListener("hashchange", routeFromHash);
    Chat.init();
    Voz.init();
    Views.init();
    const [cfg, product] = await Promise.all([api("/api/config").catch(() => null), api("/api/produto").catch(() => null)]);
    if (cfg) Chat.S.webDefault = !!cfg.internet_default;
    if (product) {
      Chat.S.product = product;
      Chat.setVoice(product.voz);
      if (product.nucleo && !product.nucleo.ok) banner(`O núcleo cognitivo não carregou: ${esc(product.nucleo.erro || "erro desconhecido")}. Veja Ajustes › Sistema.`, "danger");
    }
    await refreshStatus();
    await Chat.loadConvs();
    Chat.newChat();
    routeFromHash();
    $("#boot").classList.add("done");
    offerLegacyImport();
    setInterval(() => { if (!Chat.S.busy && document.visibilityState === "visible") refreshStatus(); }, 30000);
  }

  window.App = { go, setActivity, refreshStatus, status: null };
  document.addEventListener("DOMContentLoaded", () => init().catch((e) => { $("#boot").classList.add("done"); banner("Falha ao iniciar: " + esc(e.message), "danger"); }));
})();
