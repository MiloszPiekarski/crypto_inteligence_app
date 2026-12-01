// biome-ignore-all lint/correctness/noUnusedVariables: pliki src/*.js są łączone w jeden code.js (build.py); funkcje są używane w innych plikach.
// --- komponenty (komponenty.md) ---------------------------------------------------

async function bBaner(parent) {
  const c = comp("baner-porady", 1440, 44, "ostrzezenie-tlo");
  parent.appendChild(c);
  await T(c, "ⓘ", "Etykieta", "ostrzezenie-tekst", 32, 11, { name: "ikona" });
  await T(c, BANER, "Tabela", "tekst", 54, 11, { name: "tekst" });
  await T(c, "Jak liczymy oceny →", "Etykieta", "akcent", 1408, 11, { right: true, name: "link" });
  c.description =
    "Stała informacja o braku porady inwestycyjnej (role=note); bez przycisku zamknięcia.";
  return c;
}

async function bNaglowek(parent) {
  const items = [
    ["przeglad", "Przegląd rynku"],
    ["laboratorium", "Laboratorium"],
    ["metody", "Metody i wiarygodność"],
  ];
  const comps = [];
  for (const [active] of items) {
    const c = comp(`aktywna=${active}`, 1440, 64, "tlo");
    parent.appendChild(c);
    R(c, 0, 63, 1440, 1, "obramowanie", { name: "linia" });
    await T(c, "GoatCash", "Podtytuł", "tekst", 32, 17, { name: "logo" });
    let x = 220;
    for (const [id, label] of items) {
      const on = id === active;
      const t = await T(c, label, "Etykieta", on ? "akcent" : "tekst-drugorzedny", x, 21, {
        name: `nav/${id}`,
      });
      if (on) R(c, x, 61, t.width, 3, "akcent", { name: "podkreslenie" });
      x += t.width + 40;
    }
    await input(c, "Szukaj aktywa (symbol, nazwa)", {
      x: 952,
      y: 12,
      w: 280,
      placeholder: true,
      name: "wyszukiwarka",
    });
    await T(c, "Dane: 14:00 UTC", "Tabela", "tekst-drugorzedny", 1408, 21, {
      right: true,
      name: "czas-danych",
    });
    comps.push(c);
  }
  return variants("naglowek", comps, parent, "col", 16, 0);
}

async function bZmiana(parent) {
  const defs = [
    ["wzrost", "▲ +2,14%", "wzrost"],
    ["spadek", "▼ −0,82%", "spadek"],
    ["bez-zmiany", "■ ±0,00%", "neutralny"],
    ["brak-danych", "brak danych ⓘ", "tekst-drugorzedny"],
  ];
  const comps = [];
  for (const [v, txt, col] of defs) {
    const c = comp(`wariant=${v}`, 10, 10, null);
    parent.appendChild(c);
    AL(c, "HORIZONTAL", { padY: 2 });
    await T(c, txt, "Tabela", col, null, null, { name: "wartosc" });
    comps.push(c);
  }
  return variants("zmiana-procentowa", comps, parent);
}

async function bLadowanie(parent) {
  const comps = [];
  // linia tekstu
  let c = comp("ksztalt=linia", 320, 16, null);
  parent.appendChild(c);
  R(c, 0, 0, 320, 16, "powierzchnia", { r: 4, stretch: true, name: "szkielet" });
  comps.push(c);
  // karta
  c = comp("ksztalt=karta", 326, 112, "powierzchnia", { r: 8 });
  parent.appendChild(c);
  R(c, 16, 18, 140, 12, "obramowanie", { r: 4, name: "szkielet-1" });
  R(c, 16, 46, 220, 20, "obramowanie", { r: 4, name: "szkielet-2" });
  R(c, 16, 80, 120, 12, "obramowanie", { r: 4, name: "szkielet-3" });
  for (const ch of c.children) ch.constraints = { horizontal: "SCALE", vertical: "SCALE" };
  comps.push(c);
  // wiersz tabeli
  c = comp("ksztalt=wiersz-tabeli", 1376, 40, "tlo");
  parent.appendChild(c);
  R(c, 0, 39, 1376, 1, "obramowanie", { name: "linia" });
  for (let i = 0; i < 8; i++)
    R(c, 12 + i * 172, 13, i === 0 ? 120 : 90, 14, "powierzchnia", { r: 4, name: "komorka" });
  comps.push(c);
  // wykres
  c = comp("ksztalt=wykres", 600, 300, "powierzchnia", { r: 8 });
  parent.appendChild(c);
  const ax = L(
    c,
    [
      [40, 24],
      [40, 260],
      [576, 260],
    ],
    "wykres-os",
    { w: 1, name: "osie" },
  );
  ax.constraints = { horizontal: "STRETCH", vertical: "STRETCH" };
  comps.push(c);
  const set = variants("stan-ladowania", comps, parent);
  set.description =
    "Szkielety w kształcie treści; aria-busy=true; bez animacji przy prefers-reduced-motion.";
  return set;
}

async function bBrakDanych(parent) {
  const c = comp("stan-brak-danych", 442, 100, "powierzchnia", { r: 8, stroke: "obramowanie" });
  parent.appendChild(c);
  AL(c, "VERTICAL", { pad: 16, gap: 4, fixedCross: true });
  c.resize(442, 100);
  const row = figma.createFrame();
  c.appendChild(row);
  row.name = "naglowek";
  row.fills = [];
  AL(row, "HORIZONTAL", { gap: 8, alignCross: "CENTER" });
  await T(row, "ⓘ", "Podtytuł", "tekst-drugorzedny", null, null, { name: "ikona" });
  await T(row, "Brak danych", "Etykieta", "tekst", null, null, { name: "tytul" });
  const p = await T(c, "Brak świecy sprzed 24 h.", "Tabela", "tekst-drugorzedny", null, null, {
    name: "powod",
  });
  fillW(p);
  p.textAutoResize = "HEIGHT";
  const t = await T(
    c,
    "Ostatnie dane: 30.11.2026, 11:00 UTC",
    "Podpis",
    "tekst-drugorzedny",
    null,
    null,
    { name: "czas" },
  );
  fillW(t);
  t.textAutoResize = "HEIGHT";
  c.description = "Nigdy zero ani ostatnia wartość bez oznaczenia.";
  return c;
}

