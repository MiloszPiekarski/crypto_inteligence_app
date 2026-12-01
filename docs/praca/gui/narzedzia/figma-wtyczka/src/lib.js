// biome-ignore-all lint/correctness/noUnusedVariables: pliki src/*.js są łączone w jeden code.js (build.py); funkcje są używane w innych plikach.
// GoatCash GUI (E12a): wtyczka deweloperska budująca plik według docs/praca/gui/figma.md.
// Kolory wyłącznie przez zmienne z kolekcji „GoatCash”, teksty wyłącznie stylami tekstu.

const TEXT_STYLES = [
  ["Tytuł", 32, 600],
  ["Nagłówek", 24, 600],
  ["Podtytuł", 20, 600],
  ["Tekst", 16, 400],
  ["Tabela", 14, 400],
  ["Etykieta", 14, 500],
  ["Podpis", 12, 400],
];
const BANER =
  "To nie jest porada inwestycyjna. GoatCash pokazuje wyniki analizy w formie informacyjnej; decyzje inwestycyjne należą do Ciebie.";
const STOPKA =
  "Źródła: OKX, Bybit (cena referencyjna, świece 1 h od 01.01.2023) · Metody i wiarygodność · To nie jest porada inwestycyjna.";

const V = {}; // nazwa zmiennej -> Variable
const S = {}; // nazwa stylu -> TextStyle
const FONTS = {}; // waga -> FontName

function hexRgb(h) {
  const n = parseInt(h.slice(1), 16);
  return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255 };
}

async function resolveFonts() {
  const all = await figma.listAvailableFontsAsync();
  const inter = all.filter((f) => f.fontName.family === "Inter").map((f) => f.fontName.style);
  const pick = (re) => {
    const s = inter.find((x) => re.test(x));
    if (!s) throw new Error(`Brak kroju Inter: ${re}`);
    return { family: "Inter", style: s };
  };
  FONTS[400] = pick(/^Regular$/i);
  FONTS[500] = pick(/^Medium$/i);
  FONTS[600] = pick(/^Semi ?Bold$/i);
  for (const w of [400, 500, 600]) await figma.loadFontAsync(FONTS[w]);
}

async function loadVarsAndStyles() {
  await resolveFonts();
  const cols = await figma.variables.getLocalVariableCollectionsAsync();
  const col = cols.find((c) => c.name === "GoatCash");
  if (!col) throw new Error("Brak kolekcji GoatCash (uruchom krok 2)");
  const vars = await figma.variables.getLocalVariablesAsync("COLOR");
  for (const v of vars) if (v.variableCollectionId === col.id) V[v.name] = v;
  for (const s of await figma.getLocalTextStylesAsync()) S[s.name] = s;
  for (const n of Object.keys(COLORS)) if (!V[n]) throw new Error(`Brak zmiennej ${n}`);
  for (const [n] of TEXT_STYLES) if (!S[n]) throw new Error(`Brak stylu ${n}`);
}

function P(name, opacity) {
  if (!V[name]) throw new Error(`Nieznana zmienna ${name}`);
  const p = figma.variables.setBoundVariableForPaint(
    { type: "SOLID", color: { r: 0, g: 0, b: 0 }, opacity: opacity === undefined ? 1 : opacity },
    "color",
    V[name],
  );
  return p;
}

async function page(name) {
  await figma.loadAllPagesAsync();
  const p = figma.root.children.find((x) => x.name === name);
  if (!p) throw new Error(`Brak strony ${name}`);
  return p;
}

function removeNamed(parent, name) {
  for (const n of parent.children.filter((c) => c.name === name)) n.remove();
}

// --- prymitywy ---------------------------------------------------------------

function R(parent, x, y, w, h, fill, o = {}) {
  const r = figma.createRectangle();
  parent.appendChild(r);
  r.x = x;
  r.y = y;
  r.resize(Math.max(w, 0.01), Math.max(h, 0.01));
  r.fills = fill ? [P(fill, o.opacity)] : [];
  if (o.r) r.cornerRadius = o.r;
  if (o.stroke) {
    r.strokes = [P(o.stroke)];
    r.strokeWeight = o.sw || 1;
    r.strokeAlign = "INSIDE";
    if (o.dash) r.dashPattern = o.dash;
  }
  r.name = o.name || "prostokat";
  if (o.stretch) r.constraints = { horizontal: "STRETCH", vertical: "STRETCH" };
  return r;
}

function E(parent, cx, cy, d, fill, o = {}) {
  const e = figma.createEllipse();
  parent.appendChild(e);
  e.resize(d, d);
  e.x = cx - d / 2;
  e.y = cy - d / 2;
  e.fills = fill ? [P(fill, o.opacity)] : [];
  if (o.stroke) {
    e.strokes = [P(o.stroke)];
    e.strokeWeight = o.sw || 1.5;
  }
  e.name = o.name || "punkt";
  return e;
}

