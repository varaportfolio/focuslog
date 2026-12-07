"use strict";

const TARGET_FALLBACK = 120;
const TAG_PALETTE = [
  "#58a6ff",
  "#3fb950",
  "#d2a8ff",
  "#f0883e",
  "#ff7b72",
  "#79c0ff",
  "#e3b341",
  "#56d4dd",
];

const state = {
  stats: null,
  sessions: [],
  hover: null,
  tagColors: new Map(),
  chartMetrics: null,
};

const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (chars) => {
    switch (chars) {
      case "&":
        return "&amp;";
      case "<":
        return "&lt;";
      case ">":
        return "&gt;";
      case '"':
        return "&quot;";
      default:
        return "&#39;";
    }
  });
}

function formatDetail(detail) {
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (item && item.msg ? item.msg : JSON.stringify(item)))
      .join("; ");
  }
  if (detail && typeof detail === "object") {
    return JSON.stringify(detail);
  }
  return detail ? String(detail) : "";
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    let message = response.statusText;
    try {
      const body = await response.json();
      message = formatDetail(body.detail) || message;
    } catch (error) {
      /* non-JSON error body */
    }
    throw new Error(message);
  }
  if (response.status === 204) {
    return null;
  }
  return response.json();
}

function setStatus(kind, text) {
  const status = $("#status");
  status.className = `status status--${kind}`;
  $("#statusText").textContent = text;
}

function setHint(text, variant) {
  const hint = $("#formHint");
  hint.textContent = text || "";
  hint.className = "form-hint" + (variant ? ` is-${variant}` : "");
}

function colorFor(tag) {
  if (!state.tagColors.has(tag)) {
    state.tagColors.set(tag, TAG_PALETTE[state.tagColors.size % TAG_PALETTE.length]);
  }
  return state.tagColors.get(tag);
}

function dateLabel(isoDate) {
  const parsed = new Date(`${isoDate}T00:00:00`);
  return parsed.toLocaleDateString(undefined, {
    weekday: "long",
    month: "short",
    day: "numeric",
  });
}

function shortDate(isoDate) {
  const parsed = new Date(`${isoDate}T00:00:00`);
  return parsed.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function timeLabel(timestamp) {
  const parsed = new Date(timestamp);
  const now = new Date();
  const sameDay =
    parsed.getFullYear() === now.getFullYear() &&
    parsed.getMonth() === now.getMonth() &&
    parsed.getDate() === now.getDate();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const isYesterday =
    parsed.getFullYear() === yesterday.getFullYear() &&
    parsed.getMonth() === yesterday.getMonth() &&
    parsed.getDate() === yesterday.getDate();

  const time = parsed.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
  });
  if (sameDay) return `Today · ${time}`;
  if (isYesterday) return `Yesterday · ${time}`;
  const day = parsed.toLocaleDateString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
  });
  return `${day} · ${time}`;
}

function renderToday(stats) {
  const today = stats.today;
  const target = today.target || TARGET_FALLBACK;
  const percent = target ? Math.round((today.minutes / target) * 100) : 0;
  const fill = $("#progressFill");
  const progress = $("#progress");

  $("#todayMinutes").textContent = today.minutes;
  $("#targetMinutes").textContent = target;
  $("#todaySessions").textContent = today.sessions;
  $("#todayDate").textContent = dateLabel(today.date);
  $("#progressPercent").textContent = `${percent}%`;

  fill.style.width = `${Math.min(100, percent)}%`;
  fill.classList.toggle("is-complete", today.minutes >= target);

  progress.setAttribute("aria-valuemax", String(target));
  progress.setAttribute("aria-valuenow", String(today.minutes));

  if (today.minutes >= target) {
    $("#progressStatus").textContent =
      today.minutes > target
        ? `${today.minutes - target}m past target ✔`
        : "Target reached ✔";
  } else {
    $("#progressStatus").textContent = `${target - today.minutes}m to go`;
  }
}

