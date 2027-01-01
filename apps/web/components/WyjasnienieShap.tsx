import { Tabela } from "@/components/kino/Tabela";
import { cechy, nazwaCechy, podsumowanieShap, punktyProcentowe, wartoscCechy } from "@/lib/cechy";
import { type JezykFormatu, liczba, szansa } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import { type NapisyAktywa, type NapisyEtykiet, wstaw } from "@/lib/napisy";
import { szansaAgentaDoPokazania } from "@/lib/sygnaly";
import type { ForecastExplanation, ShapPart } from "@/lib/typy";
import pl from "@/messages/pl.json";

type NapisyShap = NapisyAktywa["shap"];

/** „Dlaczego?” dla prognozy modelu ML (E8, G8p2, F-15), w dwóch warstwach (poprawki
 * interfejsu 10.12.2026, punkt 6): na wierzchu podsumowanie słowami i cechy po ludzku z wpływem
 * w przybliżonych punktach procentowych szansy wzrostu (`punktyProcentowe`, lib/cechy.ts);
 * udziały SHAP w logicie, wzory cech, wartość bazowa i mediana zwrotu w „Szczegółach dla
 * zaawansowanych”. Kolor i strzałka mówią o kierunku, liczba jest zawsze obok. */

export function zapisUdzialu(x: number, jf: JezykFormatu = "pl"): string {
  if (x === 0) return liczba(0, 3, false, jf);
  const znak = x > 0 ? "+" : "−";
  const abs = Math.abs(x);
  return `${znak}${abs < 0.001 ? liczba(abs, 5, false, jf) : liczba(abs, 3, false, jf)}`;
}

export function szerokosc(x: number, maks: number): number {
  if (!(maks > 0) || !Number.isFinite(x)) return 0;
  return Math.min(100, (Math.abs(x) / maks) * 100);
}

function zapisPunktow(pp: number, n: NapisyShap, jf: JezykFormatu): string {
  if (!Number.isFinite(pp)) return n.brakDanych;
  const t = liczba(Math.abs(pp), 1, false, jf);
  // „0,0” po polsku i „0.0” po angielsku (uwaga Graphify na #612)
  if (/^0.0$/.test(t)) return n.okZero;
  return wstaw(n.punkty, { znak: pp > 0 ? "+" : "−", t });
}

const kierunekZnaku = (x: number) => (x > 0 ? "wzrost" : x < 0 ? "spadek" : "neutralny");

function Slupek({ x, maks }: { x: number; maks: number }) {
  const k = kierunekZnaku(x);
  return (
    <span className={`shap__slupek shap__slupek--${k}`}>
      <span className="shap__wypelnienie" style={{ width: `${szerokosc(x, maks)}%` }} />
    </span>
  );
}

