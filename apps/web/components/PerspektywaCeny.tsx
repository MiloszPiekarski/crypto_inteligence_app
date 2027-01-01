import { Podpowiedz } from "@/components/Podpowiedz";
import { WERDYKT } from "@/lib/etykiety";
import { cenaZLiczby, dzienDanych, type JezykFormatu, liczba, procent, szansa } from "@/lib/format";
import { type NapisyAktywa, type NapisyEtykiet, rezimN, wstaw, wstawElementy } from "@/lib/napisy";
import { analogie, rezimRozpoznany, ryzykoKwotowo, zakresCeny } from "@/lib/scenariusze";
import type { Assessment, Chance, Evidence, Outlook } from "@/lib/typy";
import pl from "@/messages/pl.json";

type NapisyPerspektywy = NapisyAktywa["perspektywa"];

/** Szansa z API: liczba albo granica tam, gdzie test nie potwierdził liczby (S27d). */
function zapisSzansy(s: Chance, n: NapisyPerspektywy, jf: JezykFormatu): string {
  if (s.kind === "value") return szansa(s.p, jf);
  return wstaw(s.kind === "below" ? n.mniejNiz : n.ponad, { p: szansa(s.p, jf) });
}

function kotwica(dowody: Evidence[], nazwa: string): Evidence | undefined {
  return dowody.find((d) => d.agent.name === nazwa && d.status === "active");
}

/** Krotność słownie: „1,8 raza”. */
const razy = (x: number, n: NapisyPerspektywy, jf: JezykFormatu) =>
  wstaw(n.razy, { x: liczba(x, 1, false, jf) });

/** Wynik testu panelu na prawdziwych cenach (S27d), jednym zdaniem. */
function opisTestu(
  c: NonNullable<Outlook["checked"]>,
  n: NapisyPerspektywy,
  jf: JezykFormatu,
): string {
  return wstaw(n.opisTestu, {
    pary: String(c.pairs),
    od: dzienDanych(c.period_from, jf),
    do: dzienDanych(c.period_to, jf),
    pokrycie: procent(c.range_80_coverage, 1, jf),
    min: procent(c.range_80_bucket_min, 1, jf),
    maks: procent(c.range_80_bucket_max, 1, jf),
    blad: liczba(100 * c.chance_max_abs_error, 1, false, jf),
  });
}

/**
 * „Co może się stać w ciągu 24 h” (poprawki interfejsu 10.12.2026, punkt 5): skalibrowane
 * informacje procentowe na pierwszym planie, każda z API i z jednym zdaniem po ludzku. Zakres,
 * szanse i wahania liczy API (`/outlook`, metody: docs/praca/metody.md, 6b); panel przelicza
 * tylko jednostki (`lib/scenariusze.ts`). Kierunek („brak przewagi”) zostaje
 * jako jedno zdanie, nie największy element strony. Brak danych dla kafla = kafel nie powstaje.
 */
