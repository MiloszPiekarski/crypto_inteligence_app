// biome-ignore-all lint/correctness/noUnusedVariables: pliki src/*.js są łączone w jeden code.js (build.py); funkcje są używane w innych plikach.
// --- makiety hi-fi (ekrany.md) -----------------------------------------------------

// 20 par (kolejność: wolumen 24 h malejąco); zmiana: [kierunek, tekst]
const PARY = [
  ["BTC", "Bitcoin", "96 412,10", "w", "+2,14", "1,8 mld", 58, "n", "trend wzrostowy"],
  ["ETH", "Ethereum", "3 280,15", "s", "−0,82", "920 mln", 47, "p", "konsolidacja"],
  ["SOL", "Solana", "182,40", "w", "+4,90", "410 mln", 61, "w", "wysoka zmienność"],
  ["XRP", "XRP", "2,31", "z", "±0,00", "300 mln", 50, "n", "konsolidacja"],
  ["DOGE", "Dogecoin", "0,412", "s", "−1,25", "120 mln", 55, "p", "trend spadkowy"],
  ["ADA", "Cardano", "1,08", "w", "+1,12", "96 mln", 54, "n", "konsolidacja"],
  ["AVAX", "Avalanche", "41,27", "w", "+3,48", "88 mln", 60, "w", "wysoka zmienność"],
  ["LINK", "Chainlink", "23,64", "w", "+1,96", "74 mln", 56, "n", "trend wzrostowy"],
  ["TRX", "TRON", "0,251", "w", "+0,35", "62 mln", 51, "n", "konsolidacja"],
  ["LTC", "Litecoin", "118,90", "s", "−0,41", "55 mln", 49, "n", "konsolidacja"],
  ["BCH", "Bitcoin Cash", "512,30", "w", "+0,88", "48 mln", 52, "n", "konsolidacja"],
  ["DOT", "Polkadot", "8,42", "s", "−0,64", "41 mln", 48, "n", "trend spadkowy"],
  ["NEAR", "NEAR Protocol", "6,95", "w", "+2,77", "39 mln", 57, "p", "trend wzrostowy"],
  ["APT", "Aptos", "13,08", "w", "+5,12", "36 mln", 62, "w", "wysoka zmienność"],
  ["UNI", "Uniswap", "14,71", "s", "−1,90", "31 mln", 44, "n", "trend spadkowy"],
  ["AAVE", "Aave", "312,50", "w", "+0,91", "28 mln", 53, "n", "konsolidacja"],
  ["ATOM", "Cosmos", "9,86", "s", "−0,37", "24 mln", 49, "n", "konsolidacja"],
  ["XLM", "Stellar", "0,468", "w", "+0,52", "21 mln", 51, "n", "konsolidacja"],
  ["ETC", "Ethereum Classic", "33,15", "s", "−2,08", "18 mln", 43, "n", "trend spadkowy"],
  ["FIL", "Filecoin", "7,12", "w", "+1,44", "15 mln", 55, "n", "trend wzrostowy"],
];
const KIER = { w: ["wzrost", "▲ "], s: ["spadek", "▼ "], z: ["bez-zmiany", "■ "] };
const RYZ = {
  n: ["niskie", "ryzyko-niskie"],
  p: ["podwyższone", "ryzyko-podwyzszone"],
  w: ["wysokie", "ryzyko-wysokie"],
};

async function hifiFrame(page, name, x, y, active) {
  removeNamed(page, name);
  const f = F(page, name, x, y, 1440, 2000, "tlo", { clip: true });
  grid12(f);
  put(f, inst("naglowek", `aktywna=${active}`), 0, 0);
  put(f, inst("baner-porady"), 0, 64);
  return f;
}

async function footer(f, y) {
  R(f, 32, y, 1376, 1, "obramowanie", { name: "stopka-linia" });
  await T(f, STOPKA, "Podpis", "tekst-drugorzedny", 32, y + 16, { name: "stopka" });
  f.resize(1440, y + 56);
}

function skel(variant, w, h) {
  const s = inst("stan-ladowania", `ksztalt=${variant}`);
  if (w) s.resize(w, h || s.height);
  return s;
}

async function card(f, x, y, label, value, sub) {
  const c = F(f, `karta: ${label}`, x, y, spanW(3), 112, "powierzchnia", { r: 8 });
  AL(c, "VERTICAL", { pad: 16, gap: 6, fixedCross: true, fixedMain: true });
  c.resize(spanW(3), 112);
  await T(c, label, "Etykieta", "tekst-drugorzedny", null, null, { name: "etykieta" });
  await T(c, value, "Podtytuł", "tekst", null, null, { name: "wartosc" });
  await T(c, sub, "Podpis", "tekst-drugorzedny", null, null, { name: "opis" });
  return c;
}

