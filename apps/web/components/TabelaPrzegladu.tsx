"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Tabela } from "@/components/kino/Tabela";
import { Podpowiedz } from "@/components/Podpowiedz";
import { useStrefa } from "@/components/Strefa";
import { ZmianaProcentowa } from "@/components/ZmianaProcentowa";
import { jakoscDanych, OPIS_WERDYKTU, rezim, TOKEN_RYZYKA, WERDYKT, werdykt } from "@/lib/etykiety";
import { cena, czas, procent, wolumen } from "@/lib/format";
import { BRAK_AKTUALNEJ_OCENY } from "@/lib/ocena";
import { pasuje, type Wiersz } from "@/lib/przeglad";
import { szansaDoPokazania } from "@/lib/sygnaly";

type Kolumna =
  | "aktywo"
  | "sygnal"
  | "cena"
  | "zmiana"
  | "wolumen"
  | "szansa"
  | "ryzyko"
  | "rezim"
  | "dane";
/** Kolumny z sortowaniem; wolumen jest w jednostkach różnych aktywów (audyt E12b, nr 3). */
type Sortowalna = Exclude<Kolumna, "wolumen" | "sygnal">;
type Sort = { kolumna: Sortowalna; rosnaco: boolean } | null;

const RYZYKO_RANGA = { niskie: 0, podwyższone: 1, wysokie: 2 } as const;
const DQ_RANGA = { ok: 0, degraded: 1, stale: 2, down: 3 } as const;
// sortowanie kolumny „Kierunek 24 h”: najpierw werdykt, w nim szansa wzrostu (0–1)
const RANGA_WERDYKTU = { down: 0, no_edge: 2, up: 4 } as const;

/** Wartość do sortowania; `null` (brak danych) zawsze na końcu, w obu kierunkach. */
function klucz(w: Wiersz, k: Sortowalna): number | string | null {
  switch (k) {
    case "aktywo":
      return w.symbol;
    case "cena":
      return Number(w.cena);
    case "zmiana":
      return w.zmiana;
    case "szansa":
      // werdykt (przewaga wzrostu, brak przewagi, przewaga spadku), w nim szansa wzrostu
      return w.ocena?.kierunek && w.ocena.pUp !== null
        ? RANGA_WERDYKTU[w.ocena.kierunek] + w.ocena.pUp
        : null;
    case "ryzyko":
      return w.ocena ? RYZYKO_RANGA[w.ocena.ryzyko] : null;
    case "rezim":
      return w.ocena?.rezim ? rezim(w.ocena.rezim) : null;
    case "dane":
      return w.dq ? DQ_RANGA[w.dq] : null;
  }
}

export function posortowane(w: Wiersz[], sort: Sort): Wiersz[] {
  if (!sort) return w;
  const kopia = [...w];
  kopia.sort((a, b) => {
    const x = klucz(a, sort.kolumna);
    const y = klucz(b, sort.kolumna);
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    const wynik = typeof x === "string" ? x.localeCompare(String(y), "pl") : x - Number(y);
    return sort.rosnaco ? wynik : -wynik;
  });
  return kopia;
}

