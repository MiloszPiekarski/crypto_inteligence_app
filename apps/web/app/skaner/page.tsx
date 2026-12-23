import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Tabela } from "@/components/kino/Tabela";
import { Karta, Pierscien, Udzial } from "@/components/kino/Wskazniki";
import { StanBledu, StanPusty } from "@/components/Stany";
import { pobierzSkanTokenu } from "@/lib/api";
import { logowanieDostepne } from "@/lib/auth";
import { czas } from "@/lib/format";
import { czasDanychSceny } from "@/lib/kino/czas";
import { daneDlaApi, pobierzUzytkownika } from "@/lib/sesja";
import {
  type Dowod,
  NAZWY_FLAG,
  NAZWY_SKLADOWYCH,
  odczytajDowod,
  opisLimitu,
  opisPowiazan,
  poprawnyMint,
  portfeleTrzymaja,
  skrotAdresu,
  spadek,
  sposobOtrzymania,
  stanBledu,
  swiezosc,
  udzial,
  WZOR_MINTU,
  wniosek,
} from "@/lib/skaner";
import { strefaZadania } from "@/lib/strefa-serwer";
import type { OnchainScan } from "@/lib/typy";

// Skaner tokenów Solana (E18, rozmowa 11): ocena ryzyka 0–100 tokenu pump.fun z odczytu
// łańcucha. Zakładka bez nowego miejsca w świecie (przygaszone tło, jak Zapytaj rynek). Moduł
// wyłącznie informacyjny: bez przycisku „kup” i bez żadnej czynności handlowej.
export const metadata: Metadata = { title: "Skaner Solana" };
export const dynamic = "force-dynamic";

type Parametry = { searchParams: Promise<{ mint?: string | string[] }> };

function Formularz({ mint }: { mint: string }) {
  return (
    <form method="get" action="/skaner" className="formularz" data-testid="formularz-skanera">
      <div className="pole-formularza">
        <label htmlFor="mint">Adres tokenu (mint)</label>
        <input
          id="mint"
          name="mint"
          className="pole"
          defaultValue={mint}
          required
          pattern={WZOR_MINTU}
          autoComplete="off"
          spellCheck={false}
          aria-describedby="mint-podpowiedz"
        />
        <p id="mint-podpowiedz" className="drugorzedny">
          Adres mintu tokena Solana (32–44 znaki), np. skopiowany ze strony pump.fun. Każdy nowy
          skan zużywa dzienny limit konta; wynik sprawdzonego tokenu jest pamiętany przez 10 min.
        </p>
      </div>
      <div>
        <button type="submit" className="przycisk przycisk--glowny">
          Sprawdź token
        </button>
      </div>
    </form>
  );
}

function Posiadacze({ s }: { s: OnchainScan }) {
  if (s.holders.length === 0) {
    return (
      <StanPusty tytul="Brak posiadaczy do pokazania">
        <p>Odczyt posiadaczy się nie udał albo wszystkie duże konta to infrastruktura.</p>
      </StanPusty>
    );
  }
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label="Najwięksi posiadacze, przewijane">
      <Tabela data-testid="tabela-posiadaczy">
        <thead>
          <tr>
            <th scope="col">Portfel</th>
            <th scope="col">Udział w podaży</th>
            <th scope="col">Świeży portfel</th>
            <th scope="col">Jak dostał token</th>
            <th scope="col">Grupa</th>
          </tr>
        </thead>
        <tbody>
          {s.holders.map((h) => (
            <tr key={h.owner}>
              <th scope="row">
                <span className="liczby" title={h.owner}>
                  {skrotAdresu(h.owner)}
                </span>
                {h.kind === "program" ? " (konto programu)" : null}
              </th>
              <td className="liczby">
                {udzial(h.share)}
                <Udzial ile={h.share} razem={1} />
              </td>
              <td>{swiezosc(h.fresh)}</td>
              <td>{sposobOtrzymania(h.acquired)}</td>
              <td className="liczby">{h.operator === null ? "—" : `nr ${h.operator + 1}`}</td>
            </tr>
          ))}
        </tbody>
      </Tabela>
    </section>
  );
}

function Grupy({ s }: { s: OnchainScan }) {
  const grupy = s.operators.filter((o) => o.wallets > 1);
  if (grupy.length === 0) {
    return (
      <StanPusty tytul="Brak powiązanych portfeli">
        <p>Wśród sprawdzonych portfeli nie znaleźliśmy powiązań (każdy portfel osobno).</p>
      </StanPusty>
    );
  }
  return (
    <ul className="stos" data-testid="grupy-portfeli">
      {grupy.map((o) => (
        <li key={o.index} className="karta stos-maly">
          <p className="etykieta-karty">Grupa nr {o.index + 1}</p>
          <p>
            {portfeleTrzymaja(o.wallets)} <span className="liczby">{udzial(o.share)}</span> podaży.
            Powiązanie: {opisPowiazan(o.edge_kinds)}.
          </p>
          <p>
            Gdyby sprzedały wszystko naraz, cena spadłaby o{" "}
            <span className="liczby">{spadek(o.sell_drop)}</span>.
          </p>
        </li>
      ))}
    </ul>
  );
}

