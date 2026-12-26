"use strict";

const $ = (s) => document.querySelector(s);
const VERSION = new URL(document.currentScript.src).search; // "?v=...", filled in by the server
const WIDE = window.matchMedia("(min-width: 900px)"); // keep in sync with style.css
const ICON_URL = (n) => `/static/vendor/icons/${n}.${n.startsWith("i8-") ? "png" : "svg"}`; // i8- = Icons8 (PNG)
const TAPE_ORDER = ["3.5", "6", "9", "12", "18", "24"];
const FRAMES = [
  ["none", "frameNone", '<rect x="2" y="3" width="60" height="16" rx="2" stroke-dasharray="3 3" stroke-width="1"/>'],
  ["line", "frameLine", '<rect x="2" y="3" width="60" height="16" stroke-width="1.6"/>'],
  ["rounded", "frameRounded", '<rect x="2" y="3" width="60" height="16" rx="5" stroke-width="1.6"/>'],
  ["pill", "framePill", '<rect x="2" y="3" width="60" height="16" rx="8" stroke-width="1.6"/>'],
  ["thick", "frameThick", '<rect x="3" y="4" width="58" height="14" rx="5" stroke-width="3"/>'],
  ["double", "frameDouble", '<rect x="2" y="2" width="60" height="18" rx="6" stroke-width="1.2"/><rect x="5" y="5" width="54" height="12" rx="3.5" stroke-width="1.2"/>'],
];
const PARTS = ["nut", "screw-flat-top", "screw-lag", "nail", "wrench", "tools", "toolbox", "hammer", "screwdriver",
  "tape-measure", "ruler", "magnet", "power-plug", "usb-flash-drive", "battery", "lightbulb", "resistor", "chip", "sd",
  "needle", "content-cut", "brush", "pen", "paperclip", "archive", "package-variant", "medical-bag", "spray-bottle",
  "sprout", "flower"];

const DEFAULTS = {
  mode: "single", tape: "12", text: "", sub: "", icon: null, iconAuto: true,
  frame: "rounded", divider: true, font: "inter", weight: 700, size: 0.86, align: "icon-left",
  lenMode: "auto", lenMm: 60, wrap: "auto", listText: "", listIcons: {}, cut: "each", chain: false, copies: 1,
  printer: "brother", ltFlip: false, pad: "normal",
};
const STYLE_KEYS = ["tape", "frame", "divider", "font", "weight", "size", "align", "lenMode", "lenMm", "wrap", "pad"];
const PADS = { none: 0, small: 0.5, normal: 1, large: 2 }; // space between frame and content, relative to the default
const CODE_MAX = 3; // a code of up to 3 characters can take the place of the icon

let CFG = { tapes: { "3.5": 24, "6": 32, "9": 50, "12": 70, "18": 112, "24": 128 }, margin_dots: 14, printer: null };
let ICONS = [];
let FONTS = []; // uploaded fonts: [{ id, name }], loaded as "LF-<id>"
let ICON_NAMES = new Set();
let WORDS = {}; // search words in the interface language -> icon names, from vendor/words-<lang>.json
let WORD_KEYS = [];
let S = loadState();
let canvases = [];
let previewItems = [];
let printerTape = null;
let tapeTouched = false;

/** What the chosen printer can do: tape widths (mm -> printable dots), dots per mm, blank dots per side. */
function prof(st) {
  // tight: the LetraTag prints only 30 dots high, so keep the blank space inside the label to a minimum
  if (st.printer === "letratag") return { tapes: { "12": LetraTag.HEAD }, dpmm: LetraTag.DPI / 25.4, margin: LetraTag.MARGIN, tight: true };
  return { tapes: CFG.tapes, dpmm: 180 / 25.4, margin: CFG.margin_dots, tight: false };
}
const isLT = (st = S) => st.printer === "letratag";

// ------------------------------------------------------------------ state

function loadState() {
  try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem("label-state") || "{}") }; }
  catch { return { ...DEFAULTS }; }
}
function saveState() {
  try { localStorage.setItem("label-state", JSON.stringify(S)); } catch { /* private mode */ }
}
function set(patch) { Object.assign(S, patch); saveState(); syncUI(); render(); }

// ------------------------------------------------------------------ icon suggestions

const isCode = (icon) => typeof icon === "string" && icon.startsWith("code:");
const codeText = (icon) => icon.slice(5);
const outlined = (name) => (ICON_NAMES.has(name + "-outline") ? name + "-outline" : name);

/** The icon for a label: undefined = automatic, null or "none" = no icon, "code:A1" = a short code. */
function pickIcon(chosen, text) {
  if (chosen === null || chosen === "none") return null;
  if (isCode(chosen)) return chosen;
  if (chosen) {
    if (ICON_NAMES.has(chosen)) return chosen;
    const name = outlined(chosen.replace(/^mdi-/, "")); // chosen in an earlier version with other icons
    if (ICON_NAMES.has(name)) return name;
  }
  return suggest(text)[0] || null;
}

const suggestCache = new Map(); // searching all icons is slow, and a list asks for every line on each keystroke
function suggest(text, n = 8) {
  const t = text.toLowerCase().trim();
  if (!t) return [];
  const key = `${n}|${t}`;
  let found = suggestCache.get(key);
  if (!found) {
    if (suggestCache.size > 2000) suggestCache.clear();
    suggestCache.set(key, found = findSuggestions(t, n));
  }
  return [...found];
}

