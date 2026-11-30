// biome-ignore-all lint/correctness/noUnusedVariables: pliki src/*.js są łączone w jeden code.js (build.sh); funkcje są używane w innych plikach.
// --- krok 1: strony -----------------------------------------------------------
async function krokStrony() {
  await figma.loadAllPagesAsync();
  const want = ["Design system", "Lo-fi", "Hi-fi"];
  const pages = figma.root.children;
  if (pages.length > 3) throw new Error("Plik ma więcej niż 3 strony");
  pages[0].name = want[0];
  for (let i = 1; i < 3; i++) {
    if (!figma.root.children[i]) figma.createPage();
    figma.root.children[i].name = want[i];
  }
  return `Strony: ${figma.root.children.map((p) => p.name).join(", ")}`;
}

// --- krok 2: zmienne i style tekstu -------------------------------------------
async function krokZmienne() {
  await resolveFonts();
  const cols = await figma.variables.getLocalVariableCollectionsAsync();
  let col = cols.find((c) => c.name === "GoatCash");
  if (!col) col = figma.variables.createVariableCollection("GoatCash");
  if (col.modes.length !== 1) throw new Error("Kolekcja ma więcej niż jeden tryb");
  const modeId = col.modes[0].modeId;
  col.renameMode(modeId, "jasny");
  const existing = (await figma.variables.getLocalVariablesAsync("COLOR")).filter(
    (v) => v.variableCollectionId === col.id,
  );
  for (const [name, hex] of Object.entries(COLORS)) {
    let v = existing.find((x) => x.name === name);
    if (!v) v = figma.variables.createVariable(name, col, "COLOR");
    v.setValueForMode(modeId, hexRgb(hex));
    v.scopes = ["ALL_SCOPES"];
  }
  const styles = await figma.getLocalTextStylesAsync();
  for (const [name, size, weight] of TEXT_STYLES) {
    let s = styles.find((x) => x.name === name);
    if (!s) s = figma.createTextStyle();
    s.name = name;
    s.fontName = FONTS[weight];
    s.fontSize = size;
    s.lineHeight = { unit: "PERCENT", value: 150 };
    s.letterSpacing = { unit: "PERCENT", value: 0 };
  }
  return `Zmienne: ${Object.keys(COLORS).length}, style tekstu: ${TEXT_STYLES.length}`;
}

// --- krok 3: lo-fi ---------------------------------------------------------------
async function krokLofi() {
  const p = await page("Lo-fi");
  await p.loadAsync();
  await figma.setCurrentPageAsync(p);
  let y = 0;
  const out = [];
  for (const v of ["przeglad", "aktywo", "laboratorium", "metody"]) {
    removeNamed(p, `lofi/${v}`);
    const node = figma.createNodeFromSvg(LOFI[v]);
    p.appendChild(node);
    node.name = `lofi/${v}`;
    node.x = 0;
    node.y = y;
    node.clipsContent = true;
    y += node.height + 200;
    const texts = node.findAll((n) => n.type === "TEXT").length;
    out.push(`${v} ${Math.round(node.width)}×${Math.round(node.height)} (${texts} tekstów)`);
  }
  return `Lo-fi: ${out.join("; ")}`;
}