async function T(parent, str, style, color, x, y, o = {}) {
  const t = figma.createText();
  parent.appendChild(t);
  t.fontName = FONTS[400];
  await t.setTextStyleIdAsync(S[style].id);
  t.characters = str;
  t.fills = [P(color)];
  if (o.w) {
    t.textAutoResize = "HEIGHT";
    t.resize(o.w, t.height);
  }
  if (o.align) t.textAlignHorizontal = o.align;
  if (x !== undefined && x !== null) t.x = o.right ? x - t.width : x;
  if (y !== undefined && y !== null) t.y = y;
  t.name = o.name || str.slice(0, 40);
  return t;
}

// linia łamana / wielokąt: pts = [[x,y],...] we współrzędnych rodzica
function L(parent, pts, color, o = {}) {
  const v = figma.createVector();
  parent.appendChild(v);
  const minX = Math.min(...pts.map((p) => p[0]));
  const minY = Math.min(...pts.map((p) => p[1]));
  const d =
    pts
      .map((p, i) => `${(i ? "L " : "M ") + (p[0] - minX).toFixed(2)} ${(p[1] - minY).toFixed(2)}`)
      .join(" ") + (o.closed ? " Z" : "");
  v.vectorPaths = [{ windingRule: o.closed ? "NONZERO" : "NONE", data: d }];
  v.x = minX;
  v.y = minY;
  if (o.fill) v.fills = [P(o.fill, o.opacity)];
  else v.fills = [];
  if (color) {
    v.strokes = [P(color)];
    v.strokeWeight = o.w || 2;
    if (o.dash) v.dashPattern = o.dash;
    v.strokeJoin = "ROUND";
  } else v.strokes = [];
  v.name = o.name || "linia";
  return v;
}

function F(parent, name, x, y, w, h, fill, o = {}) {
  const f = figma.createFrame();
  parent.appendChild(f);
  f.name = name;
  f.x = x;
  f.y = y;
  f.resize(w, h);
  f.fills = fill ? [P(fill)] : [];
  if (o.r) f.cornerRadius = o.r;
  if (o.stroke) {
    f.strokes = [P(o.stroke)];
    f.strokeWeight = o.sw || 1;
    f.strokeAlign = "INSIDE";
  }
  f.clipsContent = !!o.clip;
  return f;
}

// auto layout
function AL(node, dir, o = {}) {
  node.layoutMode = dir;
  const p = o.pad === undefined ? 0 : o.pad;
  node.paddingTop = node.paddingBottom = o.padY === undefined ? p : o.padY;
  node.paddingLeft = node.paddingRight = o.padX === undefined ? p : o.padX;
  node.itemSpacing = o.gap || 0;
  node.primaryAxisSizingMode = o.fixedMain ? "FIXED" : "AUTO";
  node.counterAxisSizingMode = o.fixedCross ? "FIXED" : "AUTO";
  if (o.alignCross) node.counterAxisAlignItems = o.alignCross;
  if (o.alignMain) node.primaryAxisAlignItems = o.alignMain;
  return node;
}

function fillW(n) {
  n.layoutSizingHorizontal = "FILL";
  return n;
}

function grid12(frame) {
  frame.layoutGrids = [
    {
      pattern: "COLUMNS",
      alignment: "STRETCH",
      count: 12,
      gutterSize: 24,
      offset: 32,
      visible: true,
      color: { r: 1, g: 0, b: 0, a: 0.06 },
    },
  ];
}

// kolumny siatki 12 (1440, margines 32, odstęp 24)
const COLW = (1376 - 11 * 24) / 12;
function colX(i) {
  return 32 + i * (COLW + 24);
}
function spanW(n) {
  return n * COLW + (n - 1) * 24;
}