function roundedTopRect(ctx, x, y, width, height, radius) {
  const r = Math.max(0, Math.min(radius, width / 2, height));
  ctx.beginPath();
  ctx.moveTo(x, y + height);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.lineTo(x + width - r, y);
  ctx.quadraticCurveTo(x + width, y, x + width, y + r);
  ctx.lineTo(x + width, y + height);
  ctx.closePath();
}

function renderChart() {
  if (!state.stats) return;
  const canvas = $("#chart");
  const wrap = $("#chartWrap");
  const ctx = canvas.getContext("2d");
  const width = Math.max(wrap.clientWidth, 280);
  const height = 260;
  const dpr = window.devicePixelRatio || 1;

  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  canvas.style.width = `${width}px`;
  canvas.style.height = `${height}px`;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const days = state.stats.days;
  const target = state.stats.target || TARGET_FALLBACK;
  const pad = { top: 26, right: 10, bottom: 36, left: 38 };
  const plotWidth = width - pad.left - pad.right;
  const plotHeight = height - pad.top - pad.bottom;
  const peak = Math.max(target, ...days.map((day) => day.minutes), 30);
  const scaleMax = Math.ceil(peak / 30) * 30;
  const slot = plotWidth / days.length;
  const barWidth = Math.min(46, slot * 0.56);

  const ticks = [...new Set([0, Math.round(target / 2), target, scaleMax])]
    .filter((tick) => tick <= scaleMax)
    .sort((a, b) => a - b);

  ctx.font = '11px "Inter", "Segoe UI", system-ui, sans-serif';
  ctx.textBaseline = "middle";
  ctx.textAlign = "right";
  for (const tick of ticks) {
    const y = pad.top + plotHeight - (tick / scaleMax) * plotHeight;
    ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(pad.left + plotWidth, y);
    ctx.stroke();
    ctx.fillStyle = "rgba(148, 163, 184, 0.8)";
    ctx.fillText(`${tick}m`, pad.left - 8, y);
  }

  const hover = state.hover;
  days.forEach((day, index) => {
    const x = pad.left + slot * index;
    const barX = x + (slot - barWidth) / 2;
    const baseline = pad.top + plotHeight;

    if (day.is_today || index === hover) {
      ctx.fillStyle = day.is_today
        ? "rgba(88, 166, 255, 0.09)"
        : "rgba(230, 237, 243, 0.05)";
      ctx.beginPath();
      const columnTop = pad.top - 10;
      ctx.roundRect
        ? ctx.roundRect(x + 2, columnTop, slot - 4, baseline - columnTop + 6, 10)
        : ctx.rect(x + 2, columnTop, slot - 4, baseline - columnTop + 6);
      ctx.fill();
    }

    if (day.minutes > 0) {
      const segments = Object.entries(day.tags).sort((a, b) => b[1] - a[1]);
      let stacked = 0;
      segments.forEach(([tag, minutes], segmentIndex) => {
        const segmentHeight = (minutes / scaleMax) * plotHeight;
        const y = baseline - stacked - segmentHeight;
        ctx.fillStyle = colorFor(tag);
        ctx.globalAlpha = index === hover ? 1 : 0.9;
        if (segmentIndex === segments.length - 1) {
          roundedTopRect(ctx, barX, y, barWidth, segmentHeight, 6);
          ctx.fill();
        } else {
          ctx.fillRect(barX, y, barWidth, segmentHeight + 0.5);
        }
        ctx.globalAlpha = 1;
        stacked += segmentHeight;
      });
    } else {
      ctx.fillStyle = "rgba(148, 163, 184, 0.22)";
      roundedTopRect(ctx, barX, baseline - 3, barWidth, 3, 1.5);
      ctx.fill();
    }

    ctx.textAlign = "center";
    ctx.fillStyle = day.is_today ? "#e6edf3" : "rgba(148, 163, 184, 0.9)";
    ctx.font = `${day.is_today ? "600 " : ""}12px "Inter", "Segoe UI", system-ui, sans-serif`;
    ctx.fillText(day.label, x + slot / 2, height - 16);

    if (day.minutes > 0) {
      const topY = baseline - (day.minutes / scaleMax) * plotHeight;
      ctx.fillStyle = day.is_today ? "#e6edf3" : "rgba(203, 213, 225, 0.85)";
      ctx.font = `600 11px "Inter", "Segoe UI", system-ui, sans-serif`;
      ctx.fillText(`${day.minutes}m`, x + slot / 2, Math.max(topY - 9, pad.top - 4));
    }
  });

  state.chartMetrics = {
    left: pad.left,
    top: pad.top,
    slot,
    plotWidth,
    baseline: pad.top + plotHeight,
    scaleMax,
  };
}