async function tableRow(row, p, o = {}) {
  const [sym, name, price, k, ch, vol, pup, rz, reg] = p;
  setText(row, "symbol", sym);
  setText(row, "nazwa", name);
  setText(row, "cena", price);
  setText(row, "wolumen", vol);
  setText(row, "szansa", `${pup}%`);
  const op = row.findOne((n) => n.name === "szansa-opis");
  op.visible = pup >= 45 && pup <= 55;
  setText(row, "ryzyko", RYZ[rz][0]);
  setFill(row, "ryzyko-kolor", RYZ[rz][1]);
  setText(row, "rezim", reg);
  if (!o.noChange) {
    const z = row.findOne((n) => n.name === "zmiana");
    z.swapComponent(
      C["zmiana-procentowa"].children.find((x) => x.name === `wariant=${KIER[k][0]}`),
    );
    setText(z, "wartosc", `${KIER[k][1] + ch}%`, o.grey ? "tekst-drugorzedny" : null);
  }
}

async function overviewTable(f, y, rows, _o = {}) {
  const t = F(f, "tabela-przegladu", 32, y, 1376, 40, null);
  t.fills = [];
  AL(t, "VERTICAL", {});
  t.appendChild(inst("tabela-przegladu", "wiersz=naglowek"));
  for (const r of rows) {
    const kind = r.kind || "pelny";
    const row = inst("tabela-przegladu", `wiersz=${kind}`);
    t.appendChild(row);
    await tableRow(row, r.p, { noChange: kind === "brak-danych", grey: kind === "nieaktualny" });
    if (kind === "nieaktualny") setText(row, "dane", r.dq || "nieaktualne");
    row.name = `wiersz ${r.p[0]}`;
  }
  return t;
}

