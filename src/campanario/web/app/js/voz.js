// Campanário · conversa por voz contínua (sessão 11). Tudo local:
// - escuta contínua com detecção de fala (VAD por energia com piso de ruído adaptativo) e fim de turno por silêncio;
// - o áudio da fala (com 350 ms antes do início) vira WAV 16 kHz e é transcrito no próprio computador (faster-whisper);
// - a resposta é falada frase a frase enquanto o texto ainda chega (TTS local do Campanário; sem ele, vozes locais
//   do sistema pelo navegador);
// - interrupção (barge-in): falar durante a resposta para a voz e a geração e começa um novo turno;
// - eco: cancelamento de eco do navegador + limiar mais alto e início mais longo enquanto o Campanário fala.
// Nenhum áudio é guardado: o servidor apaga a gravação logo após transcrever.
// Sessão 12 (voz coletiva): cada agente fala com a própria voz (Ajustes › Agentes › Voz); uma única fila toca as
// falas em ordem, sem sobreposição; o agente que fala é indicado na barra de participantes; uma fala começada
// enquanto o Campanário fala primeiro ABAIXA o volume e só interrompe se a transcrição for fala de verdade e não o
// eco da própria voz (filtro de autorreconhecimento); palavra de ativação opcional; voz de cada agente silenciável.
"use strict";
(function () {
  const { $, api, toast } = UI;
  const PRE_ROLL_S = 0.35, END_SILENCE_MS = 800, MAX_UTTER_S = 30;
  const ONSET_MS = { normal: 140, speaking: 300 };
  const LABEL = {
    ouvindo: "Ouvindo… fale quando quiser", gravando: "Ouvindo você…", transcrevendo: "Entendendo…",
    pensando: "Pensando…", falando: "Falando — fale para interromper", pausado: "Escuta pausada",
  };
  const ECHO_WINDOW_MS = 25000, NEAR_SPEECH_MS = 2000, WAKE_WINDOW_MS = 45000;
  const V = {
    on: false, state: "off", ctx: null, stream: null, src: null, proc: null, rate: 48000,
    ring: [], ringLen: 0, rec: null, recLen: 0, floor: 0.004, onsetMs: 0, silenceMs: 0,
    queue: [], audio: null, playing: false, turn: 0, pending: "", inCode: false, streamDone: true, useServerTTS: true, spoke: false,
    agent: null, group: false, voiceMuted: new Set(), spokenLog: [], lastSpokeEnd: 0, deferred: false, nearSpeech: false,
    speaker: null, lastExchange: 0,
  };
  const norm = (t) => (t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^\p{L}\p{N}\s]/gu, " ").split(/\s+/).filter((w) => w.length > 1);

  // ---------------------------------------------------------------- estados e painel
  function setState(st) {
    V.state = st;
    window.dispatchEvent(new CustomEvent("voz:estado", { detail: st }));
    const p = $("#voicePanel");
    if (!p) return;
    p.dataset.state = st;
    $("#voiceLabel").textContent = st === "falando" && V.speaker ? `${V.speaker} falando — fale para interromper` : LABEL[st] || "";
    const sig = $("#voicePanel .sigil");
    if (sig) sig.dataset.state = st === "pensando" || st === "transcrevendo" ? "thinking" : st === "falando" ? "speaking" : "idle";
    $("#voicePause").setAttribute("aria-pressed", String(st === "pausado"));
    window.App && window.App.setActivity(st === "falando" ? "speaking" : st === "pensando" || st === "transcrevendo" ? "thinking" : "idle");
  }

  // ---------------------------------------------------------------- microfone e detecção de fala
  async function start() {
    if (V.on) return;
    const situ = window.Chat.situacao ? window.Chat.situacao() : "ok";
    if (situ !== "ok") { window.Chat.renderGate(); toast("Sem agente disponível para conversar por voz.", "", 3000); return; }
    try {
      V.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (_) { toast("Microfone indisponível ou não autorizado.", "error"); return; }
    V.ctx = new (window.AudioContext || window.webkitAudioContext)();
    V.rate = V.ctx.sampleRate;
    V.src = V.ctx.createMediaStreamSource(V.stream);
    V.proc = V.ctx.createScriptProcessor(1024, 1, 1);
    V.proc.onaudioprocess = (e) => onFrame(new Float32Array(e.inputBuffer.getChannelData(0)));
    V.src.connect(V.proc); V.proc.connect(V.ctx.destination);      // saída muda: o nó só precisa estar ligado
    V.on = true; V.ring = []; V.ringLen = 0; V.rec = null; V.floor = 0.004;
    window.Chat.S.onEvent = onChatEvent;
    $("#voicePanel").hidden = false; $("#voiceBtn").setAttribute("aria-pressed", "true");
    setState("ouvindo");
  }

  function stop() {
    if (!V.on) return;
    V.on = false; V.turn++;
    stopSpeaking();
    try { V.proc.disconnect(); V.src.disconnect(); } catch (_) { /* já desligado */ }
    V.stream.getTracks().forEach((t) => t.stop());
    V.ctx.close();
    window.Chat.S.onEvent = null;
    $("#voicePanel").hidden = true; $("#voiceBtn").setAttribute("aria-pressed", "false");
    V.state = "off"; window.App && window.App.setActivity("idle");
  }

  function onFrame(frame) {
    if (!V.on || V.state === "pausado" || V.state === "transcrevendo") return;
    let sum = 0;
    for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
    const rms = Math.sqrt(sum / frame.length);
    const frameMs = (frame.length / V.rate) * 1000;
    const speaking = V.state === "falando";
    const thr = Math.max(V.floor * (speaking ? 4.5 : 3), speaking ? 0.02 : 0.008);
    const meter = $("#voiceLevel");
    if (meter) meter.style.setProperty("--lvl", Math.min(1, rms / 0.12).toFixed(3));
    if (!V.rec) {
      V.ring.push(frame); V.ringLen += frame.length;
      while (V.ringLen - V.ring[0].length > PRE_ROLL_S * V.rate) V.ringLen -= V.ring.shift().length;
      if (rms < thr) { V.floor = V.floor * 0.97 + rms * 0.03; V.onsetMs = 0; }
      else V.onsetMs += frameMs;
      if (V.onsetMs >= ONSET_MS[speaking ? "speaking" : "normal"]) beginUtterance();
    } else {
      V.rec.push(frame); V.recLen += frame.length;
      V.silenceMs = rms > thr * 0.7 ? 0 : V.silenceMs + frameMs;
      if (V.silenceMs >= END_SILENCE_MS || V.recLen / V.rate > MAX_UTTER_S) endUtterance();
    }
  }

  function beginUtterance() {
    // Fala durante a resposta: abaixa o volume e espera a transcrição. Só interrompe (barge-in) se for fala de verdade;
    // se for o eco da própria voz, o volume volta e a resposta continua.
    V.nearSpeech = V.state === "falando" || V.playing || Date.now() - V.lastSpokeEnd < NEAR_SPEECH_MS;
    V.deferred = V.state === "falando" || V.state === "pensando";
    if (V.deferred) duck(true);
    V.rec = V.ring.slice(); V.recLen = V.ringLen; V.ring = []; V.ringLen = 0; V.silenceMs = 0; V.onsetMs = 0;
    setState("gravando");
  }

  function duck(on) {
    V.ducked = on;
    if (V.audio && "volume" in V.audio) V.audio.volume = on ? 0.2 : 1;
  }
  function isEcho(text) {
    if (!V.nearSpeech) return false;
    const now = Date.now();
    V.spokenLog = V.spokenLog.filter((x) => now - x.t < ECHO_WINDOW_MS);
    const said = new Set(V.spokenLog.flatMap((x) => norm(x.text)));
    const words = norm(text);
    if (!words.length || !said.size) return false;
    return words.filter((w) => said.has(w)).length / words.length >= 0.75;   // a própria voz voltando pelo microfone
  }
  function wakeCheck(text) {
    const w = (localStorage.getItem("voz.ativacao") || "").trim();
    if (!w || Date.now() - V.lastExchange < WAKE_WINDOW_MS) return text;       // dentro da conversa: sem palavra
    const ww = norm(w), words = norm(text);
    const i = words.findIndex((_, k) => ww.every((x, j) => words[k + j] === x));
    return i < 0 ? null : text;
  }
  function resumeAfterDefer() {
    V.deferred = false; duck(false);
    setState(V.playing ? "falando" : window.Chat.S.busy ? "pensando" : "ouvindo");
  }

  function interrupt() {
    V.turn++;                                  // eventos da resposta anterior passam a ser ignorados
    stopSpeaking();
    if (window.Chat.S.busy) window.Chat.stop();
  }

  async function endUtterance() {
    const frames = V.rec; V.rec = null;
    const speechS = V.recLen / V.rate - END_SILENCE_MS / 1000;
    if (speechS < 0.3) { if (V.deferred) resumeAfterDefer(); else setState("ouvindo"); return; }   // estalo ou ruído curto
    const deferred = V.deferred;
    setState("transcrevendo");
    const startTurn = V.turn;
    let text = "";
    try {
      const wav = encodeWav(frames, V.rate, 16000);
      const c = window.Chat.S.conv;
      const r = await fetch("/api/voz/transcrever?idioma=pt" + (c ? `&conversa=${c.id}` : ""), { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav });
      const j = await UI.readJSON(r);
      if (!r.ok) throw new Error(UI.errorText(j, r));
      text = (j.text || "").trim();
    } catch (e) { toast("Transcrição falhou: " + e.message, "error"); }
    if (!V.on) return;
    const noise = text.replace(/[^\p{L}\p{N}]/gu, "").length < 2;
    const echo = !noise && isEcho(text);
    const woke = noise || echo ? null : wakeCheck(text);
    if (noise || echo || woke === null) {
      if (echo) console.info("voz: eco da própria fala ignorado:", text);
      if (deferred && V.turn === startTurn) resumeAfterDefer(); else setState(V.playing ? "falando" : "ouvindo");
      return;
    }
    if (deferred || V.playing || window.Chat.S.busy) interrupt();       // fala de verdade: barge-in
    V.deferred = false; V.ducked = false;
    const turn = ++V.turn;
    V.lastExchange = Date.now();
    for (let i = 0; i < 50 && window.Chat.S.busy; i++) await new Promise((r) => setTimeout(r, 100));   // fim da interrompida
    if (turn !== V.turn) return;
    V.pending = ""; V.inCode = false; V.streamDone = false; V.queue = []; V.spoke = false; V.group = false; V.agent = null;
    setState("pensando");
    window.Chat.send(text);
  }

  // PCM float -> WAV 16 bits mono reamostrado (média por janela: filtro passa-baixa simples antes de dizimar)
  function encodeWav(frames, rateIn, rateOut) {
    const total = frames.reduce((n, f) => n + f.length, 0);
    const data = new Float32Array(total);
    let o = 0;
    for (const f of frames) { data.set(f, o); o += f.length; }
    const ratio = rateIn / rateOut, n = Math.floor(total / ratio);
    const buf = new ArrayBuffer(44 + n * 2), dv = new DataView(buf);
    const w = (p, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(p + i, s.charCodeAt(i)); };
    w(0, "RIFF"); dv.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt "); dv.setUint32(16, 16, true);
    dv.setUint16(20, 1, true); dv.setUint16(22, 1, true); dv.setUint32(24, rateOut, true); dv.setUint32(28, rateOut * 2, true);
    dv.setUint16(32, 2, true); dv.setUint16(34, 16, true); w(36, "data"); dv.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * ratio), b = Math.min(total, Math.floor((i + 1) * ratio));
      let s = 0; for (let k = a; k < b; k++) s += data[k];
      const v = Math.max(-1, Math.min(1, s / Math.max(1, b - a)));
      dv.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  // ---------------------------------------------------------------- resposta falada progressiva
  function onChatEvent(ev, d) {
    if (!V.on) return;
    if (ev === "turn_start") {                  // conversa em grupo: cada fala tem o próprio autor e a própria voz
      flushSentences(true);
      // V4 informa quantas falas a rodada tem (de): fala única termina no "done"; o V3 (sem "de") termina no round_end
      V.group = d.de === undefined ? true : d.de > 1; V.agent = d.agente; V.spoke = false; V.inCode = false; V.pending = ""; V.streamDone = false;
      return;
    }
    if (ev === "user_saved") { V.streamDone = false; return; }
    if (ev === "text") { V.pending += d.delta; flushSentences(false); }
    else if (ev === "step" || ev === "retry") V.pending = "";            // texto antes de uma ferramenta: rascunho
    else if (ev === "done") { if (!V.spoke) V.pending = d.content || ""; flushSentences(true); if (!V.group) finishStream(); }
    else if (ev === "round_end") { flushSentences(true); finishStream(); V.lastExchange = Date.now(); }
    else if (ev === "error") { V.pending = ""; finishStream(); }
  }
  function finishStream() { V.streamDone = true; V.lastExchange = Date.now(); if (!V.queue.length && !V.playing && V.on && !["gravando", "transcrevendo"].includes(V.state)) setState("ouvindo"); }

  function flushSentences(all) {
    const re = /^[\s\S]*?(?:[.!?…]+["')\]»]*(?=\s)|\n{1,})/;
    let m;
    while ((m = V.pending.match(re))) {
      let piece = m[0];
      if (!all && piece.replace(/\s/g, "").length < 18 && V.pending.length < 400) {   // frase curta demais: junta à próxima
        const next = V.pending.slice(piece.length).match(re);
        if (!next) break;
        piece += next[0];
      }
      V.pending = V.pending.slice(piece.length);
      enqueue(piece);
    }
    if (all && V.pending.trim()) { enqueue(V.pending); V.pending = ""; }
  }

  function speechText(s) {
    if ((s.match(/```/g) || []).length % 2) V.inCode = !V.inCode;
    if (V.inCode || s.includes("```")) return "";
    return s.replace(/\[(?:d\d+:c\d+|m\d+)[^\]]*\]/g, "").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/https?:\/\/\S+/g, "").replace(/^\s*(?:#{1,6}|[-*+]|\d+[.)]|>)\s+/gm, "").replace(/[*_`#|~]/g, "")
      .replace(/\s+/g, " ").trim();
  }

  function enqueue(raw) {
    const text = speechText(raw);
    if (!text || !/[\p{L}\p{N}]/u.test(text)) return;
    V.spoke = true;
    const agent = currentAgent();
    if (!agent) return;                                                   // sessão 14: não existe voz do Campanário
    if (V.voiceMuted.has(agent)) return;                                  // voz deste agente silenciada: só texto
    const item = { text, turn: V.turn, agent, audio: V.useServerTTS ? synth(text, agent) : null };
    V.queue.push(item);
    if (!V.playing) playNext();
  }

  // Toda fala tem um agente responsável, com a própria voz. Sem agente não há fala (avisos do sistema são só visuais).
  function currentAgent() {
    if (V.agent) return V.agent;
    const ps = (window.Chat.parts ? window.Chat.parts() : []).filter((p) => !p.silenciado && p.habilitado !== false);
    return ps.length === 1 ? ps[0].agente : null;
  }

  // Voz automática: estável por agente, mas distinta entre os participantes da mesma conversa (sem duas vozes iguais
  // enquanto houver vozes instaladas suficientes). A voz escolhida em Ajustes › Agentes sempre tem prioridade.
  let VOZES = null;
  async function vozesInstaladas() {
    if (VOZES === null) { try { VOZES = (await (await fetch("/api/v1/voice/vozes")).json()).vozes || []; } catch (_) { VOZES = []; } }
    return VOZES;
  }
  const hash = (t) => { let h = 2166136261; for (const c of t) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; } return h; };
  async function autoVoice(agent) {
    const lista = await vozesInstaladas();
    if (!lista.length) return "";
    const ps = (window.Chat.parts ? window.Chat.parts() : []).map((x) => x.agente);
    if (!ps.includes(agent)) ps.push(agent);
    const persona = (s) => (window.Chat.personaOf && window.Chat.personaOf(s)) || {};
    const usadas = new Set(ps.map((s) => (persona(s).voz || {}).modelo).filter(Boolean));
    for (const s of ps) {
      if ((persona(s).voz || {}).modelo) continue;
      const livres = lista.filter((v) => !usadas.has(v));
      const pool = livres.length ? livres : lista;
      const v = pool[hash(s) % pool.length];
      if (s === agent) return v;
      usadas.add(v);
    }
    return "";
  }

  async function synth(text, agent) {
    const p = (window.Chat.personaOf && window.Chat.personaOf(agent)) || {};
    const voz = { ...(p.voz || {}) };
    if (!voz.modelo) voz.modelo = await autoVoice(agent);
    try {
      const r = await fetch("/api/v1/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent, text: text.slice(0, 1200), model: voz.modelo || "", rate: voz.ritmo || 1 }) });
      if (!r.ok) throw new Error(String(r.status));
      return URL.createObjectURL(await r.blob());
    } catch (_) { V.useServerTTS = false; return null; }        // sem TTS local do Campanário: vozes locais do sistema
  }

  async function playNext() {
    const item = V.queue.shift();
    if (!item) { V.audio = null; V.playing = false; speaking(null); if (V.streamDone && V.on && V.state === "falando") setState("ouvindo"); return; }
    if (item.turn !== V.turn) return playNext();
    V.playing = true;                                  // antes do await: evita dois tocadores ao mesmo tempo
    speaking(item.agent);
    if (!["gravando", "transcrevendo"].includes(V.state)) setState("falando");
    const url = item.audio ? await item.audio : null;
    if (item.turn !== V.turn || !V.on) return;
    V.spokenLog.push({ text: item.text, t: Date.now() });
    if (url) {
      const a = new Audio(url);
      V.audio = a;
      if (V.ducked) a.volume = 0.2;
      a.onended = a.onerror = () => { URL.revokeObjectURL(url); V.lastSpokeEnd = Date.now(); if (V.audio === a) playNext(); };
      a.play().catch((e) => { console.warn("voz: reprodução falhou", e); playNext(); });
    } else systemSpeak(item.text, playNext);
  }

  function systemSpeak(text, done) {
    const synthApi = window.speechSynthesis;
    if (!synthApi) { V.audio = null; return done(); }
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "pt-BR";
    const voice = synthApi.getVoices().find((v) => v.localService && /^pt(-|_)BR/i.test(v.lang));
    if (voice) u.voice = voice;                        // só vozes locais do sistema (nada sai do computador)
    else if (synthApi.getVoices().some((v) => !v.localService && /^pt/i.test(v.lang))) { V.audio = null; return done(); }
    let timer = null;
    const handle = { pause() { clearTimeout(timer); synthApi.cancel(); } };
    V.audio = handle;
    const finish = () => { clearTimeout(timer); V.lastSpokeEnd = Date.now(); if (V.audio === handle) done(); };
    u.onend = u.onerror = finish;
    timer = setTimeout(finish, 3000 + text.length * 90);     // alguns motores nunca avisam o fim
    synthApi.speak(u);
  }

  // indicador de quem está falando (barra de participantes e painel de voz)
  function speaking(agent) {
    const prev = V.speakerSlug;
    if (prev === agent) return;
    if (prev) window.dispatchEvent(new CustomEvent("voz:falando", { detail: { agente: prev, on: false } }));
    V.speakerSlug = agent;
    const p = agent && window.Chat.personaOf ? window.Chat.personaOf(agent) : null;
    V.speaker = p ? p.nome : null;
    if (agent) window.dispatchEvent(new CustomEvent("voz:falando", { detail: { agente: agent, on: true } }));
    if (V.state === "falando") setState("falando");
  }
  function muteAgent(slug, on) {
    if (on) V.voiceMuted.add(slug); else V.voiceMuted.delete(slug);
    if (on) { V.queue = V.queue.filter((x) => x.agent !== slug); if (V.speakerSlug === slug && V.audio) { try { V.audio.pause(); } catch (_) { /* */ } playNext(); } }
  }

  function stopSpeaking() {
    speaking(null);
    V.queue = []; V.playing = false; V.lastSpokeEnd = Date.now();
    if (V.audio) { try { V.audio.pause(); } catch (_) { /* nada */ } V.audio = null; }
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }

  // ---------------------------------------------------------------- integração com a interface
  function init() {
    $("#voiceOrb").innerHTML = UI.sigil(34, "idle");
    $("#voiceBtn").onclick = () => (V.on ? stop() : start());
    $("#voiceEnd").onclick = stop;
    $("#voicePause").onclick = () => {
      if (V.state === "pausado") setState("ouvindo");
      else { V.rec = null; stopSpeaking(); setState("pausado"); }
    };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && V.on) stop(); });
  }
  function available(v) {
    const ok = !!(v && v.stt && navigator.mediaDevices && (window.AudioContext || window.webkitAudioContext));
    $("#voiceBtn").hidden = !ok;
    V.useServerTTS = !!(v && v.tts);                  // TTS local do Campanário instalado; senão, vozes locais do sistema
    if (!ok && V.on) stop();
  }

  // "Ouvir" uma resposta guardada: sempre com a voz do agente responsável (sem agente, não há voz).
  async function ouvir(agent, text) {
    if (!agent || !V.useServerTTS) return null;
    const url = await synth(speechText(text), agent);
    if (!url) return null;
    const a = new Audio(url);
    a.addEventListener("ended", () => URL.revokeObjectURL(url));
    a.play().catch(() => {});
    return a;
  }

  window.Voz = { init, start, stop, available, ativo: () => V.on, parar: stop, ouvir, muteAgent, voiceMuted: (s) => V.voiceMuted.has(s), state: () => V.state,
    _encodeWav: encodeWav, _speechText: speechText, _isEcho: (t, near = true) => { V.nearSpeech = near; return isEcho(t); }, _said: (text) => V.spokenLog.push({ text, t: Date.now() }), _wake: wakeCheck };
})();
