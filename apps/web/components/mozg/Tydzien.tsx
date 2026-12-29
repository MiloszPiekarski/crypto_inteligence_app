import Link from "next/link";
import { Tabela } from "@/components/kino/Tabela";
import { Wynik } from "@/components/mozg/czesci";
import { StanBledu } from "@/components/Stany";
import { type DaneKonta, pobierzTydzien } from "@/lib/api";
import { nazwaAgenta, nazwaStrategii } from "@/lib/biurko";
import { liczba } from "@/lib/format";
import {
  adresTygodnia,
  NAJDALEJ,
  opisTransakcji,
  opisWlasciciela,
  zakresTygodnia,
} from "@/lib/tydzien";
import type { BrainWeek } from "@/lib/typy";

// Raport tygodnia (E21b, BA8, część 5). Pyta API dopiero po otwarciu (parametr w adresie),
// a otwarty raport się nie odświeża.

function Odmowy({ t }: { t: BrainWeek }) {
  if (t.reasons.length === 0) return null;
  return (
    <Tabela data-testid="tydzien-odmowy" aria-label="Powody odmowy">
      <thead>
        <tr>
          <th scope="col">Dlaczego mózg odmówił</th>
          <th scope="col">Okazje</th>
        </tr>
      </thead>
      <tbody>
        {t.reasons.map((r) => (
          <tr key={r.code}>
            <th scope="row">{r.text}</th>
            <td className="liczby">{liczba(r.count, 0)}</td>
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}

function Strategie({ t }: { t: BrainWeek }) {
  if (t.strategies.length === 0) return null;
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label="Strategie w tygodniu, przewijane">
      <Tabela data-testid="tydzien-strategie">
        <thead>
          <tr>
            <th scope="col">Strategia</th>
            <th scope="col">Znalezione okazje</th>
            <th scope="col">Przyjęte</th>
            <th scope="col">Zakończone transakcje</th>
            <th scope="col">Wynik po kosztach</th>
          </tr>
        </thead>
        <tbody>
          {t.strategies.map((s) => (
            <tr key={s.name}>
              <th scope="row">{nazwaStrategii(s.name)}</th>
              <td className="liczby">{liczba(s.found, 0)}</td>
              <td className="liczby">{liczba(s.accepted, 0)}</td>
              <td className="liczby">
                {t.result === null ? "—" : liczba(s.result?.trades ?? 0, 0)}
              </td>
              <td>
                <Wynik x={s.result && s.result.trades > 0 ? s.result.net : null} />
              </td>
            </tr>
          ))}
        </tbody>
      </Tabela>
    </section>
  );
}

function Agenci({ t }: { t: BrainWeek }) {
  if (t.agents.length === 0) return null;
  return (
    <details>
      <summary>Co mówił zespół agentów (ocenione okazje: {liczba(t.heard, 0)})</summary>
      {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
      <section className="przewijanie" tabIndex={0} aria-label="Agenci w tygodniu, przewijane">
        <Tabela data-testid="tydzien-agenci">
          <thead>
            <tr>
              <th scope="col">Agent</th>
              <th scope="col">Za</th>
              <th scope="col">Przeciw</th>
              <th scope="col">Neutralnie</th>
              <th scope="col">Bez danych</th>
            </tr>
          </thead>
          <tbody>
            {t.agents.map((a) => (
              <tr key={a.agent}>
                <th scope="row">{nazwaAgenta(a.agent)}</th>
                <td className="liczby">{liczba(a.supports, 0)}</td>
                <td className="liczby">{liczba(a.opposes, 0)}</td>
                <td className="liczby">{liczba(a.neutral, 0)}</td>
                <td className="liczby">{liczba(a.missing, 0)}</td>
              </tr>
            ))}
          </tbody>
        </Tabela>
      </section>
    </details>
  );
}

async function Raport({ wstecz, konto }: { wstecz: number; konto: DaneKonta }) {
  const wynik = await pobierzTydzien(wstecz, konto);
  if (!wynik.ok) return <StanBledu blad={wynik.blad} sekcja="Raport tygodnia" />;
  const t = wynik.data;
  const wlasciciel = opisWlasciciela(t.owner);
  return (
    <>
      <h3>
        {zakresTygodnia(t)}
        {t.finished ? "" : ", tydzień jeszcze trwa"}
      </h3>
      <ul className="stos-maly" data-testid="tydzien-zdania">
        {t.summary.map((zdanie) => (
          <li key={zdanie}>{zdanie}</li>
        ))}
        {wlasciciel ? <li>{wlasciciel}</li> : null}
        {t.unreadable > 0 ? (
          <li className="ostrzezenie">
            Nieczytelne wpisy w dzienniku: {liczba(t.unreadable, 0)}. Ich okazji tu nie ma.
          </li>
        ) : null}
      </ul>
      {t.best ? (
        <p>
          Najlepsza transakcja: {opisTransakcji(t.best)}, wynik <Wynik x={t.best.net} />
        </p>
      ) : null}
      {t.worst ? (
        <p>
          Najgorsza transakcja: {opisTransakcji(t.worst)}, wynik <Wynik x={t.worst.net} />
        </p>
      ) : null}
      <Strategie t={t} />
      <Odmowy t={t} />
      <Agenci t={t} />
    </>
  );
}

export function Tydzien({ wstecz, konto }: { wstecz: number | null; konto: DaneKonta }) {
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-tydzien">
      <h2 id="biurko-tydzien" className="kino-h3">
        Raport tygodnia
      </h2>
      <p className="drugorzedny">
        Ile mózg pracował, co znalazł, dlaczego odmawiał i z jakim wynikiem. Wszystko policzone z
        dziennika decyzji. Pieniądze są wirtualne, bez dowodu przewagi.
      </p>
      {wstecz === null ? null : <Raport wstecz={wstecz} konto={konto} />}
      <div className="rzad">
        {wstecz === 0 ? null : (
          <Link className="przycisk" href={adresTygodnia(0)} prefetch={false}>
            Ten tydzień
          </Link>
        )}
        {wstecz === NAJDALEJ ? null : (
          <Link className="przycisk" href={adresTygodnia((wstecz ?? 0) + 1)} prefetch={false}>
            {wstecz ? "Wcześniejszy tydzień" : "Poprzedni tydzień"}
          </Link>
        )}
        {wstecz === null ? null : (
          <Link className="przycisk" href="/mozg" prefetch={false}>
            Zamknij raport
          </Link>
        )}
      </div>
    </section>
  );
}