// --- krok 4: komponenty -----------------------------------------------------------
async function krokKomponenty() {
  await loadVarsAndStyles();
  const p = await page("Design system");
  await p.loadAsync();
  await figma.setCurrentPageAsync(p);
  for (const n of [...p.children]) n.remove();
  const ds = F(p, "design-system", 0, 0, 1440, 4000, "tlo");
  grid12(ds);
  let y = 48;
  await T(ds, "GoatCash: mini design system (E12a)", "Tytuł", "tekst", 32, y);
  y += 56;
  await T(
    ds,
    "Źródło prawdy: apps/web/design/tokens.json. Jeden motyw jasny; kolory wyłącznie ze zmiennych kolekcji GoatCash.",
    "Tekst",
    "tekst-drugorzedny",
    32,
    y,
  );
  y += 56;

  // paleta
  await T(ds, "Kolory (zmienne)", "Nagłówek", "tekst", 32, y);
  y += 52;
  const names = Object.keys(COLORS);
  for (let i = 0; i < names.length; i++) {
    const cx = 32 + (i % 11) * 125;
    const cy = y + Math.floor(i / 11) * 140;
    R(ds, cx, cy, 64, 64, names[i], { r: 8, stroke: "obramowanie", name: `kolor/${names[i]}` });
    await T(ds, names[i], "Podpis", "tekst", cx, cy + 72, { w: 118 });
    await T(ds, COLORS[names[i]], "Podpis", "tekst-drugorzedny", cx, cy + 108);
  }
  y += 2 * 140 + 24;

  // typografia
  await T(ds, "Typografia (Inter, interlinia 150%)", "Nagłówek", "tekst", 32, y);
  y += 52;
  for (const [name, size, weight] of TEXT_STYLES) {
    await T(ds, `${name} · ${size}/${weight}`, "Podpis", "tekst-drugorzedny", 32, y + 4);
    const t = await T(
      ds,
      "Szansa wzrostu w 24 h: 58% · 3 280,15 USDT · ▲ +2,14%",
      name,
      "tekst",
      240,
      y,
    );
    y += Math.max(t.height, 24) + 12;
  }
  y += 24;

  // siatka
  await T(
    ds,
    "Siatka: 12 kolumn, ramka 1440 px, margines 32 px, odstęp 24 px",
    "Nagłówek",
    "tekst",
    32,
    y,
  );
  y += 52;
  for (let i = 0; i < 12; i++)
    R(ds, colX(i), y, COLW, 64, "stozek-pasmo", { name: `kolumna ${i + 1}` });
  for (let i = 0; i < 12; i++)
    await T(ds, String(i + 1), "Podpis", "tekst", colX(i) + COLW / 2 - 4, y + 22);
  y += 64 + 16;
  await T(
    ds,
    "Odstępy (skala 4 px): 4, 8, 12, 16, 24, 32, 48 · promienie: 4 px (pola, przyciski), 8 px (karty) · cel kliknięcia ≥ 24 × 24 px",
    "Tabela",
    "tekst-drugorzedny",
    32,
    y,
  );
  y += 64;

  await T(ds, "Komponenty (19, nazwy jak w komponenty.md)", "Nagłówek", "tekst", 32, y);
  y += 56;

  const builders = [
    ["baner-porady", bBaner, 0],
    ["naglowek", bNaglowek, 0],
    ["zmiana-procentowa", bZmiana],
    ["stan-ladowania", bLadowanie],
    ["stan-brak-danych", bBrakDanych],
    ["stan-bledu", bBlad],
    ["stan-pusty", bPusty],
    ["karta-oceny", bKartaOceny],
    ["pasek-ryzyka", bPasekRyzyka],
    ["karta-agenta", bKartaAgenta],
    ["stozek-scenariuszy", bStozek],
    ["komunikat-ostrzegawczy", bKomunikat],
    ["tabela-przegladu", bTabela],
    ["wykres-ceny", bWykresCeny],
    ["formularz-strategii", bFormularz],
    ["kafel-metryki", bKafel],
    ["krzywa-kapitalu", bKrzywa],
    ["wykres-kalibracji", bKalibracja],
    ["wykres-briera", bBrier],
  ];
  for (const [id, fn, x] of builders) {
    await T(ds, id, "Etykieta", "tekst-drugorzedny", 32, y);
    y += 28;
    const node = await fn(ds);
    node.x = x === undefined ? 32 : x;
    node.y = y;
    C[id] = node;
    y += node.height + 48;
  }
  ds.resize(1440, y + 32);
  return `Komponenty: ${builders.length}, wysokość ramki ${Math.round(y + 32)}`;
}

// --- krok 6: ustawienia eksportu ------------------------------------------------
async function krokEksport() {
  await figma.loadAllPagesAsync();
  const out = [];
  for (const p of figma.root.children) {
    await p.loadAsync();
    for (const n of p.children) {
      if (/^(lofi|hifi)\//.test(n.name)) {
        n.exportSettings = [
          {
            format: "PNG",
            constraint: { type: "SCALE", value: 1 },
            suffix: "",
            contentsOnly: true,
          },
        ];
        out.push(n.name);
      } else if (n.name === "design-system") {
        n.exportSettings = [{ format: "PDF", suffix: "", contentsOnly: true }];
        out.push(n.name);
      }
    }
  }
  // eksport tym samym eksporterem Figmy (exportAsync) do lokalnego serwera (zapis w ~/Downloads/goatcash-eksport)
  const html = `<pre id="o" style="font:13px Menlo,monospace;white-space:pre-wrap;margin:8px"></pre><script>
  const o = document.getElementById("o");
  onmessage = async (e) => {
    const m = e.data.pluginMessage;
    if (m.done) { o.textContent += "\\nKONIEC: " + m.done; return; }
    try {
      const r = await fetch("http://localhost:8765/" + m.path, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: m.bytes });
      o.textContent += m.path + " " + m.bytes.length + " B -> " + r.status + "\\n";
      parent.postMessage({ pluginMessage: { ok: m.path, status: r.status } }, "*");
    } catch (err) { o.textContent += m.path + " BŁĄD " + err + "\\n"; parent.postMessage({ pluginMessage: { ok: m.path, status: 0 } }, "*"); }
  };</script>`;
  figma.showUI(html, { width: 900, height: 600, title: "GoatCash: eksport" });
  const results = [];
  for (const p of figma.root.children) {
    for (const n of p.children) {
      if (!n.exportSettings?.length) continue;
      const fmt = n.exportSettings[0].format;
      const bytes =
        fmt === "PDF"
          ? await n.exportAsync({ format: "PDF" })
          : await n.exportAsync({ format: "PNG", constraint: { type: "SCALE", value: 1 } });
      const path = n.name === "design-system" ? "design-system.pdf" : `${n.name}.png`;
      const done = new Promise((res) => (figma.ui.onmessage = (msg) => res(msg)));
      figma.ui.postMessage({ path, bytes });
      const r = await done;
      results.push(`${r.ok}:${r.status}`);
    }
  }
  const okCount = results.filter((r) => r.endsWith(":200")).length;
  figma.ui.postMessage({ done: `${okCount}/${results.length} plików zapisanych` });
  return null;
}

