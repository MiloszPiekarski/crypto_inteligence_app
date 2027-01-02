import Link from "next/link";
import { Kontrakt } from "@/components/Kontrakt";
import { Pierscien } from "@/components/kino/Wskazniki";
import { Podpowiedz } from "@/components/Podpowiedz";
import { cenaZLiczby, czas, procent } from "@/lib/format";
import {
  czynnosc,
  GIELDA_KWARTALNA,
  type Kapital,
  krokiCarry,
  krokiKwartalne,
  krokiPlanu,
  kwartalnyBrak,
  naZywoTypu,
  OPIS_TESTOWEGO,
  STATUSY,
  trafnoscTypu,
  wynikProcent,
  zmianaDo,
} from "@/lib/sygnaly";
import type { AssetSignal } from "@/lib/typy";

/**
 * „Plan transakcji” na stronie waluty (E19b, ADR-0011): sygnał z silnika (pewność ≥ 60%,
 * oczekiwany wynik po kosztach > 0) jako kroki na giełdzie dla początkującego i szczegóły dla
 * zaawansowanego, albo „Brak sygnału” z powodem z API i godziną następnego sprawdzenia.
 * Liczby wyłącznie z `GET /v1/assets/{id}/signal`; panel przelicza tylko procenty i ilość.
 */
