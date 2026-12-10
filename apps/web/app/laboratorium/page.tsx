import type { Metadata } from "next";
import Link from "next/link";
import { GeneratorStrategii } from "@/components/GeneratorStrategii";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { StolReliefowy, type TerenStartowy } from "@/components/kino/StolReliefowy";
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
export const metadata: Metadata = { title: "Laboratorium" };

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
    <div className="kino-tresc">
      <header className="kino-tytul">
        <p className="kino-kicker">Stół reliefowy · Laboratorium</p>
        <h1 className="kino-h1">Laboratorium: test strategii na historii</h1>
        <p className="kino-drugorzedny">
          Tu widać, jak prosta strategia zachowywałaby się w przeszłości. Wynik historyczny nie
          przesądza o przyszłych wynikach.
        </p>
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
            Opis jednym zdaniem zamienia się w konfigurację testu do sprawdzenia; test rusza dopiero
            po potwierdzeniu podglądu.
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