// --- Przegląd rynku ---
async function vPrzeglad(pg, x, state) {
  const f = await hifiFrame(pg, `hifi/przeglad-${state}`, x, 0, "przeglad");
  let y = 140;
  await T(f, "Przegląd rynku", "Tytuł", "tekst", 32, y, { name: "tytul" });
  y += 56;
  if (state === "ladowanie") put(f, skel("linia", 560, 20), 32, y + 2);
  else
    await T(
      f,
      state === "brak-danych"
        ? "W ostatnich 24 h rośnie 12 z 19 par ze zmianą 24 h; 3 pary mają podwyższone ryzyko. Dla 2 par dane są niepełne."
        : "W ostatnich 24 h rośnie 12 z 20 par; 3 pary mają podwyższone ryzyko.",
      "Tekst",
      "tekst",
      32,
      y,
      { name: "odpowiedz" },
    );
  y += 28;
  await T(
    f,
    "Stan na 30.11.2026, 14:00 UTC (ostatnia zamknięta świeca 1 h)",
    "Tabela",
    "tekst-drugorzedny",
    32,
    y,
    {
      name: "stan-na",
    },
  );
  y += 44;
  if (state === "ladowanie")
    for (let i = 0; i < 4; i++) put(f, skel("karta", spanW(3), 112), colX(i * 3), y);
  else {
    const bd = state === "brak-danych";
    await card(f, colX(0), y, "Reżim rynku (BTC)", "trend wzrostowy", "od 28.11.2026, 09:00 UTC");
    await card(f, colX(3), y, "Ryzyko", "3 podwyższone · 3 wysokie", "14 par z ryzykiem niskim");
    await card(
      f,
      colX(6),
      y,
      "Rosnące i spadające (24 h)",
      bd ? "▲ 12   ▼ 6   ■ 1" : "▲ 12   ▼ 7   ■ 1",
      bd ? "19 z 20 par; DOGE: brak zmiany 24 h (brak danych)" : "rośnie 12 z 20 par",
    );
    await card(
      f,
      colX(9),
      y,
      "Jakość danych",
      bd ? "18/20 par" : "20/20 par",
      bd ? "1 para nieaktualna, 1 bez świecy sprzed 24 h" : "z aktualnymi danymi (OKX, Bybit)",
    );
  }
  y += 112 + 32;
  await input(f, "Filtruj pary…", { x: 32, y, w: spanW(3), placeholder: true, name: "filtr" });
  await T(
    f,
    "Sortowanie: Wolumen 24 h, malejąco · cały wiersz prowadzi do strony aktywa",
    "Podpis",
    "tekst-drugorzedny",
    1408,
    y + 12,
    {
      right: true,
    },
  );
  y += 56;
  if (state === "dane") {
    const t = await overviewTable(
      f,
      y,
      PARY.map((p) => ({ p })),
    );
    y += t.height + 40;
  } else if (state === "ladowanie") {
    const t = F(f, "tabela-przegladu (ładowanie)", 32, y, 1376, 40, null);
    AL(t, "VERTICAL", {});
    t.appendChild(inst("tabela-przegladu", "wiersz=naglowek"));
    for (let i = 0; i < 10; i++) t.appendChild(skel("wiersz-tabeli"));
    y += t.height + 40;
  } else {
    await T(f, "Wariant A: brak części danych", "Etykieta", "tekst-drugorzedny", 32, y);
    y += 32;
    const rows = PARY.slice(0, 9).map((p) => ({ p }));
    rows[4] = { p: PARY[4], kind: "brak-danych" };
    rows[8] = { p: PARY[8], kind: "nieaktualny", dq: "nieaktualne" };
    const t = await overviewTable(f, y, rows);
    // podpowiedź ⓘ przy DOGE
    const tip = F(f, "podpowiedz", TAB_X[2] + 32 + 96, y + 40 * 5 - 6, 330, 40, "tekst", { r: 6 });
    AL(tip, "VERTICAL", { padX: 12, padY: 8, fixedCross: true });
    tip.resize(330, 40);
    const tt = await T(
      tip,
      "Brak świecy sprzed 24 h. Zmiana pojawi się po uzupełnieniu danych.",
      "Podpis",
      "tlo",
      null,
      null,
    );
    fillW(tt);
    tt.textAutoResize = "HEIGHT";
    y += t.height + 16;
    await T(f, "… 11 kolejnych par z pełnymi danymi", "Podpis", "tekst-drugorzedny", 44, y);
    y += 48;
    await T(
      f,
      "Wariant B: brak wszystkich danych (pusta lista items)",
      "Etykieta",
      "tekst-drugorzedny",
      32,
      y,
    );
    y += 32;
    put(f, inst("tabela-przegladu", "wiersz=naglowek"), 32, y);
    y += 40;
    const b = put(f, inst("stan-brak-danych"), 32, y + 16);
    b.resize(1376, b.height);
    setText(
      b,
      "powod",
      "Brak danych rynkowych. Ostatnie pobranie nie powiodło się albo trwa uzupełnianie historii.",
    );
    setText(b, "czas", "Ostatnia świeca: 30.11.2026, 11:00 UTC");
    y += 16 + b.height + 40;
  }
  await footer(f, y);
  return f;
}

