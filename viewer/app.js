(() => {
  const tooltip = document.getElementById("tooltip");
  const timelineEl = document.getElementById("timeline");
  const flameEl = document.getElementById("flame");
  const tableBody = document.querySelector("#span-table tbody");
  const summaryEl = document.getElementById("summary");
  const selectEl = document.getElementById("trace-select");

  const KIND_COLOR = {
    llm: "var(--llm)",
    tool: "var(--tool)",
    agent: "var(--agent)",
    other: "var(--other)",
  };

  function showTip(evt, text) {
    tooltip.hidden = false;
    tooltip.textContent = text;
    const x = Math.min(evt.clientX + 12, window.innerWidth - 340);
    const y = Math.min(evt.clientY + 12, window.innerHeight - 120);
    tooltip.style.left = `${x}px`;
    tooltip.style.top = `${y}px`;
  }

  function hideTip() {
    tooltip.hidden = true;
  }

  function spanTip(s) {
    const lines = [
      s.name,
      `kind: ${s.kind}`,
      `duration: ${s.duration_ms.toFixed(1)} ms`,
    ];
    if (s.kind === "llm") {
      lines.push(`model: ${s.model || "-"}`);
      lines.push(`tokens in/out: ${s.tokens_in}/${s.tokens_out}`);
      lines.push(`cache read/write: ${s.cache_read_tokens}/${s.cache_write_tokens}`);
      lines.push(`cost: $${Number(s.cost_usd).toFixed(6)}`);
    }
    if (s.kind === "tool") {
      lines.push(`tool: ${s.tool_name || s.name}`);
      lines.push(`success: ${s.success}`);
    }
    return lines.join("\n");
  }

  function renderTimeline(trace) {
    const spans = trace.spans || [];
    const crit = new Set(trace.critical_path || []);
    const t0 = trace.start_ms || 0;
    const dur = Math.max(trace.duration_ms || 1, 1);
    const rowH = 26;
    const padL = 160;
    const padR = 24;
    const width = Math.max(timelineEl.clientWidth || 900, 640);
    const plotW = width - padL - padR;
    const height = Math.max(spans.length * rowH + 20, 80);

    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", String(width));
    svg.setAttribute("height", String(height));
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    spans
      .slice()
      .sort((a, b) => a.start_ms - b.start_ms)
      .forEach((s, i) => {
        const y = 10 + i * rowH;
        const x = padL + ((s.start_ms - t0) / dur) * plotW;
        const w = Math.max(((s.duration_ms || 0) / dur) * plotW, 2);
        const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
        label.setAttribute("x", "8");
        label.setAttribute("y", String(y + 14));
        label.setAttribute("class", "label");
        label.textContent = s.name.length > 22 ? s.name.slice(0, 21) + "…" : s.name;
        svg.appendChild(label);

        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("x", String(x));
        rect.setAttribute("y", String(y));
        rect.setAttribute("width", String(w));
        rect.setAttribute("height", "18");
        rect.setAttribute("rx", "3");
        rect.setAttribute("fill", KIND_COLOR[s.kind] || KIND_COLOR.other);
        rect.setAttribute("class", crit.has(s.span_id) ? "bar critical" : "bar");
        rect.addEventListener("mousemove", (e) => showTip(e, spanTip(s)));
        rect.addEventListener("mouseleave", hideTip);
        svg.appendChild(rect);
      });

    timelineEl.innerHTML = "";
    timelineEl.appendChild(svg);
  }

  function buildTree(spans) {
    const byId = Object.fromEntries(spans.map((s) => [s.span_id, s]));
    const children = {};
    spans.forEach((s) => {
      const p = s.parent_id && byId[s.parent_id] ? s.parent_id : null;
      if (!children[p]) children[p] = [];
      children[p].push(s);
    });
    Object.values(children).forEach((arr) => arr.sort((a, b) => a.start_ms - b.start_ms));
    return children;
  }

  function renderFlame(trace) {
    const spans = trace.spans || [];
    const crit = new Set(trace.critical_path || []);
    const children = buildTree(spans);
    const roots = children[null] || spans;
    const total = Math.max(
      roots.reduce((acc, s) => acc + (s.duration_ms || 0), 0),
      trace.duration_ms || 1,
      1
    );

    const width = Math.max(flameEl.clientWidth || 900, 640);
    const rowH = 28;
    const levels = [];

    function walk(span, depth, x0, x1) {
      if (!levels[depth]) levels[depth] = [];
      levels[depth].push({ span, x0, x1 });
      const kids = children[span.span_id] || [];
      const kidTotal = kids.reduce((a, k) => a + (k.duration_ms || 0), 0) || 1;
      let cursor = x0;
      const spanW = x1 - x0;
      kids.forEach((k) => {
        const frac = (k.duration_ms || 0) / kidTotal;
        const w = Math.max(spanW * frac, 0);
        walk(k, depth + 1, cursor, cursor + w);
        cursor += w;
      });
    }

    let x = 0;
    roots.forEach((r) => {
      const w = ((r.duration_ms || 0) / total) * width;
      walk(r, 0, x, x + Math.max(w, 2));
      x += Math.max(w, 2);
    });

    const height = Math.max(levels.length * rowH + 16, 80);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", String(width));
    svg.setAttribute("height", String(height));
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    levels.forEach((row, depth) => {
      row.forEach(({ span, x0, x1 }) => {
        const w = Math.max(x1 - x0, 2);
        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("x", String(x0));
        rect.setAttribute("y", String(8 + depth * rowH));
        rect.setAttribute("width", String(w));
        rect.setAttribute("height", String(rowH - 4));
        rect.setAttribute("rx", "3");
        rect.setAttribute("fill", KIND_COLOR[span.kind] || KIND_COLOR.other);
        rect.setAttribute("class", crit.has(span.span_id) ? "bar critical" : "bar");
        rect.addEventListener("mousemove", (e) => showTip(e, spanTip(span)));
        rect.addEventListener("mouseleave", hideTip);
        svg.appendChild(rect);

        if (w > 48) {
          const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
          label.setAttribute("x", String(x0 + 6));
          label.setAttribute("y", String(8 + depth * rowH + 17));
          label.setAttribute("class", "label");
          label.textContent = span.name;
          svg.appendChild(label);
        }
      });
    });

    flameEl.innerHTML = "";
    flameEl.appendChild(svg);
  }

  function renderTable(trace) {
    const crit = new Set(trace.critical_path || []);
    tableBody.innerHTML = "";
    (trace.spans || [])
      .slice()
      .sort((a, b) => a.start_ms - b.start_ms)
      .forEach((s) => {
        const tr = document.createElement("tr");
        if (crit.has(s.span_id)) tr.classList.add("critical");
        tr.innerHTML = `
          <td>${escapeHtml(s.name)}</td>
          <td>${escapeHtml(s.kind)}</td>
          <td>${Number(s.duration_ms).toFixed(1)}</td>
          <td>${s.tokens_in || 0}/${s.tokens_out || 0}</td>
          <td>${s.cache_read_tokens || 0}</td>
          <td>${Number(s.cost_usd || 0).toFixed(6)}</td>
          <td>${crit.has(s.span_id) ? "yes" : ""}</td>
        `;
        tableBody.appendChild(tr);
      });
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderSummary(trace) {
    const parts = [
      `${trace.name}`,
      `${Number(trace.duration_ms).toFixed(0)} ms`,
      `${trace.total_tokens_in}/${trace.total_tokens_out} tokens`,
      `$${Number(trace.total_cost_usd).toFixed(4)}`,
    ];
    if (trace.metadata && trace.metadata.task_success != null) {
      parts.push(trace.metadata.task_success ? "success" : "fail");
    }
    summaryEl.textContent = parts.join(" · ");
  }

  async function loadTrace(name) {
    const url = name ? `/api/trace?name=${encodeURIComponent(name)}` : "/api/trace";
    const res = await fetch(url);
    if (!res.ok) throw new Error(`failed to load trace: ${res.status}`);
    const trace = await res.json();
    renderSummary(trace);
    renderTimeline(trace);
    renderFlame(trace);
    renderTable(trace);
  }

  async function init() {
    const listRes = await fetch("/api/traces");
    const list = await listRes.json();
    const files = list.traces || [];
    selectEl.innerHTML = "";
    files.forEach((f) => {
      const opt = document.createElement("option");
      opt.value = f;
      opt.textContent = f;
      selectEl.appendChild(opt);
    });
    const preferred = files.includes("sample_trace.json")
      ? "sample_trace.json"
      : files[0];
    if (preferred) {
      selectEl.value = preferred;
      await loadTrace(preferred);
    }
    selectEl.addEventListener("change", () => loadTrace(selectEl.value));
    window.addEventListener("resize", () => {
      if (selectEl.value) loadTrace(selectEl.value);
    });
  }

  init().catch((err) => {
    summaryEl.textContent = String(err);
  });
})();