export function PerspektywaCeny({
  symbol,
  ocena,
  zamkniecie,
  dowody,
  perspektywa,
  napisy: n = pl.aktywo.perspektywa,
  etykiety: e = pl.etykiety,
  jezyk: jf = "pl",
}: {
  symbol: string;
  ocena: Assessment;
  /** cena z chwili oceny (zamknięcie świecy kończącej się w `as_of`); `null` = brak ceny */
  zamkniecie: number | null;
  dowody: Evidence[];
  /** `GET /v1/assets/{id}/outlook` tej samej oceny; `null` = brak (błąd albo inna ocena) */
  perspektywa: Outlook | null;
  napisy?: NapisyPerspektywy;
  etykiety?: NapisyEtykiet;
  jezyk?: JezykFormatu;
}) {
  const pp = perspektywa?.assessment_id === ocena.assessment_id ? perspektywa : null;
  const zakres = pp?.range_80 && zamkniecie !== null ? zakresCeny(zamkniecie, pp.range_80) : null;
  const zm = pp?.volatility ?? null;
  const kw = ryzykoKwotowo(kotwica(dowody, "risk"));
  const rz = rezimRozpoznany(kotwica(dowody, "regime"));
  const an = analogie(kotwica(dowody, "historical"));
  const k = ocena.direction;
  const q = ocena.quantiles;
  return (
    <section
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="perspektywa-tytul"
      data-testid="perspektywa"
    >
      <h2 id="perspektywa-tytul" className="kino-h3">
        {n.tytul}
      </h2>
      {zakres ? (
        <p className="kino-lead" data-testid="perspektywa-zakres">
          {wstawElementy(n.zakres, {
            symbol,
            od: <strong className="liczby">{cenaZLiczby(zakres.od, jf)}</strong>,
            do: <strong className="liczby">{cenaZLiczby(zakres.do, jf)}</strong>,
          })}{" "}
          <Podpowiedz
            nazwa={e.wyjasnienie}
            tresc={wstaw(n.zakresPodpowiedz, {
              test: pp?.checked ? opisTestu(pp.checked, n, jf) : "",
            })}
          />
        </p>
      ) : pp?.chances_hidden === "macro" ? (
        <p className="drugorzedny" data-testid="perspektywa-zakres-makro">
          {n.zakresMakro}
        </p>
      ) : (
        <p className="drugorzedny">{n.zakresBrak}</p>
      )}
      <dl className="kino-perspektywa">
        {pp?.drop && pp.rise ? (
          <>
            <div data-testid="perspektywa-spadek">
              <dt>{wstaw(n.szansaSpadku, { prog: procent(pp.move_threshold, 0, jf) })}</dt>
              <dd className="liczby kierunek-spadek">
                <span aria-hidden="true">▼ </span>
                {zapisSzansy(pp.drop, n, jf)}
              </dd>
            </div>
            <div data-testid="perspektywa-wzrost">
              <dt>{wstaw(n.szansaWzrostu, { prog: procent(pp.move_threshold, 0, jf) })}</dt>
              <dd className="liczby kierunek-wzrost">
                <span aria-hidden="true">▲ </span>
                {zapisSzansy(pp.rise, n, jf)}
              </dd>
            </div>
          </>
        ) : pp?.chances_hidden === "macro" ? (
          <div data-testid="perspektywa-szanse-makro">
            <dt>{wstaw(n.szanseRuchu, { prog: procent(pp.move_threshold, 0, jf) })}</dt>
            <dd className="drugorzedny">{n.szanseMakro}</dd>
          </div>
        ) : null}
        {zm ? (
          <div data-testid="perspektywa-zmiennosc">
            <dt>{n.wahania}</dt>
            <dd>
              <span className="liczby">
                {zm.ratio >= 1 ? razy(zm.ratio, n, jf) : razy(1 / zm.ratio, n, jf)}
              </span>{" "}
              {/* S27 (weryfikacja 19.12.2026): „zwykle” bez okresu kłóciło się z prognozami,
                  które porównują z ostatnimi 30 dniami; tu okres podany wprost */}
              {wstaw(zm.ratio >= 1 ? n.wiekszeNizTypowo : n.mniejszeNizTypowo, {
                dni: String(zm.days),
              })}
            </dd>
            <dd className="drugorzedny">
              {wstawElementy(n.percentyl, {
                procent: <span className="liczby">{procent(zm.percentile, 0, jf)}</span>,
                okno: String(zm.window_days),
                dni: String(zm.days),
              })}
            </dd>
          </div>
        ) : null}
        {rz ? (
          <div data-testid="perspektywa-rezim">
            <dt>{n.stanRynku}</dt>
            <dd>{rezimN(e, rz.rezim).replace(/^./, (c) => c.toUpperCase())}</dd>
            {/* audyt 19.12.2026 (C2, decyzja S46): prawdopodobieństwo stanu z filtra HMM nie ma
                sprawdzonej trafności, więc bez liczby (warunek właściciela: nic fałszywego) */}
            <dd className="drugorzedny">{n.stanRynkuOpis}</dd>
          </div>
        ) : null}
        {kw ? (
          <div data-testid="perspektywa-ryzyko">
            <dt>{wstaw(n.zlyDzien, { kapital: liczba(kw.kapital, 0, true, jf) })}</dt>
            <dd>
              {wstawElementy(n.strataPonad, {
                kwota: <span className="liczby">{liczba(kw.var95, 0, true, jf)}</span>,
              })}
            </dd>
            <dd className="drugorzedny">
              {wstawElementy(n.zlyDzienOpis, {
                kwota: <span className="liczby">{liczba(kw.cvar95, 0, true, jf)}</span>,
              })}
            </dd>
          </div>
        ) : null}
        {an ? (
          <div data-testid="perspektywa-analogie">
            <dt>{wstaw(n.analogie, { k: String(an.k) })}</dt>
            {an.przewaga ? (
              <dd>
                {wstawElementy(n.analogiePo, {
                  wzrosty: <span className="liczby">{liczba(an.wzrosty, 0, false, jf)}</span>,
                  spadki: <span className="liczby">{liczba(an.spadki, 0, false, jf)}</span>,
                })}
              </dd>
            ) : (
              <dd data-testid="analogie-bez-przewagi">{n.analogieBezPrzewagi}</dd>
            )}
            {an.przewaga && an.mediana !== null ? (
              <dd className="drugorzedny">
                {n.mediana}{" "}
                <span className="liczby">
                  {an.mediana > 0 ? "+" : ""}
                  {procent(an.mediana, 1, jf)}
                </span>
              </dd>
            ) : null}
          </div>
        ) : null}
      </dl>
      {k ? (
        <p data-testid="perspektywa-kierunek">
          {n.kierunek}{" "}
          <span className={WERDYKT[k].klasa}>
            {WERDYKT[k].znak} {e.werdykt[k]}
          </span>
          . {k === "no_edge" ? n.kierunekBrak : n.kierunekStrona}{" "}
          <Podpowiedz tresc={e.opisWerdyktu} nazwa={e.wyjasnienie} />
        </p>
      ) : null}
      <details className="szczegoly-zaawansowane">
        <summary>{n.szczegoly}</summary>
        <ul className="lista drugorzedny">
          <li>
            {n.szczegolyZakres}
            {pp?.checked ? <> {opisTestu(pp.checked, n, jf)}</> : null}
            {q ? (
              <>
                {" "}
                {n.kwantyle}{" "}
                <span className="liczby">
                  {[q.q05, q.q25, q.q50, q.q75, q.q95]
                    .map((x) => liczba(x, 4, false, jf))
                    .join(" · ")}
                </span>
                .
              </>
            ) : null}
          </li>
          {zm ? (
            <li>
              {wstawElementy(n.szczegolyWahania, {
                sigma: <span className="liczby">{procent(zm.sigma_24h, 2, jf)}</span>,
                norma: <span className="liczby">{procent(zm.norm, 2, jf)}</span>,
                okna: String(zm.windows),
                okno: String(zm.window_days),
              })}
            </li>
          ) : null}
          {rz ? <li>{n.szczegolyStan}</li> : null}
          {kw ? <li>{n.szczegolyZlyDzien}</li> : null}
          {an ? <li>{n.szczegolyAnalogie}</li> : null}
        </ul>
      </details>
    </section>
  );
}