function findSuggestions(t, n) {
  const out = [];
  const add = (x) => { if (x && !out.includes(x)) out.push(x); };
  (WORDS[t] || []).forEach(add);
  const words = t.split(/[^a-zà-ÿ0-9]+/).filter((w) => w.length > 1);
  words.forEach((w) => (WORDS[w] || []).forEach(add));
  // Three letters only count at the start of a word: "cat" in "catfood", but not "pen" in "openers".
  const contains = (k) => (k.length > 3 ? t.includes(k) : words.some((w) => w.startsWith(k)));
  for (const k of WORD_KEYS) {
    if (k.length >= 3 && (contains(k) || (t.length >= 3 && k.startsWith(t)))) WORDS[k].forEach(add);
  }
  for (const w of words) {
    if (w.length < 3) continue;
    for (const [name, , tags] of ICONS) {
      if (out.length >= n) break;
      const base = name.replace(/^i8-/, "");
      if (base === w || base.startsWith(w + "-") || (" " + tags + " ").includes(" " + w + " ")) add(name);
    }
  }
  return out.slice(0, n);
}

function searchIcons(q, limit = 300) {
  q = q.toLowerCase().trim();
  const out = suggest(q, 24);
  if (q.length < 2) return out;
  for (const [name, cat, tags] of ICONS) {
    if (out.length >= limit) break;
    if (name.includes(q) || tags.includes(q) || cat.toLowerCase() === q) if (!out.includes(name)) out.push(name);
  }
  return out;
}

// ------------------------------------------------------------------ rendering

const iconImgs = {};
function iconImage(name) {
  iconImgs[name] ||= (async () => {
    const img = new Image();
    img.src = ICON_URL(name);
    await img.decode();
    return img;
  })().catch(() => { delete iconImgs[name]; return null; }); // try again next time
  return iconImgs[name];
}

function fontFamily(st) {
  if (st.font === "nunito") return "LNunito";
  const id = typeof st.font === "string" && st.font.startsWith("f:") ? st.font.slice(2) : null;
  return id && FONTS.some((f) => f.id === id) ? `"LF-${id}", LInter` : "LInter"; // a deleted font falls back to Inter
}

function fontStr(st, px, sub, weight) {
  const w = weight ?? (sub ? Math.min(st.weight, 600) : st.weight);
  return `${w} ${px.toFixed(2)}px ${fontFamily(st)}`;
}

const measureCtx = document.createElement("canvas").getContext("2d");
function fontBox(st, sub) {
  measureCtx.font = fontStr(st, 100, sub);
  const m = measureCtx.measureText("Hg");
  return { asc: m.actualBoundingBoxAscent / 100, desc: m.actualBoundingBoxDescent / 100 };
}
function textWidth(st, txt, px, sub) {
  measureCtx.font = fontStr(st, px, sub);
  return measureCtx.measureText(txt).width;
}

/** Split between words so that both lines are about equally long; null for a single word. */
function splitText(st, text) {
  const words = text.split(/\s+/).filter(Boolean);
  let best = null, bestW = Infinity;
  for (let i = 1; i < words.length; i++) {
    const pair = [words.slice(0, i).join(" "), words.slice(i).join(" ")];
    const w = Math.max(...pair.map((t) => textWidth(st, t, 100, false)));
    if (w < bestW) { best = pair; bestW = w; }
  }
  return best;
}

