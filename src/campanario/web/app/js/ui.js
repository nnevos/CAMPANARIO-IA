// Campanário · utilitários de interface compartilhados (Dark Matter). Sem dependências externas.
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// ------------------------------------------------------------------ API local
// Lê a resposta como JSON SEM quebrar quando o servidor devolve texto/HTML (ex.: 500 de um proxy ou traceback):
// devolve {detail} com o início do texto, para a mensagem de erro fazer sentido.
async function readJSON(r) {
  const raw = await r.text();
  try { return raw ? JSON.parse(raw) : {}; } catch (_) {
    const txt = raw.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 200);
    return { detail: txt || `${r.status} ${r.statusText}`, _nao_json: true };
  }
}
function errorText(j, r) {
  const d = j && j.detail !== undefined ? j.detail : `${r.status} ${r.statusText}`;
  return typeof d === "string" ? d : JSON.stringify(d);
}

async function api(path, opts = {}) {
  const init = { ...opts };
  if (opts.json !== undefined) {
    init.method = init.method || "POST";
    init.headers = { "Content-Type": "application/json", ...(init.headers || {}) };
    init.body = JSON.stringify(opts.json);
    delete init.json;
  }
  const r = await fetch(path, init);
  if (!r.ok) throw new Error(errorText(await readJSON(r), r));
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? readJSON(r) : r.text();
}