// --- Strona aktywa ---
async function vAktywo(pg, x, state) {
  const f = await hifiFrame(pg, `hifi/aktywo-${state}`, x, 0, "przeglad");
  let y = 132;
  const bc = await T(f, "Przegląd rynku", "Tabela", "akcent", 32, y, { name: "okruszki/link" });
  await T(f, " / ETH", "Tabela", "tekst-drugorzedny", 32 + bc.width, y, { name: "okruszki" });
  y += 32;
  const h1 = await T(f, "ETH · Ethereum", "Nagłówek", "tekst", 32, y, { name: "aktywo" });
  const pr = await T(f, "3 280,15 USDT", "Nagłówek", "tekst", 32 + h1.width + 32, y, {
    name: "cena",
  });
  const z = put(f, inst("zmiana-procentowa", "wariant=spadek"), pr.x + pr.width + 24, y + 6);
  z.name = "zmiana";
  await T(f, "(24 h)", "Tabela", "tekst-drugorzedny", z.x + z.width + 6, y + 8);
  y += 40;
  await T(
    f,
    state === "brak-danych"
      ? "Dane częściowe · brak świec 03:00–05:00 UTC · ostatnia świeca 30.11.2026, 14:00 UTC"
      : "Dane aktualne · ostatnia świeca 30.11.2026, 14:00 UTC",
    "Tabela",
    "tekst-drugorzedny",
    32,
    y,
    { name: "status-danych" },
  );
  y += 44;
  const rx = colX(8),
    rw = spanW(4);
  let chartH;
  if (state === "ladowanie") {
    const s = put(f, skel("wykres", spanW(8), 470), 32, y);
    chartH = s.height;
    let ry = y;
    for (const h of [150, 170, 90]) {
      put(f, skel("karta", rw, h), rx, ry);
      ry += h + 16;
    }
  } else {
    const ch = put(
      f,
      inst("wykres-ceny", state === "brak-danych" ? "wariant=luka-w-danych" : "wariant=dane"),
      32,
      y,
    );
    chartH = ch.height;
    let ry = y;
    const ko = put(
      f,
      inst("karta-oceny", state === "brak-danych" ? "wariant=z-adnotacja" : "wariant=pelna"),
      rx,
      ry,
    );
    ry += ko.height + 16;
    const pr2 = put(f, inst("pasek-ryzyka", "poziom=podwyzszone"), rx, ry);
    ry += pr2.height + 16;
    const k1 = put(f, inst("komunikat-ostrzegawczy", "wariant=ostrzezenie"), rx, ry);
    ry += k1.height + 12;
    const k2 = put(f, inst("komunikat-ostrzegawczy", "wariant=podpowiedz"), rx, ry);
    if (state === "brak-danych") {
      // Dane przykładowe zgodne z kartami agentów (audyt E12a): bez agenta Historycznego.
      setText(k2, "tytul", "ⓘ Ocena bez jednego agenta");
      setText(
        k2,
        "tresc",
        "Trend i Model ML wskazują spadek; agent Historyczny nie ma aktualnego dowodu, więc ocena łączna jest niepełna.",
      );
    }
    ry += k2.height;
    chartH = Math.max(chartH, ry - y);
  }
  y += chartH + 32;
  let st;
  if (state === "ladowanie") st = put(f, skel("wykres", 1376, 360), 32, y);
  else
    st = put(
      f,
      inst(
        "stozek-scenariuszy",
        state === "brak-danych" ? "wariant=brak-kwantyli" : "wariant=pelny",
      ),
      32,
      y,
    );
  y += st.height + 40;
  await T(f, "Co mówią agenci", "Nagłówek", "tekst", 32, y);
  y += 48;
  const agents = [
    [
      "Trend",
      "EMA i siła trendu ADX",
      "Trend słaby; brak wyraźnej przewagi kierunku.",
      "Szansa wzrostu w 24 h: 44%",
      "Brier 0,231 (punkt odniesienia 0,250, lepiej o 8%)",
    ],
    [
      "Ryzyko i zmienność",
      "GARCH(1,1) i EWMA",
      "Zmienność powyżej przeciętnej z ostatnich 90 dni.",
      "q05–q95: ▼ −5,4% … ▲ +4,0%",
      "pokrycie przedziału 88% (cel 90%)",
    ],
    [
      "Reżim",
      "ukryty model Markowa (HMM)",
      "Rynek w konsolidacji od 2 dni.",
      "konsolidacja (p = 0,71)",
      "Brier 0,248 (punkt odniesienia 0,250, lepiej o 1%)",
    ],
    [
      "Historyczny",
      "analogie kNN na cechach fs-1p",
      "Podobne sytuacje kończyły się różnie.",
      "Szansa wzrostu w 24 h: 52%",
      "Brier 0,252 (punkt odniesienia 0,250, gorzej o 1%)",
    ],
  ];
  let maxH = 0;
  if (state === "ladowanie") {
    for (let i = 0; i < 4; i++) put(f, skel("karta", spanW(3), 200), colX(i * 3), y);
    maxH = 200;
    y += maxH + 24;
    put(f, skel("karta", 1376, 160), 32, y);
    y += 160 + 40;
  } else {
    for (let i = 0; i < 4; i++) {
      const [n, m, w, val, tr] = agents[i];
      let card;
      if (state === "brak-danych" && n === "Historyczny") {
        card = inst("karta-agenta", "stan=brak-dowodu, widok=zwinieta");
        setText(card, "nazwa", n);
        setText(card, "metoda", m);
      } else {
        card = inst(
          "karta-agenta",
          n === "Historyczny"
            ? "stan=eksperymentalny, widok=zwinieta"
            : "stan=aktualny, widok=zwinieta",
        );
        setText(card, "nazwa", n);
        setText(card, "metoda", m);
        setText(card, "wniosek", w);
        setText(card, "wartosc", val);
        setText(card, "trafnosc", `Trafność w historii: ${tr}`);
      }
      put(f, card, colX(i * 3), y);
      card.name = `karta-agenta: ${n}`;
      maxH = Math.max(maxH, card.height);
    }
    y += maxH + 24;
    const ml = inst(
      "karta-agenta",
      state === "dane" ? "stan=aktualny, widok=rozwinieta" : "stan=aktualny, widok=zwinieta",
    );
    if (state !== "dane") ml.resize(1376, ml.height);
    setText(ml, "nazwa", "Model ML");
    setText(ml, "metoda", "LightGBM z kalibracją izotoniczną");
    setText(ml, "wniosek", "Model nie widzi wyraźnej przewagi kierunku w 24 h.");
    setText(ml, "wartosc", "Szansa wzrostu w 24 h: 45%");
    setText(
      ml,
      "trafnosc",
      "Trafność w historii: Brier 0,240 (punkt odniesienia 0,250, lepiej o 4%)",
    );
    put(f, ml, 32, y);
    ml.name = "karta-agenta: Model ML";
    y += ml.height + 40;
  }
  await footer(f, y);
  return f;
}