async function bBlad(parent) {
  const c = comp("stan-bledu", 442, 100, "tlo", { r: 8, stroke: "blad" });
  parent.appendChild(c);
  AL(c, "VERTICAL", { pad: 16, gap: 8, fixedCross: true });
  c.resize(442, 100);
  const row = figma.createFrame();
  c.appendChild(row);
  row.name = "naglowek";
  row.fills = [];
  AL(row, "HORIZONTAL", { gap: 8, alignCross: "CENTER" });
  await T(row, "⊘", "Podtytuł", "blad", null, null, { name: "ikona" });
  await T(row, "Nie udało się pobrać danych", "Etykieta", "blad", null, null, { name: "tytul" });
  const d = await T(
    c,
    "Serwer nie odpowiedział na czas. Dane w pozostałych sekcjach są aktualne.",
    "Tabela",
    "tekst",
    null,
    null,
    {
      name: "opis",
    },
  );
  fillW(d);
  d.textAutoResize = "HEIGHT";
  await button(c, "Spróbuj ponownie", "drugorzedny", { name: "ponow" });
  c.description = "Tytuł i opis z odpowiedzi RFC 9457 (title, detail), bez treści technicznych.";
  return c;
}

async function bPusty(parent) {
  const c = comp("stan-pusty", 909, 100, "powierzchnia", { r: 8 });
  parent.appendChild(c);
  AL(c, "VERTICAL", { pad: 32, gap: 12, fixedCross: true, alignCross: "CENTER" });
  c.resize(909, 100);
  const mini = figma.createFrame();
  c.appendChild(mini);
  mini.name = "miniatura";
  mini.resize(280, 96);
  mini.fills = [P("tlo")];
  mini.cornerRadius = 8;
  mini.strokes = [P("obramowanie")];
  const r = rng(7);
  let yv = 70;
  const pts = [];
  for (let i = 0; i <= 20; i++) {
    yv = Math.max(14, Math.min(80, yv - (r() - 0.38) * 10));
    pts.push([12 + i * 12.8, yv]);
  }
  L(mini, pts, "akcent", { w: 2, name: "przyklad" });
  await T(
    c,
    "Przykład krzywej kapitału (ilustracja, nie wynik)",
    "Podpis",
    "tekst-drugorzedny",
    null,
    null,
    { name: "podpis" },
  );
  await T(c, "Nie uruchomiono jeszcze testu", "Podtytuł", "tekst", null, null, { name: "tytul" });
  await T(
    c,
    "Ustaw strategię i uruchom test, aby zobaczyć wynik.",
    "Tekst",
    "tekst-drugorzedny",
    null,
    null,
    {
      name: "opis",
    },
  );
  await button(c, "Uruchom test na historii", "glowny", { name: "akcja" });
  return c;
}

async function bKartaOceny(parent) {
  const defs = ["pelna", "z-adnotacja", "brak-oceny"];
  const comps = [];
  for (const v of defs) {
    const c = comp(`wariant=${v}`, 442, 100, "powierzchnia", { r: 8 });
    parent.appendChild(c);
    AL(c, "VERTICAL", { pad: 16, gap: 8, fixedCross: true });
    c.resize(442, 100);
    await T(c, "Ocena łączna", "Etykieta", "tekst-drugorzedny", null, null, { name: "etykieta" });
    if (v === "brak-oceny") {
      await T(c, "Brak oceny", "Podtytuł", "tekst", null, null, { name: "glowne" });
      const o = await T(
        c,
        "Ocena pojawi się po pierwszym przebiegu agentów (co godzinę).",
        "Tabela",
        "tekst-drugorzedny",
        null,
        null,
        {
          name: "opis",
        },
      );
      fillW(o);
      o.textAutoResize = "HEIGHT";
    } else {
      await T(c, "Szansa wzrostu w 24 h: 47%", "Podtytuł", "tekst", null, null, { name: "glowne" });
      await T(
        c,
        v === "pelna"
          ? "blisko rzutu monetą · 5 z 5 agentów"
          : "blisko rzutu monetą · 4 z 5 agentów",
        "Tabela",
        "tekst-drugorzedny",
        null,
        null,
        {
          name: "opis",
        },
      );
      const bar = figma.createFrame();
      c.appendChild(bar);
      bar.name = "pasek";
      bar.fills = [];
      bar.resize(410, 34);
      fillW(bar);
      R(bar, 0, 6, 410, 8, "tlo", { r: 4, stroke: "obramowanie", name: "tor" });
      R(bar, 0, 6, 410 * 0.47, 8, "spadek", { r: 4, name: "wartosc" });
      R(bar, 205, 0, 2, 20, "tekst", { name: "znacznik-50" });
      await T(bar, "0%", "Podpis", "tekst-drugorzedny", 0, 18);
      await T(bar, "50%", "Podpis", "tekst-drugorzedny", 195, 18);
      await T(bar, "100%", "Podpis", "tekst-drugorzedny", 410, 18, { right: true });
      if (v === "z-adnotacja")
        await T(
          c,
          "ⓘ Ocena bez agenta Historycznego (brak dowodu)",
          "Tabela",
          "ostrzezenie-tekst",
          null,
          null,
          {
            name: "adnotacja",
          },
        );
      await T(
        c,
        "reżim: konsolidacja · ocena 30.11.2026, 14:00 UTC",
        "Podpis",
        "tekst-drugorzedny",
        null,
        null,
        {
          name: "czas",
        },
      );
    }
    comps.push(c);
  }
  return variants("karta-oceny", comps, parent);
}

async function bPasekRyzyka(parent) {
  const lv = [
    ["niskie", "ryzyko-niskie"],
    ["podwyzszone", "ryzyko-podwyzszone"],
    ["wysokie", "ryzyko-wysokie"],
  ];
  const words = {
    niskie: "niskie",
    podwyzszone: "podwyższone",
    wysokie: "wysokie",
    "brak-oceny": "brak oceny",
  };
  const reasons = {
    niskie: ["• VaR 95% poniżej 3%", "• zgoda agentów wysoka"],
    podwyzszone: ["• VaR 95% powyżej 6%", "• niezgoda agentów wysoka"],
    wysokie: ["• VaR 95% powyżej 9%", "• zmienność wyższa niż w 95% dni od 2023 r."],
    "brak-oceny": ["Ocena ryzyka pojawi się po pierwszym przebiegu agentów."],
  };
  const comps = [];
  for (const v of ["niskie", "podwyzszone", "wysokie", "brak-oceny"]) {
    const c = comp(`poziom=${v}`, 442, 100, "powierzchnia", { r: 8 });
    parent.appendChild(c);
    AL(c, "VERTICAL", { pad: 16, gap: 8, fixedCross: true });
    c.resize(442, 100);
    await T(c, `Ryzyko: ${words[v]}`, "Podtytuł", "tekst", null, null, { name: "etykieta" });
    const bar = figma.createFrame();
    c.appendChild(bar);
    bar.name = "pasek";
    bar.fills = [];
    bar.resize(410, 52);
    fillW(bar);
    const sw = (410 - 8) / 3;
    for (let i = 0; i < 3; i++) {
      const [id, col] = lv[i];
      const on = id === v;
      const x = i * (sw + 4);
      R(bar, x, on ? 16 : 19, sw, on ? 14 : 8, v === "brak-oceny" ? "obramowanie" : col, {
        r: 3,
        name: `segment/${id}`,
        stroke: on ? "tekst" : null,
        sw: 2,
      });
      await T(
        bar,
        words[id],
        on ? "Etykieta" : "Podpis",
        on ? "tekst" : "tekst-drugorzedny",
        x + sw / 2,
        33,
        {
          name: `podpis/${id}`,
        },
      ).then((t) => (t.x = x + sw / 2 - t.width / 2));
      if (on) {
        const m = await T(bar, "▼", "Podpis", "tekst", x + sw / 2, -2, { name: "znacznik" });
        m.x = x + sw / 2 - m.width / 2;
      }
    }
    for (const r of reasons[v]) await T(c, r, "Tabela", "tekst", null, null, { name: "powod" });
    comps.push(c);
  }
  const set = variants("pasek-ryzyka", comps, parent);
  set.description = "Poziom zawsze słowem i znacznikiem nad segmentem; kolor jest dodatkiem.";
  return set;
}