// deterministyczny generator liczb (powtarzalne makiety)
function rng(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

// przycisk (wysokość ≥ 24 px, cel kliknięcia WCAG 2.2)
async function button(parent, label, kind, o = {}) {
  const b = figma.createFrame();
  parent.appendChild(b);
  b.name = o.name || "przycisk";
  AL(b, "HORIZONTAL", { padX: 16, padY: o.small ? 6 : 10, gap: 6, alignCross: "CENTER" });
  b.cornerRadius = 4;
  if (kind === "glowny") b.fills = [P("akcent")];
  else if (kind === "zablokowany") {
    b.fills = [P("powierzchnia")];
    b.strokes = [P("obramowanie")];
  } else {
    b.fills = [P("tlo")];
    b.strokes = [P("obramowanie-kontrolki")];
  }
  b.strokeAlign = "INSIDE";
  const color =
    kind === "glowny" ? "tlo" : kind === "zablokowany" ? "tekst-drugorzedny" : o.color || "tekst";
  await T(b, label, "Etykieta", color, null, null, { name: "etykieta" });
  if (o.x !== undefined) {
    b.x = o.x;
    b.y = o.y;
  }
  return b;
}

// pole formularza
async function input(parent, value, o = {}) {
  const f = figma.createFrame();
  parent.appendChild(f);
  f.name = o.name || "pole";
  AL(f, "HORIZONTAL", { padX: 12, padY: 9, gap: 8, alignCross: "CENTER", fixedMain: true });
  f.resize(o.w || 200, 40);
  f.cornerRadius = 4;
  f.fills = [P("tlo")];
  f.strokes = [P(o.error ? "blad" : "obramowanie-kontrolki")];
  f.strokeWeight = o.error ? 2 : 1;
  f.strokeAlign = "INSIDE";
  const t = await T(f, value, "Tabela", o.placeholder ? "tekst-drugorzedny" : "tekst", null, null, {
    name: "wartosc",
  });
  t.layoutGrow = 1;
  if (o.x !== undefined) {
    f.x = o.x;
    f.y = o.y;
  }
  return f;
}

async function labeled(parent, label, build) {
  const g = figma.createFrame();
  parent.appendChild(g);
  g.name = `pole: ${label}`;
  g.fills = [];
  AL(g, "VERTICAL", { gap: 6 });
  await T(g, label, "Etykieta", "tekst", null, null, { name: "etykieta" });
  await build(g);
  return g;
}

function comp(name, w, h, fill, o = {}) {
  const c = figma.createComponent();
  c.name = name;
  c.resize(w, h);
  c.fills = fill ? [P(fill)] : [];
  if (o.r) c.cornerRadius = o.r;
  if (o.stroke) {
    c.strokes = [P(o.stroke)];
    c.strokeWeight = o.sw || 1;
    c.strokeAlign = "INSIDE";
  }
  c.clipsContent = false;
  return c;
}

// łączy komponenty w zestaw wariantów i układa je w rzędzie albo kolumnie
function variants(id, comps, parent, dir = "row", gap = 24, pad = 16) {
  const set = figma.combineAsVariants(comps, parent);
  set.name = id;
  let x = pad,
    y = pad,
    maxW = 0,
    maxH = 0;
  if (dir === "row") {
    const total = set.children.reduce((a, c) => a + c.width + gap, 0) - gap + 2 * pad;
    if (total > 1376) dir = "col";
  }
  for (const c of set.children) {
    c.x = x;
    c.y = y;
    if (dir === "row") {
      x += c.width + gap;
      maxH = Math.max(maxH, c.height);
    } else {
      y += c.height + gap;
      maxW = Math.max(maxW, c.width);
    }
  }
  if (dir === "row") set.resize(x - gap + pad, maxH + 2 * pad);
  else set.resize(maxW + 2 * pad, y - gap + pad);
  set.fills = [];
  set.strokes = [P("obramowanie")];
  set.dashPattern = [6, 4];
  set.cornerRadius = 8;
  return set;
}

// --- dostęp do komponentów (z innych uruchomień) -----------------------------

const C = {};
async function loadComponents() {
  const p = await page("Design system");
  await p.loadAsync();
  const ds = p.children.find((n) => n.name === "design-system");
  if (!ds) throw new Error("Brak ramki design-system (uruchom krok 4)");
  for (const n of ds.findAll(
    (n) =>
      n.type === "COMPONENT_SET" || (n.type === "COMPONENT" && n.parent.type !== "COMPONENT_SET"),
  ))
    C[n.name] = n;
}

function inst(id, variant) {
  const c = C[id];
  if (!c) throw new Error(`Brak komponentu ${id}`);
  if (c.type === "COMPONENT") return c.createInstance();
  let v = c.defaultVariant;
  if (variant) {
    v = c.children.find((x) => x.name === variant);
    if (!v) throw new Error(`Brak wariantu ${id} / ${variant}`);
  }
  return v.createInstance();
}

function put(parent, node, x, y) {
  parent.appendChild(node);
  node.x = x;
  node.y = y;
  return node;
}

function setText(node, name, value, color) {
  const t = node.findOne((n) => n.type === "TEXT" && n.name === name);
  if (!t) throw new Error(`Brak tekstu ${name} w ${node.name}`);
  t.characters = value;
  if (color && !sameVar(t, color)) t.fills = [P(color)];
  return t;
}

// Nadpisanie wypełnienia w instancji tą samą zmienną co w komponencie głównym daje czarny
// kolor (audyt E12a, 01.12.2026), więc nadpisujemy tylko inną zmienną.
function sameVar(node, color) {
  const f = node.fills;
  const b = Array.isArray(f) && f.length === 1 ? f[0].boundVariables : null;
  return !!(b && b.color && b.color.id === V[color].id);
}

function setFill(node, name, color) {
  const n = node.findOne((x) => x.name === name);
  if (!n) throw new Error(`Brak warstwy ${name} w ${node.name}`);
  if (!sameVar(n, color)) n.fills = [P(color)];
  return n;
}

function hide(node, name) {
  const n = node.findOne((x) => x.name === name);
  if (!n) throw new Error(`Brak warstwy ${name} w ${node.name}`);
  n.visible = false;
}

function fmtK(n) {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}
