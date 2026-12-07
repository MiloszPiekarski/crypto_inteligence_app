import { liczba, szansa } from "@/lib/format";
import type { ForecastExplanation, ShapPart } from "@/lib/typy";

/** „Dlaczego?” dla prognozy modelu ML (E8, G8p2, F-15): udziały SHAP pięciu cech, które
 * najmocniej przesunęły wynik modelu, i suma pozostałych. Słupki są skalowane do największego
 * |udziału| w części; kolor i strzałka mówią o kierunku (wzrost/spadek wyniku), a tabela
 * podaje wartości dla czytnika ekranu i do sprawdzenia. */

const OPIS_CZESCI: Record<ShapPart["space"], { tytul: string; jednostka: string }> = {
  logit: {
    tytul: "Kierunek: co przesunęło szansę wzrostu",
    jednostka: "udział w logicie kierunku (przed kalibracją)",
  },
  log_return: {
    tytul: "Mediana zwrotu: co przesunęło środek scenariuszy",
    jednostka: "udział w medianie zwrotu logarytmicznego 24 h",
  },
};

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

function Czesc({ czesc, id }: { czesc: ShapPart; id: string }) {
  const opis = OPIS_CZESCI[czesc.space];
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
  return (
    <div className="stos-maly" data-testid={`shap-${czesc.space}`}>
      <h3 id={id}>{opis.tytul}</h3>
      <table className="shap" aria-labelledby={id}>
        <thead>
          <tr>
            <th scope="col">Cecha</th>
            <th scope="col">Wartość cechy</th>
            <th scope="col">Udział</th>
          </tr>
        </thead>
        <tbody>
          {wiersze.map((w) => {
            const kierunek = w.udzial > 0 ? "wzrost" : w.udzial < 0 ? "spadek" : "neutralny";
            return (
              <tr key={w.klucz} data-testid={`shap-wiersz-${w.klucz}`}>
                <th scope="row" className="shap__nazwa">
                  {w.nazwa}
                </th>
                <td className="liczby">
                  {w.klucz === "rest" ? "" : w.wartosc === null ? "brak" : liczba(w.wartosc, 4)}
                </td>
                <td className="shap__udzial">
                  <span className={`shap__slupek shap__slupek--${kierunek}`}>
                    <span
                      className="shap__wypelnienie"
                      style={{ width: `${szerokosc(w.udzial, maks)}%` }}
                    />
                  </span>
                  <span className={`liczby kierunek-${kierunek}`}>
                    <span aria-hidden="true">
                      {kierunek === "wzrost" ? "▲ " : kierunek === "spadek" ? "▼ " : ""}
                    </span>
                    {zapisUdzialu(w.udzial)}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="drugorzedny liczby">
        Wartość bazowa {zapisUdzialu(czesc.base)} + suma udziałów = wynik modelu{" "}
        {zapisUdzialu(czesc.output)} ({opis.jednostka}).
      </p>
    </div>
  );
}

export function WyjasnienieShap({ wyjasnienie }: { wyjasnienie: ForecastExplanation }) {
  return (
    <div className="stos" data-testid="wyjasnienie-shap">
      <p>
        Prognoza modelu ML
        {wyjasnienie.p_up === null
          ? " nie podała szansy wzrostu."
          : `: szansa wzrostu ${szansa(wyjasnienie.p_up)} (po kalibracji).`}{" "}
        Niżej cechy, które najmocniej przesunęły wynik modelu w tej godzinie; dodatni udział podnosi
        wynik, ujemny go obniża.
      </p>
      <Czesc czesc={wyjasnienie.direction} id="shap-kierunek" />
      <Czesc czesc={wyjasnienie.median} id="shap-mediana" />
      <p className="drugorzedny">{wyjasnienie.note}</p>
      {wyjasnienie.model_version ? (
        <p className="drugorzedny">
          Wersja modelu: <span className="mono">{wyjasnienie.model_version}</span>
        </p>
      ) : null}
    </div>
  );
}