async function agentCard(parent, name, o) {
  const c = comp(name, o.w, 100, o.bg || "tlo", { r: 8, stroke: "obramowanie" });
  parent.appendChild(c);
  AL(c, "VERTICAL", { pad: 16, gap: 8, fixedCross: true });
  c.resize(o.w, 100);
  const head = figma.createFrame();
  c.appendChild(head);
  head.name = "naglowek";
  head.fills = [];
  AL(head, "HORIZONTAL", { gap: 8, alignCross: "CENTER" });
  await T(head, "Trend", "Etykieta", "tekst", null, null, { name: "nazwa" });
  if (o.experimental) {
    const b = figma.createFrame();
    head.appendChild(b);
    b.name = "etykieta-eksperymentalny";
    AL(b, "HORIZONTAL", { padX: 8, padY: 2 });
    b.fills = [P("ostrzezenie-tlo")];
    b.strokes = [P("ostrzezenie-tekst")];
    b.cornerRadius = 4;
    await T(b, "eksperymentalny", "Podpis", "ostrzezenie-tekst", null, null, { name: "etykieta" });
  }
  await T(c, "EMA i siła trendu ADX", "Podpis", "tekst-drugorzedny", null, null, {
    name: "metoda",
  });
  if (o.noEvidence) {
    const b = inst("stan-brak-danych");
    c.appendChild(b);
    fillW(b);
    setText(b, "powod", "Brak aktualnego dowodu (ostatni: 29.11.2026, 08:00 UTC, wygasł).");
    setText(b, "czas", "Nie pokazujemy wygasłego dowodu jako aktualnego.");
    return c;
  }
  const w = await T(
    c,
    "Trend słaby; brak wyraźnej przewagi kierunku.",
    "Tabela",
    "tekst",
    null,
    null,
    { name: "wniosek" },
  );
  fillW(w);
  w.textAutoResize = "HEIGHT";
  await T(c, "Szansa wzrostu w 24 h: 44%", "Podtytuł", "tekst", null, null, { name: "wartosc" });
  const tr = await T(
    c,
    "Trafność w historii: Brier 0,231 (punkt odniesienia 0,250, lepiej o 8%)",
    "Podpis",
    "tekst-drugorzedny",
    null,
    null,
    {
      name: "trafnosc",
    },
  );
  fillW(tr);
  tr.textAutoResize = "HEIGHT";
  if (o.expanded) {
    R(c, 0, 0, 10, 1, "obramowanie", { name: "separator" });
    fillW(c.children[c.children.length - 1]);
    await T(c, "Dlaczego? Fakty z dowodu (Evidence v1)", "Etykieta", "tekst", null, null, {
      name: "fakty-tytul",
    });
    const facts = [
      "• zwrot 24 h: −0,8% (słaby spadek)",
      "• zmienność 30 dni: 3,1% dziennie (typowa)",
      "• RSI 14 = 44 (bez wykupienia i wyprzedania)",
      "• ADX 14 = 17 (trend słaby)",
    ];
    for (const f of facts) await T(c, f, "Tabela", "tekst", null, null, { name: "fakt" });
    await T(
      c,
      "Warunek unieważnienia: zamknięcie 1 h powyżej 3 420 USDT",
      "Tabela",
      "tekst",
      null,
      null,
      {
        name: "uniewaznienie",
      },
    );
    await T(
      c,
      "as_of 30.11.2026, 14:00 UTC · data_cutoff 30.11.2026, 14:00 UTC · wersja agenta 1.0.0 · model lgbm-2026.11",
      "Podpis",
      "tekst-drugorzedny",
      null,
      null,
      { name: "metadane" },
    );
  }
  await button(c, o.expanded ? "Zwiń ▴" : "Dlaczego? ▾", "drugorzedny", {
    name: "dlaczego",
    color: "akcent",
    small: true,
  });
  return c;
}

async function bKartaAgenta(parent) {
  const comps = [
    await agentCard(parent, "stan=aktualny, widok=zwinieta", { w: 326 }),
    await agentCard(parent, "stan=eksperymentalny, widok=zwinieta", { w: 326, experimental: true }),
    await agentCard(parent, "stan=brak-dowodu, widok=zwinieta", { w: 326, noEvidence: true }),
    await agentCard(parent, "stan=aktualny, widok=rozwinieta", { w: 1376, expanded: true }),
  ];
  const set = figma.combineAsVariants(comps, parent);
  set.name = "karta-agenta";
  let x = 16;
  for (let i = 0; i < 3; i++) {
    set.children[i].x = x;
    set.children[i].y = 16;
    x += 326 + 24;
  }
  const maxH = Math.max(...set.children.slice(0, 3).map((c) => c.height));
  set.children[3].x = 16;
  set.children[3].y = 16 + maxH + 24;
  set.resize(1376 + 32, 16 + maxH + 24 + set.children[3].height + 16);
  set.fills = [];
  set.strokes = [P("obramowanie")];
  set.dashPattern = [6, 4];
  set.cornerRadius = 8;
  return set;
}

