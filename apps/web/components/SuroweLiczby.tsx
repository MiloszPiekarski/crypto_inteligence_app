import Link from "next/link";
import type { ReactNode } from "react";
import { StanBrakDanych } from "@/components/Stany";
import { czas, liczba, procent } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import { wstaw, wstawElementy } from "@/lib/napisy";
import { zwrotProsty } from "@/lib/ocena";
import {
  adresDanych,
  doCsv,
  doJson,
  KWANTYLE,
  nazwaPliku,
  type Pole,
  type Surowe,
  type Wartosc,
} from "@/lib/quant";
import { KOTWICA_TRYBU, type Tryb } from "@/lib/tryb";
import type pl from "@/messages/pl.json";

type Napisy = (typeof pl)["aktywo"]["quant"];

/** Panel „Surowe liczby” na stronie aktywa (E12-2, persona quant). Komponent serwerowy (bez
 * JavaScriptu w przeglądarce, budżet JS G12p3). W trybie zwykłym: jedno zdanie i przełącznik;
 * w trybie zaawansowanym (ciasteczko `tryb`, lib/tryb.ts): ocena, kwantyle, dowody i fakty
 * agentów w tabelach oraz pliki CSV i JSON (`data:`, bez nowego punktu API). Liczby ukryte
 * według reguł prezentacji (lib/quant.ts) są podpisane powodem, nie znikają. */