// --- Laboratorium ---
const KAFLE = [
  ["Zwrot całkowity ⓘ", "▲ +38,2%", "wzrost", "kup i trzymaj: ▲ +52,4%"],
  ["CAGR ⓘ", "▲ +17,6%", "wzrost", "kup i trzymaj: ▲ +23,5%"],
  ["Sharpe ⓘ", "0,94", "tekst", "kup i trzymaj: 0,88"],
  ["Sortino ⓘ", "1,31", "tekst", "kup i trzymaj: 1,19"],
  ["Maks. obsunięcie ⓘ", "▼ −24,8%", "spadek", "38 dni · kup i trzymaj: ▼ −31,6%"],
  ["Trafność ⓘ", "41%", "tekst", "kup i trzymaj: nie dotyczy"],
  ["Profit factor ⓘ", "1,42", "tekst", "kup i trzymaj: nie dotyczy"],
  ["Liczba transakcji ⓘ", "23", "tekst", "kup i trzymaj: 1"],
];

async function tiles(f, x, y, defs) {
  const w = (spanW(8) - 3 * 24) / 4;
  let h = 0;
  for (let i = 0; i < 8; i++) {
    const [n, v, col, cmp, variant] = defs[i];
    const t = inst("kafel-metryki", `wariant=${variant || "zwykly"}`);
    t.resize(w, t.height);
    setText(t, "nazwa", n);
    setText(t, "wartosc", v, col);
    setText(t, "porownanie", cmp);
    put(f, t, x + (i % 4) * (w + 24), y + Math.floor(i / 4) * 116);
    t.name = `kafel: ${n}`;
    h = Math.max(h, t.height);
  }
  return 116 + h;
}