/** Lay out one label; returns the minimum length and a draw(ctx, length) function. */
async function layout(item, st) {
  const p = prof(st);
  const H = p.tapes[st.tape] ?? p.tapes["12"];
  const wmul = { 500: 0.8, 700: 1, 800: 1.25 }[st.weight] || 1;
  const lw = Math.max(1, Math.round((H / 42) * wmul));
  const o = Math.max(1, Math.round(H * 0.035));
  const frameW = { none: 0, thick: lw * 2, double: lw * 3 }[st.frame] ?? lw;
  const pk = PADS[st.pad] ?? 1;
  // The LetraTag has only 30 dots: there the vertical space goes in whole dots.
  const pad = p.tight ? [0, 1, 1, 2][[0, 0.5, 1, 2].indexOf(pk)] ?? 1 : pk && Math.max(Math.round(2 * pk), Math.round(H * 0.09 * pk));
  const edge = (st.frame === "none" ? 0 : o + frameW) + pad;
  const ch = Math.max(4, H - 2 * edge);
  const r = { none: 0, line: 0, rounded: H * 0.16, pill: (H - 2 * o) / 2, thick: H * 0.16, double: H * 0.18 }[st.frame];
  const hEdge = edge + Math.round(H * 0.09 * pk) + (st.frame === "pill" ? Math.round((H - 2 * o) * 0.22) : 0);

  // icon, or a short code in its place
  const code = isCode(item.icon) ? codeText(item.icon) : null;
  let codeF = 0, codeAsc = 0, codeH = 0, codeW = 0;
  if (code) {
    const w = Math.max(700, st.weight);
    measureCtx.font = fontStr(st, 100, false, w);
    const m = measureCtx.measureText(code);
    const hh = (m.actualBoundingBoxAscent + m.actualBoundingBoxDescent) / 100 || 0.7;
    codeF = (ch * 0.8) / hh;
    codeAsc = (m.actualBoundingBoxAscent / 100) * codeF;
    codeH = ch * 0.8;
    codeW = (m.width / 100) * codeF;
  }
  const s = item.icon ? ch : 0;
  const boxW = code ? Math.max(s, Math.ceil(codeW)) : s; // the box grows for a code of 3 characters
  const gap = item.icon ? Math.round(ch * 0.28) : 0;
  const divider = item.icon && st.divider;
  const iconBlock = item.icon ? boxW + gap + (divider ? lw + gap : 0) : 0;
  const img = item.icon && !code ? await iconImage(item.icon) : null;

  // text
  const hasSub = !!item.sub;
  const sizeMul = Math.min(1, st.size / 0.86);
  const line = (txt, h, sub) => {
    const box = fontBox(st, sub);
    const f = h / (box.asc + box.desc);
    return { txt, h, sub, f, asc: box.asc, w: txt ? textWidth(st, txt, f, sub) : 0 };
  };
  const block = (lines) => ({ lines, textW: Math.max(...lines.map((l) => l.w)) });
  const normal = block(hasSub
    ? [line(item.text, ch * 0.55 * sizeMul, false), line(item.sub, ch * 0.34, true)]
    : [line(item.text, ch * st.size, false)]);
  const parts = hasSub || st.wrap === "never" ? null : splitText(st, item.text);
  const wrapped = parts && block(parts.map((t) => line(t, ch * 0.46 * sizeMul, false)));
  const lineGap = ch * 0.08;
  const base = wrapped && st.wrap === "always" ? wrapped : normal;
  const minDots = Math.ceil(Math.max(2 * hEdge + iconBlock + base.textW, H * 1.2));

  function draw(ctx, L) {
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, L, H);
    ctx.strokeStyle = "#000";
    ctx.fillStyle = "#000";

    if (st.frame !== "none") {
      const rect = (inset, w, rad) => {
        ctx.lineWidth = w;
        ctx.beginPath();
        ctx.roundRect(inset + w / 2, inset + w / 2, L - 2 * inset - w, H - 2 * inset - w, Math.max(0, rad));
        ctx.stroke();
      };
      if (st.frame === "double") { rect(o, lw, r); rect(o + 2 * lw, lw, r - 2 * lw); }
      else rect(o, frameW, r);
    }

    // shrink text if a fixed length is too short; two lines if that keeps the letters bigger
    const room = L - 2 * hEdge - iconBlock;
    const fit = (b) => (b.textW > room ? room / b.textW : 1);
    let use = base;
    if (wrapped && st.wrap === "auto" && wrapped.lines[0].f * fit(wrapped) > normal.lines[0].f * fit(normal)) use = wrapped;
    const k = Math.max(0.3, fit(use));
    const TW = use.textW * k;
    const blockH = (use.lines.reduce((sum, l) => sum + l.h, 0) + lineGap * (use.lines.length - 1)) * k;

    let x0, tx0, tx1;
    const align = item.icon ? st.align : st.align === "left" ? "left" : "center";
    if (align === "icon-left") { x0 = hEdge; tx0 = hEdge + iconBlock; tx1 = L - hEdge; }
    else if (align === "left") { x0 = hEdge; tx0 = hEdge + iconBlock; tx1 = tx0 + TW; }
    else { x0 = Math.round((L - iconBlock - TW) / 2); tx0 = x0 + iconBlock; tx1 = tx0 + TW; }

    if (img) ctx.drawImage(img, Math.round(x0), Math.round(edge + (ch - s) / 2), s, s);
    if (code) {
      ctx.font = fontStr(st, codeF, false, Math.max(700, st.weight));
      ctx.textBaseline = "alphabetic";
      ctx.fillText(code, x0 + (boxW - codeW) / 2, edge + (ch - codeH) / 2 + codeAsc);
    }
    if (divider) ctx.fillRect(Math.round(x0 + boxW + gap), Math.round(edge + ch * 0.12), lw, Math.round(ch * 0.76));

    let y = edge + (ch - blockH) / 2;
    ctx.textBaseline = "alphabetic";
    for (const l of use.lines) {
      const x = align === "left" ? tx0 : tx0 + (tx1 - tx0 - l.w * k) / 2;
      ctx.font = fontStr(st, l.f * k, l.sub);
      if (l.txt) ctx.fillText(l.txt, x, y + l.asc * l.f * k);
      y += (l.h + lineGap) * k;
    }
  }
  return { minDots, draw, H, iconMissing: !!item.icon && !code && !img };
}

function toCanvas(lay, L) {
  const c = document.createElement("canvas");
  c.width = L;
  c.height = lay.H;
  const ctx = c.getContext("2d", { willReadFrequently: true });
  lay.draw(ctx, L);
  // hard 1-bit threshold: what you see is exactly what prints
  const d = ctx.getImageData(0, 0, L, lay.H);
  const px = d.data;
  for (let i = 0; i < px.length; i += 4) {
    const v = px[i] * 0.3 + px[i + 1] * 0.59 + px[i + 2] * 0.11 < 150 ? 0 : 255;
    px[i] = px[i + 1] = px[i + 2] = v;
    px[i + 3] = 255;
  }
  ctx.putImageData(d, 0, 0);
  return c;
}

function fixedDots(st) {
  const p = prof(st);
  return Math.max(20, Math.round(st.lenMm * p.dpmm) - 2 * p.margin);
}

async function renderItems(items, st) {
  const lays = await Promise.all(items.map((it) => layout(it, st)));
  let L = null;
  if (st.lenMode === "fixed") L = fixedDots(st);
  if (st.lenMode === "equal") L = Math.max(...lays.map((l) => l.minDots));
  return lays.map((l) => Object.assign(toCanvas(l, L ?? l.minDots), { iconMissing: l.iconMissing }));
}

function listItems() {
  return S.listText.split("\n").map((l) => l.trim()).filter(Boolean).map((line) => {
    const [text, ...rest] = line.split("|");
    const t = text.trim(), sub = rest.join("|").trim();
    const key = t.toLowerCase();
    return { text: t, sub, key, icon: pickIcon(S.listIcons[key], t) };
  });
}

function singleItem() {
  const icon = pickIcon(S.iconAuto ? undefined : S.icon, S.text);
  return { text: S.text.trim(), sub: S.sub.trim(), icon };
}