export function PlanTransakcji({
  dane,
  strefa,
  kapital,
}: {
  dane: AssetSignal;
  strefa: string;
  kapital: Kapital | null;
}) {
  const s = dane.signal;
  const typ = dane.signal_type_info ?? null;
  const ostatni = dane.last_closed;
  return (
    <section
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="plan-tytul"
      data-testid="plan-transakcji"
    >
      <h2 id="plan-tytul" className="kino-h3">
        Plan transakcji
      </h2>
      {s ? (
        <>
          {s.type_status === "testowy" ? (
            <p className="kino-drugorzedny" data-testid="plan-testowy">
              <strong>Typ testowy</strong>: {OPIS_TESTOWEGO}.
            </p>
          ) : null}
          <p className="kino-lead" data-testid="plan-wniosek">
            <strong className={s.side === "long" ? "kierunek-wzrost" : "kierunek-spadek"}>
              <span aria-hidden="true">{s.side === "long" ? "▲ " : "▼ "}</span>
              {czynnosc(s.side)} {s.asset}
            </strong>{" "}
            <span className="parametry">
              <span>
                w strefie{" "}
                <b>
                  {cenaZLiczby(s.entry_low)}–<wbr />
                  {cenaZLiczby(s.entry_high)} {s.quote}
                </b>
                <span className="tylko-czytnik">, </span>
              </span>
              <span>
                stop <b>{cenaZLiczby(s.stop)}</b>
                <span className="tylko-czytnik">, </span>
              </span>
              <span>
                cel <b>{cenaZLiczby(s.target1)}</b>
                <span className="tylko-czytnik">, </span>
              </span>
              <span>
                zamknij najpóźniej <b>{czas(s.close_by, strefa)}</b>
                <span className="tylko-czytnik">.</span>
              </span>
            </span>
          </p>
          <p className="kino-drugorzedny miara-planu">
            <Pierscien ile={s.confidence} razem={1} />
            <span>
              Szansa, że cel padnie przed stopem:{" "}
              <strong className="liczby" data-testid="plan-pewnosc">
                {procent(s.confidence, 0)}
              </strong>{" "}
              (model skalibrowany na historii; sygnał powstaje dopiero od 60%).
              {typ ? (
                <span data-testid="plan-trafnosc">
                  {" "}
                  W teście poza próbą ten typ: {trafnoscTypu(typ, dane.min_signals)}; na żywo:{" "}
                  {naZywoTypu(typ, dane.min_signals)}.
                </span>
              ) : null}{" "}
              Stan sygnału: {STATUSY[s.status]}.{" "}
              <Podpowiedz tresc="Sygnał jest zapisany w dzienniku przed faktem i rozliczony po świecach. Typ sygnału jest wyłączany, gdy przestaje mieć przewagę." />
            </span>
          </p>
          <ol className="stos" data-testid="plan-kroki">
            {krokiPlanu(s, strefa, kapital).map((krok) => (
              <li key={krok}>{krok}</li>
            ))}
          </ol>
          {kapital ? null : (
            <p className="drugorzedny">
              Ilość do kupienia policzymy po ustawieniu kapitału i ryzyka w{" "}
              <Link href="/konto">Moim koncie</Link>.
            </p>
          )}
          <details className="szczegoly-zaawansowane">
            <summary>Szczegóły dla zaawansowanych</summary>
            <dl className="kino-perspektywa">
              <div>
                <dt>Typ sygnału</dt>
                <dd>
                  {s.signal_type} ({s.horizon_hours} h), {s.type_status}
                </dd>
              </div>
              <div>
                <dt>Oczekiwany wynik po kosztach</dt>
                <dd className="liczby">{procent(wynikProcent(s.expected_net))}</dd>
              </div>
              <div>
                <dt>Do stopu / do celu</dt>
                <dd className="liczby">
                  {procent(Math.abs(zmianaDo(s.price, s.stop)))} /{" "}
                  {procent(Math.abs(zmianaDo(s.price, s.target1)))}
                </dd>
              </div>
              <div>
                <dt>Chwila decyzji</dt>
                <dd>
                  {czas(s.as_of, strefa)}, cena {cenaZLiczby(s.price)} {s.quote}
                </dd>
              </div>
            </dl>
          </details>
        </>
      ) : (
        <>
          <p className="kino-lead" data-testid="plan-brak">
            Brak sygnału dla {dane.asset}.
          </p>
          <p className="kino-drugorzedny" data-testid="plan-powod">
            {dane.reason}
          </p>
          <p className="drugorzedny">
            Następne sprawdzenie: {czas(dane.next_check, strefa)}. Wszystkie sygnały i ich wyniki:{" "}
            <Link href="/sygnaly">Sygnały</Link>.
          </p>
        </>
      )}
      {dane.quarterly.length === 0 && (dane.asset === "BTC" || dane.asset === "ETH") ? (
        <p className="drugorzedny" data-testid="plan-kwartalny-brak-danych">
          Kontrakty z datą wygaśnięcia {dane.asset}: brak świeżych cen z Binance i Deribit.
        </p>
      ) : null}
      {dane.quarterly.map((q) =>
        q.signal ? (
          <div key={q.contract} className="stos-maly" data-testid="plan-kwartalny">
            <p className="kino-lead">
              {q.asset}: kup spot i sprzedaj kontrakt z datą wygaśnięcia {q.contract} (
              {GIELDA_KWARTALNA[q.exchange]}).
            </p>
            <Kontrakt q={q} strefa={strefa} plan />
            <ol className="stos-maly">
              {krokiKwartalne(q, strefa).map((k) => (
                <li key={k}>{k}</li>
              ))}
            </ol>
          </div>
        ) : (
          <p key={q.contract} className="drugorzedny" data-testid="plan-kwartalny-brak">
            {kwartalnyBrak(q)}
          </p>
        ),
      )}
      {dane.carry ? (
        <div className="stos-maly" data-testid="plan-carry">
          <p className="kino-lead">
            Carry {dane.asset}: szansa wyniku po kosztach powyżej zera{" "}
            <strong className="liczby">{procent(dane.carry.confidence, 0)}</strong>
            {dane.carry.type_status === "testowy"
              ? " (typ testowy: przewaga z historii, na żywo jeszcze bez potwierdzenia)"
              : ""}
            .
          </p>
          <ol className="stos-maly">
            {krokiCarry(dane.carry, strefa, new Date()).map((k) => (
              <li key={k}>{k}</li>
            ))}
          </ol>
        </div>
      ) : null}
      {ostatni ? (
        <p className="drugorzedny" data-testid="plan-ostatni">
          Ostatni sygnał {dane.asset}: {czynnosc(ostatni.side).toLowerCase()} z{" "}
          {czas(ostatni.as_of, strefa)}, {STATUSY[ostatni.status]}
          {ostatni.net !== null && ostatni.net !== undefined
            ? `, wynik po kosztach ${procent(wynikProcent(ostatni.net))}`
            : ""}
          .
        </p>
      ) : null}
    </section>
  );
}
