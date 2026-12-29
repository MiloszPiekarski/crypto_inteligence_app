import Link from "next/link";
import { Fragment } from "react";
import { Tabela } from "@/components/kino/Tabela";
import { Kierunek, Okazja, Wynik } from "@/components/mozg/czesci";
import { StanBledu, StanPusty } from "@/components/Stany";
import { type DaneKonta, pobierzDecyzje, pobierzDziennik } from "@/lib/api";
import { chwila, nazwaStrategii, para } from "@/lib/biurko";
import {
  adresDziennika,
  daneDecyzji,
  kiedy,
  koniecTransakcji,
  ODTWORZENIE,
  opisZdarzenia,
  POKAZ,
  type Pokaz,
  pytanieDziennika,
  type Szukanie,
  type Wpis,
} from "@/lib/dziennik";
import { cenaZLiczby, czas, liczba } from "@/lib/format";
import type { BrainDecision } from "@/lib/typy";

// Dziennik decyzji (E21b, BA8, część 4): szukanie w jednej dobie i odtworzenie decyzji. Pyta API
// dopiero po wysłaniu formularza (parametry w adresie), a otwarty dziennik się nie odświeża.

function Formularz({ s, dzis }: { s: Szukanie | null; dzis: string }) {
  return (
    <form
      method="get"
      action="/mozg#biurko-dziennik"
      className="formularz"
      data-testid="formularz-dziennika"
    >
      <div className="pole-formularza">
        <label htmlFor="dziennik-dzien">Dzień</label>
        <input
          id="dziennik-dzien"
          name="dzien"
          type="date"
          className="pole"
          defaultValue={s?.dzien ?? dzis}
          max={dzis}
          required
        />
      </div>
      <div className="pole-formularza">
        <label htmlFor="dziennik-waluta">Waluta</label>
        <input
          id="dziennik-waluta"
          name="waluta"
          className="pole"
          defaultValue={s?.waluta ?? ""}
          maxLength={20}
          autoComplete="off"
          spellCheck={false}
          aria-describedby="dziennik-waluta-opis"
        />
        <p id="dziennik-waluta-opis" className="drugorzedny">
          Skrót, na przykład ETH. Puste pole = wszystkie.
        </p>
      </div>
      <div className="pole-formularza">
        <label htmlFor="dziennik-pokaz">Pokaż</label>
        <select
          id="dziennik-pokaz"
          name="pokaz"
          className="pole"
          defaultValue={s?.pokaz ?? "chances"}
        >
          {(Object.keys(POKAZ) as Pokaz[]).map((k) => (
            <option key={k} value={k}>
              {POKAZ[k]}
            </option>
          ))}
        </select>
      </div>
      <div>
        <button type="submit" className="przycisk">
          Szukaj w dzienniku
        </button>
      </div>
    </form>
  );
}

function Wiersz({ w, s, strefa }: { w: Wpis; s: Szukanie; strefa: string }) {
  const zdarzenie = opisZdarzenia(w);
  return (
    <li className="karta stos-maly" data-wpis={w.seq}>
      <p className="etykieta-karty">
        Wpis {w.seq} · {kiedy(w, strefa)}
      </p>
      {zdarzenie ? <p>{zdarzenie}</p> : null}
      {w.closed.map((z) => (
        <p key={`${z.symbol}-${z.family}-${z.direction}`}>
          Zakończona: <strong>{para(z.symbol)}</strong> <Kierunek d={z.direction} />,{" "}
          {nazwaStrategii(z.family)}, {koniecTransakcji(z.end)}
          {z.price === null ? "" : ` po ${cenaZLiczby(z.price)}`}. Wynik po kosztach:{" "}
          <Wynik x={z.net} />
        </p>
      ))}
      {w.reasons.length > 0 ? (
        <p className={w.chances.length > 0 ? "drugorzedny" : undefined}>
          Bez nowej pozycji: {w.reasons.join("; ")}.
        </p>
      ) : null}
      {w.chances.length > 0 ? (
        <ul className="lista-kart stos-maly">
          {w.chances.map((c) => (
            <Okazja key={c.id} c={c} strefa={strefa} />
          ))}
        </ul>
      ) : null}
      {w.kind === "cycle" ? (
        <p>
          <Link href={adresDziennika(s, { wpis: w.seq })} prefetch={false}>
            Odtwórz decyzję {w.seq}
          </Link>
        </p>
      ) : null}
    </li>
  );
}

