// Renderizador Markdown pequeno e seguro (escapa todo HTML; sem dependencias externas: funciona offline).
// Origem: nucleo (sessao 9). Ajustes do produto: colunas numericas alinhadas, links autolinkados, botao de copiar.
(function () {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  function rotuloLink(u) {
    if (u.length <= 60) return u;
    const m = u.match(/^https?:\/\/([^\/?#]+)([^?#]*)/);
    if (!m) return u.slice(0, 57) + "…";
    const host = m[1].replace(/^www\./, "");
    const caminho = m[2].length > 24 ? m[2].slice(0, 24) + "…" : m[2];
    return host + caminho;
  }

  function inline(s) {
    const codes = [];
    s = s.replace(/`([^`\n]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
    s = esc(s);
    s = s.replace(/\[((?:d\d+:c\d+|w\d+(?::p\d+)?)(?:\s*[,;]\s*(?:d\d+:c\d+|w\d+(?::p\d+)?))*)\]/g, (_, ids) =>
      ids.split(/\s*[,;]\s*/).map((id) => `<a class="cite" data-id="${id}" href="#">${id}</a>`).join(""));
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    // M17: endereco solto e longo (ex.: links do Google Noticias com 400 caracteres) vira um rotulo curto (dominio e
    // inicio do caminho); o endereco inteiro continua no link e no title
    s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)"]+[^\s<)".,;:!?])/g, (_, pre, u) =>
      `${pre}<a href="${u}" target="_blank" rel="noopener" title="${u}">${rotuloLink(u)}</a>`);
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/__([^_]+)__/g, "<strong>$1</strong>");
    s = s.replace(/(^|[^*\w])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
    s = s.replace(/~~([^~]+)~~/g, "<del>$1</del>");
    s = s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${esc(codes[+i])}</code>`);
    return s;
  }

  function splitRow(line) {
    let t = line.trim();
    if (t.startsWith("|")) t = t.slice(1);
    if (t.endsWith("|")) t = t.slice(0, -1);
    return t.split("|").map((c) => c.trim());
  }

  function render(src) {
    const blocks = [];
    src = (src || "").replace(/\r\n/g, "\n");
    // blocos de codigo (inclusive um bloco ainda aberto durante o streaming)
    src = src.replace(/```([\w+-]*)[^\n]*\n([\s\S]*?)(?:```|$)/g, (_, lang, code) => {
      blocks.push({ lang, code: code.replace(/\n$/, "") });
      return `\n\u0001${blocks.length - 1}\u0001\n`;
    });
    const lines = src.split("\n");
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      const m = line.match(/^\u0001(\d+)\u0001$/);
      if (m) {
        const b = blocks[+m[1]];
        out.push(`<div class="code"><div class="code-head"><span>${esc(b.lang || "código")}</span>` +
          `<button class="btn btn--ghost btn--sm" data-copy>copiar</button></div><pre><code>${esc(b.code)}</code></pre></div>`);
        i++; continue;
      }
      if (!line.trim()) { i++; continue; }
      let h = line.match(/^(#{1,6})\s+(.*)$/);
      if (h) { const n = h[1].length; out.push(`<h${n}>${inline(h[2])}</h${n}>`); i++; continue; }
      if (/^\s*([-*_])\s*\1\s*\1[\s\1]*$/.test(line)) { out.push("<hr>"); i++; continue; }
      if (line.includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])) {
        const head = splitRow(line);
        const sep = splitRow(lines[i + 1]);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) { rows.push(splitRow(lines[i])); i++; }
        const plain = (c) => (c || "").replace(/[*_`]/g, "").trim();
        const isNum = (c) => /^[-+]?(R\$\s*)?[\d.,]+\s*(%|km|kg|m|h|s)?$/.test(plain(c)) && /\d/.test(c);
        const align = sep.map((c) => /^\s*:?-+:\s*$/.test(c) && !/^\s*:-+:\s*$/.test(c));
        const numCol = head.map((_, k) => align[k] || (rows.length > 0 && rows.every((r) => !r[k] || isNum(r[k]))));
        const cls = (k) => (numCol[k] ? ' class="num"' : "");
        out.push('<div class="table-wrap"><table><thead><tr>' + head.map((c, k) => `<th${cls(k)}>${inline(c)}</th>`).join("") +
          "</tr></thead><tbody>" + rows.map((r) => "<tr>" + r.map((c, k) => `<td${cls(k)}>${inline(c)}</td>`).join("") + "</tr>").join("") +
          "</tbody></table></div>");
        continue;
      }
      if (/^\s*>/.test(line)) {
        const q = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) { q.push(lines[i].replace(/^\s*>\s?/, "")); i++; }
        out.push(`<blockquote>${render(q.join("\n"))}</blockquote>`);
        continue;
      }
      if (/^\s*([-*+]|\d+[.)])\s+/.test(line)) {
        const ordered = /^\s*\d+[.)]/.test(line);
        const items = [];
        while (i < lines.length && (/^\s*([-*+]|\d+[.)])\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
          const l = lines[i];
          const mm = l.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
          if (mm && mm[1].length < 2) items.push([mm[3]]);
          else items[items.length - 1].push(l.replace(/^\s{2,4}/, ""));
          i++;
        }
        const start = ordered ? (parseInt(line.trim(), 10) || 1) : 1;
        const tag = ordered ? "ol" : "ul";
        out.push(`<${tag}${ordered && start !== 1 ? ` start="${start}"` : ""}>` + items.map((it) => {
          const [first, ...rest] = it;
          let t = first;
          const cb = t.match(/^\[([ xX])\]\s+(.*)$/);
          if (cb) t = (cb[1] === " " ? "☐ " : "☑ ") + cb[2];
          return "<li>" + inline(t) + (rest.length ? render(rest.join("\n")) : "") + "</li>";
        }).join("") + `</${tag}>`);
        continue;
      }
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|\s*>|\s*([-*+]|\d+[.)])\s+|\u0001)/.test(lines[i]) &&
        !(lines[i].includes("|") && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1]))) {
        para.push(lines[i]); i++;
      }
      if (!para.length) { para.push(lines[i]); i++; }
      out.push(`<p>${para.map(inline).join("<br>")}</p>`);
    }
    return out.join("\n");
  }

  window.renderMarkdown = render;
  window.escapeHtml = esc;
})();
