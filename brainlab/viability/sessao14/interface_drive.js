// Validação da interface (sessão 14) com backend de modelo SIMULADO: prova fluxo, bloqueios, contratos e persistência
// — não a inteligência nem a naturalidade das conversas.
const { chromium } = require("playwright");
const path = require("path");
const { execFileSync } = require("child_process");
const OUT = path.dirname(__filename);
const B = process.env.B || "http://127.0.0.1:18792/";
const DB = process.env.DB;
const log = (...a) => console.log(...a);
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 860 }, deviceScaleFactor: 1 });
  const errors = [], http = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("response", (r) => { const u = r.url(); if (u.includes("/api/") && !u.includes("/api/estado") && r.request().method() !== "GET") http.push(`${r.request().method()} ${u.replace(B, "/")} ${r.status()}`); });
  page.on("dialog", (d) => d.accept());
  const authors = async () => page.$$eval(".msg-ai .who-name", (e) => e.map((x) => x.textContent.trim()));
  const gate = async () => page.evaluate(() => ({ situ: window.Chat.S.situ, bloqueado: document.querySelector("#input").disabled,
    envio: document.querySelector("#sendBtn").disabled, voz: document.querySelector("#voiceBtn").disabled,
    aviso: document.querySelector("#gateBar").hidden ? "" : document.querySelector("#gateBar").textContent.trim().replace(/\s+/g, " ") }));
  const sendMsg = async (t, wait = 3500) => { await page.fill("#input", t); await page.keyboard.press("Enter"); await page.waitForTimeout(wait); };
  const api = async (m, u, data) => { const r = await page.request[m](B + u, data ? { data } : undefined); return { status: r.status(), json: await r.json().catch(() => null) }; };
  const shot = (n) => page.screenshot({ path: path.join(OUT, n) });

  // ---- 1. Campanário sem agentes
  for (const p of (await api("get", "api/personas")).json) await api("delete", `api/personas/${p.slug}`);
  await page.goto(B); await page.waitForTimeout(1500);
  log("1. estado vazio:", (await page.textContent(".welcome h1")).trim(), "|", JSON.stringify(await gate()));
  log("   banner de versão visível:", await page.$eval("#banner", (e) => !e.hidden));
  const c0 = (await api("post", "api/conversas", {})).json;
  const r0 = await api("post", `api/conversas/${c0.id}/mensagens`, { content: "oi" });
  log("   API direta sem agentes:", r0.status, r0.json && r0.json.codigo, "| mensagens gravadas:", (await api("get", `api/conversas/${c0.id}`)).json.messages.length);
  log("   áreas administrativas:", (await api("get", "api/memorias")).status, (await api("get", "api/documentos")).status, (await api("get", "api/config")).status);
  await shot("1_vazio.png");

  // ---- 2. primeiro agente pela criação rápida
  await page.fill("#qaNome", "Iris"); await page.fill("#qaResumo", "Curiosa e cética."); await page.click("#quickAgent button[type=submit]");
  await page.waitForTimeout(1200);
  log("2. após criar Iris:", (await page.textContent(".welcome h1")).trim(), "| selecionados:", JSON.stringify(await page.evaluate(() => window.Chat.S.pendingParts)), "|", JSON.stringify(await gate()));

  // ---- 3. conversa nova com todos os agentes selecionados por padrão
  await api("post", "api/personas", { nome: "Morgana", resumo: "Intuitiva e direta.", acento: "violeta" });
  await api("post", "api/personas", { nome: "Todd", resumo: "Analítico e preciso.", acento: "ambar" });
  await page.goto(B); await page.waitForTimeout(1500);
  log("3. seletor:", JSON.stringify(await page.$$eval("#picker .pick[data-pick]", (e) => e.map((x) => x.dataset.pick + ":" + x.getAttribute("aria-pressed")))));
  await shot("2_nova_conversa_todos.png");
  let reqC = page.waitForRequest((r) => r.url().endsWith("/api/conversas") && r.method() === "POST");
  await page.fill("#input", "Olá a todos! O que vocês acham de dias de chuva?"); await page.keyboard.press("Enter");
  log("   corpo de criação:", (await reqC).postData());
  await page.waitForTimeout(3500);
  log("   coletivo, autores:", JSON.stringify(await authors()), "| membros:", (await page.textContent("#membersLabel")).trim());

  // ---- 4. subconjunto (só Todd) e cálculo
  await page.click("#newChat"); await page.waitForTimeout(500);
  await page.click("[data-pick-none]"); await page.waitForTimeout(200);
  log("4. nenhum selecionado:", JSON.stringify(await gate()));
  await page.click('#picker [data-pick="todd"]'); await page.waitForTimeout(200);
  reqC = page.waitForRequest((r) => r.url().endsWith("/api/conversas") && r.method() === "POST");
  await page.fill("#input", "Quanto é 25% de 80?"); await page.keyboard.press("Enter");
  log("   corpo de criação:", (await reqC).postData());
  await page.waitForTimeout(3500);
  log("   autores:", JSON.stringify(await authors()), "| placeholder:", await page.getAttribute("#input", "placeholder"));
  await shot("3_individual_todd.png");
  const cidTodd = await page.evaluate(() => window.Chat.S.conv.id);

  // ---- 5. chamada individual por @menção numa conversa coletiva
  await page.click(".conv >> nth=1"); await page.waitForTimeout(800);
  const cidGrupo = await page.evaluate(() => window.Chat.S.conv.id);
  await page.fill("#input", ""); await page.type("#input", "@To"); await page.waitForTimeout(200);
  await page.keyboard.press("Enter"); await page.type("#input", "confere isso?");
  const reqM = page.waitForRequest((r) => r.url().includes("/mensagens") && r.method() === "POST");
  await page.keyboard.press("Enter");
  log("5. @menção, corpo:", (await reqM).postData());
  await page.waitForTimeout(3500);

  // ---- 6. remover todos os integrantes
  for (const s of ["iris", "morgana", "todd"]) await page.evaluate((x) => window.Chat.setMember(x, false), s);
  await page.waitForTimeout(500);
  const hist = (await authors()).length;
  log("6. sem integrantes:", JSON.stringify(await gate()), "| histórico preservado:", hist, "falas");
  await shot("4_sem_integrantes.png");
  await page.click("#gateBar [data-sys-act]"); await page.waitForTimeout(500);
  log("   ação do aviso abre:", await page.$eval(".sheet h2", (e) => e.textContent));
  await page.click('.sheet .member[data-part-slug="todd"] [data-act="add"]'); await page.waitForTimeout(500);
  await page.keyboard.press("Escape"); await page.waitForTimeout(300);

  // ---- 7. todos silenciados
  await page.evaluate(() => window.Chat.setMuted("todd", true)); await page.waitForTimeout(400);
  log("7. todos silenciados:", JSON.stringify(await gate()));
  await shot("5_silenciados.png");
  await page.click("#gateBar [data-sys-act]"); await page.waitForTimeout(500);
  log("   após Reativar:", JSON.stringify(await gate()));

  // ---- 8. agente indisponível (desabilitado nos Ajustes)
  await api("put", "api/personas/todd", { habilitado: false });
  await page.evaluate(() => window.Chat.loadPersonas()); await page.evaluate(() => window.Chat.openConv(window.Chat.S.conv.id)); await page.waitForTimeout(600);
  log("8. integrante desabilitado:", JSON.stringify(await gate()));
  await page.click("#newChat"); await page.waitForTimeout(400);
  log("   padrão de conversa nova sem o desabilitado:", JSON.stringify(await page.evaluate(() => window.Chat.S.pendingParts)));
  await api("put", "api/personas/todd", { habilitado: true });

  // ---- 9. corrida: a interface acha que há interlocutor, mas o núcleo recusa (409) → aviso do sistema
  await page.evaluate((id) => window.Chat.openConv(id), cidTodd); await page.waitForTimeout(600);
  await api("delete", `api/conversas/${cidTodd}/participantes/todd`);
  await sendMsg("Ainda está aí?", 1500);
  log("9. 409 do núcleo:", JSON.stringify(await page.$$eval(".msg-sys", (e) => e.map((x) => x.textContent.trim().replace(/\s+/g, " ")))),
    "| texto devolvido ao campo:", await page.inputValue("#input"), "| bolha sem autor:", await page.$$eval(".msg-ai:not(.msg-agent):not(.msg-legacy)", (e) => e.length));
  await shot("6_aviso_sistema.png");

  // ---- 10. persistência
  await page.goto(B); await page.waitForTimeout(1000);
  await page.click(`.conv[data-id="${cidGrupo}"]`); await page.waitForTimeout(800);
  log("10. após recarregar:", (await page.textContent("#membersLabel")).trim(), JSON.stringify((await api("get", `api/conversas/${cidGrupo}`)).json.participantes.map((p) => p.agente + (p.silenciado ? "(s)" : ""))));

  // ---- 11. conversa antiga com mensagens do Campanário
  if (DB) {
    const out = execFileSync("python3", ["-c", `
import sqlite3,time,sys
c=sqlite3.connect(sys.argv[1]); t=time.time()
cid=c.execute("INSERT INTO conversations(title,created,updated,origin,user_id) VALUES('Conversa anterior',?,?,'legado',(SELECT id FROM usuarios ORDER BY criador DESC, id LIMIT 1))",(t,t)).lastrowid
c.execute("INSERT INTO messages(conv_id,role,content,meta,created,author) VALUES(?,?,?,?,?,?)",(cid,'user','Oi, Campanário','{}',t,'anonimo'))
c.execute("INSERT INTO messages(conv_id,role,content,meta,created,author) VALUES(?,?,?,?,?,?)",(cid,'assistant','Olá! (resposta antiga do Campanário)','{}',t+1,'campanario'))
c.commit(); print(cid)`, DB]).toString().trim();
    await page.goto(B); await page.waitForTimeout(1000);
    await page.click(`.conv[data-id="${out}"]`); await page.waitForTimeout(800);
    log("11. conversa antiga:", JSON.stringify(await page.$$eval(".msg-ai .who", (e) => e.map((x) => x.textContent.trim().replace(/\s+/g, " ")))), "|", JSON.stringify(await gate()));
    await shot("7_conversa_antiga.png");
    await page.evaluate(() => window.Chat.setMember("morgana", true)); await page.waitForTimeout(400);
    await sendMsg("E agora, Morgana?");
    log("    com integrante:", JSON.stringify(await authors()));
  }

  // ---- 12. Reconhecimento (botão permanente no histórico)
  await page.click("#reconBtn"); await page.waitForTimeout(600);
  log("12. Reconhecimento:", await page.$eval(".sheet h2", (e) => e.textContent), JSON.stringify(await page.$$eval(".sheet .pick", (e) => e.map((x) => x.dataset.pick + ":" + x.getAttribute("aria-pressed")))));
  await shot("8_reconhecimento.png");
  const reqR = page.waitForRequest((r) => r.url().endsWith("/api/conversas") && r.method() === "POST");
  await page.click(".sheet [data-ok]");
  log("    corpo:", (await reqR).postData());
  await page.waitForTimeout(4000);
  const rc = await page.evaluate(() => window.Chat.S.conv);
  log("    modo:", rc.modo, "| abertura pelos agentes:", JSON.stringify(await authors()));

  // ---- 13. voz não abre sem interlocutor
  await page.click("#newChat"); await page.waitForTimeout(300);
  await page.click("[data-pick-none]"); await page.waitForTimeout(200);
  await page.evaluate(() => window.Voz.start()); await page.waitForTimeout(300);
  log("13. voz sem interlocutor: ativa?", await page.evaluate(() => window.Voz.ativo()), "| botão desabilitado:", (await gate()).voz);

  log("HTTP (mutações):\n  " + http.join("\n  "));
  log("erros console:", JSON.stringify(errors.filter((e) => !e.includes("409"))));
  log("erros 409 no console (esperados nos testes de bloqueio):", errors.filter((e) => e.includes("409")).length);
  await browser.close();
})();
