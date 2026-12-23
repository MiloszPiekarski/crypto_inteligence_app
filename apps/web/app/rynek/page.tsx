import type { Metadata } from "next";
import Link from "next/link";
import { GranZmian } from "@/components/kino/GranZmian";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Karta } from "@/components/kino/Wskazniki";
import { Podpowiedz } from "@/components/Podpowiedz";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { TabelaPrzegladu } from "@/components/TabelaPrzegladu";
import { pobierzOcene, pobierzPrzeglad, pobierzSygnaly } from "@/lib/api";
import { pageTitle } from "@/lib/brand";
import { rezim } from "@/lib/etykiety";
import { czas, godzina, koniecSwiecy, zmiana } from "@/lib/format";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { kolejnoscGrani } from "@/lib/kino/uklad";
import { czyAktualna } from "@/lib/ocena";
import { podsumowanie, wiersze, zdaniaRynku } from "@/lib/przeglad";
import { strefaZadania } from "@/lib/strefa-serwer";

// Przegląd rynku w scenie (wizja „Grań”, docs/frontend-kinowy/wizja.md; wewnętrzna nazwa
// miejsca: „panorama”). Od poprawek interfejsu 10.12.2026 pod adresem `/rynek` (strona główna
// jest pod `/`, stare `/?szukaj=` przekierowuje next.config.ts), bez intro i bez legendy sceny:
// na górze podsumowanie rynku zwykłym językiem. Dane z tych samych punktów API.

export const metadata: Metadata = { title: { absolute: pageTitle("Przegląd rynku") } };

