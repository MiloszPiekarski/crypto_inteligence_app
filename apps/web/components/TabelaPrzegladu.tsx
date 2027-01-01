"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Tabela } from "@/components/kino/Tabela";
import { Podpowiedz } from "@/components/Podpowiedz";
import { useStrefa } from "@/components/Strefa";
import { ZmianaProcentowa } from "@/components/ZmianaProcentowa";
import { rezim, TOKEN_RYZYKA, WERDYKT } from "@/lib/etykiety";
import { cena, czas, type JezykFormatu, procent, wolumen } from "@/lib/format";
import { jakoscDanychN, type NapisyTabeli, rezimN, ryzykoN, werdyktN, wstaw } from "@/lib/napisy";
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
function klucz(
  w: Wiersz,
  k: Sortowalna,
  etykietaRezimu: (kod: string) => string,
): number | string | null {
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
      return w.ocena?.rezim ? etykietaRezimu(w.ocena.rezim) : null;
    case "dane":
      return w.dq ? DQ_RANGA[w.dq] : null;
  }
}

/** `etykietaRezimu` i `jezyk`: stan rynku sortowany po nazwie w języku interfejsu. */
export function posortowane(
  w: Wiersz[],
  sort: Sort,
  etykietaRezimu: (kod: string) => string = rezim,
  jezyk = "pl",
): Wiersz[] {
  if (!sort) return w;
  const kopia = [...w];
  kopia.sort((a, b) => {
    const x = klucz(a, sort.kolumna, etykietaRezimu);
    const y = klucz(b, sort.kolumna, etykietaRezimu);
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    const wynik = typeof x === "string" ? x.localeCompare(String(y), jezyk) : x - Number(y);
    return sort.rosnaco ? wynik : -wynik;
  });
  return kopia;
}

type OpisKolumny = {
  id: Kolumna;
  liczba: boolean;
  podpowiedz?: "opisSygnalu" | "opisWolumenu" | "opisWerdyktu";
  bezSortowania?: boolean;
};

const KOLUMNY: OpisKolumny[] = [
  { id: "aktywo", liczba: false },
  { id: "sygnal", liczba: false, bezSortowania: true, podpowiedz: "opisSygnalu" },
  { id: "cena", liczba: true },
  { id: "zmiana", liczba: true },
  // API podaje wolumen w walucie bazowej pary (BTC, ETH, …): między parami to różne
  // jednostki, więc kolumna nie ma sortowania (audyt E12b, nr 3)
  { id: "wolumen", liczba: true, bezSortowania: true, podpowiedz: "opisWolumenu" },
  { id: "szansa", liczba: false, podpowiedz: "opisWerdyktu" },
  { id: "ryzyko", liczba: false },
  { id: "rezim", liczba: false },
  { id: "dane", liczba: false },
];

function podpowiedzKolumny(n: NapisyTabeli, k: OpisKolumny): string | undefined {
  if (!k.podpowiedz) return undefined;
  return k.podpowiedz === "opisWerdyktu" ? n.etykiety.opisWerdyktu : n[k.podpowiedz];
}

function BrakOceny({ w, n, jf }: { w: Wiersz; n: NapisyTabeli; jf: JezykFormatu }) {
  const strefa = useStrefa();
  return (
    <span className="drugorzedny">
      {n.brakOceny}{" "}
      <Podpowiedz
        nazwa={n.dlaczegoBrakOceny}
        tresc={
          w.ocenaWygasla
            ? wstaw(n.ocenaWygasla, { czas: czas(w.ocenaWygasla, strefa, jf) })
            : wstaw(n.brakAktualnejOceny, { powod: n.etykiety.brakAktualnejOceny })
        }
      />
    </span>
  );
}

