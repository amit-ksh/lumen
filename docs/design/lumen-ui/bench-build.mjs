// Lumen hero figure: "Header-only bench". Built with the Anatomy kit.
// A packet card leaves a synthetic QNX device, passes a passive tap, has its payload cut off
// at the transport header by a guillotine (offcut drops into a bin: 0 B kept) and the header
// strip reaches a dial gauge that sums header-derived bytes against the approved limit.
// Writes: bench-preview.html (standalone, for checks) and bench-figure.js (drop-in for the landing).
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const SKILL = "C:/Users/<user>/.agents/skills/anatomy";
const k = await import("file:///" + SKILL + "/kit/iso-kit.mjs");
const { kitScript } = await import("file:///" + SKILL + "/scripts/inline-kit.mjs");
const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = process.argv[2] || HERE;

const WIDTH = 760;
const HEIGHT = 430;

/* ---------- the model (true numbers) ---------- */
const HEADER_B = 42; // Ethernet 14 + IPv4 20 + UDP 8
const NORMAL_B = 214; // telemetry datagram, as in the lab feed
const BURST_B = 1381; // sized so ~30 s of burst lands near the recorded 69,064 B
const LIMIT_B = 32768; // approved per-connection limit (NET-004 baseline)
const SCALE_B = 65536; // dial full scale
const WINDOW_S = 30;

/* ---------- world layout (x right, y toward the front-left, z up) ---------- */
const PLATE = { x: -168, y: -66, w: 336, d: 132, r: 9 };
const PLATE_H = 12;
const FOOT_H = 5;
const DEVICE = { x: -158, y: -30, w: 46, d: 60, r: 4 };
const DEVICE_H = 52;
const RAIL_Y = [-17, 13];
const BELT = { x: -112, y: -13, w: 214, d: 26, r: 3 };
const BELT_Z = 18;
const BELT_TOP = BELT_Z + 2;
const TAP_X = -84;
const BLADE_X = -20;
const BLADE_REST = 34;
const CARD_L = 30;
const CARD_D = 18;
const HEAD_L = 8;
const BIN = { x: -48, y: 30, w: 44, d: 30, r: 3 };
const BIN_H = 15;
const PED = { x: 112, y: -26, w: 50, d: 52, r: 5 };
const PED_H = 22;
const DIAL = [137, 0];
const DIAL_R = 20;
const DIAL_Z = PED_H;
const DIAL_TOP = DIAL_Z + 7;
const LAMP = [154, 19];

const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), [DEVICE.x, DEVICE.y, DEVICE_H + 2], [BLADE_X, -24, 64], [BIN.x, BIN.y + BIN.d, 0]],
  WIDTH,
  HEIGHT,
  { pad: 26, azimuth: 40 },
);
const at = (p) => k.iso(p, P);
const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (pts, style) => k.dotsSvg(pts, style);
const byDepth = (pts) => [...pts].sort((a, b) => k.depthOf([a[0], a[1], 0], P) - k.depthOf([b[0], b[1], 0], P));