function Szczegoly({ d, s, strefa }: { d: Dowod; s: OnchainScan; strefa: string }) {
  return (
    <details className="szczegoly-zaawansowane">
      <summary>Szczegóły dla zaawansowanych</summary>
      <div className="stos-maly">
        <p>
          Składowe oceny (udziały 0–1, wersja wag {d.wersjaWag}; wagi jawne,{" "}
          {d.skalibrowany ? "skalibrowane na historii" : "jeszcze nieskalibrowane"}):
        </p>
        <ul>
          {Object.entries(d.skladowe).map(([k, v]) => (
            <li key={k}>
              {NAZWY_SKLADOWYCH[k] ?? k}:{" "}
              <span className="liczby">{v === null ? "brak pomiaru" : udzial(v)}</span>
            </li>
          ))}
        </ul>
        {d.powodyNiepelnego.length > 0 ? (
          <>
            <p>Czego nie udało się odczytać:</p>
            <ul data-testid="powody-niepelnego">
              {d.powodyNiepelnego.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </>
        ) : null}
        {s.notes.length > 0 ? (
          <ul>
            {s.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        ) : null}
        <p className="drugorzedny">
          Odczyt: {czas(d.chwila, strefa)}
          {s.cached ? " (wynik z pamięci, bez zużycia limitu)" : ""}. Nowe skany dziś:{" "}
          {s.remaining_today}.
        </p>
      </div>
    </details>
  );
}

function Wynik({ s, strefa }: { s: OnchainScan; strefa: string }) {
  const d = odczytajDowod(s.evidence);
  if (d === null) {
    return (
      <section className="kino-panel stos" data-kino-panel aria-labelledby="tytul-wyniku">
        <h2 id="tytul-wyniku">Wynik skanu</h2>
        <StanBledu
          blad={{ status: 502, title: "Wynik skanu ma zły kształt", detail: null }}
          sekcja="Skan tokenu"
        />
      </section>
    );
  }
  return (
    <>
      <section
        className="kino-panel stos"
        data-kino-panel
        aria-labelledby="tytul-wyniku"
        data-testid="wynik-skanu"
        data-przedzial={d.przedzial}
      >
        <h2 id="tytul-wyniku">Co wiemy o tym tokenie</h2>
        <div className="wynik-skan">
          <Pierscien ile={d.ocena} razem={100} />
          <p className="stan__tytul" data-testid="wniosek-skanu">
            {wniosek(d)}
          </p>
          <span>
            Flagi ostrzegawcze <b className="liczby">{d.flagi.length}</b>
          </span>
        </div>
        <p className="drugorzedny">
          Ocena to suma pięciu składowych z jawnymi wagami (0 = brak sygnałów ostrzegawczych, 100 =
          wszystkie naraz). To nie jest prawdopodobieństwo spadku.
          {d.skalibrowany ? "" : " Wagi są jeszcze nieskalibrowane na historii tokenów."}
        </p>
        {d.flagi.length > 0 ? (
          <ul className="stos-maly" data-testid="flagi-skanu">
            {d.flagi.map((f) => (
              <li key={f} className="stan stan--blad">
                <span aria-hidden="true">⚠ </span>
                {NAZWY_FLAG[f] ?? f}
              </li>
            ))}
          </ul>
        ) : null}
        <ul className="stos-maly" data-testid="fakty-skanu">
          {d.fakty.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
        <p className="drugorzedny" title={s.mint}>
          Token: <span className="liczby">{skrotAdresu(s.mint)}</span>
        </p>
      </section>
      <section className="kino-panel stos" data-kino-panel aria-labelledby="tytul-grup">
        <h2 id="tytul-grup">Powiązane portfele</h2>
        <Grupy s={s} />
      </section>
      <section className="kino-panel stos" data-kino-panel aria-labelledby="tytul-posiadaczy">
        <h2 id="tytul-posiadaczy">Najwięksi posiadacze</h2>
        <p className="drugorzedny">
          Bez krzywej pump.fun, puli i adresu spalania (to nie są osoby).
        </p>
        <Posiadacze s={s} />
        <Szczegoly d={d} s={s} strefa={strefa} />
        <p className="drugorzedny">{s.disclaimer}</p>
      </section>
    </>
  );
}

/** Stan zamiast wyniku: jeden panel z nagłówkiem (zasada 3). */
function PanelStanu({ children }: { children: ReactNode }) {
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="tytul-stanu">
      <h2 id="tytul-stanu">Wynik skanu</h2>
      {children}
    </section>
  );
}

async function Tresc({ mint, strefa }: { mint: string; strefa: string }) {
  const stan = await StanLubWynik({ mint, strefa });
  return stan.wynik ? stan.tresc : <PanelStanu>{stan.tresc}</PanelStanu>;
}

async function StanLubWynik({
  mint,
  strefa,
}: {
  mint: string;
  strefa: string;
}): Promise<{ wynik: boolean; tresc: ReactNode }> {
  const tylko = (tresc: ReactNode) => ({ wynik: false, tresc });
  if (!logowanieDostepne()) {
    return tylko(
      <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
        <p>
          Skaner wymaga konta (każdy skan kosztuje odczyty łańcucha, limit liczony na konto), a
          logowanie jest wyłączone na tym serwerze.
        </p>
      </div>,
    );
  }
  const [uzytkownik, konto] = await Promise.all([pobierzUzytkownika(), daneDlaApi()]);
  if (uzytkownik === null || konto === null) {
    return tylko(
      <div className="stan stan--pusty" data-stan="niezalogowany">
        <p>
          Skaner jest dostępny po zalogowaniu (limit skanów liczony na konto).{" "}
          <Link href="/konto">Logowanie i nowe konto</Link>
        </p>
      </div>,
    );
  }
  if (mint === "") {
    return tylko(
      <StanPusty tytul="Wpisz adres tokenu">
        <p>
          Skaner sprawdza, kto naprawdę trzyma token, które portfele są powiązane i jak bardzo
          spadłaby cena, gdyby sprzedały razem.
        </p>
      </StanPusty>,
    );
  }
  if (!poprawnyMint(mint)) {
    return tylko(
      <p className="stan stan--blad" role="alert" data-stan="zly-adres">
        To nie jest adres tokena Solana (32–44 znaki base58, bez 0, O, I i l).
      </p>,
    );
  }
  const wynik = await pobierzSkanTokenu(mint, konto);
  if (wynik.ok) return { wynik: true, tresc: <Wynik s={wynik.data} strefa={strefa} /> };
  const stan = stanBledu(wynik.blad.status);
  if (stan === "niezalogowany") {
    return tylko(
      <div className="stan stan--pusty" data-stan="niezalogowany">
        <p>
          Sesja wygasła. <Link href="/konto">Zaloguj się ponownie</Link>
        </p>
      </div>,
    );
  }
  if (stan === "brak-klucza" && wynik.blad.detail?.startsWith("Skaner")) {
    return tylko(
      <div className="stan stan--brak" data-stan="brak-klucza">
        <p className="stan__tytul">Skaner jest jeszcze wyłączony</p>
        <p>
          Serwer nie ma jeszcze dostępu do odczytu łańcucha Solana (brak klucza dostawcy RPC).
          Pozostałe zakładki działają bez zmian.
        </p>
      </div>,
    );
  }
  if (stan === "limit") {
    return tylko(
      <p className="stan stan--blad" role="alert" data-stan="limit">
        {opisLimitu(wynik.blad.ponowZa)}
      </p>,
    );
  }
  if (stan === "zly-adres") {
    return tylko(
      <p className="stan stan--blad" role="alert" data-stan="zly-adres">
        Ten adres nie jest mintem tokena SPL.
      </p>,
    );
  }
  return tylko(<StanBledu blad={wynik.blad} sekcja="Skan tokenu" />);
}

export default async function Skaner({ searchParams }: Parametry) {
  const surowy = (await searchParams).mint;
  const mint = (typeof surowy === "string" ? surowy : "").trim();
  const strefa = await strefaZadania();
  const czasDanych = await czasDanychSceny(strefa);
  const tresc = await Tresc({ mint, strefa });
  return (
    <div data-widok="skaner" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj typ="skaner" />
        <p className="kino-kicker">Tokeny Solana · Ocena ryzyka</p>
        <h1 className="kino-h1" id="tytul-skanera">
          Skaner tokenów Solana
        </h1>
        <div className="wynik-siatka">
          <Karta ikona="skaner" tytul="Powiązania portfeli">
            Dla nowego tokenu z pump.fun: kto naprawdę go trzyma, które portfele są powiązane i jak
            bardzo spadłaby cena, gdyby sprzedały razem.
          </Karta>
          <Karta ikona="metody" tytul="Skala ryzyka">
            Wynik to ocena ryzyka 0–100 z jawnymi wagami, wyłącznie informacyjnie.
          </Karta>
        </div>
      </header>
      <section className="kino-panel stos" data-kino-panel aria-labelledby="tytul-formularza">
        <h2 id="tytul-formularza">Sprawdź token</h2>
        <Formularz mint={mint} />
      </section>
      {tresc}
      <MiejsceSceny miejsce="rozmowa" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
