// Campanário · Atividades e Sistema (sessão 15): Tarefas, Rotinas, Novidades, Central do Sistema, Atividade.
// Tudo lê e grava dados reais do núcleo (/api/tarefas, /api/rotinas, /api/sistema, /api/atividade) e do produto
// (/api/produto/novidades, /api/produto/migracao). Nada aqui é gerado por IA.
"use strict";
(function () {
  const { $, $$, esc, api, icon, toast, sheet, dialog, fmt } = UI;

  // ================================================================== TAREFAS
  const T = { list: [], agentes: [], filter: "abertas" };
  const GRUPOS = [["atrasada", "Atrasadas"], ["hoje", "Hoje"], ["revisao", "Aguardando sua confirmação"], ["futura", "Próximas"],
    ["sem_prazo", "Sem prazo"], ["concluida", "Concluídas"], ["cancelada", "Canceladas"]];
  const ESTADO = { aberta: "Aberta", em_andamento: "Em andamento", aguardando: "Aguardando", revisao: "Em revisão", concluida: "Concluída", cancelada: "Cancelada" };
  const PRI = { urgente: "tag--warn", alta: "tag--warn", normal: "", baixa: "" };

  async function loadTasks() {
    try { const r = await api("/api/tarefas"); T.list = r.tarefas; T.agentes = r.agentes; } catch (e) { $("#taskList").innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    renderTasks();
    offerMigration();
    loadPlans();
  }

  // ================================================================== PLANOS, PROJETOS, INVESTIGAÇÕES (macrossessão 16)
  // Criados pelos agentes na conversa; aqui a pessoa acompanha, APROVA planos e muda o estado dos projetos.
  const PL_ESTADO = { sugerido: ["Sugerido", "tag--warn"], aprovado: ["Aprovado", ""], em_execucao: ["Em execução", ""], concluido: ["Concluído", ""], interrompido: ["Interrompido", ""] };
  const ET_ICON = { concluida: "✓", em_andamento: "▸", bloqueada: "■", cancelada: "×", pendente: "○" };
  async function loadPlans() {
    const box = $("#planList"); if (!box) return;
    let pl, pj, inv;
    try { [pl, pj, inv] = await Promise.all([api("/api/planos"), api("/api/projetos"), api("/api/investigacoes")]); }
    catch (e) { box.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    const planos = pl.planos, projetos = pj.projetos, invs = inv.investigacoes;
    if (!planos.length && !projetos.length && !invs.length) { box.innerHTML = ""; return; }
    const etapas = (p, pai, nivel) => p.etapas.filter((e) => e.pai === pai).map((e) => `<div class="plan-step${p.prontas.includes(e.id) ? " is-ready" : ""}" style="padding-left:${nivel * 18}px">
        <span class="plan-mark" data-state="${e.estado}" title="${esc(e.estado)}">${ET_ICON[e.estado] || "○"}</span><span class="grow">${esc(e.titulo)}${e.criterio ? ` <span class="muted">· ${esc(e.criterio)}</span>` : ""}${e.evidencia ? ` <span class="muted">· evidência: ${esc(e.evidencia.slice(0, 100))}</span>` : ""}${e.tarefa ? ` <span class="tag">tarefa</span>` : ""}${p.bloqueadas.includes(e.id) && e.depende.length ? ` <span class="tag">aguarda etapa anterior</span>` : ""}</span></div>` + etapas(p, e.id, nivel + 1)).join("");
    const plano = (p) => {
      const pr = p.progresso, pct = pr.total ? Math.round((100 * pr.concluidas) / pr.total) : 0, st = PL_ESTADO[p.estado] || [p.estado, ""];
      const temFolhaLivre = p.etapas.some((e) => !e.tarefa && !["concluida", "cancelada"].includes(e.estado) && !p.etapas.some((x) => x.pai === e.id));
      return `<div class="card plan-card" data-plan="${p.id}"><div class="plan-head"><div class="grow"><div class="row-title" style="white-space:normal">${esc(p.titulo)}</div>
        <div class="row-sub"><span class="tag ${st[1]}">${st[0]}</span>${pr.concluidas}/${pr.total} etapas${p.objetivo ? " · " + esc(p.objetivo.slice(0, 140)) : ""}${p.autor && p.autor.startsWith("agente:") ? " · sugerido por " + esc(p.autor.slice(7)) : ""}</div></div>
        <div class="row-actions">${p.estado === "sugerido" ? `<button class="btn btn--sm btn--primary" data-act="aprovado">${icon("check", "ic--sm")}Aprovar</button>` : ""}
        ${["aprovado", "em_execucao"].includes(p.estado) && temFolhaLivre ? `<button class="btn btn--sm" data-mat>${icon("task", "ic--sm")}Criar tarefas</button>` : ""}
        ${p.estado === "aprovado" ? `<button class="btn btn--sm" data-act="em_execucao">Iniciar</button>` : ""}${["aprovado", "em_execucao"].includes(p.estado) ? `<button class="btn btn--sm" data-act="concluido">Concluir</button><button class="btn btn--sm btn--ghost" data-act="interrompido">Interromper</button>` : ""}</div></div>
        <div class="progress" aria-label="Progresso ${pct}%"><i style="width:${pct}%"></i></div>${p.criterio ? `<p class="muted plan-crit">Concluído quando: ${esc(p.criterio)}</p>` : ""}
        <div class="plan-steps">${etapas(p, null, 0)}</div>
        ${p.revisoes.length > 1 ? `<details class="plan-rev"><summary>Histórico (${p.revisoes.length})</summary>${p.revisoes.map((r) => `<div class="muted">${fmt.datetime(r.quando)} · ${esc(r.autor.replace("agente:", ""))}: ${esc(r.motivo)} (${esc(r.mudanca)})</div>`).join("")}</details>` : ""}</div>`;
    };
    const PJ = { ativo: "Ativo", pausado: "Pausado", concluido: "Concluído", arquivado: "Arquivado" };
    const projeto = (p) => {
      const por = {}; p.itens.forEach((i) => (por[i.tipo] = (por[i.tipo] || 0) + 1));
      return `<div class="row" data-proj="${p.id}"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(p.nome)}</span>
        <span class="row-sub"><span class="tag">${PJ[p.estado] || esc(p.estado)}</span>${[p.descricao && esc(p.descricao.slice(0, 120)), Object.entries(por).map(([k, n]) => `${n} ${esc(k)}`).join(", "), p.conversas.length && `${p.conversas.length} conversa(s)`].filter(Boolean).join(" · ")}</span></div>
        <div class="row-actions"><button class="btn btn--sm" data-view>Ver</button><select class="select" data-state aria-label="Estado do projeto" style="width:auto">${Object.entries(PJ).map(([k, t]) => `<option value="${k}"${k === p.estado ? " selected" : ""}>${t}</option>`).join("")}</select></div></div>`;
    };
    box.innerHTML = (planos.length ? `<div class="eyebrow tool-section">Planos</div><p class="muted">Os agentes sugerem; só você aprova. As etapas ligadas a tarefas seguem o estado da tarefa.</p>${planos.map(plano).join("")}` : "")
      + (projetos.length ? `<div class="eyebrow tool-section">Projetos</div><div class="list">${projetos.map(projeto).join("")}</div>` : "")
      + (invs.length ? `<div class="eyebrow tool-section">Investigações</div><div class="list">${invs.map((i) => `<div class="row" data-inv="${i.id}"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(i.pergunta)}</span><span class="row-sub"><span class="tag">${esc(i.estado)}</span>escopo ${esc(i.escopo)}${i.conclusao ? " · " + esc(i.conclusao.slice(0, 140)) : ""}</span></div><div class="row-actions"><button class="btn btn--sm" data-view>Ver</button></div></div>`).join("")}</div>` : "");
    $$("[data-plan]", box).forEach((c) => {
      const id = +c.dataset.plan;
      $$("[data-act]", c).forEach((b) => (b.onclick = () => planPut(id, { estado: b.dataset.act })));
      const m = $("[data-mat]", c); if (m) m.onclick = () => planPut(id, { materializar: true });
    });
    $$("[data-proj]", box).forEach((r) => {
      const id = +r.dataset.proj;
      $("[data-state]", r).onchange = async (e) => { try { await api(`/api/projetos/${id}`, { method: "PUT", json: { estado: e.target.value } }); toast("Estado do projeto atualizado.", "ok"); loadPlans(); } catch (err) { toast(err.message, "error"); } };
      $("[data-view]", r).onclick = async () => { try { const d = await api(`/api/projetos/${id}`); sheet(d.nome, { wide: true }).body.innerHTML = `<pre class="plan-pre">${esc(d.resumo)}</pre>`; } catch (err) { toast(err.message, "error"); } };
    });
    $$("[data-inv]", box).forEach((r) => {
      const i = invs.find((x) => x.id === +r.dataset.inv);
      $("[data-view]", r).onclick = () => (sheet("Investigação", { wide: true }).body.innerHTML = `<pre class="plan-pre">${esc(i.detalhes)}</pre>`);
    });
  }
  async function planPut(id, json) {
    try { const r = await api(`/api/planos/${id}`, { method: "PUT", json }); if (r.tarefas_criadas) toast(`${r.tarefas_criadas} tarefa(s) criada(s) a partir do plano.`, "ok"); loadTasks(); }
    catch (e) { toast(e.message, "error"); }
  }
  async function offerMigration() {
    const box = $("#taskMigr");
    let m; try { m = await api("/api/produto/migracao"); } catch (_) { box.innerHTML = ""; return; }
    if (!m.disponivel || !(m.notas + m.tarefas)) { box.innerHTML = ""; return; }
    box.innerHTML = `<div class="notice">${icon("info", "ic--sm")}<div class="grow">As ferramentas antigas têm ${m.tarefas} tarefa(s) e ${m.notas} nota(s) ainda não trazidas. As tarefas vêm para cá e as notas vão para Conhecimento; os originais não são apagados.</div><button class="btn btn--sm" id="migrGo">Trazer agora</button></div>`;
    $("#migrGo").onclick = async () => {
      try { const r = await api("/api/produto/migracao", { method: "POST" }); toast(`${r.tarefas} tarefa(s) e ${r.notas} nota(s) trazidas.`, "ok"); loadTasks(); } catch (e) { toast(e.message, "error"); }
    };
  }
  function renderTasks() {
    const abertas = (t) => !["concluida", "cancelada"].includes(t.estado);
    const counts = { abertas: T.list.filter(abertas).length, todas: T.list.length, delegadas: T.list.filter((t) => t.responsavel && abertas(t)).length };
    $("#taskFilter").innerHTML = [["abertas", "Abertas"], ["delegadas", "Com agentes"], ["todas", "Todas"]].map(([k, t]) => `<button type="button" data-f="${k}" aria-pressed="${T.filter === k}">${t}<span class="count">${counts[k]}</span></button>`).join("");
    $$("#taskFilter [data-f]").forEach((b) => (b.onclick = () => { T.filter = b.dataset.f; renderTasks(); }));
    const sel = T.list.filter((t) => T.filter === "todas" || (abertas(t) && (T.filter === "abertas" || t.responsavel)));
    const box = $("#taskList");
    if (!sel.length) { box.innerHTML = `<div class="empty">${icon("task", "ic--lg")}<h3>Nada por aqui</h3><p>Crie uma tarefa acima ou peça a um agente na conversa.</p></div>`; return; }
    const filhos = (id) => sel.filter((x) => x.pai === id);
    const nome = (r) => (T.agentes.find((a) => "agente:" + a.slug === r) || {}).nome || r.replace("agente:", "");
    const row = (t, sub) => `<div class="row${sub ? " row--sub" : ""}" data-task="${t.id}">
      <label class="task-check" title="${t.estado === "concluida" ? "Reabrir" : "Concluir"}"><input type="checkbox" data-done ${t.estado === "concluida" ? "checked" : ""}><span></span></label>
      <div class="row-main"><span class="row-title" style="white-space:normal">${esc(t.titulo)}</span>
        <span class="row-sub"><span class="tag ${t.estado === "revisao" ? "tag--warn" : ""}">${ESTADO[t.estado] || t.estado}</span>${t.prioridade !== "normal" ? `<span class="tag ${PRI[t.prioridade]}">${t.prioridade}</span>` : ""}
        ${[t.prazo && "prazo " + t.prazo.split("-").reverse().join("/"), t.projeto && "projeto " + esc(t.projeto), t.responsavel && "com " + esc(nome(t.responsavel)), t.origem && t.origem.startsWith("agente:") && "criada por " + esc(nome(t.origem)), t.evidencia && "evidência: " + esc(t.evidencia.slice(0, 120))].filter(Boolean).join(" · ")}</span></div>
      <div class="row-actions">${t.estado === "revisao" ? `<button class="btn btn--sm" data-confirm>${icon("check", "ic--sm")}Confirmar</button>` : ""}<button class="icon-btn" data-edit aria-label="Editar">${icon("edit")}</button><button class="icon-btn" data-del aria-label="Apagar">${icon("trash")}</button></div></div>`;
    box.innerHTML = GRUPOS.map(([g, label]) => {
      const raiz = sel.filter((t) => t.grupo === g && !(t.pai && sel.some((x) => x.id === t.pai)));
      return raiz.length ? `<div class="eyebrow tool-section">${label}</div><div class="list">${raiz.map((t) => row(t) + filhos(t.id).map((f) => row(f, true)).join("")).join("")}</div>` : "";
    }).join("");
    $$(".row[data-task]", box).forEach((r) => {
      const t = T.list.find((x) => x.id === +r.dataset.task);
      $("[data-done]", r).onchange = (e) => upd(t.id, { estado: e.target.checked ? "concluida" : "aberta" });
      const c = $("[data-confirm]", r); if (c) c.onclick = () => upd(t.id, { estado: "concluida" });
      $("[data-edit]", r).onclick = () => taskSheet(t);
      $("[data-del]", r).onclick = async () => {
        if (!(await dialog({ title: "Apagar tarefa?", text: "Subtarefas também são apagadas.", confirm: "Apagar", danger: true }))) return;
        await api(`/api/tarefas/${t.id}`, { method: "DELETE" }); loadTasks();
      };
    });
  }
  async function upd(id, json) { try { await api(`/api/tarefas/${id}`, { method: "PUT", json }); loadTasks(); } catch (e) { toast(e.message, "error"); } }
  function taskSheet(t) {
    const sh = sheet(t ? "Editar tarefa" : "Nova tarefa");
    const v = t || { titulo: "", descricao: "", projeto: "", prioridade: "normal", prazo: "", estado: "aberta", pai: null, responsavel: "" };
    const opt = (list, cur) => list.map(([k, l]) => `<option value="${esc(k)}" ${k === cur ? "selected" : ""}>${esc(l)}</option>`).join("");
    sh.body.innerHTML = `<div class="field"><label for="tTit">Título</label><input class="input" id="tTit" value="${esc(v.titulo)}"></div>
      <div class="field"><label for="tDesc">Descrição</label><textarea class="textarea" id="tDesc" rows="3">${esc(v.descricao || "")}</textarea></div>
      <div class="field"><label for="tEst">Estado</label><select class="select" id="tEst">${opt(Object.entries(ESTADO), v.estado)}</select></div>
      <div class="field"><label for="tPri">Prioridade</label><select class="select" id="tPri">${opt([["baixa", "Baixa"], ["normal", "Normal"], ["alta", "Alta"], ["urgente", "Urgente"]], v.prioridade)}</select></div>
      <div class="field"><label for="tPrazo">Prazo</label><input class="input" id="tPrazo" type="date" value="${esc(v.prazo || "")}"></div>
      <div class="field"><label for="tProj">Projeto</label><input class="input" id="tProj" value="${esc(v.projeto || "")}"></div>
      <div class="field"><label for="tPai">Subtarefa de</label><select class="select" id="tPai"><option value="">— nenhuma —</option>${opt(T.list.filter((x) => !t || x.id !== t.id).map((x) => [String(x.id), x.titulo]), v.pai ? String(v.pai) : "")}</select></div>
      <div class="field"><label for="tResp">Responsável</label><select class="select" id="tResp"><option value="">Você</option>${opt(T.agentes.map((a) => ["agente:" + a.slug, a.nome]), v.responsavel)}</select><span class="hint">Delegar a um agente não dá a ele permissões novas; ele só pode marcar “em revisão”.</span></div>`;
    sh.foot.hidden = false;
    sh.foot.innerHTML = `${t ? `<button class="btn btn--ghost" data-hist>${icon("history", "ic--sm")}Histórico</button>` : ""}<span class="grow"></span><button class="btn btn--primary" data-ok>Salvar</button>`;
    $("[data-ok]", sh.foot).onclick = async () => {
      const json = { titulo: $("#tTit").value, descricao: $("#tDesc").value, estado: $("#tEst").value, prioridade: $("#tPri").value,
        prazo: $("#tPrazo").value, projeto: $("#tProj").value, responsavel: $("#tResp").value, pai: $("#tPai").value ? +$("#tPai").value : null };
      try { await api(t ? `/api/tarefas/${t.id}` : "/api/tarefas", { method: t ? "PUT" : "POST", json }); sh.close(); loadTasks(); } catch (e) { toast(e.message, "error"); }
    };
    const h = $("[data-hist]", sh.foot);
    if (h) h.onclick = async () => {
      const hist = await api(`/api/tarefas/${t.id}/historico`);
      const s2 = sheet("Histórico da tarefa");
      s2.body.innerHTML = `<div class="list">${hist.map((x) => `<div class="row"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(x.mudanca)}</span><span class="row-sub">${esc(x.autor)} · ${fmt.datetime(x.quando)}</span></div></div>`).join("")}</div>`;
    };
  }

  // ================================================================== ROTINAS
  const R = { list: [], acoes: {}, running: [] };
  const GAT = { frase: "Frase", intencao: "Intenção", horario: "Horário", inicializacao: "Ao abrir", manual: "Manual" };
  const DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];
  const ST = { ok: "concluída", parcial: "parcial", erro: "erro", interrompida: "interrompida", perdida: "perdida", executando: "executando" };
  const gatTxt = (g) => g.tipo === "horario" ? `às ${g.hora}${(g.dias || []).length ? " (" + g.dias.map((d) => DIAS[d]).join(", ") + ")" : ""}` : g.tipo === "frase" ? `“${g.texto}”` : g.tipo === "intencao" ? g.texto : GAT[g.tipo];

  async function loadRoutines() {
    try { const r = await api("/api/rotinas"); R.list = r.rotinas; R.acoes = r.acoes; R.running = r.executando; } catch (e) { $("#routineList").innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    const box = $("#routineList");
    box.innerHTML = R.list.length ? `<div class="list">${R.list.map((r) => {
      const run = R.running.find((x) => x.rotina === r.id);
      return `<div class="row" data-rot="${r.id}"><label class="switch" title="Ativa"><input type="checkbox" data-on ${r.ativa ? "checked" : ""}><span></span></label>
        <div class="row-main"><span class="row-title">${esc(r.nome)}</span>
        <span class="row-sub">${run ? `<span class="tag tag--warn">em execução${run.passo ? " · " + esc(run.passo) : ""}</span> ` : ""}${r.internet ? '<span class="tag">internet autorizada</span>' : (r.acoes.some((a) => R.acoes[a.tipo] && R.acoes[a.tipo].internet) ? '<span class="tag tag--warn">sem internet</span>' : "")}
        ${[r.gatilhos.map(gatTxt).join(" · "), r.condicoes.janela && `entre ${r.condicoes.janela.join("–")}`, r.condicoes.uma_vez_por_dia && "1×/dia",
          r.ultima_execucao && "última " + fmt.datetime(r.ultima_execucao), r.proxima_execucao && "próxima " + fmt.datetime(r.proxima_execucao)].filter(Boolean).map(esc).join(" · ")}</span></div>
        <div class="row-actions">${run ? `<button class="btn btn--sm" data-stop>${icon("stop", "ic--sm")}Parar</button>` : `<button class="btn btn--sm" data-run>${icon("send", "ic--sm")}Executar</button>`}<button class="icon-btn" data-edit aria-label="Editar">${icon("edit")}</button><button class="icon-btn" data-del aria-label="Apagar">${icon("trash")}</button></div></div>`;
    }).join("")}</div>` : `<div class="empty"><h3>Nenhuma rotina</h3><p>Crie uma em “Nova rotina” ou peça a um agente na conversa.</p></div>`;
    $$(".row[data-rot]", box).forEach((row) => {
      const r = R.list.find((x) => x.id === +row.dataset.rot);
      $("[data-on]", row).onchange = async (e) => { try { await api(`/api/rotinas/${r.id}`, { method: "PUT", json: { ativa: e.target.checked } }); loadRoutines(); } catch (err) { toast(err.message, "error"); } };
      const run = $("[data-run]", row); if (run) run.onclick = () => runRoutine(r);
      const stop = $("[data-stop]", row); if (stop) stop.onclick = async () => { await api(`/api/rotinas/${r.id}/parar`, { method: "POST" }); toast("Interrompendo…"); setTimeout(loadRoutines, 800); };
      $("[data-edit]", row).onclick = () => routineSheet(r);
      $("[data-del]", row).onclick = async () => {
        if (!(await dialog({ title: `Apagar a rotina ${r.nome}?`, text: "O histórico de execuções continua registrado.", confirm: "Apagar", danger: true }))) return;
        await api(`/api/rotinas/${r.id}`, { method: "DELETE" }); loadRoutines();
      };
    });
    loadHistory($("#routineHist"), 30);
  }
  async function runRoutine(r) {
    toast(`Executando ${r.nome}…`, "", 2000);
    try {
      const resp = await fetch(`/api/rotinas/${r.id}/executar`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      if (!resp.ok) { const j = await UI.readJSON(resp); throw new Error(UI.errorText(j, resp)); }
      let fim = null;
      setTimeout(loadRoutines, 500);
      await UI.readSSE(resp, (ev, d) => { if (ev === "rotina" && d.fase === "fim") fim = d; });
      if (fim) {
        toast(`${r.nome}: ${ST[fim.status] || fim.status}${fim.erro ? " — " + fim.erro : ""}`, fim.status === "ok" ? "ok" : "", 4000);
        if (fim.conv_id) { await window.Chat.loadConvs(); }
      }
    } catch (e) { toast(e.message, "error"); }
    loadRoutines();
  }
  async function loadHistory(box, limite) {
    let h; try { h = await api(`/api/atividade?limite=${limite}`); } catch (e) { box.innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    if (!h.length) { box.innerHTML = `<div class="muted">Nenhuma execução ainda.</div>`; return; }
    box.innerHTML = `<div class="list">${h.map((e) => `<details class="row hist-row"><summary><div class="row-main"><span class="row-title">${esc(e.nome)} <span class="tag ${["erro", "parcial", "perdida", "interrompida"].includes(e.status) ? "tag--warn" : ""}">${ST[e.status] || esc(e.status)}</span></span>
      <span class="row-sub">${fmt.datetime(e.inicio)} · ${esc(e.gatilho || "")}${e.agentes.length ? " · apresentada por " + esc(e.agentes.join(", ")) : ""}${e.erro ? " · " + esc(e.erro) : ""}</span></div>
      ${e.conv_id ? `<button class="btn btn--sm btn--ghost" data-conv="${e.conv_id}">Abrir conversa</button>` : ""}</summary>
      <div class="hist-steps">${e.passos.map((p) => `<div class="hist-step"><strong>${p.ok ? "✓" : "✗"} ${esc(p.rotulo)}</strong>${p.ok ? `<pre>${esc(p.saida.slice(0, 1500))}</pre>` : `<div class="muted">${esc(p.erro)}</div>`}</div>`).join("") || '<div class="muted">Sem passos registrados.</div>'}</div></details>`).join("")}</div>`;
    $$("[data-conv]", box).forEach((b) => (b.onclick = (ev) => { ev.preventDefault(); window.App.go("chat"); window.Chat.openConv(+b.dataset.conv); }));
  }
  function routineSheet(r) {
    const novo = !r;
    const v = r || { nome: "", descricao: "", ativa: true, gatilhos: [{ tipo: "manual" }], condicoes: { uma_vez_por_dia: false }, acoes: [{ tipo: "data_hora" }], agentes: [], internet: false, perdidas: "ignorar" };
    const sh = sheet(novo ? "Nova rotina" : `Rotina ${v.nome}`, { wide: true });
    const g = (t) => v.gatilhos.find((x) => x.tipo === t);
    const hor = g("horario");
    const a = (t) => v.acoes.find((x) => x.tipo === t);
    const personas = (window.Chat && window.Chat.S.personas) || [];
    sh.body.innerHTML = `<div class="field"><label for="rNome">Nome</label><input class="input" id="rNome" value="${esc(v.nome)}"></div>
      <div class="field"><label for="rDesc">Descrição</label><input class="input" id="rDesc" value="${esc(v.descricao)}"></div>
      <h3 class="section-title">Gatilhos</h3>
      <div class="field"><label><input type="checkbox" id="gFrase" ${g("frase") ? "checked" : ""}> Frase dita por você</label><input class="input" id="gFraseT" value="${esc((g("frase") || {}).texto || "")}" placeholder="Ex.: bom dia"><span class="hint">Quem decide é o modelo, lendo a sua mensagem: citações, textos colados e menções não acionam.</span></div>
      <div class="field"><label><input type="checkbox" id="gInt" ${g("intencao") ? "checked" : ""}> Intenção</label><input class="input" id="gIntT" value="${esc((g("intencao") || {}).texto || "")}" placeholder="Ex.: a pessoa pede o resumo do dia"></div>
      <div class="field"><label><input type="checkbox" id="gHor" ${hor ? "checked" : ""}> Horário</label><div class="mem-add"><input class="input" id="gHorT" type="time" value="${esc((hor || {}).hora || "07:30")}" style="width:auto">
        ${DIAS.map((d, i) => `<label class="chip"><input type="checkbox" data-dia="${i}" ${hor && (hor.dias || []).includes(i) ? "checked" : ""}> ${d}</label>`).join("")}</div><span class="hint">Sem dias marcados = todos os dias. Só roda com o Campanário aberto.</span></div>
      <div class="field"><label><input type="checkbox" id="gIni" ${g("inicializacao") ? "checked" : ""}> Ao abrir o Campanário</label></div>
      <div class="field"><label for="rPerd">Se o Campanário estava fechado no horário</label><select class="select" id="rPerd"><option value="ignorar" ${v.perdidas === "ignorar" ? "selected" : ""}>Não executar (registrar como perdida)</option><option value="executar_ao_abrir" ${v.perdidas === "executar_ao_abrir" ? "selected" : ""}>Executar ao abrir, no mesmo dia</option></select></div>
      <h3 class="section-title">Condições</h3>
      <div class="field"><label><input type="checkbox" id="cJan" ${v.condicoes.janela ? "checked" : ""}> Só entre</label><div class="mem-add"><input class="input" id="cJanA" type="time" value="${esc((v.condicoes.janela || ["05:00"])[0])}" style="width:auto"> e <input class="input" id="cJanB" type="time" value="${esc((v.condicoes.janela || ["05:00", "11:00"])[1])}" style="width:auto"></div></div>
      <div class="field"><label><input type="checkbox" id="cUma" ${v.condicoes.uma_vez_por_dia ? "checked" : ""}> No máximo uma vez por dia</label></div>
      <h3 class="section-title">Ações (em ordem)</h3>
      <div class="field"><label><input type="checkbox" id="aDH" ${a("data_hora") ? "checked" : ""}> Data e hora</label></div>
      <div class="field"><label><input type="checkbox" id="aCl" ${a("clima") ? "checked" : ""}> Clima</label><input class="input" id="aClT" value="${esc((a("clima") || {}).local || "")}" placeholder="Cidade (vazio = local padrão dos Ajustes)"></div>
      <div class="field"><label><input type="checkbox" id="aNo" ${a("noticias") ? "checked" : ""}> Notícias</label><input class="input" id="aNoT" value="${esc(((a("noticias") || {}).categorias || ["destaques"]).join(", "))}" placeholder="Categorias separadas por vírgula"></div>
      <div class="field"><label><input type="checkbox" id="aTa" ${a("tarefas") ? "checked" : ""}> Tarefas</label></div>
      <div class="field"><label><input type="checkbox" id="aPe" ${a("pendencias") ? "checked" : ""}> Pendências com você</label></div>
      <div class="field"><label><input type="checkbox" id="aMs" ${a("mensagem") ? "checked" : ""}> Orientação para os agentes</label><textarea class="textarea" id="aMsT" rows="2">${esc((a("mensagem") || {}).texto || "")}</textarea></div>
      <h3 class="section-title">Agentes e permissões</h3>
      <div class="field"><label>Quem apresenta</label><div class="mem-add">${personas.map((p) => `<label class="chip"><input type="checkbox" data-ag="${esc(p.slug)}" ${v.agentes.includes(p.slug) ? "checked" : ""}> ${esc(p.nome)}</label>`).join("") || '<span class="muted">Nenhum agente criado.</span>'}</div><span class="hint">Nenhum marcado = os integrantes da conversa (ou todos os habilitados, numa conversa nova).</span></div>
      <label class="set-row switch"><div class="lbl"><span>Internet para esta rotina</span><small>Autorização específica desta rotina, revogável a qualquer momento. Não muda a internet das conversas nem o padrão global.</small></div><input type="checkbox" id="rNet" ${v.internet ? "checked" : ""}></label>`;
    sh.foot.hidden = false;
    sh.foot.innerHTML = `<span class="grow"></span><button class="btn btn--primary" data-ok>Salvar</button>`;
    $("[data-ok]", sh.foot).onclick = async () => {
      const gat = [];
      if ($("#gFrase").checked) gat.push({ tipo: "frase", texto: $("#gFraseT").value });
      if ($("#gInt").checked) gat.push({ tipo: "intencao", texto: $("#gIntT").value });
      if ($("#gHor").checked) gat.push({ tipo: "horario", hora: $("#gHorT").value, dias: $$("[data-dia]", sh.body).filter((x) => x.checked).map((x) => +x.dataset.dia) });
      if ($("#gIni").checked) gat.push({ tipo: "inicializacao" });
      gat.push({ tipo: "manual" });
      const acoes = [];
      if ($("#aDH").checked) acoes.push({ tipo: "data_hora" });
      if ($("#aCl").checked) acoes.push({ tipo: "clima", local: $("#aClT").value.trim() });
      if ($("#aNo").checked) acoes.push({ tipo: "noticias", categorias: $("#aNoT").value.split(",").map((x) => x.trim()).filter(Boolean) });
      if ($("#aTa").checked) acoes.push({ tipo: "tarefas" });
      if ($("#aPe").checked) acoes.push({ tipo: "pendencias" });
      if ($("#aMs").checked) acoes.push({ tipo: "mensagem", texto: $("#aMsT").value });
      const json = { nome: $("#rNome").value, descricao: $("#rDesc").value, gatilhos: gat, acoes, perdidas: $("#rPerd").value,
        condicoes: { uma_vez_por_dia: $("#cUma").checked, ...($("#cJan").checked ? { janela: [$("#cJanA").value, $("#cJanB").value] } : {}) },
        agentes: $$("[data-ag]", sh.body).filter((x) => x.checked).map((x) => x.dataset.ag), internet: $("#rNet").checked };
      try { await api(novo ? "/api/rotinas" : `/api/rotinas/${r.id}`, { method: novo ? "POST" : "PUT", json }); sh.close(); toast("Rotina salva.", "ok"); loadRoutines(); }
      catch (e) { toast(e.message, "error"); }
    };
  }
  // indicador real (estado do núcleo): rotinas rodando em segundo plano aparecem na lateral e no campo de mensagem
  function setRunning(list) {
    R.running = list;
    const item = $('.rail-item[data-nav="routines"]');
    if (item) item.dataset.busy = list.length ? "1" : "0";
    if (item) item.title = list.length ? list.map((x) => `Rotina ${x.nome} em execução${x.passo ? " · " + x.passo : ""}`).join("\n") : "Rotinas";
    if ($("#shell").dataset.view === "routines" && list.length !== (R.lastRunning || 0)) loadRoutines();
    R.lastRunning = list.length;
  }

  // ================================================================== NOVIDADES
  const TIPO = { novo: ["Novo", ""], melhoria: ["Melhoria", ""], correcao: ["Correção", "tag--warn"], removido: ["Removido", ""] };
  async function loadNews() {
    let n; try { n = await api("/api/produto/novidades"); } catch (e) { $("#newsBody").innerHTML = `<div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    $("#newsVersion").innerHTML = `Versão instalada: <strong>${esc(n.instalada || "desconhecida")}</strong> · núcleo ${esc(n.nucleo || "?")}` +
      (n.coerente ? "" : ` · <span class="tag tag--warn">o histórico não corresponde à versão instalada</span>`);
    $("#newsBody").innerHTML = n.versoes.map((v, i) => `<div class="card about-card news-ver"><div class="eyebrow">${esc(v.versao)} · ${esc(v.data.split("-").reverse().join("/"))}${i === 0 && v.versao === n.instalada ? " · instalada" : ""}</div>
      <h2 class="section-title" style="margin-top:4px">${esc(v.titulo)}</h2>
      <div class="list">${v.itens.map((it) => `<div class="row"><div class="row-main"><span class="row-title" style="white-space:normal">${esc(it.texto)}</span><span class="row-sub"><span class="tag ${TIPO[it.tipo] ? TIPO[it.tipo][1] : ""}">${TIPO[it.tipo] ? TIPO[it.tipo][0] : esc(it.tipo)}</span>${esc(it.area || "")}</span></div></div>`).join("")}</div></div>`).join("");
  }

  // ================================================================== CENTRAL DO SISTEMA
  const val = (x, suf = "") => x === undefined || x === null || x === "" ? "indisponível" : typeof x === "string" && x.startsWith("indisponivel") ? "indisponível" + x.slice(12) : esc(String(x)) + suf;
  async function secCentral(body) {
    body.innerHTML = `<h2>Central do Sistema</h2><p class="muted">Valores lidos agora do sistema operacional, do driver e dos serviços. O que não pode ser lido aparece como “indisponível” — nunca estimado.</p><div class="skeleton" style="height:200px"></div>`;
    let d; try { d = await api("/api/sistema"); } catch (e) { body.insertAdjacentHTML("beforeend", `<div class="notice notice--danger">${esc(e.message)}</div>`); return; }
    const m = d.maquina, a = d.armazenamento, mo = d.modelo, n = d.nucleo;
    const inf = (l, v) => `<div class="set-row"><div class="lbl"><span>${l}</span></div><div class="val">${v}</div></div>`;
    const gpu = Array.isArray(d.gpu) ? d.gpu.map((g) => inf(esc(g.nome), `VRAM ${val(g.vram_usada_mb)} / ${val(g.vram_total_mb, " MB")} · uso ${val(g.uso, "%")} · ${val(g.temperatura, " °C")} · driver ${val(g.driver)}`)).join("") : inf("GPU", val(d.gpu));
    const temps = typeof m.temperaturas === "object" ? Object.entries(m.temperaturas).map(([k, t]) => `${esc(k)} ${t} °C`).join(" · ") : val(m.temperaturas);
    const disco = typeof a.disco_dos_dados === "object" ? `${a.disco_dos_dados.livre_gb} GB livres de ${a.disco_dos_dados.total_gb} GB (${a.disco_dos_dados.uso}% usado)` : val(a.disco_dos_dados);
    body.innerHTML = `<h2>Central do Sistema</h2><p class="muted">Leitura de ${fmt.datetime(d.coletado_em)} (${d.duracao_ms} ms). Valores que não puderam ser lidos aparecem como “indisponível”. <a href="#" id="cenRefresh">Atualizar</a></p>
      <div class="set-group"><h3>Máquina</h3>${inf("Sistema", val(m.sistema))}${inf("Processador", `${val(m.processador)} · ${val(m.nucleos_fisicos)} núcleos / ${val(m.nucleos)} threads · uso ${val(m.uso_cpu, "%")}`)}
        ${inf("Memória RAM", m.ram_total_gb !== undefined ? `${m.ram_usada_gb} / ${m.ram_total_gb} GB (${m.ram_uso}%)` : val(m.ram))}${inf("Temperaturas", temps)}${gpu}</div>
      <div class="set-group"><h3>Armazenamento</h3>${inf("Disco dos dados", disco)}${inf("Pasta de dados", `<code>${esc(a.pasta_de_dados)}</code> · ${val(a.tamanho_dos_dados_mb, " MB")}`)}</div>
      <div class="set-group"><h3>Modelo e servidor</h3>${inf("Servidor", `${esc(mo.backend)} ${val(mo.servidor)} · ${mo.servidor_ok ? "respondendo" : "sem resposta"}`)}${inf("Modelo", `${esc(mo.modelo)} · ${mo.modelo_instalado ? "instalado" : "não instalado"} · contexto ${mo.contexto} · raciocínio ${esc(mo.raciocinio)}`)}
        ${inf("Modelos instalados", mo.modelos.length ? mo.modelos.map(esc).join(", ") : "nenhum listado")}${inf("Visão", val(mo.visao))}</div>
      <div class="set-group"><h3>Campanário</h3>${inf("Núcleo", `${val(n.versao)} · banco ${val(n.banco_mb, " MB")}`)}${inf("Dados", `${n.conversas} conversas · ${n.memorias} memórias · ${n.documentos} documentos · ${n.agentes} agentes`)}
        ${inf("Rotinas em execução", n.rotinas_em_execucao.length ? n.rotinas_em_execucao.map((x) => esc(x.nome)).join(", ") : "nenhuma")}</div>
      <div class="set-group"><h3>Dependências</h3>${d.dependencias.map((x) => inf(esc(x.modulo), `${x.instalado ? "instalado" : '<span class="tag tag--warn">ausente</span>'} · ${esc(x.uso)}`)).join("")}</div>
      <div class="set-group"><h3>Manutenção</h3><div class="mem-add"><button class="btn" data-tool="backups">${icon("backup", "ic--sm")}Backups</button><button class="btn" data-tool="historico">${icon("history", "ic--sm")}Histórico de operações das ferramentas</button><button class="btn" data-tool="diagnostico">${icon("pulse", "ic--sm")}Diagnóstico detalhado</button></div></div>`;
    $("#cenRefresh").onclick = (e) => { e.preventDefault(); secCentral(body); };
    $$("[data-tool]", body).forEach((b) => (b.onclick = () => window.App.go("tools", b.dataset.tool)));
  }

  // ================================================================== COGNIÇÃO (macrossessão 16)
  // Catálogo documentado (docs/COMPETENCIAS_COGNITIVAS.json, com nível e evidência) + estado lido agora do sistema.
  // Nenhum número aqui é estimado: sem “porcentagem de inteligência”.
  const NIVEL = ["Conceitual", "Experimental", "Implementada", "Integrada", "Validada", "Consolidada"];
  async function secCognicao(body) {
    body.innerHTML = `<h2>Cognição</h2><div class="skeleton" style="height:200px"></div>`;
    let d; try { d = await api("/api/cognicao"); } catch (e) { body.innerHTML = `<h2>Cognição</h2><div class="notice notice--danger">${esc(e.message)}</div>`; return; }
    const a = d.autoconhecimento, k = d.contagens, dg = d.diagnostico, cs = d.catalogo.competencias || [], co = d.consolidacao;
    const inf = (l, v) => `<div class="set-row"><div class="lbl"><span>${l}</span></div><div class="val">${v}</div></div>`;
    const areas = [...new Set(cs.map((c) => c.area))];
    const mem = Object.entries(a.memorias_ativas || {}).map(([t, n]) => `${n} ${esc(t)}`).join(" · ") || "nenhuma";
    const ind = Object.entries(a.indisponiveis || {});
    const pend = co.duplicatas.length + co.vencidas.length + co.conflitos_de_relacoes.length + co.parados.length + co.pendencias_antigas.length;
    body.innerHTML = `<h2>Cognição</h2><p class="muted">Como o Campanário compreende, lembra, raciocina, planeja, investiga e aprende. A cognição não é um agente: é o conjunto de competências que todos os agentes usam. Os níveis vêm do catálogo documentado, com evidência; os números abaixo são lidos agora. <a href="#" id="cogRefresh">Atualizar</a></p>
      <div class="set-group"><h3>Estado agora</h3>${inf("Modelo", `${esc(a.modelo)} · ${a.servidor_respondendo ? "respondendo" : "sem resposta"} · contexto ${a.janela_de_contexto} · raciocínio ${esc(a.raciocinio_configurado)} · até ${a.limite_de_etapas} etapas (o agente pode ampliar numa resposta difícil)`)}
        ${inf("Conhecimento", `${a.documentos} documento(s) · embeddings ${esc(a.embeddings)}`)}${inf("Memórias ativas", mem)}
        ${inf("Estruturas", `${k.projetos} projeto(s) com ${k.itens_de_projeto} item(ns) · ${k.planos_ativos} plano(s) ativo(s)${k.planos_aguardando_aprovacao ? ` (${k.planos_aguardando_aprovacao} aguardando sua aprovação)` : ""} · ${k.investigacoes_abertas} investigação(ões) aberta(s) · ${k.relacoes} relação(ões)`)}
        ${inf("Indisponível agora", ind.length ? ind.map(([f, r]) => `<div><code>${esc(f)}</code> — ${esc(r)}</div>`).join("") : "nada")}</div>
      <div class="set-group"><h3>Revisão da memória</h3>${inf("Encontrado", pend ? `${co.duplicatas.length} duplicata(s) quase idêntica(s) · ${co.vencidas.length} com validade vencida · ${co.conflitos_de_relacoes.length} conflito(s) de relações · ${co.pendencias_antigas.length} pendência(s) antiga(s) · ${co.parados.length} plano(s)/investigação(ões) parado(s)` : "nada a revisar")}
        ${co.duplicatas.length || co.vencidas.length ? inf("Aplicar", `<button class="btn btn--sm" id="cogApply">Arquivar duplicatas e marcar vencidas</button><div class="muted">Nada é apagado: o que for arquivado continua na tela Memória e pode ser restaurado.</div>`) : ""}</div>
      <div class="set-group"><h3>Respostas recentes</h3>${inf("Analisadas", `${dg.respostas_analisadas} resposta(s) · ferramentas mais usadas: ${Object.entries(dg.usos_por_ferramenta || {}).sort((x, y) => y[1] - x[1]).slice(0, 6).map(([f, n]) => `${esc(f)} ${n}`).join(", ") || "nenhuma"}`)}
        ${inf("Falhas por categoria", Object.keys(dg.falhas || {}).length ? Object.entries(dg.falhas).map(([c, f]) => `<div>${esc(c)} <strong>${f.n}</strong> <span class="muted">— ${esc(f.descricao)}</span></div>`).join("") : "nenhuma registrada")}</div>
      ${areas.map((ar) => `<div class="set-group"><h3>${esc(ar)}</h3>${cs.filter((c) => c.area === ar).map((c) => `<div class="set-row cog-row"><div class="lbl"><span>${esc(c.nome)}</span><small>${esc(c.descricao)}</small></div>
        <div class="val"><span class="tag${c.nivel >= 3 ? "" : " tag--warn"}" title="nível ${c.nivel} de 5">${c.nivel} · ${NIVEL[c.nivel] || ""}</span>${c.nivel !== c.nivel_inicial ? ` <span class="muted">(era ${c.nivel_inicial})</span>` : ""}
        <details><summary>Evidências e limites</summary>${c.evidencias.map((x) => `<div>• ${esc(x)}</div>`).join("")}${c.limitacoes.map((x) => `<div class="muted">limite: ${esc(x)}</div>`).join("")}${c.proximos_passos.map((x) => `<div class="muted">próximo: ${esc(x)}</div>`).join("")}</details></div></div>`).join("")}</div>`).join("")}
      <p class="muted">Escala: 0 conceitual · 1 experimental · 2 implementada · 3 integrada (no laço e na interface, com testes determinísticos) · 4 validada com modelo real em uso · 5 consolidada. Testes simulados não elevam nível.</p>`;
    $("#cogRefresh").onclick = (e) => { e.preventDefault(); secCognicao(body); };
    const ap = $("#cogApply");
    if (ap) ap.onclick = async () => {
      if (!(await dialog({ title: "Aplicar a revisão?", text: "Duplicatas são arquivadas (não apagadas) e memórias vencidas ficam marcadas como desatualizadas.", confirm: "Aplicar" }))) return;
      try { const r = await api("/api/cognicao/consolidar", { json: { aplicar: true } }); toast(`${r.feitos.arquivadas} arquivada(s), ${r.feitos.desatualizadas} marcada(s).`, "ok"); secCognicao(body); } catch (e) { toast(e.message, "error"); }
    };
  }

  // ================================================================== ATIVIDADE E AUDITORIA
  async function secAtividade(body) {
    body.innerHTML = `<h2>Atividade e auditoria</h2><p class="muted">Execuções de rotinas (com cada passo, fontes e falhas). As ferramentas usadas em cada resposta ficam no próprio balão da conversa (“atividade”), sem poluir o chat.</p>
      <div class="toolbar"><div class="seg" id="atvFilter" role="group" aria-label="Filtro"><button type="button" data-f="todas" aria-pressed="true">Todas</button><button type="button" data-f="falhas" aria-pressed="false">Com falhas</button></div></div><div id="atvList"></div>`;
    const box = $("#atvList");
    await loadHistory(box, 200);
    $$("#atvFilter [data-f]").forEach((b) => (b.onclick = () => {
      $$("#atvFilter [data-f]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      $$(".hist-row", box).forEach((r) => { r.hidden = b.dataset.f === "falhas" && !r.querySelector(".tag--warn"); });
    }));
  }

  function init() {
    $("#taskForm").onsubmit = async (e) => {
      e.preventDefault();
      const titulo = $("#taskTitle").value.trim(); if (!titulo) return;
      try { await api("/api/tarefas", { json: { titulo, prazo: $("#taskDue").value, prioridade: $("#taskPri").value } }); $("#taskTitle").value = ""; $("#taskDue").value = ""; $("#taskPri").value = "normal"; loadTasks(); }
      catch (err) { toast(err.message, "error"); }
    };
    $("#routineNew").onclick = () => routineSheet(null);
  }

  window.Atividades = { init, loadTasks, loadPlans, loadRoutines, loadNews, secCentral, secCognicao, secAtividade, setRunning };
  document.addEventListener("DOMContentLoaded", init);
})();