/* ---------- static parts ---------- */
function base() {
  const out = [`<path class="iso-halo" d="${k.haloOf(PLATE, -PLATE_H - FOOT_H, PLATE_H, P)}"/>`];
  for (const [x, y] of byDepth(k.corners(PLATE, 22))) {
    out.push(S(k.cylinder(x, y, 7.5, -PLATE_H - FOOT_H, 1.6, P, 28), { tone: "lo" }));
    out.push(S(k.cylinder(x, y, 5.6, -PLATE_H - FOOT_H + 1.6, FOOT_H - 1.6, P, 28), { tone: "mid" }));
  }
  out.push(S(k.slabOf(PLATE, -PLATE_H, PLATE_H, P, 9, 1.6), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(PLATE, 5), 0, P), { tone: "faint" }));
  const screws = k.corners(PLATE, 10);
  out.push(L(screws.map(([x, y]) => k.ring(x, y, 2.3, 0, P, 16)).join(""), { tone: "lo" }));
  out.push(D(screws.map(([x, y]) => at([x, y, 0])), { size: 0.5 }));
  // ruler strip along the front edge, with ticks hanging from its back edge
  const strip = { x: 6, y: PLATE.y + PLATE.d - 14, w: 96, d: 7, r: 1 };
  out.push(S(k.slabOf(strip, 0, 0.6, P, 3), { tone: "lo", crease: "none" }));
  const ticks = k.topTicks(strip.x + 4, strip.x + strip.w - 4, 4, 5, strip.y + 0.8, 0.6, [2, 3.8], P);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  out.push(D([at([strip.x + 2, strip.y + 3.5, 0.6]), at([strip.x + strip.w - 2, strip.y + 3.5, 0.6])], { size: 0.45 }));
  // label plate with three rule lines
  const label = { x: 112, y: PLATE.y + PLATE.d - 20, w: 40, d: 13, r: 1.5 };
  out.push(S(k.slabOf(label, 0, 0.8, P, 3), { tone: "mid", crease: "none" }));
  for (let i = 0; i < 3; i++) out.push(L(k.lineOnTop([label.x + 5, label.y + 3.4 + i * 3], [label.x + label.w - 5 - i * 6, label.y + 3.4 + i * 3], 0.8, P), { tone: "faint", free: true }));
  out.push(D([at([label.x + 2.2, label.y + 2.2, 0.8]), at([label.x + label.w - 2.2, label.y + label.d - 2.2, 0.8])], { size: 0.42 }));
  return out.join("");
}

function device() {
  const out = [];
  out.push(S(k.slabOf(DEVICE, 0, 4, P, 6, 0.6), { tone: "mid" }));
  const body = k.insetPlan(DEVICE, 2);
  out.push(S(k.slabOf(body, 4, DEVICE_H - 4, P, 6, 0.9), { tone: "hi", crease: "lo", inner: L(k.sideSeam(body, 16, P, 6), { tone: "faint" }) }));
  out.push(L(k.planOutline(k.insetPlan(body, 4), DEVICE_H, P), { tone: "faint" }));
  // screen inset and status LED on the top
  const screen = { x: body.x + 7, y: body.y + 8, w: 26, d: 18, r: 2 };
  out.push(S(k.slabOf(screen, DEVICE_H, 0.6, P, 3), { tone: "lo", crease: "none" }));
  for (let i = 0; i < 3; i++) out.push(L(k.lineOnTop([screen.x + 3, screen.y + 4 + i * 4], [screen.x + 3 + 18 - i * 5, screen.y + 4 + i * 4], DEVICE_H + 0.6, P), { tone: "faint", free: true }));
  out.push(`<g data-part="led">${D([at([body.x + body.w - 8, body.y + body.d - 8, DEVICE_H])], { size: 1.1, tone: "hi" })}</g>`);
  out.push(L(k.ring(body.x + body.w - 8, body.y + body.d - 8, 2.4, DEVICE_H, P, 18), { tone: "lo" }));
  // vents on the top
  out.push(D(k.dotGrid(body.x + 8, body.y + 34, 6, 3, 3.6, DEVICE_H, P), { size: 0.38, tone: "lo" }));
  // outlet throat on the +x face, where cards leave
  const throat = { x: DEVICE.x + DEVICE.w - 2, y: -12, w: 6, d: 24, r: 1.2 };
  out.push(S(k.slabOf(throat, BELT_Z - 2, 10, P, 3, 0.4), { tone: "mid" }));
  out.push(D([at([throat.x + 3, throat.y + 2, BELT_Z + 8]), at([throat.x + 3, throat.y + throat.d - 2, BELT_Z + 8])], { size: 0.4 }));
  return out.join("");
}

