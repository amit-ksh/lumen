/* Lumen design system v3: shared behaviour for the review pages.
   Everything degrades to a complete static page: values are written in the HTML,
   motion only replays them, and prefers-reduced-motion turns the motion off. */
(function () {
  "use strict";
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const Lumen = (window.Lumen = { reduce, $, $$ });

  /* icons */
  Lumen.icons = function () {
    if (window.lucide) window.lucide.createIcons({ attrs: { "aria-hidden": "true" } });
  };

  /* theme: one button cycles system -> light -> dark */
  const THEME_KEY = "lumen-ds-theme";
  const order = ["system", "light", "dark"];
  const iconFor = { system: "monitor", light: "sun", dark: "moon" };
  function currentTheme() {
    const t = document.documentElement.getAttribute("data-theme");
    return t === "light" || t === "dark" ? t : "system";
  }
  function applyTheme(choice) {
    if (choice === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", choice);
    try {
      if (choice === "system") localStorage.removeItem(THEME_KEY);
      else localStorage.setItem(THEME_KEY, choice);
    } catch (e) {
      /* the choice still applies to this view */
    }
    $$("[data-theme-toggle]").forEach((btn) => {
      const next = order[(order.indexOf(choice) + 1) % 3];
      btn.setAttribute("aria-label", `Theme: ${choice}. Switch to ${next}`);
      btn.dataset.tip = `Theme: ${choice}`;
      btn.innerHTML = `<i data-lucide="${iconFor[choice]}"></i>`;
    });
    Lumen.icons();
  }
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") document.documentElement.setAttribute("data-theme", saved);
  } catch (e) {
    /* storage unavailable */
  }
  document.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-theme-toggle]");
    if (!btn) return;
    applyTheme(order[(order.indexOf(currentTheme()) + 1) % 3]);
  });

  /* count-up: the final value is already in the HTML; this only replays it once in view */
  function countUp(el) {
    const target = parseFloat(el.dataset.count);
    const decimals = (el.dataset.count.split(".")[1] || "").length;
    const suffix = el.dataset.suffix || "";
    if (reduce || !isFinite(target)) return;
    const start = performance.now();
    const dur = 1100;
    function frame(now) {
      const t = Math.min(1, (now - start) / dur);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = (target * eased).toFixed(decimals) + suffix;
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  /* reveal: elements stay visible; entering the viewport plays a short rise once */
  const seen = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const el = entry.target;
        seen.unobserve(el);
        if (el.classList.contains("reveal")) el.classList.add("in");
        if (el.dataset.count !== undefined) countUp(el);
        if (el.classList.contains("chart")) el.classList.add("drawn");
        el.dispatchEvent(new CustomEvent("lumen:visible"));
      }
    },
    { threshold: 0.25 },
  );
  Lumen.watch = (el) => seen.observe(el);

  /* dialogs: [data-open="id"], [data-close], click on the backdrop closes */
  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-open]");
    if (opener) {
      const dialog = document.getElementById(opener.dataset.open);
      if (dialog && !dialog.open) {
        dialog.showModal();
        const first = dialog.querySelector("input, select, button:not([data-close])");
        if (first) first.focus();
      }
      return;
    }
    if (event.target.closest("[data-close]")) {
      event.target.closest("dialog")?.close();
      return;
    }
    if (event.target instanceof HTMLDialogElement) event.target.close();
  });

  /* toast */
  Lumen.toast = function (html, icon = "bell") {
    let region = $(".toast-region");
    if (!region) {
      region = document.createElement("div");
      region.className = "toast-region";
      region.setAttribute("role", "status");
      region.setAttribute("aria-live", "polite");
      document.body.append(region);
    }
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.innerHTML = `<span class="tile accent"><i data-lucide="${icon}"></i></span><div class="grow">${html}</div><button class="btn btn-ghost btn-icon btn-sm" aria-label="Dismiss" data-dismiss><i data-lucide="x"></i></button>`;
    region.append(toast);
    Lumen.icons();
    const remove = () => {
      toast.classList.add("leaving");
      setTimeout(() => toast.remove(), reduce ? 0 : 220);
    };
    toast.querySelector("[data-dismiss]").addEventListener("click", remove);
    setTimeout(remove, 6000);
  };

  /* segmented controls and tab lists */
  document.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-seg] > button");
    if (!btn) return;
    const group = btn.parentElement;
    const attr = group.getAttribute("role") === "tablist" ? "aria-selected" : "aria-pressed";
    for (const b of group.children) b.setAttribute(attr, String(b === btn));
    group.dispatchEvent(new CustomEvent("lumen:change", { detail: btn.dataset.value }));
  });

  /* UTC clock pill */
  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  Lumen.utc = function (d = new Date(), seconds = false) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getUTCDate()} ${months[d.getUTCMonth()]} ${d.getUTCFullYear()}, ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}${seconds ? ":" + pad(d.getUTCSeconds()) : ""} UTC`;
  };
  function tickClocks() {
    const d = new Date();
    $$("[data-clock]").forEach((el) => {
      el.textContent = `${days[d.getUTCDay()]}, ${Lumen.utc(d)}`;
    });
  }

  /* line chart: one scale for marks, ticks and labels */
  Lumen.chart = function (host, values, labels, opts = {}) {
    const W = 640;
    const H = 220;
    const pad = { l: 38, r: 12, t: 24, b: 28 };
    const max = opts.max ?? Math.ceil(Math.max(...values) / 10) * 10;
    const x = (i) => pad.l + (i * (W - pad.l - pad.r)) / (values.length - 1);
    const y = (v) => pad.t + (1 - v / max) * (H - pad.t - pad.b);
    const pts = values.map((v, i) => [x(i), y(v)]);
    const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
    const area = `${line} L ${x(values.length - 1)} ${H - pad.b} L ${x(0)} ${H - pad.b} Z`;
    const ticks = [0, max / 2, max];
    const id = "g" + Math.random().toString(36).slice(2, 7);
    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${opts.label || "Chart"}">
        <defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stop-color="var(--chart-1)" stop-opacity="0.28"/>
          <stop offset="1" stop-color="var(--chart-1)" stop-opacity="0"/></linearGradient></defs>
        <g class="grid">${ticks.map((t) => `<line x1="${pad.l}" x2="${W - pad.r}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>
        <g class="axis">${ticks.map((t) => `<text x="${pad.l - 8}" y="${y(t) + 4}" text-anchor="end">${t}</text>`).join("")}
          <text x="${pad.l}" y="${H - 6}">${labels[0]}</text>
          <text x="${W - pad.r}" y="${H - 6}" text-anchor="end">${labels[labels.length - 1]}</text></g>
        <rect class="focus-band" y="${pad.t}" height="${H - pad.t - pad.b}" width="22" rx="6"/>
        <path class="area" d="${area}" fill="url(#${id})"/>
        <path class="line" d="${line}"/>
        ${pts.map((p) => `<circle class="dot" cx="${p[0]}" cy="${p[1]}" r="3.6"/>`).join("")}
      </svg>
      <span class="tip" style="opacity:0"></span>`;
    const path = host.querySelector(".line");
    host.style.setProperty("--len", Math.ceil(path.getTotalLength()));
    const svg = host.querySelector("svg");
    const tip = host.querySelector(".tip");
    const band = host.querySelector(".focus-band");
    svg.addEventListener("pointermove", (event) => {
      const r = svg.getBoundingClientRect();
      const vx = ((event.clientX - r.left) / r.width) * W;
      let i = Math.round(((vx - pad.l) / (W - pad.l - pad.r)) * (values.length - 1));
      i = Math.max(0, Math.min(values.length - 1, i));
      tip.style.opacity = 1;
      tip.style.left = (pts[i][0] / W) * 100 + "%";
      tip.style.top = (pts[i][1] / H) * 100 + "%";
      tip.textContent = `${values[i]} ${opts.unit || ""} · ${labels[i]}`;
      band.setAttribute("x", pts[i][0] - 11);
      band.style.opacity = 1;
    });
    svg.addEventListener("pointerleave", () => {
      tip.style.opacity = 0;
      band.style.opacity = 0;
    });
    Lumen.watch(host);
  };

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(currentTheme());
    $$(".reveal, [data-count]").forEach((el) => seen.observe(el));
    tickClocks();
    setInterval(tickClocks, 30000);
  });
})();
