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
import { podsumowanie, wiersze } from "@/lib/przeglad";
import { pobierzUzytkownika } from "@/lib/sesja";
import { strefaZadania } from "@/lib/strefa-serwer";
import { swieceRosnaco } from "@/lib/wykresy";

// Stół reliefowy = Laboratorium w kinowym frontendzie (wizja „Grań”,
// docs/frontend-kinowy/wizja.md). Formularz, akcja serwera i wyniki te same co
// w dotychczasowym Laboratorium; teren stołu przed testem z dziennych zamknięć domyślnego aktywa.
// Generator „Strategia opisana słowami” (rozszerzenie 07.12.2026) ten sam co na `main`, pod
// stołem, w osobnym panelu; jego wynik nie przebudowuje stołu (stół pokazuje test formularza).
export const metadata: Metadata = { title: "Laboratorium strategii" };

export default async function StolReliefowyStrona() {
  const teraz = new Date();
  const [aktywa, przeglad] = await Promise.all([pobierzAktywa(), pobierzPrzeglad()]);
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
  const czasDanych = czasDanychNaglowka(ostatniaSwieca, await strefaZadania());
  const dostepne = logowanieDostepne();
  const uzytkownik = dostepne ? await pobierzUzytkownika() : null;

  return (
    <div data-widok="laboratorium" className="kino-tresc">
      <header className="kino-tytul">
        <Pokoj typ="laboratorium" />
        <p className="kino-kicker">Test strategii na historii cen</p>
        <h1 className="kino-h1">Laboratorium strategii</h1>
        <div className="wynik-siatka wynik-kroki">
          <Karta ikona="aktywo" tytul="Wybierz aktywo">
            {aktywa.ok ? (
              <>
                Dostępne aktywa <b className="liczby">{lista.length}</b>
              </>
            ) : null}
          </Karta>
          <Karta ikona="laboratorium" tytul="Ustaw strategię">
            Okres testu i parametry
          </Karta>
          <Karta ikona="metody" tytul="Porównaj wyniki">
            Strategia i kupno po kosztach
          </Karta>
        </div>
        <p className="kino-drugorzedny">
          Tu widać, ile zarobiłaby albo straciła prosta strategia na prawdziwych cenach z
          przeszłości, po kosztach giełdy, w porównaniu z samym posiadaniem aktywa.
        </p>
        <p className="kino-drugorzedny">Wynik z przeszłości nie mówi, co stanie się dalej.</p>
        {uzytkownik !== null ? (
          <p data-testid="link-generatora">
            <a href="#generator-tytul">Wolisz opisać strategię słowami? Przejdź do generatora ↓</a>
          </p>
        ) : null}
      </header>
      {!aktywa.ok ? (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={aktywa.blad} sekcja="Lista aktywów" />
          <MiejsceSceny miejsce="laboratorium" dane={bezDanych(czasDanych)} />
        </div>
      ) : btc === undefined ? (
        <div className="kino-panel" data-kino-panel>
          <StanBrakDanych powod="Lista aktywów jest pusta, więc test nie ma na czym działać." />
          <MiejsceSceny miejsce="laboratorium" dane={bezDanych(czasDanych)} />
        </div>
      ) : (
        <StolReliefowy
          aktywa={lista}
          poczatkowe={domyslne(btc.id, teraz)}
          teren={teren}
          czasDanych={czasDanych}
          konto={!dostepne ? null : uzytkownik === null ? "niezalogowany" : "zalogowany"}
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
            Strategia opisana słowami
          </h2>
          <p>
            Wystarczy jedno zdanie, np. „ETH, średnie 20 i 50 godzin, ochrona strat 5%”. Pokażemy
            ustawienia testu do sprawdzenia; test ruszy dopiero, gdy je potwierdzisz.
          </p>
        </div>
        {!dostepne ? (
          <div className="stan stan--pusty" data-stan="logowanie-wylaczone">
            <p>
              Opis słowami wymaga konta, a logowanie jest wyłączone na tym serwerze (brak
              konfiguracji klienta Google i poczty). Formularz wyżej działa bez konta.
            </p>
          </div>
        ) : uzytkownik === null ? (
          <div className="stan stan--pusty" data-stan="niezalogowany">
            <p>
              Opis słowami jest dostępny po zalogowaniu (limit liczony na konto).{" "}
              <Link href="/konto">Logowanie i nowe konto</Link>
            </p>
          </div>
        ) : !aktywa.ok || lista.length === 0 ? null : (
          <GeneratorStrategii aktywa={lista} />
        )}
      </section>
    </div>
  );
}

function bezDanych(czasDanych: string | null) {
  return { ryzyko: null, stozek: null, czasDanych, relief: null };
}