function conveyorBack() {
  const out = [];
  // legs under the rails, at both ends
  for (const x of [BELT.x + 10, BELT.x + BELT.w - 10]) for (const y of RAIL_Y) out.push(S(k.slabOf({ x: x - 3, y: y - 1, w: 6, d: 6, r: 1 }, 0, BELT_Z - 2, P, 3, 0.4), { tone: "mid" }));
  out.push(S(k.slabOf({ x: BELT.x, y: RAIL_Y[0], w: BELT.w, d: 4, r: 1 }, BELT_Z - 6, 9, P, 3, 0.5), { tone: "mid" }));
  out.push(S(k.slabOf(BELT, BELT_Z, 2, P, 4, 0.4), { tone: "lo", crease: "none" }));
  // belt slats: each runs edge to edge across the belt top
  const slats = [];
  for (let x = BELT.x + 6; x < BELT.x + BELT.w - 4; x += 6) slats.push(k.lineOnTop([x, BELT.y], [x, BELT.y + BELT.d], BELT_TOP, P));
  out.push(L(slats.join(""), { tone: "faint" }));
  // end block at the far end where headers leave
  out.push(S(k.slabOf({ x: BELT.x + BELT.w, y: -15, w: 6, d: 30, r: 1.4 }, BELT_Z - 6, 10, P, 3, 0.4), { tone: "mid" }));
  return out.join("");
}
function conveyorFront() {
  const out = [];
  out.push(S(k.slabOf({ x: BELT.x, y: RAIL_Y[1], w: BELT.w, d: 4, r: 1 }, BELT_Z - 6, 9, P, 3, 0.5), { tone: "mid" }));
  const bolts = [];
  for (let x = BELT.x + 12; x < BELT.x + BELT.w; x += 24) bolts.push(at([x, RAIL_Y[1] + 4, BELT_Z - 1.5]));
  out.push(D(bolts, { size: 0.42 }));
  return out.join("");
}

function tap(part) {
  // a passive pickup bridge over the belt: it only looks
  const out = [];
  const post = (y) => {
    out.push(S(k.cylinder(TAP_X, y, 4, 0, 2, P, 20), { tone: "mid" }));
    out.push(S(k.cylinder(TAP_X, y, 2.4, 2, 44, P, 20), { tone: "mid", crease: "none" }));
    out.push(L(k.sideArc(TAP_X, y, 2.4, 24, P, 12), { tone: "faint" }));
  };
  if (part === "back") post(-24);
  if (part === "front") {
    post(24);
    const bar = { x: TAP_X - 5, y: -27, w: 10, d: 54, r: 2 };
    out.push(S(k.slabOf(bar, 46, 6, P, 4, 0.5), { tone: "mid" }));
    out.push(L(k.planOutline(k.insetPlan(bar, 2), 52, P, 4), { tone: "faint" }));
    out.push(S(k.cylinder(TAP_X, 0, 4.4, 41, 5, P, 28), { tone: "hi", crease: "lo" }));
    out.push(L(k.ring(TAP_X, 0, 2.2, 41, P, 20), { tone: "lo" }));
    out.push(D([at([TAP_X, -22, 52]), at([TAP_X, 22, 52])], { size: 0.45 }));
  }
  return out.join("");
}