async function vLab(pg, x, state) {
  const f = await hifiFrame(pg, `hifi/laboratorium-${state}`, x, 0, "laboratorium");
  let y = 140;
  await T(f, "Laboratorium: test strategii na historii", "Tytuł", "tekst", 32, y);
  y += 56;
  await T(
    f,
    "Sprawdź, jak prosta strategia zachowywałaby się w przeszłości. Wynik historyczny nie przesądza o przyszłych wynikach.",
    "Tekst",
    "tekst",
    32,
    y,
  );
  y += 56;
  const form = inst(
    "formularz-strategii",
    state === "ladowanie"
      ? "stan=liczy"
      : state === "brak-danych"
        ? "stan=blad-okresu"
        : "stan=zwykly",
  );
  put(f, form, 32, y);
  if (state === "pusty") {
    // wartości domyślne: BTC, ostatnie 2 lata, kup i trzymaj
    setText(
      form.findOne((n) => n.name === "od"),
      "wartosc",
      "30.11.2024",
    );
    form
      .findOne((n) => n.name === "strategia/ema")
      .findOne((n) => n.name === "kropka").visible = false;
    form
      .findOne((n) => n.name === "strategia/kup-i-trzymaj")
      .findOne((n) => n.name === "kropka").visible = true;
    hide(form, "ema");
  }
  const rx = colX(4),
    rw = spanW(8);
  let ry = y;
  if (state === "pusty") {
    const e = put(f, inst("stan-pusty"), rx, ry);
    e.resize(rw, e.height);
    ry += e.height;
  } else if (state === "ladowanie") {
    const w = (rw - 72) / 4;
    for (let i = 0; i < 8; i++)
      put(f, skel("karta", w, 92), rx + (i % 4) * (w + 24), ry + Math.floor(i / 4) * 116);
    ry += 232;
    put(f, skel("wykres", rw, 300), rx, ry);
    ry += 300 + 32;
    await T(
      f,
      "Wariant: przekroczony limit czasu (synchroniczny endpoint)",
      "Etykieta",
      "tekst-drugorzedny",
      rx,
      ry,
    );
    ry += 28;
    const e = put(f, inst("stan-bledu"), rx, ry);
    e.resize(rw, e.height);
    setText(e, "tytul", "Test trwał za długo; skróć okres");
    setText(
      e,
      "opis",
      "Obliczenia przekroczyły limit czasu 10 s. Krótszy okres albo mniej parametrów skraca test.",
    );
    ry += e.height;
  } else if (state === "brak-danych") {
    const b = put(f, inst("stan-brak-danych"), rx, ry);
    b.resize(rw, b.height);
    setText(
      b,
      "powod",
      "Dla wybranego okresu brak pełnych danych (dostępne od 01.01.2023). Zmień okres.",
    );
    setText(b, "czas", "Zaznaczone pole: Okres. Pierwsza dostępna świeca: 01.01.2023, 00:00 UTC.");
    ry += b.height + 32;
    await T(
      f,
      "Wariant: strategia bez żadnej transakcji (próg sygnału 80%)",
      "Etykieta",
      "tekst-drugorzedny",
      rx,
      ry,
    );
    ry += 28;
    const d = KAFLE.map((k) => [...k]);
    d[0] = ["Zwrot całkowity ⓘ", "■ ±0,0%", "neutralny", "kup i trzymaj: ▲ +52,4%"];
    d[1] = ["CAGR ⓘ", "■ ±0,0%", "neutralny", "kup i trzymaj: ▲ +23,5%"];
    d[2] = ["Sharpe ⓘ", "nie dotyczy", "tekst-drugorzedny", "0 transakcji", "nie-dotyczy"];
    d[3] = ["Sortino ⓘ", "nie dotyczy", "tekst-drugorzedny", "0 transakcji", "nie-dotyczy"];
    d[4] = ["Maks. obsunięcie ⓘ", "■ ±0,0%", "neutralny", "kup i trzymaj: ▼ −31,6%"];
    d[5] = ["Trafność ⓘ", "nie dotyczy", "tekst-drugorzedny", "0 transakcji", "nie-dotyczy"];
    d[6] = ["Profit factor ⓘ", "nie dotyczy", "tekst-drugorzedny", "0 transakcji", "nie-dotyczy"];
    d[7] = ["Liczba transakcji ⓘ", "0", "tekst", "kup i trzymaj: 1"];
    ry += await tiles(f, rx, ry, d);
  } else {
    await T(
      f,
      "Wynik: przecięcie EMA 20/50 na BTC, 01.12.2024 – 30.11.2026, względem „kup i trzymaj”",
      "Etykieta",
      "tekst",
      rx,
      ry,
    );
    ry += 32;
    ry += await tiles(f, rx, ry, KAFLE);
    ry += 8;
    const k = put(f, inst("krzywa-kapitalu"), rx, ry);
    ry += k.height + 24;
    // lista transakcji
    const tr = F(f, "lista-transakcji", rx, ry, rw, 40, "tlo", { r: 8, stroke: "obramowanie" });
    AL(tr, "VERTICAL", { pad: 16, gap: 8, fixedCross: true });
    tr.resize(rw, 40);
    await T(tr, "Transakcje (23)", "Etykieta", "tekst", null, null);
    const rows = [
      ["Wejście", "Wyjście", "Wynik", "Powód wyjścia"],
      ["03.02.2025, 14:00 UTC", "10.03.2025, 09:00 UTC", "▲ +3,2%", "sygnał"],
      ["21.04.2025, 08:00 UTC", "02.05.2025, 17:00 UTC", "▼ −2,1%", "SL"],
      ["14.07.2025, 11:00 UTC", "29.08.2025, 06:00 UTC", "▲ +11,4%", "TP"],
      ["… 20 kolejnych", "", "", ""],
    ];
    for (let i = 0; i < rows.length; i++) {
      const row = figma.createFrame();
      tr.appendChild(row);
      row.name = "transakcja";
      row.fills = [];
      row.resize(rw - 32, 21);
      for (let j = 0; j < 4; j++) {
        const v = rows[i][j];
        const col =
          i === 0
            ? "tekst-drugorzedny"
            : j === 2
              ? v.startsWith("▲")
                ? "wzrost"
                : "spadek"
              : "tekst";
        await T(row, v, i === 0 ? "Etykieta" : "Tabela", col, [0, 220, 440, 560][j], 0);
      }
    }
    ry += tr.height + 16;
    const w = put(f, inst("komunikat-ostrzegawczy", "wariant=ostrzezenie"), rx, ry);
    w.resize(rw, w.height);
    setText(w, "tytul", "⚠ Uproszczenia testu");
    setText(
      w,
      "tresc",
      "Uwzględniono prowizję taker i stały poślizg; bez finansowania (funding) i poślizgu zależnego od wolumenu. Wynik historyczny nie przesądza o przyszłych wynikach.",
    );
    ry += w.height;
  }
  y = Math.max(y + form.height, ry) + 48;
  await footer(f, y);
  return f;
}