async function readSSE(resp, on) {
  const reader = resp.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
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

// ------------------------------------------------------------------ ícones (traço único, 24x24)
const ICONS = {
  user: '<circle cx="12" cy="8" r="3.6"/><path d="M4.5 20c1.4-3.8 4.2-5.6 7.5-5.6s6.1 1.8 7.5 5.6"/>',
  chat: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4H6.5A2.5 2.5 0 0 1 4 13.5z"/>',
  library: '<path d="M4 4.5h4v15H4zM10 4.5h4v15h-4z"/><path d="m16.2 5.3 3.7-1 3.1 14.6-3.7 1z" transform="translate(-2.4 .4)"/>',
  memory: '<path d="M12 3 20 7.5v9L12 21l-8-4.5v-9z"/><path d="M12 12 20 7.5M12 12v9M12 12 4 7.5"/>',
  tools: '<rect x="4" y="4" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
  clip: '<path d="m20.5 11.5-8.2 8.2a5 5 0 0 1-7.1-7.1l8.6-8.6a3.4 3.4 0 0 1 4.8 4.8l-8.6 8.6a1.7 1.7 0 0 1-2.4-2.4l7.9-7.9"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.3 2.4 3.4 5.2 3.4 8.5s-1.1 6.1-3.4 8.5c-2.3-2.4-3.4-5.2-3.4-8.5S9.7 5.9 12 3.5z"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/>',
  send: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
  more: '<circle cx="5.5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="18.5" cy="12" r="1"/>',
  panel: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M14.5 4.5v15"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  archive: '<rect x="3.5" y="4" width="17" height="4.5" rx="1"/><path d="M5 8.5V19a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8.5M10 12.5h4"/>',
  restore: '<path d="M4 12a8 8 0 1 0 2.4-5.7L4 8.5"/><path d="M4 4v4.5h4.5"/>',
  trash: '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l.8 12a1 1 0 0 0 1 .9h7.4a1 1 0 0 0 1-.9l.8-12"/>',
  edit: '<path d="M4 20h4L19 9a2.1 2.1 0 0 0-3-3L5 17z"/><path d="m14.5 7.5 3 3"/>',
  copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="1.5"/><path d="M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
  refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3L19.5 9"/><path d="M19.5 4v5h-5"/>',
  volume: '<path d="M4.5 9.5h3l4.5-4v13l-4.5-4h-3z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  file: '<path d="M14 3.5H7A1.5 1.5 0 0 0 5.5 5v14A1.5 1.5 0 0 0 7 20.5h10a1.5 1.5 0 0 0 1.5-1.5V8z"/><path d="M14 3.5V8h4.5"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  note: '<path d="M5.5 4.5h13v11l-4 4h-9z"/><path d="M14.5 19.5v-4h4M9 9h6M9 12.5h4"/>',
  download: '<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>',
  map: '<path d="m9 4.5-5 2v13l5-2 6 2 5-2v-13l-5 2z"/><path d="M9 4.5v13M15 6.5v13"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  alert: '<path d="M12 4 21 19.5H3z"/><path d="M12 10v4.5M12 17.2v.3"/>',
  external: '<path d="M13.5 4.5H19.5V10.5M19.5 4.5l-8 8M17 14v4.5a1 1 0 0 1-1 1H5.5a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1H10"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  spark: '<path d="M12 3.5v4M12 16.5v4M3.5 12h4M16.5 12h4M6 6l2.6 2.6M15.4 15.4 18 18M6 18l2.6-2.6M15.4 8.6 18 6"/>',
  activity: '<path d="M3.5 12h4l2.5-6.5 4 13 2.5-6.5h4"/>',
  calc: '<rect x="5.5" y="3.5" width="13" height="17" rx="1.5"/><path d="M8.5 7.5h7M9 12h.1M12 12h.1M15 12h.1M9 15.5h.1M12 15.5h.1M15 15.5h.1"/>',
  task: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="m8 12 3 3 5-6"/>',
  folder: '<path d="M3.5 7a1.5 1.5 0 0 1 1.5-1.5h4.5l2 2.5H19A1.5 1.5 0 0 1 20.5 9.5V18a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 18z"/>',
  shield: '<path d="M12 3.5 19.5 6v6c0 4.3-3.2 7.5-7.5 8.5-4.3-1-7.5-4.2-7.5-8.5V6z"/><path d="M12 9v4M12 15.8v.2"/>',
  backup: '<path d="M7 18.5a4.5 4.5 0 0 1-.6-9 6 6 0 0 1 11.6 1.5 3.8 3.8 0 0 1-.5 7.5"/><path d="M12 12.5v7M9.5 15l2.5-2.5 2.5 2.5"/>',
  pulse: '<circle cx="12" cy="12" r="2.5"/><circle cx="12" cy="12" r="7"/>',
  case: '<rect x="3.5" y="7" width="17" height="12.5" rx="1.5"/><path d="M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3.5 12.5h17"/>',
  device: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 17.5h2"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8v.2"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m20.5 15.5-4.5-4.5-9 8.5"/>',
  wave: '<path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 11v2"/>',
  history: '<path d="M4 12a8 8 0 1 0 2.4-5.7L4 8.5"/><path d="M4 4v4.5h4.5M12 8v4.5l3 2"/>',
};
const icon = (name, cls = "") => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;

// Sigilo do Campanário: torre sineira e sino em círculos técnicos (identidade original, agora com estados vivos)
const SIGIL = `<svg viewBox="0 0 200 200" role="img" aria-label="Campanário"><g class="g">
<g class="orbit faint"><circle cx="100" cy="100" r="92" stroke-dasharray="1 10"/><circle cx="100" cy="8" r="2.2" class="center"/></g>
<g class="outer mid"><circle cx="100" cy="100" r="80"/><circle cx="100" cy="100" r="72" stroke-dasharray="1 8"/>
<path d="M100 9V19M100 181V191M9 100H19M181 100H191M36 36l8 8M156 156l8 8M36 164l8-8M156 44l8-8"/></g>
<g class="inner strong"><path d="M56 169H144M62 161H138M67 153V91H133V153M62 91H138M69 82H131M77 72H123M84 62H116"/>
<path d="M72 82L100 31L128 82M88 62L100 40L112 62"/><path d="M80 153V107Q80 87 100 87Q120 87 120 107V153"/>
<path d="M90 153V123H110V153"/><path d="M74 169V177H126V169"/><path d="M100 24V31M94 25H106"/>
<path d="M100 91V98M91 116Q92 108 94 105Q100 98 106 105Q108 108 109 116L114 123H86Z"/><path d="M94 127H106"/>
<circle class="center" cx="100" cy="130" r="3"/><path d="M48 153H58M142 153H152M48 91H58M142 91H152"/></g>
<g class="faint"><path d="M50 177H150M100 17V24"/><circle cx="100" cy="100" r="62" stroke-dasharray="2 12"/></g></g></svg>`;
const sigil = (size = 28, state = "idle", cls = "") => `<span class="sigil ${cls}" data-state="${state}" style="width:${size}px;height:${size}px">${SIGIL}</span>`;

// ------------------------------------------------------------------ avisos, menus, diálogos, folhas laterais
function toast(text, kind = "", ms = 3800) {
  const box = $("#toasts");
  const t = document.createElement("div");
  t.className = `toast ${kind ? "toast--" + kind : ""}`;
  t.setAttribute("role", kind === "error" ? "alert" : "status");
  t.innerHTML = (kind === "error" ? icon("alert", "ic--sm") : kind === "ok" ? icon("check", "ic--sm") : "") + `<span>${esc(text)}</span>`;
  box.appendChild(t);
  setTimeout(() => { t.style.transition = "opacity .3s"; t.style.opacity = "0"; setTimeout(() => t.remove(), 320); }, ms);
}

let openMenuEl = null;
function closeMenu() { if (openMenuEl) { openMenuEl.remove(); openMenuEl = null; } }
function menu(anchor, items) {
  closeMenu();
  const m = document.createElement("div");
  m.className = "menu";
  m.setAttribute("role", "menu");
  for (const it of items) {
    if (it === "-") { m.appendChild(document.createElement("hr")); continue; }
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("role", "menuitem");
    if (it.danger) b.className = "danger";
    b.innerHTML = (it.icon ? icon(it.icon, "ic--sm") : "") + `<span>${esc(it.label)}</span>`;
    b.onclick = (e) => { e.stopPropagation(); closeMenu(); it.action(); };
    m.appendChild(b);
  }
  document.body.appendChild(m);
  const r = anchor.getBoundingClientRect();
  const w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(8, Math.min(r.right - w, innerWidth - w - 8)) + "px";
  m.style.top = (r.bottom + 6 + h > innerHeight ? Math.max(8, r.top - h - 6) : r.bottom + 6) + "px";
  openMenuEl = m;
  setTimeout(() => m.querySelector("button")?.focus(), 0);
  return m;
}
document.addEventListener("click", (e) => { if (openMenuEl && !openMenuEl.contains(e.target)) closeMenu(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeMenu(); closeLayer(); } });

const layers = [];
function backdrop(onClose) {
  const b = document.createElement("div");
  b.className = "backdrop";
  b.onclick = onClose;
  document.body.appendChild(b);
  requestAnimationFrame(() => b.classList.add("open"));
  return b;
}
function closeLayer() {
  const l = layers.pop();
  if (!l) return;
  l.el.classList.remove("open"); l.bd.classList.remove("open");
  setTimeout(() => { l.el.remove(); l.bd.remove(); }, 320);
  l.onClose && l.onClose();
  l.prevFocus?.focus?.();
}

// Folha lateral (detalhes, visualização de itens). Retorna {el, body, foot, close}
function sheet(title, { onClose, wide } = {}) {
  const prevFocus = document.activeElement;
  const bd = backdrop(() => closeLayer());
  const el = document.createElement("aside");
  el.className = "sheet";
  if (wide) el.style.width = "min(760px,100vw)";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-modal", "true");
  el.innerHTML = `<div class="sheet-head"><h2>${esc(title)}</h2><button class="icon-btn" data-close aria-label="Fechar">${icon("x")}</button></div>
    <div class="sheet-body"></div><div class="sheet-foot" hidden></div>`;
  document.body.appendChild(el);
  requestAnimationFrame(() => el.classList.add("open"));
  $("[data-close]", el).onclick = () => closeLayer();
  layers.push({ el, bd, onClose, prevFocus });
  setTimeout(() => $("[data-close]", el).focus(), 50);
  return { el, body: $(".sheet-body", el), foot: $(".sheet-foot", el), title: $("h2", el), close: closeLayer };
}

// Diálogo de confirmação/entrada. Resolve com true/false ou com o texto digitado.
function dialog({ title, text = "", input = null, confirm = "Confirmar", danger = false, cancel = "Cancelar" }) {
  return new Promise((resolve) => {
    const prevFocus = document.activeElement;
    let done = false;
    const finish = (v) => { if (done) return; done = true; closeLayer(); resolve(v); };
    const bd = backdrop(() => finish(input !== null ? null : false));
    const el = document.createElement("div");
    el.className = "modal";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.innerHTML = `<div class="modal-head"><h2>${esc(title)}</h2></div><div class="modal-body">
      ${text ? `<p class="muted" style="margin:0 0 12px">${esc(text)}</p>` : ""}
      ${input !== null ? `<input class="input" value="${esc(input)}">` : ""}</div>
      <div class="modal-foot"><button class="btn btn--ghost" data-no>${esc(cancel)}</button>
      <button class="btn ${danger ? "btn--danger" : "btn--primary"}" data-yes>${esc(confirm)}</button></div>`;
    document.body.appendChild(el);
    requestAnimationFrame(() => el.classList.add("open"));
    layers.push({ el, bd, prevFocus, onClose: () => finish(input !== null ? null : false) });
    const inp = $("input", el);
    $("[data-no]", el).onclick = () => finish(input !== null ? null : false);
    $("[data-yes]", el).onclick = () => finish(input !== null ? inp.value.trim() : true);
    if (inp) { inp.onkeydown = (e) => { if (e.key === "Enter") finish(inp.value.trim()); }; setTimeout(() => { inp.focus(); inp.select(); }, 30); }
    else setTimeout(() => $("[data-yes]", el).focus(), 30);
  });
}

// ------------------------------------------------------------------ formatação
const fmt = {
  date(ts) { if (!ts) return ""; const d = new Date(ts * 1000); return d.toLocaleDateString("pt-BR"); },
  datetime(ts) { if (!ts) return ""; const d = new Date(ts * 1000); return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }); },
  time(ts) { return new Date(ts * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }); },
  relative(ts) {
    const d = new Date(ts * 1000), now = new Date();
    const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const diff = Math.round((day(now) - day(d)) / 86400000);
    if (diff <= 0) return fmt.time(ts);
    if (diff === 1) return "ontem";
    if (diff < 7) return d.toLocaleDateString("pt-BR", { weekday: "short" }).replace(".", "");
    return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" }).replace(".", "");
  },
  group(ts) {
    const d = new Date(ts * 1000), now = new Date();
    const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const diff = Math.round((day(now) - day(d)) / 86400000);
    if (diff <= 0) return "Hoje";
    if (diff === 1) return "Ontem";
    if (diff < 7) return "Últimos 7 dias";
    if (diff < 30) return "Últimos 30 dias";
    const s = d.toLocaleDateString("pt-BR", { month: "long", year: "numeric" });
    return s.charAt(0).toUpperCase() + s.slice(1);
  },
  bytes(n) { if (n == null) return ""; if (n < 1024) return n + " B"; if (n < 1048576) return (n / 1024).toFixed(1) + " KB"; return (n / 1048576).toFixed(1) + " MB"; },
  secs(s) { if (s == null) return ""; return s < 60 ? `${s.toFixed(s < 10 ? 1 : 0)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`; },
};

function copyText(text, btn) {
  const done = () => { if (btn) { const old = btn.innerHTML; btn.innerHTML = icon("check", "ic--sm"); setTimeout(() => (btn.innerHTML = old), 1400); } else toast("Copiado.", "ok", 1600); };
  if (navigator.clipboard?.writeText) navigator.clipboard.writeText(text).then(done, () => toast("Não foi possível copiar.", "error"));
  else { const t = document.createElement("textarea"); t.value = text; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove(); done(); }
}

window.UI = { $, $$, esc, api, readJSON, errorText, readSSE, icon, sigil, toast, menu, closeMenu, sheet, dialog, closeLayer, fmt, copyText };