export default async function PrzegladRynku({
  searchParams,
}: {
  searchParams: Promise<{ szukaj?: string | string[] }>;
}) {
  const { szukaj } = await searchParams;
  const fraza = typeof szukaj === "string" ? szukaj.slice(0, 40) : "";
  const teraz = new Date();
  const strefa = await strefaZadania();
  const [przeglad, sygnalyTeraz] = await Promise.all([pobierzPrzeglad(), pobierzSygnaly()]);
  // kolumna „Sygnał” (E19b): aktywne i otwarte sygnały; błąd sygnałów = same kreski
  const sygnaly: Record<string, "long" | "short"> = Object.fromEntries(
    (sygnalyTeraz.ok ? sygnalyTeraz.data.signals : []).map((s) => [s.asset, s.side]),
  );
  // recenzja S26, W5: typ bez potwierdzenia na żywo oznaczony także w tabeli
  const testowe = new Set(
    (sygnalyTeraz.ok ? sygnalyTeraz.data.signals : [])
      .filter((s) => s.type_status === "testowy")
      .map((s) => s.asset),
  );
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const p = w.length > 0 ? podsumowanie(w) : null;
  const btc = przeglad.ok ? przeglad.data.items.find((i) => i.asset.symbol === "BTC") : undefined;

  // wiatr sceny = ryzyko z aktualnej oceny BTC (ta sama ocena co na stronie aktywa)
  const ocena = btc ? await pobierzOcene(btc.asset.id) : null;
  const aktualna = ocena?.ok && czyAktualna(ocena.data.as_of, teraz) ? ocena.data : null;
  const ostatniaSwieca = p?.ostatniaSwieca ?? null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, strefa);
  const ryzykoBtc = aktualna?.risk.level ?? null;
  // grań rynku: pary z danymi o zmianie 24 h, od największego wzrostu (jak „Grań rynku”)
  const gran = kolejnoscGrani(w);
  const mapa = gran.flatMap(({ id, symbol, zmiana: ruch, wyszarzony }) =>
    ruch === null || wyszarzony ? [] : [{ id, symbol, ...zmiana(ruch) }],
  );
  const zOcena = p ? p.pary - p.bezOceny : 0;
  // światło tła = stan rynku BTC z aktualnej oceny (scena bez opisu słowami, ADR-0010 „Zmiany”)
  const rezimBtc = p?.rezimBtc ?? null;

  const panorama = (
    <div data-widok="rynek" className="kino-tresc">
      <header className="kino-tytul kino-tytul--scena">
        <Pokoj typ="rynek" />
        <p className="kino-kicker">Kryptowaluty w parach z USDT</p>
        <h1 className="kino-h1">Przegląd rynku</h1>
        {p ? (
          <>
            <div className="wynik-siatka wynik-rynek" data-testid="zdanie-odpowiedz">
              {zdaniaRynku(p, p.rezimBtc ? rezim(p.rezimBtc) : null).map((z, i) => {
                const kierunek = p.rosnace + p.spadajace + p.bezZmiany > 0;
                const ruch = kierunek && i === 0;
                const ryzyko = zOcena > 0 && i === (kierunek ? 1 : 0);
                return (
                  <Karta
                    key={z}
                    ikona={ruch ? "rynek" : ryzyko ? "skaner" : "sygnaly"}
                    tytul={ruch ? "Kierunek · 24 h" : ryzyko ? "Ryzyko" : "Bitcoin"}
                  >
                    {z}{" "}
                    {ruch ? (
                      <Pasek proporcje={[p.rosnace, 0, p.spadajace, p.bezZmiany]} />
                    ) : ryzyko ? (
                      <Pasek
                        proporcje={[p.ryzyko.niskie, p.ryzyko.podwyższone, p.ryzyko.wysokie, 0]}
                      />
                    ) : null}
                  </Karta>
                );
              })}
            </div>
            <p className="kino-drugorzedny">
              Dane na{" "}
              {ostatniaSwieca
                ? `${czas(koniecSwiecy(ostatniaSwieca), strefa)} (ostatnia pełna godzina, ${godzina(ostatniaSwieca, strefa)}–${godzina(koniecSwiecy(ostatniaSwieca), strefa)})`
                : "czas nieznany"}
            </p>
          </>
        ) : null}
      </header>
      {!przeglad.ok ? (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={przeglad.blad} sekcja="Dane rynkowe" />
        </div>
      ) : !p ? (
        <div className="kino-panel" data-kino-panel>
          <StanBrakDanych
            tytul="Brak danych rynkowych"
            powod="Ostatnie pobranie nie powiodło się albo trwa uzupełnianie historii."
          />
        </div>
      ) : (
        <>
          <div className="bilans-rynku">
            {mapa.length > 0 ? (
              <div className="mapa-zmian">
                <p>Zmiana ceny w 24 h</p>
                <div className="mapa-zmian__pola">
                  {mapa.map((para) => (
                    <Link
                      key={para.id}
                      aria-label={`Zmiana ${para.symbol} ${para.tekst}`}
                      href={`/aktywa/${para.id}`}
                      prefetch={false}
                      className={`pole-zmiany pole-zmiany--${para.kierunek}`}
                    >
                      <strong>{para.symbol}</strong>
                      <span>{para.tekst}</span>
                    </Link>
                  ))}
                </div>
              </div>
            ) : null}
            <section className="kino-statystyki" aria-label="Podsumowanie rynku">
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-rezim">
                <p className="kino-stat__etykieta">
                  Stan rynku (BTC){" "}
                  <Podpowiedz tresc="Stan rynku rozpoznany przez model dla BTC: trend wzrostowy, trend spadkowy, ruch boczny, wysoka albo skrajna zmienność. To stan modelu statystycznego bez sprawdzonej trafności." />
                </p>
                {p.rezimBtc ? (
                  <p className="kino-stat__wartosc kino-stat__wartosc--slowo">
                    {rezim(p.rezimBtc)}
                  </p>
                ) : (
                  <p className="kino-stat__brak">
                    {p.rezimBtcZnany ? "model nie rozpoznał stanu" : "brak aktualnej oceny BTC"}
                  </p>
                )}
              </div>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-ryzyko">
                <p className="kino-stat__etykieta">
                  Ryzyko (liczba par){" "}
                  <Podpowiedz tresc="Ocena ryzyka każdej pary na najbliższe 24 h: niskie, podwyższone albo wysokie. Bierze pod uwagę wahania ceny, możliwą stratę i niezgodę modeli." />
                </p>
                {zOcena === 0 ? (
                  <p className="kino-stat__brak">brak aktualnych ocen</p>
                ) : (
                  <dl className="licznik kino-licznik">
                    <div>
                      <dt>
                        <span
                          className="znacznik-ryzyka znacznik-ryzyka--niskie"
                          aria-hidden="true"
                        />
                        niskie
                      </dt>
                      <dd className="liczby">{p.ryzyko.niskie}</dd>
                    </div>
                    <div>
                      <dt>
                        <span
                          className="znacznik-ryzyka znacznik-ryzyka--podwyzszone"
                          aria-hidden="true"
                        />
                        podwyższone
                      </dt>
                      <dd className="liczby">{p.ryzyko.podwyższone}</dd>
                    </div>
                    <div>
                      <dt>
                        <span
                          className="znacznik-ryzyka znacznik-ryzyka--wysokie"
                          aria-hidden="true"
                        />
                        wysokie
                      </dt>
                      <dd className="liczby">{p.ryzyko.wysokie}</dd>
                    </div>
                  </dl>
                )}
                <Pasek
                  proporcje={[p.ryzyko.niskie, p.ryzyko.podwyższone, p.ryzyko.wysokie, p.bezOceny]}
                />
                {p.bezOceny > 0 && zOcena > 0 ? (
                  <p className="kino-stat__dopisek">bez aktualnej oceny: {p.bezOceny}</p>
                ) : null}
              </div>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-kierunek">
                <p className="kino-stat__etykieta">Rosnące i spadające (ostatnie 24 h)</p>
                <dl className="licznik kino-licznik">
                  <div>
                    <dt className="kierunek-wzrost">▲ rosnące</dt>
                    <dd className="liczby">{p.rosnace}</dd>
                  </div>
                  <div>
                    <dt className="kierunek-spadek">▼ spadające</dt>
                    <dd className="liczby">{p.spadajace}</dd>
                  </div>
                  <div>
                    <dt className="kierunek-neutralny">■ bez zmiany</dt>
                    <dd className="liczby">{p.bezZmiany}</dd>
                  </div>
                </dl>
                <Pasek proporcje={[p.rosnace, 0, p.spadajace, p.bezZmiany + p.bezDanychZmiany]} />
                {p.bezDanychZmiany > 0 ? (
                  <p className="kino-stat__dopisek">brak danych o zmianie: {p.bezDanychZmiany}</p>
                ) : null}
              </div>
              <div className="kino-panel kino-stat" data-kino-panel data-testid="karta-jakosc">
                <p className="kino-stat__etykieta">
                  Aktualne dane{" "}
                  <Podpowiedz tresc="Liczba par, dla których ostatnie ceny z giełd przeszły kontrole jakości i są aktualne." />
                </p>
                <p className="kino-stat__wartosc liczby">
                  {p.daneAktualne}
                  <span className="kino-stat__z">/{p.pary}</span>
                </p>
                <p className="kino-stat__dopisek">par z danymi aktualnymi</p>
                <Pasek proporcje={[p.daneAktualne, 0, 0, p.pary - p.daneAktualne]} />
              </div>
            </section>
          </div>
          {gran.length > 0 ? (
            <section
              className="kino-panel kino-panel--gran"
              data-kino-panel
              aria-label="Zmiana ceny w ostatnich 24 h"
            >
              <GranZmian pary={gran} bezDanych={w.length - gran.length} />
            </section>
          ) : null}
          <section className="kino-panel kino-panel--tabela" data-kino-panel aria-label="Pary">
            {/* klucz: nowa fraza z wyszukiwarki w nagłówku (ta sama zakładka, bez przeładowania)
                ustawia filtr tabeli od nowa */}
            <TabelaPrzegladu
              key={fraza}
              wiersze={w}
              szukaj={fraza}
              sygnaly={sygnaly}
              testowe={testowe}
            />
          </section>
        </>
      )}
    </div>
  );

  return (
    <>
      {panorama}
      {/* znacznik pogody dla kino.css (światło tła Panoramy); bez oceny BTC brak znacznika */}
      {rezimBtc ? <span data-kino-pogoda={rezimBtc} hidden /> : null}
      <MiejsceSceny
        miejsce="panorama"
        dane={{
          ryzyko: ryzykoBtc,
          stozek: null,
          czasDanych,
          gran: gran.length > 0 ? { zmiany: gran.map((x) => x.zmiana as number) } : null,
        }}
      />
    </>
  );
}

// Te same liczby są dostępne tekstowo w każdej karcie.
function Pasek({ proporcje }: { proporcje: [number, number, number, number] }) {
  const [dobre, ostrzezenia, slabe, pozostale] = proporcje;
  return (
    <span className="udzialy" aria-hidden="true">
      <i style={{ flexGrow: dobre }} />
      <i style={{ flexGrow: ostrzezenia }} />
      <i style={{ flexGrow: slabe }} />
      <i style={{ flexGrow: pozostale }} />
    </span>
  );
}
