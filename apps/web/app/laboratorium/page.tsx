import type { Metadata } from "next";
import Link from "next/link";
import { GeneratorStrategii } from "@/components/GeneratorStrategii";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { StolReliefowy, type TerenStartowy } from "@/components/kino/StolReliefowy";
import { Karta } from "@/components/kino/Wskazniki";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { pobierzAktywa, pobierzPrzeglad, pobierzSwiece } from "@/lib/api";
import { logowanieDostepne } from "@/lib/auth";
import { czasDanych as czasDanychNaglowka } from "@/lib/kino/czas";
import { domyslne } from "@/lib/laboratorium";
import { napisyLaboratorium } from "@/lib/napisy-laboratorium";
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { pobierzUzytkownika } from "@/lib/sesja";
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";
import { swieceRosnaco } from "@/lib/wykresy";

// Stół reliefowy = Laboratorium w kinowym frontendzie (wizja „Grań”,
// docs/frontend-kinowy/wizja.md). Formularz, akcja serwera i wyniki te same co
// w dotychczasowym Laboratorium; teren stołu przed testem z dziennych zamknięć domyślnego aktywa.
// Generator „Strategia opisana słowami” (rozszerzenie 07.12.2026) ten sam co na `main`, pod
// stołem, w osobnym panelu; jego wynik nie przebudowuje stołu (stół pokazuje test formularza).
export async function generateMetadata(): Promise<Metadata> {
  const { s } = await slownik();
  return { title: s.laboratorium.tytul };
}

export default async function StolReliefowyStrona() {
  const teraz = new Date();
  const [aktywa, przeglad, { jezyk, s }] = await Promise.all([
    pobierzAktywa(),
    pobierzPrzeglad(),
    slownik(),
  ]);
  const t = s.laboratorium;
  const napisy = napisyLaboratorium(s);
  const lista = aktywa.ok
    ? [...aktywa.data.items].sort((a, b) => a.symbol.localeCompare(b.symbol))
    : [];
  const btc = lista.find((a) => a.symbol === "BTC") ?? lista[0];
  const swiece = btc ? await pobierzSwiece(btc.id, "1d") : null;
  const rosnaco = swiece?.ok ? swieceRosnaco(swiece.data.items) : [];
  const teren: TerenStartowy | null =
    btc && rosnaco.length >= 2
      ? {
          symbol: btc.symbol,
          zamkniecia: rosnaco.map((s) => s.close),
          od: new Date(rosnaco[0]?.ts ?? 0).toISOString(),
          do: new Date(rosnaco.at(-1)?.ts ?? 0).toISOString(),
        }
      : null;
  const w = przeglad.ok ? wiersze(przeglad.data.items, teraz) : [];
  const ostatniaSwieca = w.length > 0 ? podsumowanie(w).ostatniaSwieca : null;
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, await strefaZadania(), jezyk);
  const dostepne = logowanieDostepne();
  const uzytkownik = dostepne ? await pobierzUzytkownika() : null;

  return (
    <div data-widok="laboratorium" className="kino-tresc">
      <header className="kino-tytul">
        <Pokoj
          typ="laboratorium"
          napisy={{
            planBiura: s.rama.planBiura,
            doTresci: s.rama.doTresci,
            ilustracja: s.rama.ilustracja,
            sale: s.rama.sale,
          }}
        />
        <p className="kino-kicker">{t.kicker}</p>
        <h1 className="kino-h1">{t.tytul}</h1>
        <div className="wynik-siatka wynik-kroki">
          <Karta ikona="aktywo" tytul={t.kartaAktywo}>
            {aktywa.ok ? (
              <>
                {t.dostepne} <b className="liczby">{lista.length}</b>
              </>
            ) : null}
          </Karta>
          <Karta ikona="laboratorium" tytul={t.kartaStrategia}>
            {t.kartaStrategiaOpis}
          </Karta>
          <Karta ikona="metody" tytul={t.kartaPorownaj}>
            {t.kartaPorownajOpis}
          </Karta>
        </div>
        <p className="kino-drugorzedny">{t.opis}</p>
        <p className="kino-drugorzedny">{t.przeszlosc}</p>
        {uzytkownik !== null ? (
          <p data-testid="link-generatora">
            <a href="#generator-tytul">{t.linkGeneratora}</a>
          </p>
        ) : null}
      </header>
      {!aktywa.ok ? (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={aktywa.blad} sekcja={t.sekcjaListy} />
          <MiejsceSceny miejsce="laboratorium" dane={bezDanych(czasDanych)} />
        </div>
      ) : btc === undefined ? (
        <div className="kino-panel" data-kino-panel>
          <StanBrakDanych
            tytul={s.stany.brakDanych}
            powod={t.pustaLista}
            napisOstatnie={s.stany.ostatnie}
          />
          <MiejsceSceny miejsce="laboratorium" dane={bezDanych(czasDanych)} />
        </div>
      ) : (
        <StolReliefowy
          aktywa={lista}
          poczatkowe={domyslne(btc.id, teraz)}
          teren={teren}
          czasDanych={czasDanych}
          konto={!dostepne ? null : uzytkownik === null ? "niezalogowany" : "zalogowany"}
          napisy={napisy}
        />
      )}
      <section
        className="kino-panel stos"
        data-kino-panel
        aria-labelledby="generator-tytul"
        data-testid="sekcja-generatora"
      >
        <div className="stos-maly">
          <h2 id="generator-tytul" className="kino-h3">
            {t.generatorTytul}
          </h2>
          <p>{t.generatorOpis}</p>
        </div>
        {!dostepne ? (
          <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
            <p>{t.bezLogowania}</p>
          </div>
        ) : uzytkownik === null ? (
          <div className="stan stan--pusty" data-stan="niezalogowany">
            <p>
              {t.niezalogowany} <Link href="/konto">{t.logowanie}</Link>
            </p>
          </div>
        ) : !aktywa.ok || lista.length === 0 ? null : (
          <GeneratorStrategii aktywa={lista} napisy={napisy} />
        )}
      </section>
    </div>
  );
}

function bezDanych(czasDanych: string | null) {
  return { ryzyko: null, stozek: null, czasDanych, relief: null };
}