// --- Metody i wiarygodność ---
const MET_X = [12, 168, 390, 490, 590, 680, 830, 990, 1160];
const MET_H = [
  "Agent",
  "Metoda",
  "Brier",
  "Log-loss",
  "ECE",
  "Pokrycie q05–q95",
  "vs baseline_50",
  "vs baseline_freq",
  "Status",
];
const MET = [
  [
    "Trend",
    "EMA, ADX, regresja log.",
    "0,231",
    "0,655",
    "0,031",
    "–",
    "lepiej o 8%",
    "lepiej o 7%",
    "aktywny",
  ],
  ["Ryzyko i zmienność", "GARCH(1,1), EWMA", "–", "–", "–", "88%", "–", "–", "aktywny"],
  [
    "Reżim",
    "HMM 4–5 stanów",
    "0,248",
    "0,690",
    "0,042",
    "–",
    "lepiej o 1%",
    "bez różnicy",
    "aktywny",
  ],
  [
    "Historyczny",
    "kNN na cechach fs-1p",
    "0,252",
    "0,698",
    "0,061",
    "86%",
    "gorzej o 1%",
    "gorzej o 1%",
    "eksperymentalny",
  ],
  [
    "Model ML",
    "LightGBM + izotoniczna",
    "0,240",
    "0,672",
    "0,028",
    "90%",
    "lepiej o 4%",
    "lepiej o 3%",
    "aktywny",
  ],
];

async function metTable(f, y, state) {
  const t = F(f, "tabela-metod", 32, y, 1376, 40 * 6, "tlo", {
    r: 8,
    stroke: "obramowanie",
    clip: true,
  });
  R(t, 0, 0, 1376, 40, "powierzchnia", { name: "naglowek" });
  for (let j = 0; j < 9; j++) await T(t, MET_H[j], "Etykieta", "tekst", MET_X[j], 9);
  for (let i = 0; i < 5; i++) {
    const yy = 40 * (i + 1);
    R(t, 0, yy, 1376, 1, "obramowanie", { name: "linia" });
    if (state === "ladowanie") {
      for (let j = 0; j < 9; j++) put(t, skel("linia", j < 2 ? 120 : 60, 14), MET_X[j], yy + 13);
      continue;
    }
    const r = MET[i];
    if (state === "brak-danych" && r[0] === "Historyczny") {
      await T(t, r[0], "Etykieta", "tekst", MET_X[0], yy + 9);
      await T(t, r[1], "Tabela", "tekst", MET_X[1], yy + 9);
      await T(
        t,
        "ⓘ za mało rozliczonych prognoz (12/30); metryki pojawią się po 30 rozliczeniach",
        "Tabela",
        "tekst-drugorzedny",
        MET_X[2],
        yy + 9,
      );
      // Bez metryk nie wiadomo, czy ECE > 0,05, więc status „za mało danych” (audyt E12a).
      await T(t, "za mało danych", "Etykieta", "tekst-drugorzedny", MET_X[8], yy + 9);
      continue;
    }
    for (let j = 0; j < 9; j++) {
      const v = r[j];
      const col =
        j === 8 && v === "eksperymentalny" ? "ostrzezenie-tekst" : j === 1 ? "akcent" : "tekst";
      await T(t, v, j === 0 || j === 8 ? "Etykieta" : "Tabela", col, MET_X[j], yy + 9);
    }
  }
  return t;
}