// stożek scenariuszy
async function drawCone(c, x0, y0, w) {
  const top = y0 + 8,
    bot = y0 + 236;
  const lo = 3050,
    hi = 3450;
  const Y = (p) => bot - ((p - lo) / (hi - lo)) * (bot - top);
  const now = x0 + w * 0.62,
    end = x0 + w - 150;
  for (const p of [3100, 3200, 3300, 3400]) {
    R(c, x0 + 56, Y(p), end - x0 - 56, 1, "obramowanie", { name: "siatka" });
    await T(c, fmtK(p), "Podpis", "tekst-drugorzedny", x0 + 48, Y(p) - 9, {
      right: true,
      name: "os-y",
    });
  }
  // historia 72 h
  const r = rng(42);
  const n = 72;
  const pts = [];
  let p = 3330;
  const raw = [];
  for (let i = 0; i < n; i++) {
    p += (r() - 0.52) * 22;
    raw.push(p);
  }
  const shift = 3280.15 - raw[n - 1];
  for (let i = 0; i < n; i++)
    pts.push([x0 + 56 + ((now - x0 - 56) * i) / (n - 1), Y(raw[i] + shift)]);
  const q = { q05: 3104, q25: 3226, q50: 3280, q75: 3330, q95: 3412 };
  const s = Y(3280.15);
  L(
    c,
    [
      [now, s],
      [end, Y(q.q95)],
      [end, Y(q.q05)],
    ],
    null,
    { closed: true, fill: "stozek-pasmo", name: "pasmo q05–q95" },
  );
  L(
    c,
    [
      [now, s],
      [end, Y(q.q75)],
      [end, Y(q.q25)],
    ],
    null,
    { closed: true, fill: "stozek-pasmo-wewnetrzne", name: "pasmo q25–q75" },
  );
  L(
    c,
    [
      [now, s],
      [end, Y(q.q95)],
    ],
    "stozek-mediana",
    { w: 1.5, dash: [6, 4], name: "granica q95" },
  );
  L(
    c,
    [
      [now, s],
      [end, Y(q.q05)],
    ],
    "stozek-mediana",
    { w: 1.5, dash: [6, 4], name: "granica q05" },
  );
  L(
    c,
    [
      [now, s],
      [end, Y(q.q50)],
    ],
    "stozek-mediana",
    { w: 2.5, name: "mediana q50" },
  );
  L(c, pts, "tekst", { w: 2, name: "cena 72 h" });
  L(
    c,
    [
      [now, top - 4],
      [now, bot],
    ],
    "wykres-os",
    { w: 1, dash: [4, 4], name: "teraz" },
  );
  L(
    c,
    [
      [x0 + 56, bot],
      [end, bot],
    ],
    "wykres-os",
    { w: 1, name: "os-x" },
  );
  const lab = [
    ["q95: 3 412", q.q95],
    ["q75: 3 330", q.q75],
    ["mediana: 3 280", q.q50],
    ["q25: 3 226", q.q25],
    ["q05: 3 104", q.q05],
  ];
  for (const [t, v] of lab)
    await T(c, t, "Podpis", "tekst", end + 10, Y(v) - 9, { name: "podpis-kwantyla" });
  const xl = [
    ["−72 h", x0 + 56],
    ["−48 h", x0 + 56 + (now - x0 - 56) / 3],
    ["−24 h", x0 + 56 + (2 * (now - x0 - 56)) / 3],
    ["teraz, 30.11 14:00 UTC", now],
    ["+24 h", end],
  ];
  for (const [t, x] of xl) {
    const tt = await T(c, t, "Podpis", "tekst-drugorzedny", x, bot + 6, { name: "os-x-etykieta" });
    tt.x = x - tt.width / 2;
  }
  return bot + 28;
}

async function bStozek(parent) {
  const comps = [];
  for (const v of ["pelny", "brak-kwantyli"]) {
    const c = comp(`wariant=${v}`, 1376, v === "pelny" ? 420 : 180, "tlo", {
      r: 8,
      stroke: "obramowanie",
    });
    parent.appendChild(c);
    await T(c, "Scenariusze na 24 h", "Podtytuł", "tekst", 24, 20, { name: "tytul" });
    if (v === "pelny") {
      // legenda
      let lx = 760;
      for (const [col, t] of [
        ["stozek-pasmo", "pasmo zewnętrzne q05–q95"],
        ["stozek-pasmo-wewnetrzne", "pasmo wewnętrzne q25–q75"],
        ["stozek-mediana", "mediana q50"],
      ]) {
        R(c, lx, 28, 16, 12, col, { r: 2, name: "legenda" });
        const tt = await T(c, t, "Podpis", "tekst", lx + 22, 25, { name: "legenda" });
        lx += tt.width + 46;
      }
      const yb = await drawCone(c, 24, 64, 1328);
      await T(
        c,
        "Za 24 h cena w 9 na 10 przypadków mieściłaby się między 3 104 a 3 412 USDT (model, nie pewność).",
        "Tekst",
        "tekst",
        24,
        yb + 8,
        { name: "opis" },
      );
      await T(
        c,
        "W 9 na 10 przypadków o podobnym rozrzucie cena mieściła się w pasmie zewnętrznym (pokrycie z Forecast Ledgera, 90 dni).",
        "Tabela",
        "tekst-drugorzedny",
        24,
        yb + 40,
        { name: "pokrycie" },
      );
      c.resize(1376, yb + 80);
    } else {
      const b = inst("stan-brak-danych");
      put(c, b, 24, 64);
      b.resize(1328, b.height);
      setText(b, "powod", "Brak scenariuszy dla tego aktywa.");
      setText(
        b,
        "czas",
        "Model kwantylowy nie zwrócił kwantyli dla ostatniej oceny (30.11.2026, 14:00 UTC).",
      );
      c.resize(1376, 64 + b.height + 24);
    }
    comps.push(c);
  }
  return variants("stozek-scenariuszy", comps, parent, "col");
}

async function bKomunikat(parent) {
  const defs = [
    [
      "ostrzezenie",
      "ostrzezenie-tlo",
      "⚠ Zmienność jest wysoka",
      "ostrzezenie-tekst",
      "Zmienność jest wyższa niż w 90% dni od 2023 r.",
    ],
    [
      "podpowiedz",
      "powierzchnia",
      "ⓘ Agenci różnią się w ocenie",
      "tekst",
      "Trend i Model ML wskazują spadek, Historyczny wzrost; ocena łączna jest blisko 50%.",
    ],
  ];
  const comps = [];
  for (const [v, bg, title, tcol, body] of defs) {
    const c = comp(`wariant=${v}`, 442, 80, bg, { r: 8 });
    parent.appendChild(c);
    AL(c, "VERTICAL", { pad: 12, gap: 4, fixedCross: true });
    c.resize(442, 80);
    await T(c, title, "Etykieta", tcol, null, null, { name: "tytul" });
    const b = await T(c, body, "Tabela", "tekst", null, null, { name: "tresc" });
    fillW(b);
    b.textAutoResize = "HEIGHT";
    comps.push(c);
  }
  return variants("komunikat-ostrzegawczy", comps, parent);
}

