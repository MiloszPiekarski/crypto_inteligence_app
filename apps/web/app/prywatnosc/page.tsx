import type { Metadata } from "next";
import Link from "next/link";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Spis } from "@/components/kino/Spis";
import { Tabela } from "@/components/kino/Tabela";
import { Karta } from "@/components/kino/Wskazniki";
import { czasDanychSceny } from "@/lib/kino/czas";
import { strefaZadania } from "@/lib/strefa-serwer";

// Polityka prywatności (roadmapa: tabela „Kolejność prac” wiersz 11, E6 „Rozszerzenie
// 07.12.2026” pkt 4, E12c pkt 2; audyt końcowy rozszerzenia 09.12.2026, K1). Zakładka sceny
// jak Konto (przygaszona Panorama, same panele; `lib/kino/trasy.ts`), odnośnik w stopce sceny,
// przy rejestracji i w sekcji „Dane” konta. Treść opisuje stan kodu i wdrożenia staging:
// ADR-0004 „Zmiany” (konta, limity, usunięcie), ADR-0009 pkt 10 (LLM), runbooki kopii.
export const metadata: Metadata = { title: "Polityka prywatności" };

const AKTUALIZACJA = "12 grudnia 2026";

export default async function Prywatnosc() {
  const czasDanych = await czasDanychSceny(await strefaZadania());
  return (
    <div data-widok="prywatnosc" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj typ="prywatnosc" />
        <p className="kino-kicker">Konto · Prywatność</p>
        <h1 className="kino-h1">Polityka prywatności</h1>
        <p className="kino-drugorzedny">
          Jakie dane zbiera GoatCash, po co, gdzie i jak długo są przechowywane, oraz jak je pobrać
          i usunąć. Stan na {AKTUALIZACJA}.
        </p>
      </header>
      <Spis
        sekcje={[
          ["pr-skrot", "W skrócie"],
          ["pr-administrator", "Administrator"],
          ["pr-dane", "Dane"],
          ["pr-ai", "AI"],
          ["pr-odbiorcy", "Odbiorcy"],
          ["pr-przegladarka", "Przeglądarka"],
          ["pr-prawa", "Prawa"],
        ]}
      />

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-skrot"
      >
        <h2 id="pr-skrot">W skrócie</h2>
        <div className="wynik-siatka wynik-prawa">
          <Karta ikona="rynek" tytul="Bez konta">
            Przegląd rynku, strony aktywów, laboratorium i metody działają bez konta i bez zbierania
            danych osobowych.
          </Karta>
          <Karta ikona="aktywo" tytul="Co zapisuje konto">
            Konto jest potrzebne tylko do funkcji AI (czat z pytaniami o rynek i opis strategii
            słowami). Przechowuje adres e-mail, nazwę, sesje logowania, obserwowane aktywa i
            zapisane strategie.
          </Karta>
          <Karta ikona="mozg" tytul="Dostęp modelu AI">
            Model językowy nie dostaje adresu e-mail, nazwy ani identyfikatora konta. Pytania z
            czatu nie są zapisywane w bazie.
          </Karta>
          <Karta ikona="skaner" tytul="Kontrola nad danymi">
            Bez reklam, bez analityki i bez przekazywania danych reklamodawcom. Kopię danych konta
            można pobrać, a konto usunąć w każdej chwili w zakładce „Moje konto”.
          </Karta>
        </div>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-administrator"
      >
        <h2 id="pr-administrator">Kto przetwarza dane</h2>
        <p>
          GoatCash to darmowy projekt open source (praca inżynierska, Politechnika Krakowska).
          Administratorem danych jest autor projektu. Pytania i wnioski dotyczące danych przyjmujemy
          przez zgłoszenie w{" "}
          <a href="https://github.com/MiloszPiekarski/crypto_inteligence_app" rel="noreferrer">
            repozytorium projektu
          </a>
          . Zgłoszenie nie wymaga danych konta: odpowiedź wskazuje sposób kontaktu bez publikowania
          adresu.
        </p>
      </section>

      {/* na wąskim ekranie (iPhone) tabela przewija panel w poziomie: obszar przyjmuje fokus
          z klawiatury (axe scrollable-region-focusable, WebKit w G12, E12-8) */}
      {/* biome-ignore-start lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
      <section
        className="kino-panel kino-panel--czytanie kino-panel--tabela stos"
        data-kino-panel
        aria-labelledby="pr-dane"
        tabIndex={0}
      >
        {/* biome-ignore-end lint/a11y/noNoninteractiveTabindex: przewijany obszar */}
        <h2 id="pr-dane">Jakie dane, po co i jak długo</h2>
        <Tabela data-testid="tabela-danych">
          <caption className="drugorzedny">Dane osobowe w GoatCash</caption>
          <thead>
            <tr>
              <th scope="col">Dane</th>
              <th scope="col">Po co</th>
              <th scope="col">Jak długo</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Adres e-mail, nazwa, skrót hasła (scrypt), zdjęcie z profilu Google</td>
              <td>Logowanie i rozpoznanie konta</td>
              <td>Do usunięcia konta</td>
            </tr>
            <tr>
              <td>Połączone konto Google (identyfikator Google)</td>
              <td>Logowanie przez Google</td>
              <td>Do odłączenia Google albo usunięcia konta</td>
            </tr>
            <tr>
              <td>Sesje: adres IP, opis przeglądarki, czas logowania</td>
              <td>Utrzymanie zalogowania, lista urządzeń w „Moje konto”</td>
              <td>
                Do wylogowania albo 7 dni bez użycia; wygasły wpis znika przy najbliższym logowaniu
                na serwerze
              </td>
            </tr>
            <tr>
              <td>Obserwowane aktywa, zapisane strategie (także na koncie papierowym)</td>
              <td>Funkcje konta</td>
              <td>Do usunięcia przez użytkownika albo usunięcia konta</td>
            </tr>
            <tr>
              <td>Linki z wiadomości (potwierdzenie adresu, nowe hasło)</td>
              <td>Potwierdzenie, że adres jest użytkownika</td>
              <td>Godzina</td>
            </tr>
            <tr>
              <td>Liczniki limitów (skróty adresu IP i identyfikatora konta)</td>
              <td>Ochrona przed nadużyciami i kosztem modelu językowego</td>
              <td>Najdłużej dobę, także po usunięciu konta</td>
            </tr>
            <tr>
              <td>Logi techniczne (błędy, czasy odpowiedzi)</td>
              <td>Działanie i bezpieczeństwo serwera</td>
              <td>Na serwerze do rotacji plików, w Grafana Cloud 14 dni</td>
            </tr>
            <tr>
              <td>Kopie zapasowe bazy (szyfrowane)</td>
              <td>Odtworzenie po awarii</td>
              <td>30 dni, także dla danych usuniętego konta</td>
            </tr>
          </tbody>
        </Tabela>
        <p className="drugorzedny">
          Podstawą przetwarzania jest umowa o świadczenie usługi konta (art. 6 ust. 1 lit. b RODO),
          a dla limitów, logów i kopii prawnie uzasadniony interes w bezpieczeństwie usługi (art. 6
          ust. 1 lit. f). Bez konta panel nie zapisuje danych osobowych; logi techniczne nie
          zawierają haseł ani treści pytań z czatu.
        </p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-ai"
      >
        <h2 id="pr-ai">Funkcje AI i model językowy</h2>
        <p>
          Czat z pytaniami o rynek i opis strategii słowami wysyłają do dostawcy modelu językowego
          (Anthropic, USA) tylko treść pytania albo opisu oraz dane rynkowe z GoatCash, bez adresu
          e-mail, nazwy i identyfikatora konta. Dlatego w pytaniach lepiej nie wpisywać danych
          osobowych. Dostawca przetwarza zapytania według swoich warunków dla API. Treść pytań i
          odpowiedzi nie jest zapisywana w bazie GoatCash; zapisujemy tylko liczniki limitów i koszt
          zapytań.
        </p>
        <p>
          Opisy rynku (narracje) i „Adwokat diabła” powstają z danych rynkowych i nie dotyczą
          użytkowników.
        </p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-odbiorcy"
      >
        <h2 id="pr-odbiorcy">Kto jeszcze widzi dane</h2>
        <ul className="lista">
          <li>
            <strong>Oracle Cloud</strong> (serwer w Amsterdamie): baza danych i aplikacja.
          </li>
          <li>
            <strong>Cloudflare</strong>: sieć, certyfikaty, ochrona przed atakami, przechowywanie
            szyfrowanych kopii zapasowych (R2).
          </li>
          <li>
            <strong>Google</strong>: tylko przy logowaniu przez Google (adres, nazwa, zdjęcie z
            profilu).
          </li>
          <li>
            <strong>Resend</strong>: wysyłka wiadomości z linkami (adres e-mail odbiorcy i treść
            wiadomości).
          </li>
          <li>
            <strong>Anthropic</strong>: treść pytań do czatu i opisów strategii, bez danych konta.
          </li>
          <li>
            <strong>Grafana Cloud</strong>: logi techniczne i metryki serwera.
          </li>
        </ul>
        <p className="drugorzedny">
          Część z tych firm działa poza Europejskim Obszarem Gospodarczym (USA); przekazanie opiera
          się na mechanizmach z ich warunków (standardowe klauzule umowne albo EU-US Data Privacy
          Framework).
        </p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-przegladarka"
      >
        <h2 id="pr-przegladarka">Ciasteczka i pamięć przeglądarki</h2>
        <ul className="lista" data-testid="lista-ciasteczek">
          <li>
            Ciasteczko sesji <code>better-auth.session_token</code> (tylko po zalogowaniu):
            niezbędne do zalogowania, niedostępne dla skryptów strony.
          </li>
          <li>
            Ciasteczko <code>better-auth.state</code> (tylko w czasie logowania kontem Google albo
            łączenia konta z Google, najwyżej 5 minut): losowa wartość, która chroni powrót od
            Google przed podszyciem.
          </li>
          <li>
            Ciasteczko <code>porada</code> (do końca sesji przeglądarki): zapamiętuje zwinięcie
            baneru z zastrzeżeniem; pełny tekst zastrzeżenia zostaje w stopce.
          </li>
          <li>
            Ciasteczko <code>strefa</code>: strefa czasu przeglądarki, żeby godziny na stronie były
            lokalne (rok).
          </li>
          <li>
            Ciasteczko <code>gc_kapital</code> (tylko po zapisaniu w „Moim koncie”, rok): kapitał i
            ryzyko na transakcję, z których plan transakcji liczy ilość waluty; bez konta i bez
            zapisu na serwerze.
          </li>
          <li>Pamięć przeglądarki: ustawienie przełącznika animacji.</li>
        </ul>
        <p className="drugorzedny">
          Na stronie z szyfrowanym połączeniem nazwy ciasteczek logowania mają przedrostek{" "}
          <code>__Secure-</code>, który przeglądarka sprawdza.
        </p>
        <p className="drugorzedny">
          Wszystkie są niezbędne do działania strony; GoatCash nie używa ciasteczek reklamowych ani
          analitycznych.
        </p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-prawa"
      >
        <h2 id="pr-prawa">Prawa użytkownika</h2>
        <ul className="lista">
          <li>
            <strong>Dostęp i przeniesienie:</strong> „Moje konto” → „Dane” → pobranie pliku JSON z
            danymi konta: profil (ze zdjęciem z Google, gdy jest), sposoby logowania (z
            identyfikatorem konta Google), sesje z adresem IP i pełnym opisem przeglądarki (bez
            tokenów), obserwowane aktywa i strategie. Ustawienia języka i strefy w bazie to wartości
            domyślne, wspólne dla wszystkich kont, więc w pliku ich nie ma.
          </li>
          <li>
            <strong>Sprostowanie:</strong> zmiana nazwy i adresu e-mail w „Moje konto” → „Profil”.
          </li>
          <li>
            <strong>Usunięcie:</strong> „Moje konto” → „Profil” → usunięcie konta. Dane konta
            znikają z bazy od razu; z szyfrowanych kopii zapasowych po 30 dniach.
          </li>
          <li>
            <strong>Sprzeciw i ograniczenie:</strong> zgłoszenie w repozytorium projektu (sekcja
            „Kto przetwarza dane”).
          </li>
          <li>
            <strong>Skarga:</strong> do Prezesa Urzędu Ochrony Danych Osobowych (uodo.gov.pl).
          </li>
        </ul>
        <p>
          <Link href="/konto" className="przycisk">
            Moje konto
          </Link>
        </p>
      </section>

      <MiejsceSceny miejsce="konto" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
