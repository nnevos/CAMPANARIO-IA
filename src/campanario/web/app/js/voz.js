// Campanário · conversa por voz contínua (sessão 11). Tudo local:
// - escuta contínua com detecção de fala (VAD por energia com piso de ruído adaptativo) e fim de turno por silêncio;
// - o áudio da fala (com 350 ms antes do início) vira WAV 16 kHz e é transcrito no próprio computador (faster-whisper);
// - a resposta é falada frase a frase enquanto o texto ainda chega (TTS local do Campanário; sem ele, vozes locais
//   do sistema pelo navegador);
// - interrupção (barge-in): falar durante a resposta para a voz e a geração e começa um novo turno;
// - eco: cancelamento de eco do navegador + limiar mais alto e início mais longo enquanto o Campanário fala.
// Nenhum áudio é guardado: o servidor apaga a gravação logo após transcrever.
"use strict";
(function () {
  const { $, api, toast } = UI;
  const PRE_ROLL_S = 0.35, END_SILENCE_MS = 800, MAX_UTTER_S = 30;
  const ONSET_MS = { normal: 140, speaking: 300 };
  const LABEL = {
    ouvindo: "Ouvindo… fale quando quiser", gravando: "Ouvindo você…", transcrevendo: "Entendendo…",
    pensando: "Pensando…", falando: "Falando — fale para interromper", pausado: "Escuta pausada",
  };
  const V = {
    on: false, state: "off", ctx: null, stream: null, src: null, proc: null, rate: 48000,
    ring: [], ringLen: 0, rec: null, recLen: 0, floor: 0.004, onsetMs: 0, silenceMs: 0,
    queue: [], audio: null, playing: false, turn: 0, pending: "", inCode: false, streamDone: true, useServerTTS: true, spoke: false,
  };

  // ---------------------------------------------------------------- estados e painel
  function setState(st) {
    V.state = st;
    window.dispatchEvent(new CustomEvent("voz:estado", { detail: st }));
    const p = $("#voicePanel");
    if (!p) return;
    p.dataset.state = st;
    $("#voiceLabel").textContent = LABEL[st] || "";
    const sig = $("#voicePanel .sigil");
    if (sig) sig.dataset.state = st === "pensando" || st === "transcrevendo" ? "thinking" : st === "falando" ? "speaking" : "idle";
    $("#voicePause").setAttribute("aria-pressed", String(st === "pausado"));
    window.App && window.App.setActivity(st === "falando" ? "speaking" : st === "pensando" || st === "transcrevendo" ? "thinking" : "idle");
  }

  // ---------------------------------------------------------------- microfone e detecção de fala
  async function start() {
    if (V.on) return;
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
    if (V.state === "falando" || V.state === "pensando") interrupt();     // barge-in
    V.rec = V.ring.slice(); V.recLen = V.ringLen; V.ring = []; V.ringLen = 0; V.silenceMs = 0; V.onsetMs = 0;
    setState("gravando");
  }

  function interrupt() {
    V.turn++;                                  // eventos da resposta anterior passam a ser ignorados
    stopSpeaking();
    if (window.Chat.S.busy) window.Chat.stop();
  }

  async function endUtterance() {
    const frames = V.rec; V.rec = null;
    const speechS = V.recLen / V.rate - END_SILENCE_MS / 1000;
    if (speechS < 0.3) { setState("ouvindo"); return; }                // estalo ou ruído curto
    setState("transcrevendo");
    const turn = ++V.turn;
    let text = "";
    try {
      const wav = encodeWav(frames, V.rate, 16000);
      const r = await fetch("/api/voz/transcrever?idioma=pt", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.detail || r.statusText);
      text = (j.text || "").trim();
    } catch (e) { toast("Transcrição falhou: " + e.message, "error"); }
    if (!V.on || turn !== V.turn) return;
    if (text.replace(/[^\p{L}\p{N}]/gu, "").length < 2) { setState("ouvindo"); return; }
    for (let i = 0; i < 50 && window.Chat.S.busy; i++) await new Promise((r) => setTimeout(r, 100));   // fim da interrompida
    V.pending = ""; V.inCode = false; V.streamDone = false; V.queue = []; V.spoke = false;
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
    if (!V.on || V.state === "gravando" || V.state === "transcrevendo") return;
    if (ev === "text") { V.pending += d.delta; flushSentences(false); }
    else if (ev === "step" || ev === "retry") V.pending = "";            // texto antes de uma ferramenta: rascunho
    else if (ev === "done") { if (!V.spoke) V.pending = d.content || ""; flushSentences(true); finishStream(); }
    else if (ev === "error") { V.pending = ""; finishStream(); }
  }
  function finishStream() { V.streamDone = true; if (!V.queue.length && !V.playing && V.on && V.state !== "gravando") setState("ouvindo"); }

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
    const item = { text, turn: V.turn, audio: V.useServerTTS ? synth(text) : null };
    V.queue.push(item);
    if (!V.playing) playNext();
  }

  function voiceAgent() {
    const c = window.Chat.S.conv;
    return (c && c.persona) || "campanario";
  }

  async function synth(text) {
    try {
      const r = await fetch("/api/v1/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ agent: voiceAgent(), text: text.slice(0, 1200) }) });
      if (!r.ok) throw new Error(String(r.status));
      return URL.createObjectURL(await r.blob());
    } catch (_) { V.useServerTTS = false; return null; }        // sem TTS local do Campanário: vozes locais do sistema
  }

  async function playNext() {
    const item = V.queue.shift();
    if (!item) { V.audio = null; V.playing = false; if (V.streamDone && V.on && V.state === "falando") setState("ouvindo"); return; }
    if (item.turn !== V.turn) return playNext();
    V.playing = true;                                  // antes do await: evita dois tocadores ao mesmo tempo
    setState("falando");
    const url = item.audio ? await item.audio : null;
    if (item.turn !== V.turn || !V.on) return;
    if (url) {
      const a = new Audio(url);
      V.audio = a;
      a.onended = a.onerror = () => { URL.revokeObjectURL(url); if (V.audio === a) playNext(); };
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
    const finish = () => { clearTimeout(timer); if (V.audio === handle) done(); };
    u.onend = u.onerror = finish;
    timer = setTimeout(finish, 3000 + text.length * 90);     // alguns motores nunca avisam o fim
    synthApi.speak(u);
  }

  function stopSpeaking() {
    V.queue = []; V.playing = false;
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

  window.Voz = { init, start, stop, available, state: () => V.state, _encodeWav: encodeWav, _speechText: speechText };
})();