function currentItems() {
  return (S.mode === "list" ? listItems() : [singleItem()]).filter((i) => i.text || i.icon);
}

function previewScale(cvs, box) {
  const avail = Math.min(box.clientWidth || 340, 900) - 8;
  return Math.min(4, avail / Math.max(...cvs.map((c) => c.width)));
}

function tapeElement(canvas, item, scale) {
  const list = S.mode === "list";
  const wrap = document.createElement(list ? "button" : "div");
  wrap.className = "tape" + (list ? " tappable" : "");
  if (list) {
    wrap.type = "button";
    wrap.setAttribute("aria-label", T("changeIconFor", { name: item.text }));
    wrap.onclick = () => openIconSheet(item);
  }
  canvas.style.width = `${Math.round(canvas.width * scale)}px`;
  wrap.append(canvas);
  return wrap;
}

function openAllLabels() {
  const body = document.createElement("div");
  body.className = "preview";
  openSheet(T("allLabels", { n: canvases.length }), body);
  const scale = previewScale(canvases, body);
  canvases.forEach((c, i) => {
    const copy = document.createElement("canvas"); // the original stays in the page preview
    copy.width = c.width;
    copy.height = c.height;
    copy.getContext("2d").drawImage(c, 0, 0);
    body.append(tapeElement(copy, previewItems[i], scale));
  });
}

let renderToken = 0;
let shownCount = 0;
async function render() {
  const token = ++renderToken;
  await document.fonts.ready;
  const visible = currentItems();
  const cvs = visible.length ? await renderItems(visible, S) : [];
  if (token !== renderToken) return;
  canvases = cvs;
  previewItems = visible;
  const allBtn = $("#allBtn");
  allBtn.hidden = WIDE.matches || cvs.length < 2;
  allBtn.textContent = T("viewAll", { n: cvs.length });

  const box = $("#preview");
  const oldTop = box.scrollTop;
  const atBottom = box.scrollHeight - oldTop - box.clientHeight < 8;
  box.replaceChildren();
  if (!cvs.length) {
    const p = document.createElement("div");
    p.className = "empty";
    p.textContent = T(S.mode === "list" ? "emptyList" : "emptySingle");
    box.append(p);
    $("#previewMeta").textContent = "";
  } else {
    // Phone: one label shows the styling, the rest is behind a button. Desktop: all of them.
    const shown = WIDE.matches ? cvs : cvs.slice(0, 1);
    const scale = previewScale(shown, box);
    shown.forEach((c, i) => box.append(tapeElement(c, visible[i], scale)));
    // Keep the newest label in view, unless the user scrolled up and no label was added.
    const toBottom = atBottom || shown.length > shownCount;
    box.scrollTop = toBottom ? box.scrollHeight : oldTop;
    const p = prof(S);
    const mm = (d) => Math.round((d + 2 * p.margin) / p.dpmm);
    const lens = [...new Set(cvs.map((c) => mm(c.width)))];
    const lenTxt = lens.length === 1 ? `${lens[0]} mm` : `${Math.min(...lens)}–${Math.max(...lens)} mm`;
    $("#previewMeta").textContent =
      (cvs.length > 1 ? T("labelsCount", { n: cvs.length }) : "") + T("meta", { tape: fmtNum(S.tape), len: lenTxt });
  }
  shownCount = box.querySelectorAll(".tape").length;
  renderSuggestions();
}

const renderSoon = debounce(render, 100); // while typing

// ------------------------------------------------------------------ UI

function chips(el, key, cast = (v) => v) {
  el.querySelectorAll("button").forEach((b) => {
    b.onclick = () => { if (key === "tape") tapeTouched = true; set({ [key]: cast(b.dataset.v) }); };
  });
}
function markPressed(el, val) {
  el.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(String(val) === b.dataset.v)));
}

function buildStatic() {
  $("#tapeChips").innerHTML = TAPE_ORDER.filter((t) => CFG.tapes[t])
    .map((t) => `<button type="button" data-v="${t}">${fmtNum(t)} mm</button>`).join("");
  $("#frameChips").innerHTML = FRAMES.map(([v, label, svg]) =>
    `<button type="button" data-v="${v}"><svg viewBox="0 0 64 22" aria-hidden="true">${svg}</svg>${T(label)}</button>`).join("");

  // extra: text size chips inside "More styling"
  const sizeField = document.createElement("div");
  sizeField.className = "field";
  sizeField.innerHTML = `<span>${T("size")}</span><div class="chips" id="sizeChips">
    <button type="button" data-v="0.58">${T("mini")}</button><button type="button" data-v="0.72">${T("small")}</button>
    <button type="button" data-v="0.86">${T("medium")}</button><button type="button" data-v="1">${T("large")}</button></div>`;
  $("#weightChips").parentElement.after(sizeField);

  chips($("#tapeChips"), "tape");
  $("#printerChips").querySelectorAll("button").forEach((b) =>
    (b.onclick = () => { set({ printer: b.dataset.v }); refreshStatus(false); }));
  $("#ltFlip").onchange = (e) => set({ ltFlip: e.target.checked });
  chips($("#frameChips"), "frame");
  renderFontChips();
  chips($("#padChips"), "pad");
  $("#fontFile").onchange = (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) uploadFont(f); };
  $("#fontDel").onclick = deleteFont;
  chips($("#weightChips"), "weight", Number);
  chips($("#sizeChips"), "size", Number);
  chips($("#alignChips"), "align");
  chips($("#cutChips"), "cut");
  chips($("#lenChips"), "lenMode");
  chips($("#wrapChips"), "wrap");
  $("#modeSeg").querySelectorAll("button").forEach((b) => (b.onclick = () => set({ mode: b.dataset.v })));

  $("#text").addEventListener("input", (e) => {
    S.text = e.target.value;
    if (!S.text.trim()) S.iconAuto = true;
    saveState(); renderSoon();
  });
  $("#sub").addEventListener("input", (e) => { S.sub = e.target.value; saveState(); renderSoon(); });
  $("#listText").addEventListener("input", (e) => { S.listText = e.target.value; saveState(); renderSoon(); });
  $("#divider").onchange = (e) => set({ divider: e.target.checked });
  $("#chain").onchange = (e) => set({ chain: e.target.checked });
  $("#lenMm").addEventListener("change", (e) => set({ lenMm: clamp(Number(e.target.value) || 60, 15, 300) }));
  document.querySelectorAll("#lenFixedRow .step").forEach((b) =>
    (b.onclick = () => set({ lenMm: clamp(S.lenMm + Number(b.dataset.d), 15, 300) })));
  $("#copMinus").onclick = () => set({ copies: clamp(S.copies - 1, 1, 50) });
  $("#copPlus").onclick = () => set({ copies: clamp(S.copies + 1, 1, 50) });
  $("#allBtn").onclick = openAllLabels;
  $("#iconBtn").onclick = () => openIconSheet(null);
  $("#printBtn").onclick = doPrint;
  $("#saveBtn").onclick = doSave;
  $("#savedBtn").onclick = openSaved;
  $("#statusPill").onclick = () => (isLT() ? connectLetraTag() : refreshStatus(true));
  $("#sheet").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });
  window.addEventListener("resize", debounce(render, 150));
  WIDE.addEventListener("change", render);
}