function guillotine(part) {
  const out = [];
  const upright = (y0) => {
    const plan = { x: BLADE_X - 7, y: y0, w: 14, d: 6, r: 1.4 };
    out.push(S(k.slabOf(plan, 0, 58, P, 3, 0.6), { tone: "mid", inner: L(k.sideSeam(plan, 30, P, 3), { tone: "faint" }) }));
    out.push(D([at([BLADE_X - 4, y0 + 3, 58]), at([BLADE_X + 4, y0 + 3, 58])], { size: 0.42 }));
  };
  if (part === "back") upright(-24);
  if (part === "front") {
    upright(18);
    const beam = { x: BLADE_X - 8, y: -25, w: 16, d: 50, r: 2 };
    out.push(S(k.slabOf(beam, 58, 7, P, 4, 0.6), { tone: "mid" }));
    out.push(L(k.planOutline(k.insetPlan(beam, 2.5), 65, P, 4), { tone: "faint" }));
    // actuator housing on the beam with a knurled cap
    out.push(S(k.cylinder(BLADE_X, 0, 5, 65, 6, P, 28), { tone: "mid" }));
    out.push(S(k.cylinder(BLADE_X, 0, 3.6, 71, 3, P, 24), { tone: "mid" }));
    out.push(L(k.knurl(BLADE_X, 0, 3.6, 71, 74, 18, P), { tone: "lo" }));
  }
  return out.join("");
}
const blade = () =>
  S(k.slabOf({ x: BLADE_X - 1.2, y: -16, w: 2.4, d: 32, r: 0.6 }, 0, 12, P, 2, 0.3), { tone: "hi", lit: true }) +
  S(k.slabOf({ x: BLADE_X - 2.4, y: -6, w: 4.8, d: 12, r: 1 }, 12, 12, P, 3, 0.3), { tone: "mid" });

function bin(part) {
  const out = [];
  const t = 1.6;
  if (part === "back") {
    out.push(`<path class="iso-halo" d="${k.haloOf(BIN, 0, BIN_H, P)}" style="opacity:.5"/>`);
    out.push(S(k.slabOf(BIN, 0, 1.4, P, 4), { tone: "lo" }));
    out.push(S(k.slabOf({ x: BIN.x, y: BIN.y, w: BIN.w, d: t, r: 0.6 }, 1.4, BIN_H - 1.4, P, 2), { tone: "mid" }));
    out.push(S(k.slabOf({ x: BIN.x, y: BIN.y, w: t, d: BIN.d, r: 0.6 }, 1.4, BIN_H - 1.4, P, 2), { tone: "mid" }));
  }
  if (part === "front") {
    out.push(S(k.slabOf({ x: BIN.x + BIN.w - t, y: BIN.y, w: t, d: BIN.d, r: 0.6 }, 1.4, BIN_H - 1.4, P, 2), { tone: "mid" }));
    out.push(S(k.slabOf({ x: BIN.x, y: BIN.y + BIN.d - t, w: BIN.w, d: t, r: 0.6 }, 1.4, BIN_H - 1.4, P, 2), { tone: "mid" }));
    out.push(D([at([BIN.x + 4, BIN.y + BIN.d, BIN_H - 3]), at([BIN.x + BIN.w - 4, BIN.y + BIN.d, BIN_H - 3])], { size: 0.42 }));
  }
  return out.join("");
}