// --- sprawdzenie ------------------------------------------------------------------
async function krokSprawdz() {
  await figma.loadAllPagesAsync();
  const lines = [];
  lines.push(`Strony: ${figma.root.children.map((p) => p.name).join(" | ")}`);
  const cols = await figma.variables.getLocalVariableCollectionsAsync();
  for (const c of cols) {
    lines.push(`Kolekcja ${c.name}, tryby: ${c.modes.map((m) => m.name).join(",")}`);
    const vars = (await figma.variables.getLocalVariablesAsync()).filter(
      (v) => v.variableCollectionId === c.id,
    );
    for (const v of vars) {
      const val = v.valuesByMode[c.modes[0].modeId];
      const hex =
        "#" +
        [val.r, val.g, val.b]
          .map((x) =>
            Math.round(x * 255)
              .toString(16)
              .padStart(2, "0"),
          )
          .join("")
          .toUpperCase();
      const ok = COLORS[v.name] === hex ? "OK" : `NIEZGODNE (${COLORS[v.name]})`;
      lines.push(`  ${v.name} = ${hex} ${ok}`);
    }
  }
  const hifiPage = figma.root.children.find((p) => p.name === "Hi-fi");
  await hifiPage.loadAsync();
  for (const s of await figma.getLocalTextStylesAsync()) {
    const t = hifiPage.findOne((n) => n.type === "TEXT" && n.textStyleId === s.id);
    const f = t ? t.openTypeFeatures : null;
    lines.push(`Styl ${s.name} tnum: ${f ? String(f.TNUM === true) : "brak tekstu"}`);
  }
  for (const s of await figma.getLocalTextStylesAsync())
    lines.push(
      "Styl " +
        s.name +
        ": " +
        s.fontName.family +
        " " +
        s.fontName.style +
        " " +
        s.fontSize +
        " / " +
        JSON.stringify(s.lineHeight),
    );
  for (const p of figma.root.children) {
    await p.loadAsync();
    for (const n of p.children) {
      lines.push(
        p.name +
          " › " +
          n.name +
          " " +
          Math.round(n.width) +
          "×" +
          Math.round(n.height) +
          " eksport: " +
          (n.exportSettings || []).map((e) => e.format).join(","),
      );
      if (n.name === "design-system") {
        const cs = n.findAll(
          (x) =>
            x.type === "COMPONENT_SET" ||
            (x.type === "COMPONENT" && x.parent.type !== "COMPONENT_SET"),
        );
        lines.push(
          "  komponenty (" +
            cs.length +
            "): " +
            cs
              .map((c) => c.name + (c.type === "COMPONENT_SET" ? `[${c.children.length}]` : ""))
              .join(", "),
        );
      }
    }
  }
  // twarde kolory (fills/strokes bez zmiennej) w design-system i hi-fi
  let hard = 0;
  const hardEx = [];
  for (const p of figma.root.children.filter((p) => p.name !== "Lo-fi")) {
    p.findAll((n) => {
      for (const prop of ["fills", "strokes"]) {
        const arr = n[prop];
        if (Array.isArray(arr))
          for (const paint of arr)
            if (paint.type === "SOLID" && !paint.boundVariables?.color) {
              hard++;
              if (hardEx.length < 5) hardEx.push(`${p.name}›${n.name}.${prop}`);
            }
      }
      return false;
    });
  }
  lines.push(
    "Kolory bez zmiennej (Design system, Hi-fi): " +
      hard +
      (hardEx.length ? ` np. ${hardEx.join("; ")}` : ""),
  );
  // tekst bez stylu
  let noStyle = 0;
  for (const p of figma.root.children.filter((p) => p.name !== "Lo-fi"))
    noStyle += p.findAll(
      (n) => n.type === "TEXT" && (typeof n.textStyleId !== "string" || !n.textStyleId),
    ).length;
  lines.push(`Teksty bez stylu tekstu: ${noStyle}`);
  // słowa decyzyjne i baner w ramkach
  const banned = /\b(kup|kupuj|sprzedaj|wejdź|zamknij)\b/i;
  for (const p of figma.root.children.filter((p) => p.name !== "Design system")) {
    for (const fr of p.children) {
      const texts = fr.findAll((n) => n.type === "TEXT").map((t) => t.characters);
      const all = texts.join("\n");
      const ban = texts.filter((t) => banned.test(t.replace(/kup i trzymaj/gi, "")));
      lines.push(
        fr.name +
          ": baner " +
          (all.includes(BANER) ? "TAK" : "NIE") +
          ", słowa decyzyjne: " +
          (ban.length ? ban.join(" | ") : "brak"),
      );
    }
  }
  return lines.join("\n");
}