export function TabelaPrzegladu({
  wiersze,
  napisy: n,
  jezyk = "pl",
  szukaj = "",
  sygnaly = {},
  testowe = new Set<string>(),
}: {
  wiersze: Wiersz[];
  /** gotowe napisy w języku interfejsu (z serwera; bez next-intl w przeglądarce) */
  napisy: NapisyTabeli;
  jezyk?: JezykFormatu;
  szukaj?: string;
  /** aktywne i otwarte sygnały (E19b): symbol → strona; brak wpisu = brak sygnału */
  sygnaly?: Readonly<Record<string, "long" | "short">>;
  /** symbole z sygnałem typu bez potwierdzenia na żywo (recenzja S26, W5) */
  testowe?: ReadonlySet<string>;
}) {
  // język formatu liczb = język interfejsu z serwera (ten sam co sortowanie nazw)
  const jf = jezyk;
  const [fraza, setFraza] = useState(szukaj);
  const [sort, setSort] = useState<Sort>(null);
  const [tylkoSygnaly, setTylkoSygnaly] = useState(false);
  const widoczne = useMemo(
    () =>
      posortowane(
        wiersze.filter((w) => pasuje(w, fraza) && (!tylkoSygnaly || w.symbol in sygnaly)),
        sort,
        (kod) => rezimN(n.etykiety, kod),
        jezyk,
      ),
    [wiersze, fraza, sort, tylkoSygnaly, sygnaly, n, jezyk],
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
        <h2 id="tabela-tytul">{n.tytul}</h2>
        <div className="rzad">
          <label htmlFor="filtr-tabeli">{n.filtr}</label>
          <input
            id="filtr-tabeli"
            className="pole"
            type="search"
            value={fraza}
            onChange={(e) => setFraza(e.target.value)}
            placeholder={n.podpowiedzFiltra}
          />
          <label className="rzad">
            <input
              type="checkbox"
              checked={tylkoSygnaly}
              onChange={(e) => setTylkoSygnaly(e.target.checked)}
              data-testid="tylko-sygnaly"
            />
            {n.tylkoSygnaly}
          </label>
          <p className="drugorzedny" aria-live="polite">
            {wstaw(n.widoczne, {
              n: String(widoczne.length),
              razem: String(wiersze.length),
            })}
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
                  n.kolumny[k.id]
                ) : (
                  <button
                    type="button"
                    className="sortuj"
                    onClick={() => sortuj(k.id as Sortowalna)}
                  >
                    {n.kolumny[k.id]}
                    <span aria-hidden="true">
                      {sort?.kolumna === k.id ? (sort.rosnaco ? " ↑" : " ↓") : " ↕"}
                    </span>
                  </button>
                )}
                {k.podpowiedz ? (
                  <Podpowiedz
                    nazwa={n.etykiety.wyjasnienie}
                    tresc={podpowiedzKolumny(n, k) ?? ""}
                  />
                ) : null}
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
                  <span className="kierunek-wzrost">{n.kup}</span>
                ) : sygnaly[w.symbol] === "short" ? (
                  <span className="kierunek-spadek">{n.sprzedaj}</span>
                ) : null}
                {sygnaly[w.symbol] && testowe.has(w.symbol) ? (
                  <span className="drugorzedny" data-testid="sygnal-testowy">
                    {" "}
                    {n.testowy}
                  </span>
                ) : null}
                {sygnaly[w.symbol] ? null : (
                  <span className="drugorzedny" title={n.brakSygnalu}>
                    —
                  </span>
                )}
              </td>
              <td className="do-prawej liczby">{cena(w.cena, jf)}</td>
              <td className="do-prawej">
                <ZmianaProcentowa wartosc={w.zmiana} jezyk={jf} />
              </td>
              <td className="do-prawej liczby">
                {w.wolumen === null ? (
                  <span className="drugorzedny">{n.brakDanych}</span>
                ) : (
                  <>
                    {wolumen(w.wolumen, jf)} <span className="drugorzedny">{w.symbol}</span>
                  </>
                )}
              </td>
              <td>
                {w.ocena === null ? (
                  <BrakOceny w={w} n={n} jf={jf} />
                ) : w.ocena.pUp === null || !w.ocena.kierunek ? (
                  <span className="drugorzedny">{n.etykiety.werdykt.brak}</span>
                ) : (
                  <>
                    <span
                      className={WERDYKT[w.ocena.kierunek].klasa}
                      data-werdykt={w.ocena.kierunek}
                    >
                      {werdyktN(n.etykiety, w.ocena.kierunek)}
                    </span>{" "}
                    {/* ADR-0011 pkt 2: przy braku przewagi bez liczby „około 50%” */}
                    {w.ocena.kierunek !== "no_edge" && szansaDoPokazania(w.ocena.pUp) ? (
                      <span className="drugorzedny liczby">({procent(w.ocena.pUp, 1, jf)})</span>
                    ) : null}
                  </>
                )}
              </td>
              <td>
                {w.ocena ? (
                  <span className={`plakietka plakietka--${TOKEN_RYZYKA[w.ocena.ryzyko]}`}>
                    {ryzykoN(n.etykiety, w.ocena.ryzyko)}
                  </span>
                ) : (
                  <span className="drugorzedny">{n.brakOceny}</span>
                )}
              </td>
              <td>
                {w.ocena ? (
                  rezimN(n.etykiety, w.ocena.rezim)
                ) : (
                  <span className="drugorzedny">{n.brakOceny}</span>
                )}
              </td>
              <td>
                <span className={w.dq === "ok" ? undefined : "plakietka"}>
                  {jakoscDanychN(n.etykiety, w.dq)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </Tabela>
      {widoczne.length === 0 ? (
        <p role="status">{tylkoSygnaly ? n.zadnaZSygnalem : wstaw(n.zadnaPasujaca, { fraza })}</p>
      ) : null}
    </section>
  );
}