function renderLegend() {
  const legend = $("#legend");
  legend.textContent = "";
  if (!state.stats) return;

  const totals = new Map();
  for (const day of state.stats.days) {
    for (const [tag, minutes] of Object.entries(day.tags)) {
      totals.set(tag, (totals.get(tag) || 0) + minutes);
    }
  }

  const ordered = [...totals.entries()].sort((a, b) => b[1] - a[1]);
  for (const [tag, minutes] of ordered) {
    const item = document.createElement("li");
    const dot = document.createElement("span");
    dot.className = "dot";
    dot.style.background = colorFor(tag);
    const label = document.createElement("span");
    label.textContent = `${tag} ${minutes}m`;
    item.append(dot, label);
    legend.append(item);
  }
}

function renderSessions() {
  const list = $("#sessionList");
  const count = $("#sessionCount");
  list.textContent = "";
  count.textContent = state.stats ? `${state.stats.total_sessions} total` : "";

  if (!state.sessions.length) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "No sessions yet — log one below or seed the demo data.";
    list.append(empty);
    return;
  }

  for (const session of state.sessions) {
    const item = document.createElement("li");
    item.className = "session";

    const main = document.createElement("div");
    main.className = "session-main";
    const task = document.createElement("p");
    task.className = "session-task";
    task.textContent = session.task;
    const meta = document.createElement("p");
    meta.className = "session-meta";
    meta.textContent = timeLabel(session.timestamp);
    main.append(task, meta);

    const tag = document.createElement("span");
    tag.className = "tag-pill";
    tag.style.setProperty("--tag-color", colorFor(session.tag));
    tag.textContent = session.tag;

    const minutes = document.createElement("span");
    minutes.className = "session-minutes";
    minutes.textContent = `${session.minutes}m`;

    item.append(main, tag, minutes);
    list.append(item);
  }
}

function renderAll() {
  if (!state.stats) return;
  const tags = [
    ...new Set([
      ...state.stats.days.flatMap((day) => Object.keys(day.tags)),
      ...state.sessions.map((session) => session.tag),
    ]),
  ].sort();
  state.tagColors = new Map();
  tags.forEach(colorFor);

  renderToday(state.stats);
  renderChart();
  renderLegend();
  renderSessions();
  $("#chartTotal").textContent = `${state.stats.total_minutes_7d}m in 7 days`;
}

function showTooltip(index, event) {
  const metrics = state.chartMetrics;
  const tip = $("#chartTip");
  if (!metrics || index == null) {
    tip.hidden = true;
    return;
  }
  const day = state.stats.days[index];
  if (!day) {
    tip.hidden = true;
    return;
  }

  const rows = Object.entries(day.tags)
    .sort((a, b) => b[1] - a[1])
    .map(
      ([tag, minutes]) =>
        `<div class="tip-row"><span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:${colorFor(
          tag,
        )};margin-right:6px"></span>${escapeHtml(tag)}</span><b>${minutes}m</b></div>`,
    )
    .join("");

  tip.innerHTML =
    `<strong>${escapeHtml(dateLabel(day.date))}</strong>` +
    rows +
    `<div class="tip-row"><span>Total</span><b>${day.minutes}m</b></div>`;

  const canvas = $("#chart");
  const rect = canvas.getBoundingClientRect();
  const anchorX = metrics.left + metrics.slot * index + metrics.slot / 2;
  const barTop =
    metrics.baseline - (day.minutes / metrics.scaleMax) * (metrics.baseline - metrics.top);
  tip.style.left = `${anchorX}px`;
  tip.style.top = `${Math.max(barTop - 6, 34)}px`;
  tip.hidden = false;

  if (event) {
    const offsetY = event.clientY - rect.top;
    if (offsetY < metrics.top - 14 || offsetY > metrics.baseline + 10) {
      tip.hidden = true;
    }
  }
}