const KOLUMNY: {
  id: Kolumna;
  nazwa: string;
  liczba: boolean;
  podpowiedz?: string;
  bezSortowania?: boolean;
}[] = [
  { id: "aktywo", nazwa: "Aktywo", liczba: false },
  {
    id: "sygnal",
    nazwa: "Sygnał",
    liczba: false,
    bezSortowania: true,
    podpowiedz:
      "Kup albo Sprzedaj tylko wtedy, gdy silnik sygnałów ma pewność co najmniej 60% i dodatni oczekiwany wynik po kosztach; inaczej kreska. Plan krok po kroku na stronie waluty.",
  },
  { id: "cena", nazwa: "Cena (USDT)", liczba: true },
  { id: "zmiana", nazwa: "Zmiana 24 h", liczba: true },
  {
    id: "wolumen",
    nazwa: "Wolumen 24 h",
    liczba: true,
    // API podaje wolumen w walucie bazowej pary (BTC, ETH, …): między parami to różne
    // jednostki, więc kolumna nie ma sortowania (audyt E12b, nr 3)
    bezSortowania: true,
    podpowiedz:
      "Ilość aktywa, która zmieniła właściciela w ostatnich 24 h, w jednostkach tego aktywa (np. BTC dla pary BTC/USDT). Liczb z różnych wierszy nie da się wprost porównać.",
  },
  {
    id: "szansa",
    nazwa: "Kierunek 24 h",
    liczba: false,
    podpowiedz: OPIS_WERDYKTU,
  },
  { id: "ryzyko", nazwa: "Ryzyko", liczba: false },
  { id: "rezim", nazwa: "Stan rynku", liczba: false },
  { id: "dane", nazwa: "Dane", liczba: false },
];

function BrakOceny({ w }: { w: Wiersz }) {
  const strefa = useStrefa();
  return (
    <span className="drugorzedny">
      brak oceny{" "}
      <Podpowiedz
        nazwa="Dlaczego brak oceny"
        tresc={
          w.ocenaWygasla
            ? `Brak aktualnej oceny: ostatnia jest z ${czas(w.ocenaWygasla, strefa)}, starsza niż 2 h.`
            : `Brak aktualnej oceny: ${BRAK_AKTUALNEJ_OCENY}`
        }
      />
    </span>
  );
}