const TAB_X = [12, 184, 356, 528, 700, 872, 1044, 1216];
async function bTabela(parent) {
  const comps = [];
  for (const v of ["naglowek", "pelny", "brak-danych", "nieaktualny"]) {
    const c = comp(`wiersz=${v}`, 1376, 40, v === "naglowek" ? "powierzchnia" : "tlo");
    parent.appendChild(c);
    R(c, 0, 39, 1376, 1, "obramowanie", { name: "linia" });
    if (v === "naglowek") {
      const heads = [
        "Aktywo",
        "Cena (USDT)",
        "Zmiana 24 h",
        "Wolumen 24 h ↓",
        "Szansa wzrostu 24 h",
        "Ryzyko",
        "Reżim",
        "Dane",
      ];
      for (let i = 0; i < 8; i++) {
        const right = [1, 3].includes(i);
        await T(
          c,
          heads[i],
          "Etykieta",
          "tekst",
          TAB_X[i],
          9,
          right ? { w: 150, align: "RIGHT", name: `kol/${i}` } : { name: `kol/${i}` },
        );
      }
      comps.push(c);
      continue;
    }
    const grey = v === "nieaktualny";
    const num = grey ? "tekst-drugorzedny" : "tekst";
    await T(c, "ETH", "Etykieta", grey ? "tekst-drugorzedny" : "akcent", TAB_X[0], 9, {
      name: "symbol",
    });
    await T(c, "Ethereum", "Tabela", "tekst-drugorzedny", TAB_X[0] + 48, 9, { name: "nazwa" });
    await T(c, "3 280,15", "Tabela", num, TAB_X[1], 9, { w: 150, align: "RIGHT", name: "cena" });
    const z = inst(
      "zmiana-procentowa",
      v === "brak-danych" ? "wariant=brak-danych" : "wariant=spadek",
    );
    put(c, z, TAB_X[2], 8);
    z.name = "zmiana";
    if (grey) setText(z, "wartosc", "▼ −0,82%", "tekst-drugorzedny");
    await T(c, "920 mln", "Tabela", num, TAB_X[3], 9, { w: 150, align: "RIGHT", name: "wolumen" });
    await T(c, "47%", "Tabela", num, TAB_X[4], 9, { name: "szansa" });
    await T(c, "blisko rzutu monetą", "Podpis", "tekst-drugorzedny", TAB_X[4] + 40, 11, {
      name: "szansa-opis",
    });
    R(c, TAB_X[5], 16, 8, 8, "ryzyko-podwyzszone", { r: 2, name: "ryzyko-kolor" });
    await T(c, "podwyższone", "Tabela", grey ? "tekst-drugorzedny" : "tekst", TAB_X[5] + 14, 9, {
      name: "ryzyko",
    });
    await T(c, "konsolidacja", "Tabela", num, TAB_X[6], 9, { name: "rezim" });
    await T(
      c,
      v === "nieaktualny" ? "nieaktualne" : "aktualne",
      v === "nieaktualny" ? "Etykieta" : "Tabela",
      v === "nieaktualny" ? "ostrzezenie-tekst" : "tekst-drugorzedny",
      TAB_X[7],
      9,
      { name: "dane" },
    );
    comps.push(c);
  }
  const set = variants("tabela-przegladu", comps, parent, "col", 8);
  set.description =
    "Wiersz klikalny (link w komórce Aktywo), aria-sort w nagłówkach, liczby wyrównane do prawej.";
  return set;
}

// wykres ceny (świece)
async function drawPrice(c, gap) {
  const x0 = 24,
    x1 = 820,
    top = 80,
    bot = 290;
  const r = rng(11);
  const n = 48;
  const cs = [];
  let p = 3330;
  for (let i = 0; i < n; i++) {
    const o = p;
    const cl = o + (r() - 0.53) * 26;
    const h = Math.max(o, cl) + r() * 10;
    const l = Math.min(o, cl) - r() * 10;
    cs.push([o, h, l, cl]);
    p = cl;
  }
  const shift = 3280.15 - cs[n - 1][3];
  for (const k of cs) for (let j = 0; j < 4; j++) k[j] += shift;
  const lo = Math.min(...cs.map((k) => k[2])) - 10,
    hi = Math.max(...cs.map((k) => k[1])) + 10;
  const Y = (v) => bot - ((v - lo) / (hi - lo)) * (bot - top);
  const step = (x1 - x0) / n;
  for (const g of [3250, 3300, 3350, 3400])
    if (g > lo && g < hi) {
      R(c, x0, Y(g), x1 - x0, 1, "obramowanie", { name: "siatka" });
      await T(c, fmtK(g), "Podpis", "tekst-drugorzedny", x1 + 8, Y(g) - 9, { name: "os-y" });
    }
  const gapIdx = gap ? [33, 34] : [];
  if (gap) {
    const gx = x0 + 33 * step;
    R(c, gx, top, 2 * step, bot - top, "obramowanie", { name: "luka" });
    await T(c, "brak danych 03:00–05:00 UTC", "Podpis", "tekst", gx + step, top - 19, {
      name: "luka-opis",
    }).then((t) => (t.x = gx + step - t.width / 2));
  }
  const closes = [];
  for (let i = 0; i < n; i++) {
    const [o, h, l, cl] = cs[i];
    const cx = x0 + i * step + step / 2;
    closes.push([cx, cl]);
    if (gapIdx.includes(i)) continue;
    const up = cl >= o;
    L(
      c,
      [
        [cx, Y(h)],
        [cx, Y(l)],
      ],
      up ? "wzrost" : "spadek",
      { w: 1, name: "knot" },
    );
    const bw = step * 0.62;
    const yTop = Y(Math.max(o, cl)),
      hh = Math.max(1.5, Math.abs(Y(o) - Y(cl)));
    R(c, cx - bw / 2, yTop, bw, hh, up ? "wzrost" : "tlo", {
      stroke: up ? null : "spadek",
      sw: 1.2,
      name: up ? "swieca wzrostowa" : "swieca spadkowa",
    });
  }
  // EMA
  const ema = (k) => {
    const a = 2 / (k + 1);
    let e = closes[0][1];
    return closes.map(([x, v], i) => {
      e = i ? a * v + (1 - a) * e : v;
      return [x, Y(e)];
    });
  };
  const seg = (arr) => (gap ? [arr.slice(0, 33), arr.slice(35)] : [arr]);
  for (const s of seg(ema(20))) L(c, s, "akcent", { w: 2, name: "EMA 20" });
  for (const s of seg(ema(50)))
    L(c, s, "ostrzezenie-tekst", { w: 2, dash: [6, 3], name: "EMA 50" });
  L(
    c,
    [
      [x0, bot],
      [x1, bot],
    ],
    "wykres-os",
    { w: 1, name: "os-x" },
  );
  const times = ["29.11 15:00", "29.11 23:00", "30.11 07:00", "30.11 14:00"];
  for (let i = 0; i < 4; i++) {
    const x = x0 + (i / 3) * (x1 - x0);
    const t = await T(c, times[i], "Podpis", "tekst-drugorzedny", x, bot + 4, {
      name: "os-x-etykieta",
    });
    t.x = Math.min(x1 - t.width, Math.max(x0, x - t.width / 2));
  }
  // RSI
  const rt = bot + 36,
    rb = rt + 80;
  R(c, x0, rt, x1 - x0, rb - rt, "powierzchnia", { name: "panel RSI" });
  for (const lv of [30, 70]) {
    const yy = rb - ((lv - 0) / 100) * (rb - rt);
    L(
      c,
      [
        [x0, yy],
        [x1, yy],
      ],
      "wykres-os",
      { w: 1, dash: [4, 4], name: `RSI ${lv}` },
    );
    await T(c, String(lv), "Podpis", "tekst-drugorzedny", x1 + 8, yy - 9, { name: "os-rsi" });
  }
  const rp = [];
  let rv = 52;
  for (let i = 0; i < n; i++) {
    rv = Math.max(25, Math.min(72, rv + (r() - 0.53) * 9));
    rp.push([x0 + i * step + step / 2, rb - (rv / 100) * (rb - rt)]);
  }
  rp[n - 1][1] = rb - 0.44 * (rb - rt);
  for (const s of seg(rp)) L(c, s, "akcent", { w: 1.5, name: "RSI" });
  await T(c, "RSI (14): 44", "Podpis", "tekst", x0 + 8, rt + 4, { name: "rsi-etykieta" });
  return rb;
}