export function SuroweLiczby({
  tryb,
  symbol,
  dane,
  bladDowodow,
  zastrzezenie,
  strefa,
  jezyk: jf,
  napisy: n,
}: {
  tryb: Tryb;
  symbol: string;
  dane: Surowe;
  /** stan błędu dowodów (StanBledu) albo null, gdy dowody przyszły */
  bladDowodow: ReactNode;
  zastrzezenie: string;
  strefa: string;
  jezyk: Jezyk;
  napisy: Napisy;
}) {
  const zaawansowany = tryb === "zaawansowany";
  const k = n.kolumny;
  const wartosc = (w: Wartosc | null): ReactNode => wartoscSurowa(w, jf, n);
  const pole = (p: Pole): ReactNode =>
    p.ukryte ? <span className="drugorzedny">{n.ukryte[p.ukryte]}</span> : wartosc(p.wartosc);
  const chwila = (iso: string) => <time dateTime={iso}>{czas(iso, strefa, jf)}</time>;
  const o = dane.ocena;
  const zKwantylami = [
    ...(o?.quantiles ? [{ id: o.assessment_id, zrodlo: n.ocenaWiersz, q: o.quantiles }] : []),
    ...dane.dowody.flatMap((d) =>
      d.quantiles ? [{ id: d.evidence_id, zrodlo: d.agent, q: d.quantiles }] : [],
    ),
  ];
  const fakty = dane.dowody.flatMap((d) => d.facts.map((f) => ({ d, f })));
  const pusto = !o && dane.dowody.length === 0;

  return (
    <section
      id={KOTWICA_TRYBU}
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="surowe-tytul"
      data-testid="surowe-liczby"
      data-tryb={tryb}
    >
      <h2 id="surowe-tytul" className="kino-h3">
        {n.tytul}
      </h2>
      {!zaawansowany ? (
        <p>{n.zacheta}</p>
      ) : pusto ? (
        (bladDowodow ?? <StanBrakDanych tytul={n.brakTytul} powod={n.brakPowod} />)
      ) : (
        <>
          <p>{n.wniosek}</p>
          <div className="stos-maly">
            <p className="kino-drugorzedny">{n.pobierz}</p>
            <p>
              <a
                className="przycisk przycisk--maly"
                href={adresDanych("text/csv", doCsv(dane, zastrzezenie))}
                download={nazwaPliku(symbol, o?.as_of ?? null, "csv")}
                aria-label={n.opisCsv}
                data-testid="pobierz-csv"
              >
                {n.csv}
              </a>{" "}
              <a
                className="przycisk przycisk--maly"
                href={adresDanych("application/json", doJson(dane, symbol, zastrzezenie))}
                download={nazwaPliku(symbol, o?.as_of ?? null, "json")}
                aria-label={n.opisJson}
                data-testid="pobierz-json"
              >
                {n.json}
              </a>
            </p>
          </div>

          <h3>{n.ocena}</h3>
          {o ? (
            <Przewijana nazwa={n.ocena} napisy={n}>
              <table data-testid="surowa-ocena">
                <thead>
                  <tr>
                    <th scope="col">{k.pole}</th>
                    <th scope="col">{k.wartosc}</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    [
                      ["assessment_id", wartosc(o.assessment_id)],
                      ["as_of", chwila(o.as_of)],
                      ["horizon", wartosc(o.horizon)],
                      ["method", wartosc(o.method)],
                      ["source_agent", wartosc(o.source_agent)],
                      ["direction", wartosc(o.direction)],
                      ["regime", wartosc(o.regime)],
                      ["risk.level", wartosc(o.risk_level)],
                      ["risk.reasons[].code", wartosc(o.risk_codes.join(", ") || null)],
                      ["p_up", pole(o.p_up)],
                      ["disagreement.js", wartosc(o.disagreement?.js ?? null)],
                      ["disagreement.n", wartosc(o.disagreement?.n ?? null)],
                      ["disagreement.spread", wartosc(o.disagreement?.spread ?? null)],
                      ["missing_agents", wartosc(o.missing_agents.join(", ") || null)],
                      ["evidence_ids", wartosc(o.evidence_ids.length)],
                      ["fusion_version", wartosc(o.fusion_version)],
                      ["rules_version", wartosc(o.rules_version)],
                      ["templates_version", wartosc(o.templates_version)],
                    ] as const
                  ).map(([klucz, w]) => (
                    <tr key={klucz}>
                      <th scope="row">
                        <code>{klucz}</code>
                      </th>
                      <td className="liczby">{w}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Przewijana>
          ) : (
            <p className="kino-drugorzedny">{n.brakOceny}</p>
          )}

          {zKwantylami.length > 0 ? (
            <>
              <h3>
                {n.kwantyle} {o?.horizon ?? dane.dowody[0]?.horizon ?? ""}
              </h3>
              <p className="kino-drugorzedny">{n.kwantyleOpis}</p>
              <Przewijana nazwa={n.kwantyle} napisy={n}>
                <table data-testid="surowe-kwantyle">
                  <thead>
                    <tr>
                      <th scope="col">{k.zrodlo}</th>
                      {KWANTYLE.map((q) => (
                        <th key={q} scope="col" className="do-prawej">
                          <code>{q}</code>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {zKwantylami.map((w) => (
                      <tr key={w.id}>
                        <th scope="row">
                          <code>{w.zrodlo}</code>
                        </th>
                        {KWANTYLE.map((q) => (
                          <td key={q} className="do-prawej liczby">
                            {liczba(w.q[q], 4, false, jf)}
                            <br />
                            <span className="drugorzedny">
                              {procent(zwrotProsty(w.q[q]), 2, jf)}
                            </span>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Przewijana>
            </>
          ) : null}

          <h3>{n.dowody}</h3>
          {bladDowodow ??
            (dane.dowody.length === 0 ? (
              <p className="kino-drugorzedny">{n.brakDowodow}</p>
            ) : (
              <>
                <Przewijana nazwa={n.dowody} napisy={n}>
                  <table data-testid="surowe-dowody">
                    <thead>
                      <tr>
                        <th scope="col">{k.agent}</th>
                        <th scope="col">{k.wersja}</th>
                        <th scope="col">{k.model}</th>
                        <th scope="col">{k.status}</th>
                        <th scope="col">{k.asOf}</th>
                        <th scope="col">{k.cutoff}</th>
                        <th scope="col">{k.rezim}</th>
                        <th scope="col">
                          <code>p_up</code>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {dane.dowody.map((d) => (
                        <tr key={d.evidence_id}>
                          <th scope="row">
                            <code>{d.agent}</code>
                          </th>
                          <td>{wartosc(d.agent_version)}</td>
                          <td>{wartosc(d.model_version)}</td>
                          <td>{wartosc(d.status)}</td>
                          <td>{chwila(d.as_of)}</td>
                          <td>{chwila(d.data_cutoff)}</td>
                          <td>{wartosc(d.regime_view)}</td>
                          <td className="liczby">{pole(d.p_up)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Przewijana>
                {fakty.length > 0 ? (
                  <>
                    <h3>{n.fakty}</h3>
                    <Przewijana nazwa={n.fakty} napisy={n}>
                      <table data-testid="surowe-fakty">
                        <thead>
                          <tr>
                            <th scope="col">{k.agent}</th>
                            <th scope="col">{k.fakt}</th>
                            <th scope="col" className="do-prawej">
                              {k.wartosc}
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {fakty.map(({ d, f }) => (
                            <tr key={`${d.evidence_id}-${f.klucz}`}>
                              <th scope="row">
                                <code>{d.agent}</code>
                              </th>
                              <td>
                                <code>{f.klucz}</code>
                              </td>
                              <td className="do-prawej liczby">{pole(f.pole)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </Przewijana>
                  </>
                ) : null}
              </>
            ))}
          <p className="kino-drugorzedny">
            {wstawElementy(n.trafnosc, { link: <Link href="/metody">{n.trafnoscLink}</Link> })}
          </p>
        </>
      )}
      <form method="post" action="/tryb">
        <input type="hidden" name="tryb" value={zaawansowany ? "zwykly" : "zaawansowany"} />
        <button
          type="submit"
          className="przycisk"
          aria-label={zaawansowany ? n.opisWylacz : n.opisWlacz}
          data-testid="przelacznik-trybu"
        >
          {zaawansowany ? n.wylacz : n.wlacz}
        </button>
      </form>
    </section>
  );
}

/** Przewijany obszar szerokiej tabeli (telefon 390 px bez przewijania strony w poziomie,
 * spojnosc.md zasada 9), osiągalny z klawiatury jak tabele danych wykresu. */
function Przewijana({
  nazwa,
  napisy,
  children,
}: {
  nazwa: string;
  napisy: Napisy;
  children: ReactNode;
}) {
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label={wstaw(napisy.przewijana, { nazwa })}>
      {children}
    </section>
  );
}

/** Wartość z API bez zamiany na słowa: liczby całkowite bez miejsc po przecinku, pozostałe do
 * 4 miejsc (pliki CSV i JSON bez zaokrągleń), tekst i kody jak w API; brak = napis wprost. */
export function wartoscSurowa(w: Wartosc | null, jf: Jezyk, n: Pick<Napisy, "pusto">): ReactNode {
  if (w === null || w === "") return <span className="drugorzedny">{n.pusto}</span>;
  if (typeof w === "number") return liczba(w, Number.isInteger(w) ? 0 : 4, false, jf);
  if (typeof w === "boolean") return <code>{String(w)}</code>;
  return w;
}