function gauge() {
  const out = [];
  out.push(S(k.slabOf(PED, 0, PED_H, P, 5, 0.8), { tone: "mid", inner: L(k.sideSeam(PED, 6, P, 5), { tone: "faint" }) }));
  const [x, y] = DIAL;
  out.push(S(k.cylinder(x, y, DIAL_R, DIAL_Z, 7, P, 64, 0.8), { tone: "hi", crease: "lo" }));
  out.push(L(k.knurl(x, y, DIAL_R, DIAL_TOP - 3, DIAL_TOP, 80, P, 0.3), { tone: "lo" }));
  out.push(L(k.ring(x, y, DIAL_R - 2.2, DIAL_TOP, P, 64), { tone: "lo" }));
  const SPAN = (300 / 360) * Math.PI * 2;
  const FROM = -SPAN / 2;
  const ticks = k.radialTicks(x, y, DIAL_R - 3, 32, 4, DIAL_TOP, [1.3, 2.8], P, FROM, SPAN);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  // the approved limit: one red tick at half scale
  const lim = FROM + SPAN * (LIMIT_B / SCALE_B);
  out.push(L(k.lineOnTop([x + Math.sin(lim) * (DIAL_R - 7.5), y - Math.cos(lim) * (DIAL_R - 7.5)], [x + Math.sin(lim) * (DIAL_R - 2.2), y - Math.cos(lim) * (DIAL_R - 2.2)], DIAL_TOP, P), { tone: "red", free: "start" }));
  out.push(L(k.ring(x, y, 1.6, DIAL_TOP, P, 16), { tone: "mid" }));
  // alert lamp: a short post with a dome on the pedestal corner
  out.push(S(k.cylinder(LAMP[0], LAMP[1], 4.2, PED_H, 2, P, 24), { tone: "mid" }));
  out.push(`<g data-part="lamp">${S(k.cylinder(LAMP[0], LAMP[1], 3.2, PED_H + 2, 4.5, P, 24), { tone: "hi", crease: "lo" })}</g>`);
  out.push(D([at([PED.x + 4, PED.y + 4, PED_H]), at([PED.x + PED.w - 4, PED.y + 4, PED_H]), at([PED.x + 4, PED.y + PED.d - 4, PED_H])], { size: 0.45 }));
  return out.join("");
}
const SPAN = (300 / 360) * Math.PI * 2;
const needleAt = (share) => {
  const a = -SPAN / 2 + SPAN * Math.min(1, share);
  return k.lineOnTop([DIAL[0] - Math.sin(a) * 3.2, DIAL[1] + Math.cos(a) * 3.2], [DIAL[0] + Math.sin(a) * (DIAL_R - 4), DIAL[1] - Math.cos(a) * (DIAL_R - 4)], DIAL_TOP + 0.2, P);
};

/* ---------- cards: built once at x = 0, moved with translateAlong ---------- */
const cardHead = () => S(k.slabOf({ x: CARD_L - HEAD_L, y: -CARD_D / 2, w: HEAD_L, d: CARD_D, r: 0.8 }, BELT_TOP, 1.4, P, 2, 0.3), { tone: "hi", crease: "lo" });
function cardPayload() {
  const plan = { x: 0, y: -CARD_D / 2, w: CARD_L - HEAD_L - 0.6, d: CARD_D, r: 0.8 };
  return S(k.slabOf(plan, BELT_TOP, 1.4, P, 2, 0.3), { tone: "mid" }) + D(k.dotGrid(3, -CARD_D / 2 + 3, 5, 4, 4, BELT_TOP + 1.4, P), { size: 0.34, tone: "lo" });
}
const POOL = 9;
const cards = Array.from({ length: POOL }, (_, i) => `<g data-card="${i}" style="display:none"><g data-pay>${cardPayload()}</g><g data-head>${cardHead()}</g></g>`).join("");
const offcuts = Array.from({ length: POOL }, (_, i) => `<g data-off="${i}" style="display:none">${cardPayload()}</g>`).join("");

const svg = k.figureSvg({
  width: WIDTH,
  height: HEIGHT,
  label:
    "A bench machine that explains Lumen. Packet cards leave a synthetic QNX device on a conveyor, pass under a passive tap that only observes, and reach a guillotine that cuts each card at the end of its header. The payload offcut drops into a bin and nothing of it is kept. The header strip carries on, and a dial gauge sums the header-derived bytes in a 30-second window against the approved limit; past the red mark a lamp lights.",
  body: [
    base(),
    device(),
    tap("back"),
    guillotine("back"),
    conveyorBack(),
    `<g data-layer="cards">${cards}</g>`,
    conveyorFront(),
    tap("front"),
    `<g data-part="blade" transform="${k.translateAlong(P, [0, 0, BLADE_REST])}">${blade()}</g>`,
    guillotine("front"),
    gauge(),
    bin("back"),
    `<g data-layer="offcuts">${offcuts}</g>`,
    bin("front"),
    `<path data-part="needle" class="iso-line" data-tone="lit" data-free="start" d="${needleAt(0.06)}" style="stroke-width:1.2"/>`,
  ],
});