function syncUI() {
  document.body.classList.toggle("list-mode", S.mode === "list");
  if (S.mode !== "list" && S.lenMode === "equal") S.lenMode = "auto";
  const tapes = prof(S).tapes;
  if (!tapes[S.tape]) S.tape = "12";
  $("#tapeChips").querySelectorAll("button").forEach((b) => (b.hidden = !tapes[b.dataset.v]));
  markPressed($("#printerChips"), S.printer);
  $("#ltFlipRow").hidden = !isLT();
  $("#ltFlip").checked = S.ltFlip;
  const why = isLT() && LetraTag.unavailable();
  $("#printerNote").hidden = !why;
  if (why) $("#printerNote").textContent = T(why);
  $("#cutField").hidden = isLT();
  $("#modeSeg").querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.v === S.mode)));
  $("#singleFields").hidden = S.mode !== "single";
  $("#listFields").hidden = S.mode !== "list";
  if ($("#text").value !== S.text) $("#text").value = S.text;
  if ($("#sub").value !== S.sub) $("#sub").value = S.sub;
  if ($("#listText").value !== S.listText) $("#listText").value = S.listText;
  markPressed($("#tapeChips"), S.tape);
  markPressed($("#frameChips"), S.frame);
  if (fontsLoaded && !fontKnown(S.font)) S.font = "inter";
  markPressed($("#fontChips"), S.font);
  markPressed($("#padChips"), S.pad);
  $("#fontDel").hidden = !S.font.startsWith("f:");
  markPressed($("#weightChips"), S.weight);
  markPressed($("#sizeChips"), S.size);
  markPressed($("#alignChips"), S.align);
  markPressed($("#cutChips"), S.cut);
  markPressed($("#lenChips"), S.lenMode);
  markPressed($("#wrapChips"), S.wrap);
  $("#lenFixedRow").hidden = S.lenMode !== "fixed";
  $("#lenMm").value = S.lenMm;
  $("#divider").checked = S.divider;
  $("#chain").checked = S.chain;
  $("#copies").textContent = `${S.copies}×`;
  updateTapeHint();
}

/** What shows on a button for the chosen icon: the picture, or the code as text. */
function iconHtml(icon, cls = "") {
  return isCode(icon) ? `<span class="code-chip">${esc(codeText(icon))}</span>` : `<img${cls ? ` class="${cls}"` : ""} src="${ICON_URL(icon)}" alt="">`;
}

function renderListIcons() {
  const items = listItems().filter((i) => i.text);
  $("#listIconField").hidden = !items.length;
  $("#listIconRows").replaceChildren(...items.map((item) => {
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("aria-label", T("changeIconFor", { name: item.text }));
    b.innerHTML = `<span class="ico-box">${item.icon ? iconHtml(item.icon, "ico") : T("none")}</span>
      <span class="name">${esc(item.text)}${item.sub ? ` <small>${esc(item.sub)}</small>` : ""}</span>
      <span class="change">${T("change")}</span>`;
    b.onclick = () => openIconSheet(item);
    return b;
  }));
}

function renderSuggestions() {
  if (S.mode !== "single") return renderListIcons();
  const item = singleItem();
  const btn = $("#iconBtn");
  btn.innerHTML = item.icon ? iconHtml(item.icon) : T("none");
  const label = item.icon && (isCode(item.icon) ? codeText(item.icon) : item.icon);
  btn.setAttribute("aria-label", item.icon ? T("iconIs", { name: label }) : T("chooseIcon"));
  const sugg = suggest(S.text);
  $("#iconSuggest").innerHTML = sugg.map((n) =>
    `<button type="button" data-n="${n}" aria-label="${n}" aria-pressed="${n === item.icon}"><img src="${ICON_URL(n)}" alt=""></button>`).join("");
  $("#iconSuggest").querySelectorAll("button").forEach((b) =>
    (b.onclick = () => set({ icon: b.dataset.n, iconAuto: false })));
}

// ------------------------------------------------------------------ fonts

let fontsLoaded = false;
const fontKnown = (f) => f === "inter" || f === "nunito" || (f.startsWith("f:") && FONTS.some((x) => x.id === f.slice(2)));