/** Wierzch: cechy kierunku po ludzku, wpływ w punktach procentowych szansy wzrostu. */
function Kierunek({
  czesc,
  p,
  n,
  jezyk,
}: {
  czesc: ShapPart;
  p: number | null;
  n: NapisyShap;
  jezyk: Jezyk;
}) {
  const jf: JezykFormatu = jezyk;
  const pp = (u: number) => (p === null ? Number.NaN : punktyProcentowe(u, p));
  const wiersze = [
    ...czesc.top.map((c) => ({
      klucz: c.feature,
      nazwa: nazwaCechy(c.feature, c.description, jezyk),
      objasnienie: cechy(jezyk)[c.feature]?.objasnienie ?? null,
      wartosc: wartoscCechy(c.feature, c.value, jezyk),
      pp: pp(c.contribution),
      udzial: c.contribution,
    })),
    {
      klucz: "rest",
      nazwa: n.pozostale,
      objasnienie: null,
      wartosc: "",
      pp: pp(czesc.rest),
      udzial: czesc.rest,
    },
  ];
  const maks = Math.max(0, ...wiersze.map((w) => Math.abs(w.udzial)).filter(Number.isFinite));
  return (
    <div className="stos-maly" data-testid="shap-logit">
      <h3 id="shap-kierunek">{n.tytul}</h3>
      <Tabela className="shap" aria-labelledby="shap-kierunek">
        <thead>
          <tr>
            <th scope="col">{n.cecha}</th>
            <th scope="col">{n.teraz}</th>
            <th scope="col">{n.wplyw}</th>
          </tr>
        </thead>
        <tbody>
          {wiersze.map((w) => {
            const k = kierunekZnaku(w.udzial);
            return (
              <tr key={w.klucz} data-testid={`shap-wiersz-${w.klucz}`}>
                <th scope="row" className="shap__nazwa">
                  {w.nazwa}
                  {w.objasnienie ? (
                    <span className="drugorzedny shap__objasnienie">{w.objasnienie}</span>
                  ) : null}
                </th>
                <td className="liczby">{w.wartosc}</td>
                <td className="shap__udzial">
                  <Slupek x={w.udzial} maks={maks} />
                  <span className={`liczby kierunek-${k}`}>
                    <span aria-hidden="true">
                      {k === "wzrost" ? "▲ " : k === "spadek" ? "▼ " : ""}
                    </span>
                    {zapisPunktow(w.pp, n, jf)}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </Tabela>
      <p className="drugorzedny">{n.punktyOpis}</p>
    </div>
  );
}

/** Szczegóły: pełna tabela udziałów SHAP części (logit kierunku albo mediana zwrotu). */
function TabelaTechniczna({
  czesc,
  id,
  tytul,
  n,
  jezyk: jf = "pl",
}: {
  czesc: ShapPart;
  id: string;
  tytul: string;
  n: NapisyShap;
  jezyk?: JezykFormatu;
}) {
  const wiersze = [
    ...czesc.top.map((c) => ({
      klucz: c.feature,
      nazwa: c.description,
      wartosc: c.value,
      udzial: c.contribution,
    })),
    { klucz: "rest", nazwa: n.pozostale, wartosc: null, udzial: czesc.rest },
  ];
  const maks = Math.max(0, ...wiersze.map((w) => Math.abs(w.udzial)).filter(Number.isFinite));
  const jednostka = czesc.space === "logit" ? n.jednostkaLogit : n.jednostkaMediana;
  return (
    <div
      className="stos-maly"
      data-testid={czesc.space === "logit" ? "shap-logit-szczegoly" : "shap-log_return"}
    >
      <h4 id={id}>{tytul}</h4>
      <Tabela className="shap" aria-labelledby={id}>
        <thead>
          <tr>
            <th scope="col">{n.cechaWzor}</th>
            <th scope="col">{n.wartoscCechy}</th>
            <th scope="col">{n.udzialShap}</th>
          </tr>
        </thead>
        <tbody>
          {wiersze.map((w) => {
            const k = kierunekZnaku(w.udzial);
            return (
              <tr key={w.klucz}>
                <th
                  scope="row"
                  className="shap__nazwa mono"
                  data-z-api={w.klucz === "rest" ? undefined : ""}
                >
                  {w.nazwa}
                </th>
                <td className="liczby">
                  {w.klucz === "rest"
                    ? ""
                    : w.wartosc === null
                      ? n.brak
                      : liczba(w.wartosc, 4, false, jf)}
                </td>
                <td className="shap__udzial">
                  <Slupek x={w.udzial} maks={maks} />
                  <span className={`liczby kierunek-${k}`}>{zapisUdzialu(w.udzial, jf)}</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </Tabela>
      <p className="drugorzedny liczby">
        {wstaw(n.bilans, {
          baza: zapisUdzialu(czesc.base, jf),
          wynik: zapisUdzialu(czesc.output, jf),
          jednostka,
        })}
      </p>
    </div>
  );
}

export function WyjasnienieShap({
  wyjasnienie,
  napisy: n = pl.aktywo.shap,
  etykiety: e = pl.etykiety,
  jezyk = "pl",
}: {
  wyjasnienie: ForecastExplanation;
  napisy?: NapisyShap;
  etykiety?: NapisyEtykiet;
  jezyk?: Jezyk;
}) {
  const jf: JezykFormatu = jezyk;
  const p = wyjasnienie.p_up;
  const zdania = podsumowanieShap(wyjasnienie.direction.top, jezyk);
  return (
    <div className="stos" data-testid="wyjasnienie-shap">
      <p data-testid="shap-podsumowanie">
        {p === null
          ? n.brakSzansy
          : szansaAgentaDoPokazania("ml_forecaster", p)
            ? wstaw(n.szansa, { p: szansa(p, jf) })
            : wstaw(n.bezPrzewagi, { opis: e.bezPotwierdzonejPrzewagi })}{" "}
        {zdania.join(" ")}
      </p>
      <Kierunek czesc={wyjasnienie.direction} p={p} n={n} jezyk={jezyk} />
      <p className="drugorzedny">{n.uwaga}</p>
      <details className="szczegoly-zaawansowane">
        <summary>{n.szczegoly}</summary>
        <div className="stos">
          <p className="drugorzedny" data-z-api="">
            {wyjasnienie.note}
          </p>
          <TabelaTechniczna
            czesc={wyjasnienie.direction}
            id="shap-kierunek-szczegoly"
            tytul={n.tytulLogit}
            n={n}
            jezyk={jezyk}
          />
          <TabelaTechniczna
            czesc={wyjasnienie.median}
            id="shap-mediana"
            tytul={n.tytulMediana}
            n={n}
            jezyk={jezyk}
          />
          {wyjasnienie.model_version ? (
            <p className="drugorzedny">
              {n.wersja} <span className="mono">{wyjasnienie.model_version}</span>
            </p>
          ) : null}
        </div>
      </details>
    </div>
  );
}
