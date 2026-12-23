import { Tabela } from "@/components/kino/Tabela";
import { CECHY, nazwaCechy, podsumowanieShap, punktyProcentowe, wartoscCechy } from "@/lib/cechy";
import { liczba, szansa } from "@/lib/format";
import { BEZ_POTWIERDZONEJ_PRZEWAGI, szansaAgentaDoPokazania } from "@/lib/sygnaly";
import type { ForecastExplanation, ShapPart } from "@/lib/typy";

/** „Dlaczego?” dla prognozy modelu ML (E8, G8p2, F-15), w dwóch warstwach (poprawki
 * interfejsu 10.12.2026, punkt 6): na wierzchu podsumowanie słowami i cechy po ludzku z wpływem
 * w przybliżonych punktach procentowych szansy wzrostu (`punktyProcentowe`, lib/cechy.ts);
 * udziały SHAP w logicie, wzory cech, wartość bazowa i mediana zwrotu w „Szczegółach dla
 * zaawansowanych”. Kolor i strzałka mówią o kierunku, liczba jest zawsze obok. */

export function zapisUdzialu(x: number): string {
  if (x === 0) return liczba(0, 3);
  const znak = x > 0 ? "+" : "−";
  const abs = Math.abs(x);
  return `${znak}${abs < 0.001 ? liczba(abs, 5) : liczba(abs, 3)}`;
}

export function szerokosc(x: number, maks: number): number {
  if (!(maks > 0) || !Number.isFinite(x)) return 0;
  return Math.min(100, (Math.abs(x) / maks) * 100);
}

function zapisPunktow(pp: number): string {
  if (!Number.isFinite(pp)) return "brak danych";
  const t = liczba(Math.abs(pp), 1);
  if (t === "0,0") return "ok. 0 pkt proc.";
  return `${pp > 0 ? "+" : "−"}${t} pkt proc.`;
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
function Kierunek({ czesc, p }: { czesc: ShapPart; p: number | null }) {
  const pp = (u: number) => (p === null ? Number.NaN : punktyProcentowe(u, p));
  const wiersze = [
    ...czesc.top.map((c) => ({
      klucz: c.feature,
      nazwa: nazwaCechy(c.feature, c.description),
      objasnienie: CECHY[c.feature]?.objasnienie ?? null,
      wartosc: wartoscCechy(c.feature, c.value),
      pp: pp(c.contribution),
      udzial: c.contribution,
    })),
    {
      klucz: "rest",
      nazwa: "Pozostałe cechy razem",
      objasnienie: null,
      wartosc: "",
      pp: pp(czesc.rest),
      udzial: czesc.rest,
    },
  ];
  const maks = Math.max(0, ...wiersze.map((w) => Math.abs(w.udzial)).filter(Number.isFinite));
  return (
    <div className="stos-maly" data-testid="shap-logit">
      <h3 id="shap-kierunek">Co najmocniej wpływa na szansę wzrostu</h3>
      <Tabela className="shap" aria-labelledby="shap-kierunek">
        <thead>
          <tr>
            <th scope="col">Cecha rynku</th>
            <th scope="col">Teraz</th>
            <th scope="col">Wpływ na szansę wzrostu</th>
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
                    {zapisPunktow(w.pp)}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </Tabela>
      <p className="drugorzedny">
        Punkty procentowe to przybliżenie: mówią, o ile mniej więcej dana cecha podnosi (▲) albo
        obniża (▼) szansę wzrostu przy obecnej ocenie modelu.
      </p>
    </div>
  );
}

/** Szczegóły: pełna tabela udziałów SHAP części (logit kierunku albo mediana zwrotu). */
function TabelaTechniczna({ czesc, id, tytul }: { czesc: ShapPart; id: string; tytul: string }) {
  const wiersze = [
    ...czesc.top.map((c) => ({
      klucz: c.feature,
      nazwa: c.description,
      wartosc: c.value,
      udzial: c.contribution,
    })),
    { klucz: "rest", nazwa: "Pozostałe cechy razem", wartosc: null, udzial: czesc.rest },
  ];
  const maks = Math.max(0, ...wiersze.map((w) => Math.abs(w.udzial)).filter(Number.isFinite));
  const jednostka =
    czesc.space === "logit"
      ? "udział w logicie kierunku (przed kalibracją)"
      : "udział w medianie zwrotu logarytmicznego 24 h";
  return (
    <div
      className="stos-maly"
      data-testid={czesc.space === "logit" ? "shap-logit-szczegoly" : "shap-log_return"}
    >
      <h4 id={id}>{tytul}</h4>
      <Tabela className="shap" aria-labelledby={id}>
        <thead>
          <tr>
            <th scope="col">Cecha (wzór)</th>
            <th scope="col">Wartość cechy</th>
            <th scope="col">Udział SHAP</th>
          </tr>
        </thead>
        <tbody>
          {wiersze.map((w) => {
            const k = kierunekZnaku(w.udzial);
            return (
              <tr key={w.klucz}>
                <th scope="row" className="shap__nazwa mono">
                  {w.nazwa}
                </th>
                <td className="liczby">
                  {w.klucz === "rest" ? "" : w.wartosc === null ? "brak" : liczba(w.wartosc, 4)}
                </td>
                <td className="shap__udzial">
                  <Slupek x={w.udzial} maks={maks} />
                  <span className={`liczby kierunek-${k}`}>{zapisUdzialu(w.udzial)}</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </Tabela>
      <p className="drugorzedny liczby">
        Wartość bazowa {zapisUdzialu(czesc.base)} + suma udziałów = wynik modelu{" "}
        {zapisUdzialu(czesc.output)} ({jednostka}).
      </p>
    </div>
  );
}

export function WyjasnienieShap({ wyjasnienie }: { wyjasnienie: ForecastExplanation }) {
  const p = wyjasnienie.p_up;
  const zdania = podsumowanieShap(wyjasnienie.direction.top);
  return (
    <div className="stos" data-testid="wyjasnienie-shap">
      <p data-testid="shap-podsumowanie">
        {p === null
          ? "Model ML nie podał w tej godzinie szansy wzrostu."
          : szansaAgentaDoPokazania("ml_forecaster", p)
            ? `Model ML ocenia szansę wzrostu w 24 h na ${szansa(p)}.`
            : `Model ML: ${BEZ_POTWIERDZONEJ_PRZEWAGI}.`}{" "}
        {zdania.join(" ")}
      </p>
      <Kierunek czesc={wyjasnienie.direction} p={p} />
      <p className="drugorzedny">
        To opis działania modelu, nie przyczyny ruchu ceny: model widzi tylko ceny i obroty, nie zna
        wiadomości.
      </p>
      <details className="szczegoly-zaawansowane">
        <summary>Szczegóły dla zaawansowanych</summary>
        <div className="stos">
          <p className="drugorzedny">{wyjasnienie.note}</p>
          <TabelaTechniczna
            czesc={wyjasnienie.direction}
            id="shap-kierunek-szczegoly"
            tytul="Kierunek: udziały SHAP w logicie"
          />
          <TabelaTechniczna
            czesc={wyjasnienie.median}
            id="shap-mediana"
            tytul="Mediana zwrotu: co przesunęło środek scenariuszy"
          />
          {wyjasnienie.model_version ? (
            <p className="drugorzedny">
              Wersja modelu: <span className="mono">{wyjasnienie.model_version}</span>
            </p>
          ) : null}
        </div>
      </details>
    </div>
  );
}