/* ---------- live code ---------- */
const live = `
const P = ${JSON.stringify(P)};
const M = { HEADER_B: ${HEADER_B}, NORMAL_B: ${NORMAL_B}, BURST_B: ${BURST_B}, LIMIT_B: ${LIMIT_B}, SCALE_B: ${SCALE_B}, WINDOW_S: ${WINDOW_S} };
const G = { BELT0: ${BELT.x - 2}, BELT1: ${BELT.x + BELT.w - CARD_L + 2}, BLADE_X: ${BLADE_X}, CARD_L: ${CARD_L}, HEAD_L: ${HEAD_L}, BLADE_REST: ${BLADE_REST}, BIN: ${JSON.stringify(BIN)}, BELT_TOP: ${BELT_TOP}, DIAL: ${JSON.stringify(DIAL)}, DIAL_R: ${DIAL_R}, DIAL_TOP: ${DIAL_TOP} };
const SPAN = ${SPAN};
const DIAL = G.DIAL, DIAL_R = G.DIAL_R, DIAL_TOP = G.DIAL_TOP;
const needleAt = ${needleAt.toString().replace(/k\.lineOnTop/g, "lineOnTop")};
const root = document.querySelector("[data-bench]");
const stage = root.querySelector(".iso-stage");
const svg = stage.querySelector("svg");
const cards = [...svg.querySelectorAll("[data-card]")];
const offs = [...svg.querySelectorAll("[data-off]")];
const bladeEl = svg.querySelector('[data-part="blade"]');
const needle = svg.querySelector('[data-part="needle"]');
const lamp = svg.querySelector('[data-part="lamp"]');
const led = svg.querySelector('[data-part="led"]');
const readout = root.querySelector("[data-readout]");
const modeButtons = [...root.querySelectorAll("[data-mode]")];
const still = matchMedia("(prefers-reduced-motion: reduce)");
const SPEED = 34; // world units per second along the belt
let mode = "normal", touring = true, tourClock = 0;
let spawnClock = 0, frame = 0, last = 0, visible = false;
let blade = { at: G.BLADE_REST, hold: 0 };
let shown = 0.06, window_ = [], bytesInWindow = 0, lastPacket = M.NORMAL_B;
const live_ = cards.map((el) => ({ el, on: false, x: 0, cut: false, bytes: 0, pay: el.querySelector("[data-pay]") }));
const bits = offs.map((el) => ({ el, on: false, t: 0, x: 0 }));
const fmt = (n) => Math.round(n).toLocaleString("en-US");
function setMode(next, fromUser) {
  mode = next;
  modeButtons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === next)));
  if (fromUser) { touring = false; clearTimeout(setMode.t); setMode.t = setTimeout(() => { touring = !still.matches; tourClock = 0; run(); }, 9000); }
  run();
}
function spawn(now) {
  const c = live_.find((c) => !c.on);
  if (!c) return;
  c.on = true; c.x = G.BELT0; c.cut = false; c.bytes = mode === "burst" ? M.BURST_B : M.NORMAL_B;
  c.el.style.display = ""; c.pay.style.display = "";
  lastPacket = c.bytes;
  window_.push({ t: now, b: c.bytes }); bytesInWindow += c.bytes;
  led.style.opacity = "1"; setTimeout(() => (led.style.opacity = ".35"), 120);
}
function drop(c) {
  const b = bits.find((b) => !b.on);
  if (!b) return;
  b.on = true; b.t = 0; b.x = c.x; b.el.style.display = ""; b.el.style.opacity = "1";
}
function draw() {
  for (const c of live_) if (c.on) c.el.setAttribute("transform", translateAlong(P, [c.x, 0, 0]));
  for (const b of bits) {
    if (!b.on) continue;
    const s = Math.min(1, b.t / 0.7), e = s * s * (3 - 2 * s);
    const tx = b.x + (G.BIN.x + 8 - b.x) * e, ty = (G.BIN.y + 8) * e, tz = -(G.BELT_TOP - 3) * Math.max(0, (b.t - 0.25) / 0.45) ** 2;
    b.el.setAttribute("transform", translateAlong(P, [tx, ty, Math.max(-(G.BELT_TOP - 3), tz)]));
  }
  bladeEl.setAttribute("transform", translateAlong(P, [0, 0, blade.at]));
  needle.setAttribute("d", needleAt(shown));
  const over = bytesInWindow > M.LIMIT_B;
  lamp.toggleAttribute("data-on", over);
  root.toggleAttribute("data-alert", over);
  const text = fmt(lastPacket) + " B frame · " + M.HEADER_B + " B read · 0 B stored · " + fmt(bytesInWindow) + " / " + fmt(M.LIMIT_B) + " B" + (over ? " · NET-004" : "");
  if (readout.textContent !== text) readout.textContent = text;
  stage.setAttribute("aria-valuetext", text);
}
function tick(now) {
  const t = now / 1000;
  const dt = last ? Math.min(t - last, 1 / 30) : 1 / 60;
  last = t;
  if (touring) { tourClock += dt; const want = tourClock % 16 < 8 ? "normal" : "burst"; if (want !== mode) setMode(want, false); }
  // spawn: normal every 1.7 s, burst every 0.6 s
  spawnClock += dt;
  const every = mode === "burst" ? 0.6 : 1.7;
  if (spawnClock >= every) { spawnClock = 0; spawn(t); }
  // window of 30 s of header-derived bytes
  while (window_.length && t - window_[0].t > M.WINDOW_S) bytesInWindow -= window_.shift().b;
  for (const c of live_) {
    if (!c.on) continue;
    c.x += SPEED * dt;
    const line = c.x + G.CARD_L - G.HEAD_L;
    if (!c.cut && line >= G.BLADE_X) { c.cut = true; c.pay.style.display = "none"; drop(c); blade.hold = 0.16; }
    if (c.x > G.BELT1) { c.on = false; c.el.style.display = "none"; }
  }
  for (const b of bits) { if (!b.on) continue; b.t += dt; if (b.t > 0.7) b.el.style.opacity = String(Math.max(0, 1 - (b.t - 0.7) / 0.6)); if (b.t > 1.3) { b.on = false; b.el.style.display = "none"; } }
  // blade: snaps down while a cut is held, eases back up
  const target = blade.hold > 0 ? ${BELT_TOP - 0.5} : G.BLADE_REST;
  blade.hold -= dt;
  blade.at += (target - blade.at) * (1 - Math.exp(-dt / (blade.hold > 0 ? 0.03 : 0.18)));
  shown += (Math.min(bytesInWindow, M.SCALE_B) / M.SCALE_B - shown) * (1 - Math.exp(-dt / 0.35));
  draw();
  frame = visible ? requestAnimationFrame(tick) : 0;
}
const run = () => { if (!frame && visible && !still.matches) { last = 0; frame = requestAnimationFrame(tick); } };
modeButtons.forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode, true)));
stage.addEventListener("keydown", (e) => { if (e.key === "ArrowRight" || e.key === "ArrowUp") { e.preventDefault(); setMode("burst", true); } if (e.key === "ArrowLeft" || e.key === "ArrowDown") { e.preventDefault(); setMode("normal", true); } });
new IntersectionObserver((es) => { visible = es[es.length - 1].isIntersecting; if (visible) run(); }, { rootMargin: "120px 0px" }).observe(stage);
if (still.matches) {
  // one still frame that tells the whole story: a card mid-cut, an offcut in the bin, gauge past the limit
  touring = false; mode = "burst";
  const c = live_[0]; c.on = true; c.x = G.BLADE_X - (G.CARD_L - G.HEAD_L) + 10; c.cut = true; c.pay.style.display = "none"; c.el.style.display = "";
  const c2 = live_[1]; c2.on = true; c2.x = G.BELT0 + 30; c2.el.style.display = "";
  const b = bits[0]; b.on = true; b.t = 0.7; b.x = G.BLADE_X - 20; b.el.style.display = "";
  bytesInWindow = 69064; lastPacket = M.BURST_B; shown = 1;
  modeButtons.forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.mode === "burst")));
}
draw();
`;