async function bWykresCeny(parent) {
  const comps = [];
  for (const v of ["dane", "luka-w-danych"]) {
    const c = comp(`wariant=${v}`, 909, 460, "tlo", { r: 8, stroke: "obramowanie" });
    parent.appendChild(c);
    await T(c, "Wykres ceny", "Etykieta", "tekst", 24, 18, { name: "tytul" });
    let x = 130;
    for (const [lab, on] of [
      ["1h", true],
      ["4h", false],
      ["1d", false],
    ]) {
      const b = await button(c, lab, on ? "glowny" : "drugorzedny", {
        x,
        y: 12,
        small: true,
        name: `interwal/${lab}`,
      });
      x += b.width + 4;
    }
    x += 20;
    for (const [lab, on] of [
      ["✓ EMA 20", true],
      ["✓ EMA 50", true],
      ["Bollinger", false],
      ["✓ RSI", true],
    ]) {
      const b = await button(c, lab, "drugorzedny", {
        x,
        y: 12,
        small: true,
        name: `wskaznik/${lab}`,
        color: on ? "akcent" : "tekst",
      });
      x += b.width + 4;
    }
    const pd = await button(c, "Pokaż dane", "drugorzedny", {
      x: 0,
      y: 12,
      small: true,
      name: "pokaz-dane",
    });
    pd.x = 885 - pd.width;
    const rb = await drawPrice(c, v === "luka-w-danych");
    // legenda
    let lx = 24;
    for (const [col, t, dash] of [
      ["akcent", "EMA 20", null],
      ["ostrzezenie-tekst", "EMA 50", [6, 3]],
      ["wzrost", "świeca wzrostowa (wypełniona)", null],
      ["spadek", "świeca spadkowa (obrys)", null],
    ]) {
      L(
        c,
        [
          [lx, rb + 22],
          [lx + 20, rb + 22],
        ],
        col,
        { w: 2, dash, name: "legenda" },
      );
      const tt = await T(c, t, "Podpis", "tekst-drugorzedny", lx + 26, rb + 13, {
        name: "legenda",
      });
      lx += tt.width + 52;
    }
    c.resize(909, rb + 44);
    comps.push(c);
  }
  return variants("wykres-ceny", comps, parent);
}

async function radio(parent, label, on, name) {
  const row = figma.createFrame();
  parent.appendChild(row);
  row.name = name;
  row.fills = [];
  AL(row, "HORIZONTAL", { gap: 8, alignCross: "CENTER", padY: 2 });
  const box = figma.createFrame();
  row.appendChild(box);
  box.name = "radio";
  box.resize(20, 20);
  box.fills = [];
  E(box, 10, 10, 18, "tlo", { stroke: "obramowanie-kontrolki", name: "okrag" });
  const dot = E(box, 10, 10, 10, "akcent", { name: "kropka" });
  dot.visible = on;
  await T(row, label, "Tabela", "tekst", null, null, { name: "etykieta" });
  return row;
}

async function bFormularz(parent) {
  const comps = [];
  for (const v of ["zwykly", "liczy", "blad-okresu"]) {
    const c = comp(`stan=${v}`, 442, 100, "powierzchnia", { r: 8 });
    parent.appendChild(c);
    AL(c, "VERTICAL", { pad: 16, gap: 16, fixedCross: true });
    c.resize(442, 100);
    await T(c, "Parametry testu", "Podtytuł", "tekst", null, null, { name: "tytul" });
    await labeled(
      c,
      "Aktywo",
      async (g) => await input(g, "BTC · Bitcoin  ▾", { w: 410, name: "aktywo" }),
    );
    const okres = await labeled(c, "Okres (od – do, maks. 3 lata)", async (g) => {
      const row = figma.createFrame();
      g.appendChild(row);
      row.name = "daty";
      row.fills = [];
      AL(row, "HORIZONTAL", { gap: 8, alignCross: "CENTER" });
      const err = v === "blad-okresu";
      await input(row, err ? "01.06.2022" : "01.12.2024", { w: 190, error: err, name: "od" });
      await T(row, "–", "Tabela", "tekst", null, null);
      await input(row, "30.11.2026", { w: 190, error: err, name: "do" });
      if (err)
        await T(
          g,
          "✕ Dla wybranego okresu brak pełnych danych (dostępne od 01.01.2023).",
          "Podpis",
          "blad",
          null,
          null,
          {
            name: "blad",
          },
        );
    });
    okres.name = "okres";
    const st = await labeled(c, "Strategia", async (g) => {
      await radio(g, "przecięcie EMA", true, "strategia/ema");
      await radio(g, "kup i trzymaj", false, "strategia/kup-i-trzymaj");
      await radio(g, "sygnał oceny łącznej (próg szansy wzrostu)", false, "strategia/sygnal");
    });
    st.name = "strategia";
    const pair = async (name, a, av, b, bv) => {
      const row = figma.createFrame();
      c.appendChild(row);
      row.name = name;
      row.fills = [];
      AL(row, "HORIZONTAL", { gap: 16 });
      await labeled(
        row,
        a,
        async (g) => await input(g, av, { w: 197, name: "a", placeholder: av === "—" }),
      );
      await labeled(
        row,
        b,
        async (g) => await input(g, bv, { w: 197, name: "b", placeholder: bv === "—" }),
      );
      return row;
    };
    await pair("ema", "EMA szybka", "20", "EMA wolna", "50");
    await pair("sl-tp", "Stop-loss % (opcjonalnie)", "—", "Take-profit % (opcjonalnie)", "—");
    await pair("koszty", "Prowizja taker", "0,10%", "Poślizg", "0,05%");
    const b = await button(
      c,
      v === "liczy" ? "Liczę…" : "Uruchom test na historii",
      v === "liczy" ? "zablokowany" : "glowny",
      {
        name: "uruchom",
      },
    );
    fillW(b);
    b.primaryAxisAlignItems = "CENTER";
    b.paddingTop = b.paddingBottom = 12;
    comps.push(c);
  }
  return variants("formularz-strategii", comps, parent);
}