async function addFontFace(f) {
  const face = new FontFace(`LF-${f.id}`, `url(/api/fonts/${encodeURIComponent(f.id)})`);
  await face.load();
  document.fonts.add(face);
}

/** Fetch the uploaded fonts and make them available for drawing. A font that won't load is left out. */
async function loadFonts() {
  try {
    const list = await api("/api/fonts");
    const ok = await Promise.all(list.map((f) => addFontFace(f).then(() => true, () => false)));
    FONTS = list.filter((_, i) => ok[i]);
    fontsLoaded = true;
  } catch { /* server without fonts: keep the built-in ones */ }
}

function renderFontChips() {
  const builtIn = [["inter", "LInter", T("fontInter")], ["nunito", "LNunito", T("fontNunito")]];
  const own = FONTS.map((f) => [`f:${f.id}`, `'LF-${f.id}'`, f.name]);
  $("#fontChips").innerHTML = [...builtIn, ...own].map(([v, fam, name]) =>
    `<button data-v="${esc(v)}" type="button" style="font-family:${fam}, LInter">${esc(name)}</button>`).join("")
    + `<button type="button" class="add" id="fontAdd">${T("addFont")}</button>`;
  chips($("#fontChips"), "font");
  $("#fontAdd").onclick = () => $("#fontFile").click();
  markPressed($("#fontChips"), S.font);
}