const plate = k.plateHtml({
  fig: "Fig 1",
  title: "Header-only bench",
  hint: "Arrow keys: normal or burst",
  readout: `${NORMAL_B} B frame · ${HEADER_B} B read · 0 B stored`,
  keys: [
    { mark: "lit", label: "Guillotine blade: cuts every frame at the end of its header" },
    { mark: "raised", label: "Header strip (kept) and payload offcut (dropped)" },
    { mark: "red", label: "Approved limit, 32,768 header-derived bytes per window" },
  ],
  caption:
    "Lumen never sees a payload. The tap only observes, the sanitizer cuts each frame at its transport header, and the byte counts come from header length fields. Synthetic lab model: 42 B headers, 214 B telemetry, 1,381 B burst frames, 30 s window.",
  body: `<div class="iso-stage" tabindex="0" role="img" aria-label="Header-only bench. Arrow keys switch between normal and burst traffic.">${svg}</div>`,
});
const controls = `<div class="bench-modes" role="group" aria-label="Traffic"><button type="button" data-mode="normal" aria-pressed="true">Normal</button><button type="button" data-mode="burst" aria-pressed="false">Burst</button></div>`;
const extraCss = `
.iso-solid[data-part] {}
[data-part="lamp"][data-on] .iso-top{fill:var(--anatomy-red)}
[data-part="lamp"][data-on] .iso-shade{fill:color-mix(in oklab,var(--anatomy-red) 75%,black)}
[data-part="led"]{opacity:.35;transition:opacity .12s}
.bench-modes{display:inline-flex;gap:2px;padding:3px;border-radius:999px;background:var(--anatomy-card);box-shadow:var(--anatomy-lift);margin:0 0 12px}
.bench-modes button{min-height:32px;padding:0 14px;border:0;border-radius:999px;background:transparent;color:var(--anatomy-text);font:inherit;font-size:13px;font-weight:600;cursor:pointer;transition:background-color .15s,color .15s}
.bench-modes button[aria-pressed="true"]{background:var(--anatomy-strong);color:var(--anatomy-card)}
`;
const fragment = `<div class="iso bench" data-theme="light" data-bench>${controls}${plate}</div>`;
// bare variant for a hero: the machine, the traffic switch and a small live readout, no card chrome
const fragmentBare = `<div class="iso bench bench-bare" data-theme="light" data-bench>${controls}<div class="iso-stage" tabindex="0" role="img" aria-label="Header-only bench. Arrow keys switch between normal and burst traffic.">${svg}</div><p class="bench-readout" data-readout>${NORMAL_B} B frame · ${HEADER_B} B read · 0 B stored</p></div>`;

writeFileSync(join(OUT, "bench-preview.html"), k.pageHtml({ title: "Header-only bench", theme: "light", body: fragment, script: kitScript() + live, width: 820 }).replace("</style>", extraCss + "</style>"));
const css = k.ISO_CSS + extraCss;
const js = `/* Lumen hero figure "Header-only bench" (Anatomy kit, MIT). Generated by build.mjs; do not edit by hand. */
(function () {
  "use strict";
  const host = document.getElementById("bench");
  if (!host) return;
  const style = document.createElement("style");
  style.textContent = ${JSON.stringify(css)};
  document.head.append(style);
  host.innerHTML = host.dataset.variant === "bare" ? ${JSON.stringify(fragmentBare)} : ${JSON.stringify(fragment)};
${kitScript()}
${live}
})();
`;
writeFileSync(join(OUT, "bench-figure.js"), js);
console.log("wrote bench-preview.html and bench-figure.js to", OUT);