async function bKafel(parent) {
  const defs = [
    ["zwykly", "Zwrot całkowity ⓘ", "▲ +38,2%", "wzrost", "kup i trzymaj: ▲ +52,4%"],
    ["nie-dotyczy", "Trafność ⓘ", "nie dotyczy", "tekst-drugorzedny", "0 transakcji w okresie"],
    ["brak-danych", "Sharpe ⓘ", "brak danych", "tekst-drugorzedny", "pełne dane od 01.01.2023"],
  ];
  const comps = [];
  for (const [v, name, val, col, cmp] of defs) {
    const c = comp(`wariant=${v}`, 209, 100, "powierzchnia", { r: 8 });
    parent.appendChild(c);
    AL(c, "VERTICAL", { pad: 16, gap: 4, fixedCross: true });
    c.resize(209, 100);
    await T(c, name, "Podpis", "tekst-drugorzedny", null, null, { name: "nazwa" });
    await T(c, val, v === "zwykly" ? "Nagłówek" : "Podtytuł", col, null, null, { name: "wartosc" });
    await T(c, cmp, "Podpis", "tekst-drugorzedny", null, null, { name: "porownanie" });
    comps.push(c);
  }
  return variants("kafel-metryki", comps, parent);
}

async function bKrzywa(parent) {
  const c = comp("krzywa-kapitalu", 909, 330, "tlo", { r: 8, stroke: "obramowanie" });
  parent.appendChild(c);
  await T(c, "Krzywa kapitału i obsunięcia", "Etykieta", "tekst", 24, 18, { name: "tytul" });
  let lx = 400;
  for (const [col, t, dash] of [
    ["akcent", "strategia: przecięcie EMA 20/50", null],
    ["wykres-os", "kup i trzymaj", [6, 4]],
  ]) {
    L(
      c,
      [
        [lx, 30],
        [lx + 24, 30],
      ],
      col,
      { w: 2, dash, name: "legenda" },
    );
    const tt = await T(c, t, "Podpis", "tekst", lx + 30, 21, { name: "legenda" });
    lx += tt.width + 60;
  }
  const x0 = 64,
    x1 = 885,
    top = 56,
    bot = 216;
  const r = rng(3);
  const n = 104;
  const walk = (target, vol, seed) => {
    const rr = rng(seed);
    const steps = [];
    for (let i = 0; i < n; i++) steps.push((rr() - 0.5) * vol);
    const sum = steps.reduce((x, y) => x + y, 0);
    const drift = (Math.log(target / 100) - sum) / n;
    let l = 0;
    const out = [100];
    for (let i = 1; i < n; i++) {
      l += steps[i] + drift;
      out.push(100 * Math.exp(l));
    }
    out[n - 1] = target;
    return out;
  };
  const A = walk(138.2, 0.06, 3),
    B = walk(152.4, 0.09, 8);
  const lo = Math.min(...A, ...B) - 5,
    hi = Math.max(...A, ...B) + 5;
  const Y = (v) => bot - ((v - lo) / (hi - lo)) * (bot - top);
  const X = (i) => x0 + (i / (n - 1)) * (x1 - x0);
  for (const g of [100, 125, 150]) {
    R(c, x0, Y(g), x1 - x0, 1, "obramowanie", { name: "siatka" });
    await T(c, `${g}%`, "Podpis", "tekst-drugorzedny", x0 - 8, Y(g) - 9, {
      right: true,
      name: "os-y",
    });
  }
  L(
    c,
    B.map((v, i) => [X(i), Y(v)]),
    "wykres-os",
    { w: 1.5, dash: [6, 4], name: "kup i trzymaj" },
  );
  L(
    c,
    A.map((v, i) => [X(i), Y(v)]),
    "akcent",
    { w: 2, name: "strategia" },
  );
  // obsunięcia
  const dt = bot + 24,
    db = dt + 60;
  let peak = A[0];
  const dd = A.map((v) => {
    peak = Math.max(peak, v);
    return (v / peak - 1) * 100;
  });
  const minDD = Math.min(...dd);
  const DY = (v) => dt + (v / minDD) * (db - dt);
  const area = L(c, [[x0, dt], ...dd.map((v, i) => [X(i), DY(v)]), [x1, dt]], null, {
    closed: true,
    fill: "spadek",
    name: "obsuniecia-pole",
  });
  area.opacity = 0.2;
  L(
    c,
    dd.map((v, i) => [X(i), DY(v)]),
    "spadek",
    { w: 1.5, name: "obsuniecia-linia" },
  );
  L(
    c,
    [
      [x0, dt],
      [x1, dt],
    ],
    "wykres-os",
    { w: 1, name: "zero" },
  );
  await T(c, "0%", "Podpis", "tekst-drugorzedny", x0 - 8, dt - 9, { right: true });
  await T(c, "▼ −24,8%", "Podpis", "spadek", x0 - 8, db - 9, {
    right: true,
    name: "maks-obsuniecie",
  });
  await T(c, "obsunięcie strategii", "Podpis", "tekst-drugorzedny", x0 + 8, db + 4);
  const xs = ["12.2024", "06.2025", "12.2025", "06.2026", "11.2026"];
  for (let i = 0; i < xs.length; i++) {
    const t = await T(c, xs[i], "Podpis", "tekst-drugorzedny", 0, bot + 2);
    t.x = Math.min(x1 - t.width, x0 + (i / (xs.length - 1)) * (x1 - x0) - t.width / 2);
  }
  c.resize(909, db + 28);
  return c;
}