function Decyzja({ d, strefa }: { d: BrainDecision; strefa: string }) {
  return (
    <section
      id="biurko-wpis"
      className="stos"
      data-testid="biurko-wpis"
      aria-labelledby="biurko-wpis-tytul"
    >
      <h3 id="biurko-wpis-tytul">
        Decyzja {d.seq} z {czas(chwila(d.at_ms), strefa)}
      </h3>
      <p
        className={d.replay === "different" ? "ostrzezenie" : undefined}
        data-odtworzenie={d.replay}
      >
        {ODTWORZENIE[d.replay]}
      </p>
      {d.reasons.length > 0 ? <p>Bez nowej pozycji: {d.reasons.join("; ")}.</p> : null}
      <Tabela aria-label="Dane, na których zapadła decyzja">
        <tbody>
          {daneDecyzji(d).map(([nazwa, wartosc]) => (
            <tr key={nazwa}>
              <th scope="row">{nazwa}</th>
              <td className="liczby">{wartosc}</td>
            </tr>
          ))}
        </tbody>
      </Tabela>
      {d.cards.length > 0 ? (
        <ul className="lista-kart stos-maly">
          {d.cards.map(({ chance, text }) => (
            <Okazja key={chance.id} c={chance} strefa={strefa}>
              {text ? (
                <details>
                  <summary>Pełny opis karty</summary>
                  {text
                    .split("\n")
                    .filter((linia) => linia.trim() !== "")
                    .map((linia) => (
                      <p key={linia}>{linia}</p>
                    ))}
                </details>
              ) : null}
            </Okazja>
          ))}
        </ul>
      ) : null}
      <details className="szczegoly-zaawansowane">
        <summary>Szczegóły dla zaawansowanych</summary>
        <p className="drugorzedny">
          Suma wpisu w łańcuchu dziennika:{" "}
          {[0, 16, 32, 48].map((i) => (
            <Fragment key={i}>
              {d.digest.slice(i, i + 16)}
              <wbr />
            </Fragment>
          ))}
        </p>
      </details>
    </section>
  );
}

async function Wyniki({ s, konto, strefa }: { s: Szukanie; konto: DaneKonta; strefa: string }) {
  const pytanie = pytanieDziennika(s, strefa);
  if (pytanie === null)
    return (
      <p className="ostrzezenie" role="alert">
        {s.blad ?? "Dzień ma postać 2026-12-25."}
      </p>
    );
  // po kolei: serwer szuka pojedynczo, więc dwa pytania naraz mogłyby odmówić sobie nawzajem
  const wpis = s.wpis === null ? null : await pobierzDecyzje(s.wpis, konto);
  const lista = await pobierzDziennik(pytanie, konto);
  if (!lista.ok) return <StanBledu blad={lista.blad} sekcja="Dziennik decyzji" />;
  const { entries, next } = lista.data;
  return (
    <>
      {wpis === null ? null : wpis.ok ? (
        <Decyzja d={wpis.data} strefa={strefa} />
      ) : (
        <div id="biurko-wpis">
          <StanBledu blad={wpis.blad} sekcja="Odtworzenie decyzji" />
        </div>
      )}
      <p>
        {entries.length === 0
          ? next === null
            ? "Tego dnia nie ma takich wpisów."
            : "W tej części dnia nie ma takich wpisów. Szukaj we wcześniejszych."
          : `Wiersze od najnowszych: ${liczba(entries.length, 0)}.`}{" "}
        Otwarty dziennik się nie odświeża.
      </p>
      {entries.length === 0 ? (
        <StanPusty tytul="Brak wpisów">
          <p>Zmień dzień, walutę albo rodzaj wpisów.</p>
        </StanPusty>
      ) : (
        <ul className="lista-kart stos" data-testid="biurko-dziennik-lista">
          {entries.map((w) => (
            <Wiersz key={w.seq} w={w} s={s} strefa={strefa} />
          ))}
        </ul>
      )}
      <div className="rzad">
        {next === null ? null : (
          <Link className="przycisk" href={adresDziennika(s, { przed: next })} prefetch={false}>
            Wcześniejsze wpisy
          </Link>
        )}
        <Link className="przycisk" href="/mozg" prefetch={false}>
          Zamknij dziennik
        </Link>
      </div>
    </>
  );
}

export function Dziennik({
  s,
  dzis,
  konto,
  strefa,
}: {
  s: Szukanie | null;
  dzis: string;
  konto: DaneKonta;
  strefa: string;
}) {
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-dziennik">
      <h2 id="biurko-dziennik" className="kino-h3">
        Dziennik decyzji
      </h2>
      <p className="drugorzedny">
        Każda decyzja mózgu, także „nie handluję”, z powodem. Każdą można policzyć od nowa z tych
        samych danych. Pieniądze są wirtualne, bez dowodu przewagi.
      </p>
      <Formularz s={s} dzis={dzis} />
      {s ? <Wyniki s={s} konto={konto} strefa={strefa} /> : null}
    </section>
  );
}