export function TabelaPrzegladu({
  wiersze,
  szukaj = "",
  sygnaly = {},
  testowe = new Set<string>(),
}: {
  wiersze: Wiersz[];
  szukaj?: string;
  /** aktywne i otwarte sygnały (E19b): symbol → strona; brak wpisu = brak sygnału */
  sygnaly?: Readonly<Record<string, "long" | "short">>;
  /** symbole z sygnałem typu bez potwierdzenia na żywo (recenzja S26, W5) */
  testowe?: ReadonlySet<string>;
}) {
  const [fraza, setFraza] = useState(szukaj);
  const [sort, setSort] = useState<Sort>(null);
  const [tylkoSygnaly, setTylkoSygnaly] = useState(false);
  const widoczne = useMemo(
    () =>
      posortowane(
        wiersze.filter((w) => pasuje(w, fraza) && (!tylkoSygnaly || w.symbol in sygnaly)),
        sort,
      ),
    [wiersze, fraza, sort, tylkoSygnaly, sygnaly],
  );

  function sortuj(k: Sortowalna) {
    setSort((s) =>
      s?.kolumna === k
        ? { kolumna: k, rosnaco: !s.rosnaco }
        : { kolumna: k, rosnaco: k === "aktywo" },
    );
  }

  return (
    <section className="stos" aria-labelledby="tabela-tytul">
      <div className="rzad rzad--miedzy">
        <h2 id="tabela-tytul">Wszystkie pary</h2>
        <div className="rzad">
          <label htmlFor="filtr-tabeli">Filtr tabeli</label>
          <input
            id="filtr-tabeli"
            className="pole"
            type="search"
            value={fraza}
            onChange={(e) => setFraza(e.target.value)}
            placeholder="symbol albo nazwa"
          />
          <label className="rzad">
            <input
              type="checkbox"
              checked={tylkoSygnaly}
              onChange={(e) => setTylkoSygnaly(e.target.checked)}
              data-testid="tylko-sygnaly"
            />
            tylko z sygnałem
          </label>
          <p className="drugorzedny" aria-live="polite">
            Widoczne pary: {widoczne.length} z {wiersze.length}
          </p>
        </div>
      </div>
      <Tabela data-testid="tabela-przegladu">
        <thead>
          <tr>
            {KOLUMNY.map((k) => (
              <th
                key={k.id}
                scope="col"
                className={k.liczba ? "do-prawej" : undefined}
                aria-sort={
                  k.bezSortowania
                    ? undefined
                    : sort?.kolumna === k.id
                      ? sort.rosnaco
                        ? "ascending"
                        : "descending"
                      : "none"
                }
              >
                {k.bezSortowania ? (
                  k.nazwa
                ) : (
                  <button
                    type="button"
                    className="sortuj"
                    onClick={() => sortuj(k.id as Sortowalna)}
                  >
                    {k.nazwa}
                    <span aria-hidden="true">
                      {sort?.kolumna === k.id ? (sort.rosnaco ? " ↑" : " ↓") : " ↕"}
                    </span>
                  </button>
                )}
                {k.podpowiedz ? <Podpowiedz tresc={k.podpowiedz} /> : null}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {widoczne.map((w) => (
            <tr key={w.id} className={w.wyszarzony ? "wiersz--wyszarzony" : undefined}>
              <th scope="row">
                <Link href={`/aktywa/${w.id}`} className="aktywo-link">
                  <strong>{w.symbol}</strong> <span className="drugorzedny">{w.nazwa}</span>
                </Link>
              </th>
              <td data-testid="kolumna-sygnal">
                {sygnaly[w.symbol] === "long" ? (
                  <span className="kierunek-wzrost">▲ Kup</span>
                ) : sygnaly[w.symbol] === "short" ? (
                  <span className="kierunek-spadek">▼ Sprzedaj</span>
                ) : null}
                {sygnaly[w.symbol] && testowe.has(w.symbol) ? (
                  <span className="drugorzedny" data-testid="sygnal-testowy">
                    {" "}
                    (testowy)
                  </span>
                ) : null}
                {sygnaly[w.symbol] ? null : (
                  <span className="drugorzedny" title="brak sygnału">
                    —
                  </span>
                )}
              </td>
              <td className="do-prawej liczby">{cena(w.cena)}</td>
              <td className="do-prawej">
                <ZmianaProcentowa wartosc={w.zmiana} />
              </td>
              <td className="do-prawej liczby">
                {w.wolumen === null ? (
                  <span className="drugorzedny">brak danych</span>
                ) : (
                  <>
                    {wolumen(w.wolumen)} <span className="drugorzedny">{w.symbol}</span>
                  </>
                )}
              </td>
              <td>
                {w.ocena === null ? (
                  <BrakOceny w={w} />
                ) : w.ocena.pUp === null || !w.ocena.kierunek ? (
                  <span className="drugorzedny">brak oceny kierunku</span>
                ) : (
                  <>
                    <span
                      className={WERDYKT[w.ocena.kierunek].klasa}
                      data-werdykt={w.ocena.kierunek}
                    >
                      {werdykt(w.ocena.kierunek)}
                    </span>{" "}
                    {/* ADR-0011 pkt 2: przy braku przewagi bez liczby „około 50%” */}
                    {w.ocena.kierunek !== "no_edge" && szansaDoPokazania(w.ocena.pUp) ? (
                      <span className="drugorzedny liczby">({procent(w.ocena.pUp, 1)})</span>
                    ) : null}
                  </>
                )}
              </td>
              <td>
                {w.ocena ? (
                  <span className={`plakietka plakietka--${TOKEN_RYZYKA[w.ocena.ryzyko]}`}>
                    {w.ocena.ryzyko}
                  </span>
                ) : (
                  <span className="drugorzedny">brak oceny</span>
                )}
              </td>
              <td>
                {w.ocena ? rezim(w.ocena.rezim) : <span className="drugorzedny">brak oceny</span>}
              </td>
              <td>
                <span className={w.dq === "ok" ? undefined : "plakietka"}>
                  {jakoscDanych(w.dq)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </Tabela>
      {widoczne.length === 0 ? (
        <p role="status">
          {tylkoSygnaly
            ? "Teraz żadna para nie ma sygnału (albo nie pasuje do filtra)."
            : `Żadna para nie pasuje do filtra „${fraza}”.`}
        </p>
      ) : null}
    </section>
  );
}