async function bKalibracja(parent) {
  const comps = [];
  for (const v of ["dane", "brak-danych"]) {
    const c = comp(`wariant=${v}`, 676, 420, "tlo", { r: 8, stroke: "obramowanie" });
    parent.appendChild(c);
    await T(c, "Kalibracja agenta (24 h)", "Etykieta", "tekst", 24, 18, { name: "tytul" });
    const ag = v === "dane" ? "Trend  ▾" : "Historyczny  ▾";
    await input(c, ag, { x: 24, y: 48, w: 180, name: "agent" });
    await input(c, "wszystkie reżimy  ▾", { x: 212, y: 48, w: 200, name: "rezim" });
    if (v === "brak-danych") {
      const b = inst("stan-brak-danych");
      put(c, b, 24, 104);
      b.resize(628, b.height);
      setText(
        b,
        "powod",
        "Za mało rozliczonych prognoz (12/30), żeby ocenić kalibrację agenta Historyczny.",
      );
      setText(b, "czas", "Wykres pojawi się po rozliczeniu 30 prognoz.");
      c.resize(676, 104 + b.height + 24);
      comps.push(c);
      continue;
    }
    const x0 = 80,
      y0 = 128,
      s = 250;
    for (const g of [0, 0.5, 1]) {
      await T(
        c,
        `${Math.round(g * 100)}%`,
        "Podpis",
        "tekst-drugorzedny",
        x0 - 8,
        y0 + s - g * s - 9,
        { right: true },
      );
      const t = await T(
        c,
        `${Math.round(g * 100)}%`,
        "Podpis",
        "tekst-drugorzedny",
        x0 + g * s,
        y0 + s + 4,
      );
      t.x = x0 + g * s - t.width / 2;
      R(c, x0, y0 + s - g * s, s, 1, "obramowanie", { name: "siatka" });
    }
    L(
      c,
      [
        [x0, y0],
        [x0, y0 + s],
        [x0 + s, y0 + s],
      ],
      "wykres-os",
      { w: 1, name: "osie" },
    );
    L(
      c,
      [
        [x0, y0 + s],
        [x0 + s, y0],
      ],
      "kalibracja-idealna",
      { w: 1.5, dash: [6, 4], name: "idealna kalibracja" },
    );
    const pts = [
      [0.15, 0.18, 40],
      [0.25, 0.27, 120],
      [0.35, 0.33, 260],
      [0.45, 0.46, 480],
      [0.55, 0.53, 510],
      [0.65, 0.62, 300],
      [0.75, 0.71, 110],
      [0.85, 0.8, 40],
    ];
    for (const [px, py, nn] of pts)
      E(c, x0 + px * s, y0 + s - py * s, 6 + Math.sqrt(nn) / 2.2, "akcent", {
        name: `koszyk n=${nn}`,
      });
    await T(c, "odsetek wzrostów", "Podpis", "tekst-drugorzedny", x0 - 40, y0 - 22);
    await T(
      c,
      "przewidywane prawdopodobieństwo (koszyki co 10%)",
      "Podpis",
      "tekst-drugorzedny",
      x0,
      y0 + s + 22,
    );
    // opis po prawej
    const rx = 380;
    await T(c, "ECE 0,031 · 1 860 rozliczonych prognoz", "Etykieta", "tekst", rx, 120);
    await T(
      c,
      "Rozmiar punktu = liczba prognoz w koszyku.",
      "Podpis",
      "tekst-drugorzedny",
      rx,
      148,
    );
    L(
      c,
      [
        [rx, 180],
        [rx + 24, 180],
      ],
      "kalibracja-idealna",
      { w: 1.5, dash: [6, 4], name: "legenda" },
    );
    await T(c, "przekątna = idealna kalibracja", "Podpis", "tekst", rx + 30, 171);
    E(c, rx + 12, 204, 10, "akcent", { name: "legenda" });
    await T(c, "agent Trend", "Podpis", "tekst", rx + 30, 195);
    const b = await button(c, "Pokaż tabelę koszyków", "drugorzedny", {
      x: rx,
      y: 232,
      small: true,
      name: "tabela",
    });
    c.resize(676, y0 + s + 56);
    comps.push(c);
  }
  return variants("wykres-kalibracji", comps, parent);
}

async function bBrier(parent) {
  const c = comp("wykres-briera", 676, 416, "tlo", { r: 8, stroke: "obramowanie" });
  parent.appendChild(c);
  await T(
    c,
    "Brier w czasie (30 dni kroczące) vs punkty odniesienia",
    "Etykieta",
    "tekst",
    24,
    18,
    { name: "tytul" },
  );
  const x0 = 80,
    x1 = 652,
    top = 110,
    bot = 360;
  const lo = 0.215,
    hi = 0.265;
  const Y = (v) => bot - ((v - lo) / (hi - lo)) * (bot - top);
  for (const g of [0.22, 0.23, 0.24, 0.25, 0.26]) {
    R(c, x0, Y(g), x1 - x0, 1, "obramowanie", { name: "siatka" });
    await T(c, g.toFixed(2).replace(".", ","), "Podpis", "tekst-drugorzedny", x0 - 8, Y(g) - 9, {
      right: true,
    });
  }
  const r = rng(5);
  const n = 60;
  const ag = [];
  const vals = [];
  let v = 0.246;
  for (let i = 0; i < n; i++) {
    v = Math.max(0.222, Math.min(0.258, v + (r() - 0.56) * 0.004));
    vals.push(v);
    ag.push([x0 + (i / (n - 1)) * (x1 - x0), Y(v)]);
  }
  const vEnd = vals[n - 1];
  for (let i = 0; i < n; i++) ag[i][1] = Y(vals[i] + (0.231 - vEnd) * (i / (n - 1)));
  L(
    c,
    [
      [x0, Y(0.25)],
      [x1, Y(0.25)],
    ],
    "wykres-os",
    { w: 1.5, dash: [6, 4], name: "baseline_50" },
  );
  L(
    c,
    ag.map(([x], i) => [x, Y(0.2485 + Math.sin(i / 7) * 0.0012)]),
    "tekst-drugorzedny",
    { w: 1.5, dash: [2, 3], name: "baseline_freq" },
  );
  L(c, ag, "akcent", { w: 2, name: "agent Trend" });
  L(
    c,
    [
      [x0, top],
      [x0, bot],
      [x1, bot],
    ],
    "wykres-os",
    { w: 1, name: "osie" },
  );
  await T(c, "Brier ↓ niżej = lepiej", "Podpis", "tekst", x0 - 56, top - 26, { name: "os-opis" });
  const xs = ["01.09", "01.10", "01.11", "30.11"];
  for (let i = 0; i < xs.length; i++) {
    const t = await T(c, xs[i], "Podpis", "tekst-drugorzedny", 0, bot + 4);
    t.x = Math.min(x1 - t.width, x0 + (i / 3) * (x1 - x0) - t.width / 2);
  }
  let lx = 24;
  for (const [col, t, dash] of [
    ["akcent", "agent Trend (0,231)", null],
    ["wykres-os", "baseline_50 (0,250)", [6, 4]],
    ["tekst-drugorzedny", "baseline_freq (0,249)", [2, 3]],
  ]) {
    L(
      c,
      [
        [lx, 64],
        [lx + 24, 64],
      ],
      col,
      { w: 2, dash, name: "legenda" },
    );
    const tt = await T(c, t, "Podpis", "tekst", lx + 30, 55, { name: "legenda" });
    lx += tt.width + 64;
  }
  c.resize(676, bot + 40);
  return c;
}