async function uploadFont(file) {
  if (file.size > 5 * 1024 * 1024) return toast(T("fontTooBig"), true);
  try {
    const r = await fetch("/api/fonts", {
      method: "POST", body: file,
      headers: { "Content-Type": "application/octet-stream", "X-Font-Name": encodeURIComponent(file.name.replace(/\.[^.]+$/, "")) },
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : T("error", { status: r.status }));
    await addFontFace(data).catch(() => { throw new Error(T("fontBroken")); });
    FONTS.push(data);
    renderFontChips();
    set({ font: `f:${data.id}` });
    toast(T("fontAdded", { name: data.name }));
  } catch (e) {
    toast(e.message, true);
  }
}

async function deleteFont() {
  const btn = $("#fontDel");
  if (!btn.dataset.armed) {
    btn.dataset.armed = "1";
    btn.textContent = T("tapAgain");
    setTimeout(() => { delete btn.dataset.armed; btn.textContent = T("deleteFont"); }, 3000);
    return;
  }
  delete btn.dataset.armed;
  btn.textContent = T("deleteFont");
  const id = S.font.slice(2);
  try {
    await api(`/api/fonts/${encodeURIComponent(id)}`, { method: "DELETE" });
    FONTS = FONTS.filter((f) => f.id !== id);
    renderFontChips();
    set({ font: "inter" });
  } catch (e) {
    toast(e.message, true);
  }
}

// ------------------------------------------------------------------ sheets

function openSheet(title, body) {
  $("#sheetTitle").textContent = title;
  $("#sheetBody").replaceChildren(body);
  $("#sheet").hidden = false;
  document.body.style.overflow = "hidden";
}
function closeSheet() {
  $("#sheet").hidden = true;
  document.body.style.overflow = "";
}

function openIconSheet(listItem) {
  const current = listItem ? listItem.icon : singleItem().icon;
  const seed = listItem ? listItem.text : S.text;
  const pick = (name) => {
    if (listItem) set({ listIcons: { ...S.listIcons, [listItem.key]: name || "none" } });
    else set({ icon: name, iconAuto: false });
    closeSheet();
  };

  const body = document.createElement("div");
  body.innerHTML = `<form class="code-row"><input type="text" class="code-in" maxlength="${CODE_MAX}" placeholder="A1"
      aria-label="${T("codeLabel")}" autocomplete="off" autocapitalize="characters" enterkeyhint="done">
    <button type="submit">${T("useCode")}</button></form>
    <p class="grid-label">${T("codeHint", { n: CODE_MAX })}</p>
    <input type="search" placeholder="${T("searchPh")}" aria-label="${T("searchIcon")}" enterkeyhint="search">
    <button type="button" class="none-btn">${T("noIcon")}</button><div class="results"></div>`;
  const codeIn = body.querySelector(".code-in");
  if (isCode(current)) codeIn.value = codeText(current);
  body.querySelector(".code-row").onsubmit = (e) => {
    e.preventDefault();
    const v = codeIn.value.trim().slice(0, CODE_MAX);
    if (v) pick("code:" + v); else codeIn.focus();
  };
  const input = body.querySelector("input[type=search]");
  const results = body.querySelector(".results");
  body.querySelector(".none-btn").onclick = () => pick(null);
  if (listItem && S.listIcons[listItem.key] !== undefined) {
    const auto = document.createElement("button");
    auto.type = "button"; auto.className = "none-btn"; auto.textContent = T("autoPick");
    auto.onclick = () => { const li = { ...S.listIcons }; delete li[listItem.key]; set({ listIcons: li }); closeSheet(); };
    body.querySelector(".none-btn").after(auto);
  } else if (!listItem && !S.iconAuto) {
    const auto = document.createElement("button");
    auto.type = "button"; auto.className = "none-btn"; auto.textContent = T("autoPick");
    auto.onclick = () => { set({ iconAuto: true }); closeSheet(); };
    body.querySelector(".none-btn").after(auto);
  }

  const grid = (title, names) => {
    if (!names.length) return "";
    return `<p class="grid-label">${title}</p><div class="grid">${names.map((n) =>
      `<button type="button" data-n="${n}" title="${n}" aria-label="${n}" aria-pressed="${n === current}"><img src="${ICON_URL(n)}" alt="" loading="lazy"></button>`).join("")}</div>`;
  };
  const show = () => {
    const q = input.value.trim();
    if (q) {
      const r = searchIcons(q);
      results.innerHTML = r.length ? grid(T("results", { n: r.length }), r) : `<p class="grid-label">${T("nothingFound")}</p>`;
    } else {
      const food = ICONS.filter((i) => i[1] === "Food" && outlined(i[0]) === i[0]).map((i) => i[0]);
      const i8 = food.filter((n) => n.startsWith("i8-"));
      const mdi = food.filter((n) => !n.startsWith("i8-"));
      results.innerHTML = grid(T("suggestions"), suggest(seed, 12)) + grid(T("kitchen"), i8.length ? i8 : mdi)
        + (i8.length ? grid(T("kitchenSimple"), mdi) : "") + grid(T("parts"), PARTS.map(outlined));
    }
    results.querySelectorAll("button[data-n]").forEach((b) => (b.onclick = () => pick(b.dataset.n)));
  };
  input.addEventListener("input", debounce(show, 120));
  show();
  openSheet(listItem ? T("iconFor", { name: listItem.text }) : T("icon"), body);
}

async function openSaved() {
  const body = document.createElement("div");
  body.innerHTML = `<p class="grid-label">${T("loading")}</p>`;
  openSheet(T("savedLabels"), body);
  let items = [];
  try { items = await api("/api/labels"); } catch (e) { body.innerHTML = `<p class="grid-label">${esc(e.message)}</p>`; return; }
  if (!items.length) { body.innerHTML = `<p class="grid-label">${T("nothingSaved")}</p>`; return; }
  const list = document.createElement("div");
  list.className = "saved-list";
  body.replaceChildren(list);
  for (const it of items) {
    const row = document.createElement("div");
    row.className = "saved-item";
    row.innerHTML = `<button type="button" class="thumb"></button>
      <button type="button" class="icon-btn del" aria-label="${T("delete")}"><img src="${ICON_URL("trash-can-outline")}" alt=""></button>`;
    const thumb = row.querySelector(".thumb");
    const d = { ...DEFAULTS, ...it.design };
    const first = d.mode === "list" ? (d.listText.split("\n").find((l) => l.trim()) || "") : d.text;
    const [t, ...rest] = first.split(d.mode === "list" ? "|" : "\u0000");
    const item = d.mode === "list"
      ? { text: t.trim(), sub: rest.join("|").trim(), icon: pickIcon(d.listIcons[t.trim().toLowerCase()], t) }
      : { text: d.text, sub: d.sub, icon: pickIcon(d.iconAuto ? undefined : d.icon, d.text) };
    renderItems([item], { ...d, printer: S.printer, lenMode: d.lenMode === "equal" ? "auto" : d.lenMode }).then(([c]) => {
      thumb.prepend(c);
    });
    const n = d.mode === "list" ? d.listText.split("\n").filter((l) => l.trim()).length : 1;
    const small = document.createElement("small");
    small.textContent = `${n > 1 ? T("labelsCount", { n }) : ""}${fmtNum(d.tape)} mm`;
    thumb.append(small);
    thumb.onclick = () => {
      tapeTouched = true;
      S = { ...S, wrap: DEFAULTS.wrap, ...it.design }; // older designs have no wrap
      saveState(); syncUI(); render(); closeSheet();
      toast(T("loaded"));
    };
    row.querySelector(".del").onclick = async () => {
      if (!confirmDelete(row)) return;
      await api(`/api/labels/${it.id}`, { method: "DELETE" });
      row.remove();
    };
    list.append(row);
  }
}
function confirmDelete(row) {
  if (row.dataset.armed) return true;
  row.dataset.armed = "1";
  row.querySelector(".del").style.borderColor = "var(--danger)";
  toast(T("tapAgain"));
  setTimeout(() => { delete row.dataset.armed; row.querySelector(".del").style.borderColor = ""; }, 3000);
  return false;
}

// ------------------------------------------------------------------ actions

async function doPrint() {
  // Draw again instead of using the preview: that can be a moment behind while typing.
  const st = { ...S }, items = currentItems();
  if (!items.length) return toast(T("nothingToPrint"), true);
  const btn = $("#printBtn");
  btn.disabled = true;
  btn.textContent = T("busy");
  try {
    // Connect first: Chrome only shows its Bluetooth chooser right after a tap.
    if (isLT(st)) await LetraTag.connect(true).catch((e) => { throw ltError(e); });
    await document.fonts.ready;
    const cvs = await renderItems(items, st);
    if (cvs.some((c) => c.iconMissing)) throw new Error(T("iconFailed"));
    if (isLT(st)) return await printLetraTag(cvs, st, btn);
    const r = await api("/api/print", {
      method: "POST",
      body: {
        tape_mm: Number(st.tape), labels: cvs.map((c) => c.toDataURL("image/png")),
        copies: st.copies, cut_each: st.cut === "each", half_cut: st.cut === "half", chain: st.chain,
      },
    });
    const sent = r.labels === 1 ? T("sentOne") : T("sentMany", { n: r.labels });
    toast(r.status_known ? sent : T("noStatus", { sent }), !r.status_known);
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = T("print");
  }
}

/** Print on the LetraTag from this browser, one label at a time (copies included). */
async function printLetraTag(cvs, st, btn) {
  const jobs = Array.from({ length: st.copies }, () => cvs).flat();
  let warn = null, unknown = false;
  for (let i = 0; i < jobs.length; i++) {
    if (jobs.length > 1) btn.textContent = T("ltPrinting", { i: i + 1, n: jobs.length });
    const r = await LetraTag.print(canvasImage(jobs[i]), { flip: st.ltFlip }).catch((e) => { throw ltError(e); });
    if (!r.ok) {
      const done = i ? ` ${T("ltDoneBefore", { n: i })}` : "";
      throw new Error(T(r.key) + done);
    }
    if (r.key === "ltLowBattery") warn = r.key;
    if (r.key === "ltNoStatus") unknown = true;
  }
  const sent = jobs.length === 1 ? T("sentOne") : T("sentMany", { n: jobs.length });
  if (unknown) toast(T("noStatus", { sent }), true);
  else if (warn) toast(T(warn, { sent }), true);
  else toast(sent);
}

/** A canvas as LetraTag wants it: size and a black(x, y) test. */
function canvasImage(c) {
  const px = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
  return { width: c.width, height: c.height, black: (x, y) => px[(y * c.width + x) * 4] < 128 };
}

function ltError(e) {
  return new Error(e.key ? T(e.key, { error: e.detail || "" }) : e.message);
}

async function connectLetraTag() {
  try {
    await LetraTag.connect(true);
    toast(T("ltConnected", { name: LetraTag.name || "LetraTag" }));
  } catch (e) {
    toast(ltError(e).message, true);
  }
}

async function doSave() {
  const design = {};
  for (const k of STYLE_KEYS) design[k] = S[k];
  if (S.mode === "list") Object.assign(design, { mode: "list", listText: S.listText, listIcons: S.listIcons });
  else Object.assign(design, { mode: "single", text: S.text, sub: S.sub, icon: S.icon, iconAuto: S.iconAuto });
  const name = S.mode === "list" ? S.listText.split("\n")[0] : S.text;
  if (!name.trim()) return toast(T("typeFirst"), true);
  try { await api("/api/labels", { method: "POST", body: { design, name } }); toast(T("saved")); }
  catch (e) { toast(e.message, true); }
}

async function refreshStatus(verbose) {
  const pill = $("#statusPill");
  if (isLT()) {
    // No server involved: the pill shows whether this browser is connected to the LetraTag.
    printerTape = null;
    const on = LetraTag.connected();
    pill.classList.toggle("ok", on);
    pill.classList.toggle("err", !!LetraTag.unavailable());
    $("#statusText").textContent = on ? "LetraTag" : T("ltPill");
    updateTapeHint();
    return;
  }
  try {
    const st = await api("/api/status");
    if (isLT()) return; // switched printers while waiting
    pill.classList.toggle("ok", !!(st.connected && st.ok));
    pill.classList.toggle("err", !st.connected || st.ok === false);
    if (!st.connected) {
      $("#statusText").textContent = CFG.printer ? T("offline") : T("noPrinter");
      printerTape = null;
      if (verbose) toast(st.error, true);
    } else {
      printerTape = st.tape_mm ? String(st.tape_mm).replace(/\.0$/, "") : null;
      $("#statusText").textContent = st.errors?.length ? st.errors[0] : printerTape ? `${fmtNum(printerTape)} mm` : T("connected");
      if (verbose) toast(st.errors?.length ? st.errors.join(", ") : `${T("connected")} · ${st.media || ""}`, !!st.errors?.length);
      if (printerTape && !tapeTouched && CFG.tapes[printerTape] && S.tape !== printerTape) set({ tape: printerTape });
    }
  } catch {
    pill.classList.add("err");
    $("#statusText").textContent = T("serverDown");
  }
  updateTapeHint();
}

function updateTapeHint() {
  const h = $("#tapeHint");
  if (printerTape && CFG.tapes[printerTape] && printerTape !== S.tape) {
    h.hidden = false;
    const tape = fmtNum(printerTape);
    h.innerHTML = `<span>${T("printerHas", { tape })}</span><button type="button">${T("useTape", { tape })}</button>`;
    h.querySelector("button").onclick = () => set({ tape: printerTape });
  } else h.hidden = true;
}

// ------------------------------------------------------------------ helpers

async function api(url, opts = {}) {
  const init = { method: opts.method || "GET", headers: {} };
  if (opts.body) { init.body = JSON.stringify(opts.body); init.headers["Content-Type"] = "application/json"; }
  const r = await fetch(url, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join(", ") : T("error", { status: r.status }));
  }
  return data;
}
function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show" + (err ? " err" : "");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.className = "toast" + (err ? " err" : "")), err ? 4500 : 2200);
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
function clamp(v, a, b) { return Math.min(b, Math.max(a, v)); }
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }

// ------------------------------------------------------------------ boot

(async function boot() {
  translatePage();
  try {
    const [cfg, icons, words] = await Promise.all([
      api("/api/config"),
      fetch("/static/vendor/icons.json" + VERSION).then((r) => r.json()),
      fetch(`/static/vendor/words-${LANG}.json${VERSION}`).then((r) => r.json()),
    ]);
    CFG = cfg; ICONS = icons; WORDS = words;
    ICON_NAMES = new Set(ICONS.map((i) => i[0]));
    WORD_KEYS = Object.keys(WORDS).sort((a, b) => b.length - a.length);
  } catch (e) {
    toast(T("configFailed"), true);
  }
  await loadFonts(); // before the first drawing, so labels with an uploaded font look right
  if (!prof(S).tapes[S.tape]) S.tape = "12";
  LetraTag.onchange = () => refreshStatus(false);
  if (isLT()) LetraTag.connect(false).catch(() => {}); // reconnect quietly to a printer chosen before
  buildStatic();
  syncUI();
  await Promise.all(["LInter", "LNunito"].flatMap((f) => [500, 700, 800].map((w) => document.fonts.load(`${w} 40px ${f}`))));
  render();
  refreshStatus(false);
  setInterval(() => { if (!document.hidden) refreshStatus(false); }, 30000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshStatus(false); });
})();