function handlePointerMove(event) {
  if (!state.stats || !state.chartMetrics) return;
  const rect = $("#chart").getBoundingClientRect();
  const x = event.clientX - rect.left;
  const { left, slot, plotWidth } = state.chartMetrics;

  let index = null;
  if (x >= left && x <= left + plotWidth) {
    index = Math.floor((x - left) / slot);
    if (index < 0 || index >= state.stats.days.length) index = null;
  }

  if (index !== state.hover) {
    state.hover = index;
    renderChart();
  }
  showTooltip(index, event);
}

function handlePointerLeave() {
  state.hover = null;
  $("#chartTip").hidden = true;
  renderChart();
}

async function refresh() {
  setStatus("syncing", "Syncing…");
  try {
    const [stats, sessions] = await Promise.all([
      api("/api/stats"),
      api("/api/sessions?limit=8"),
    ]);
    state.stats = stats;
    state.sessions = sessions.sessions;
    renderAll();
    setStatus("live", "Live");
  } catch (error) {
    setStatus("offline", "Offline");
    setHint(`Could not reach the API: ${error.message}`, "error");
    console.error(error);
  }
}

function bindSeed() {
  const button = $("#seedBtn");
  button.addEventListener("click", async () => {
    if (
      !window.confirm(
        "Replace your current sessions with 7 days of realistic demo data?",
      )
    ) {
      return;
    }
    button.disabled = true;
    const original = button.textContent;
    button.textContent = "Seeding…";
    setHint("");
    try {
      const result = await api("/api/seed", { method: "POST" });
      await refresh();
      setHint(result.message || "Demo data seeded.", "ok");
    } catch (error) {
      setHint(`Seeding failed: ${error.message}`, "error");
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  });
}

function bindForm() {
  const form = $("#sessionForm");
  const button = $("#submitBtn");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const task = $("#taskInput").value.trim();
    const minutesValue = $("#minutesInput").value;
    const minutes = Number(minutesValue);
    const tag = $("#tagInput").value.trim() || "general";

    if (!task) {
      setHint("Task is required.", "error");
      $("#taskInput").focus();
      return;
    }
    if (!Number.isInteger(minutes) || minutes <= 0 || minutes > 1440) {
      setHint("Minutes must be a whole number between 1 and 1440.", "error");
      $("#minutesInput").focus();
      return;
    }

    button.disabled = true;
    const original = button.textContent;
    button.textContent = "Saving…";
    setHint("");

    try {
      const result = await api("/api/sessions", {
        method: "POST",
        body: JSON.stringify({ task, minutes, tag }),
      });
      $("#taskInput").value = "";
      await refresh();
      setHint(
        `Logged ${result.session.minutes}m · ${result.session.tag}.`,
        "ok",
      );
    } catch (error) {
      setHint(`Could not log session: ${error.message}`, "error");
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
  });
}

function init() {
  bindSeed();
  bindForm();

  const canvas = $("#chart");
  canvas.addEventListener("pointermove", handlePointerMove);
  canvas.addEventListener("pointerleave", handlePointerLeave);
  canvas.addEventListener("pointerdown", handlePointerMove);

  if ("ResizeObserver" in window) {
    new ResizeObserver(() => renderChart()).observe($("#chartWrap"));
  } else {
    window.addEventListener("resize", renderChart);
  }

  refresh();
  window.setInterval(refresh, 60000);
}

init();