async function vMetody(pg, x, state) {
  const f = await hifiFrame(pg, `hifi/metody-${state}`, x, 0, "metody");
  let y = 140;
  await T(f, "Metody i wiarygodność", "Tytuł", "tekst", 32, y);
  y += 56;
  if (state === "ladowanie") put(f, skel("linia", 620, 20), 32, y + 2);
  else
    await T(
      f,
      state === "brak-danych"
        ? "3 z 5 agentów ma lepszy wynik Briera niż prosty punkt odniesienia (90 dni, horyzont 24 h); agent Historyczny ma za mało rozliczonych prognoz (12/30)."
        : "3 z 5 agentów ma lepszy wynik Briera niż prosty punkt odniesienia (90 dni, horyzont 24 h).",
      "Tekst",
      "tekst",
      32,
      y,
    );
  y += 28;
  await T(
    f,
    "Rozliczone prognozy z Forecast Ledgera, stan na 30.11.2026, 14:00 UTC; status „eksperymentalny”, gdy ECE > 0,05.",
    "Tabela",
    "tekst-drugorzedny",
    32,
    y,
  );
  y += 48;
  const t = await metTable(f, y, state);
  y += t.height + 32;
  if (state === "ladowanie") {
    put(f, skel("wykres", spanW(6), 360), colX(0), y);
    put(f, skel("wykres", spanW(6), 360), colX(6), y);
    y += 360 + 40;
  } else {
    const k = put(
      f,
      inst("wykres-kalibracji", state === "brak-danych" ? "wariant=brak-danych" : "wariant=dane"),
      colX(0),
      y,
    );
    const b = put(f, inst("wykres-briera"), colX(6), y);
    y += Math.max(k.height, b.height) + 40;
  }
  await T(f, "Jak działają metody (prostym językiem)", "Podtytuł", "tekst", 32, y);
  y += 40;
  if (state === "ladowanie") {
    for (let i = 0; i < 6; i++) {
      put(f, skel("linia", 900 - i * 60, 16), 32, y);
      y += 28;
    }
  } else {
    const opis = [
      "Trend: porównuje średnie kroczące EMA i siłę trendu ADX; regresja logistyczna zamienia je na szansę wzrostu.",
      "Ryzyko i zmienność: GARCH(1,1) i EWMA szacują rozrzut zwrotów na 24 h (przedział q05–q95).",
      "Reżim: ukryty model Markowa rozpoznaje stan rynku (trend, konsolidacja, wysoka zmienność).",
      "Historyczny: szuka podobnych sytuacji w przeszłości (kNN) i liczy, jak często cena rosła.",
      "Model ML: LightGBM na cechach fs-1p z kalibracją izotoniczną prawdopodobieństw.",
      "• Każda ocena korzysta tylko z danych dostępnych w chwili oceny (point-in-time).",
      "• Każda prognoza jest zapisywana przed faktem i rozliczana po 24 h w Forecast Ledgerze.",
      "• Wyniki pokazujemy uczciwie, także gdy agent nie jest lepszy od prostego punktu odniesienia.",
    ];
    for (const o of opis) {
      const tt = await T(f, o, "Tekst", "tekst", 32, y, { w: spanW(10) });
      y += tt.height + 6;
    }
    y += 10;
  }
  if (state === "brak-danych") {
    y += 24;
    await T(
      f,
      "Wariant: Ledger bez żadnych rozliczeń (pierwsze 24 h po starcie)",
      "Etykieta",
      "tekst-drugorzedny",
      32,
      y,
    );
    y += 28;
    const b = put(f, inst("stan-brak-danych"), 32, y);
    b.resize(1376, b.height);
    setText(b, "powod", "Pierwsze prognozy zostaną rozliczone po 24 h od uruchomienia.");
    setText(
      b,
      "czas",
      "Uruchomienie: 30.11.2026, 14:00 UTC; pierwsze rozliczenie: 01.12.2026, 14:00 UTC.",
    );
    y += b.height + 40;
  }
  y += 16;
  await footer(f, y);
  return f;
}

const HIFI = [
  ["przeglad", vPrzeglad, ["dane", "ladowanie", "brak-danych"]],
  ["aktywo", vAktywo, ["dane", "ladowanie", "brak-danych"]],
  ["laboratorium", vLab, ["pusty", "dane", "ladowanie", "brak-danych"]],
  ["metody", vMetody, ["dane", "ladowanie", "brak-danych"]],
];

async function krokHifi(only) {
  await loadVarsAndStyles();
  await loadComponents();
  const pg = await page("Hi-fi");
  await pg.loadAsync();
  await figma.setCurrentPageAsync(pg);
  const made = [];
  let row = 0;
  for (const [view, fn, states] of HIFI) {
    let x = 0;
    let maxH = 0;
    for (const s of states) {
      const name = `hifi/${view}-${s}`;
      if (only && only !== name) {
        x += 1640;
        continue;
      }
      const f = await fn(pg, x, s);
      f.y = row;
      made.push(f);
      maxH = Math.max(maxH, f.height);
      x += 1640;
    }
    const existing = pg.children.filter((n) => n.name.startsWith(`hifi/${view}-`));
    for (const e of existing) e.y = row;
    maxH = Math.max(maxH, ...existing.map((e) => e.height), 0);
    row += maxH + 400;
  }
  figma.viewport.scrollAndZoomIntoView(made);
  figma.currentPage.selection = made;
  return (
    "Hi-fi: " +
    made.map((m) => `${m.name} ${Math.round(m.width)}×${Math.round(m.height)}`).join("; ")
  );
}
