import Link from "next/link";
import { usunPasskey, wylaczTotp } from "@/app/konto/drugi-skladnik-akcje";
import {
  odlaczGoogle,
  polaczGoogle,
  ustawHaslo,
  wylogujInne,
  wylogujSesje,
  zmienEmail,
  zmienHaslo,
  zmienNazwe,
} from "@/app/konto/konto-akcje";
import { usunStrategie } from "@/app/konto/strategie-akcje";
import { FormularzKonta, Pole } from "@/components/FormularzKonta";
import { NowyPasskey, WlaczenieTotp } from "@/components/konto/DrugiSkladnik";
import { KontoPapierowe } from "@/components/konto/KontoPapierowe";
import { UstawieniaProfilu, WierszeProfilu } from "@/components/konto/Ustawienia";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import { UsunKonto } from "@/components/UsunKonto";
import { pobierzAktywa, pobierzObserwowane, pobierzStrategie, type Wynik } from "@/lib/api";
import { HASLO_MAX, HASLO_MIN, SWIEZA_SESJA_MIN } from "@/lib/auth";
import { czas, data } from "@/lib/format";
import type { Konto } from "@/lib/konto";
import { NAZWA_STRATEGII } from "@/lib/laboratorium";
import { daneDlaApi } from "@/lib/sesja";
import type { Me } from "@/lib/typy";

/** Sekcje „Moje konto” (strona `/konto`, ADR-0004 „Zmiany” 08.12.2026). Komponenty serwera
 * z klasami panelu; formularze to `FormularzKonta` z akcjami z `app/konto/konto-akcje.ts`. */

const OPIS_HASLA = `Od ${HASLO_MIN} do ${HASLO_MAX} znaków; bez haseł z list wycieków.`;
const SWIEZE = `Dodanie sposobu logowania wymaga logowania z ostatnich ${SWIEZA_SESJA_MIN} minut; o zmianie informuje wiadomość na adres konta.`;

/** Ponowne potwierdzenie przed dodaniem sposobu logowania (`lib/potwierdzenie.ts`; audyt
 * 19.12.2026, A2): konto z hasłem podaje hasło, konto bez hasła z TOTP kod z aplikacji, konto
 * bez obu nie ma pola (wystarcza świeża sesja). Rodzaj sprawdza też serwer. */
function PolePotwierdzenia({
  formularz,
  haslo,
  totp,
}: {
  formularz: string;
  haslo: boolean;
  totp: boolean;
}) {
  if (haslo)
    return (
      <Pole
        formularz={formularz}
        nazwa="potwierdzenie-haslo"
        etykieta="Obecne hasło (potwierdzenie)"
        typ="password"
        autouzupelnianie="current-password"
        maks={HASLO_MAX}
      />
    );
  if (totp)
    return (
      <Pole
        formularz={formularz}
        nazwa="potwierdzenie-kod"
        etykieta="Kod z aplikacji uwierzytelniającej (potwierdzenie)"
        autouzupelnianie="one-time-code"
        min={6}
        maks={6}
      />
    );
  return null;
}

function PolaNowegoHasla({ formularz }: { formularz: string }) {
  return (
    <>
      <Pole
        formularz={formularz}
        nazwa="haslo"
        etykieta="Nowe hasło"
        typ="password"
        autouzupelnianie="new-password"
        min={HASLO_MIN}
        maks={HASLO_MAX}
        opis={OPIS_HASLA}
      />
      <Pole
        formularz={formularz}
        nazwa="haslo-powtorzone"
        etykieta="Nowe hasło jeszcze raz"
        typ="password"
        autouzupelnianie="new-password"
        min={HASLO_MIN}
        maks={HASLO_MAX}
      />
    </>
  );
}

export function SekcjaProfil({
  konto,
  strefa,
  email,
  profil,
}: {
  konto: Konto;
  strefa: string;
  email: boolean;
  /** profil z API (`GET /v1/me`); null bez tokena do API */
  profil: Wynik<Me> | null;
}) {
  const sposoby = [konto.haslo ? "e-mail i hasło" : null, konto.google ? "Google" : null]
    .filter(Boolean)
    .join(", ");
  return (
    <div className="stos" data-sekcja="profil">
      <dl className="dane-konta" data-testid="ustawienia-profilu">
        <dt>Nazwa</dt>
        <dd>{konto.nazwa}</dd>
        <dt>E-mail</dt>
        <dd>
          {konto.email}{" "}
          <span className="drugorzedny">
            ({konto.potwierdzony ? "potwierdzony" : "niepotwierdzony"})
          </span>
        </dd>
        <dt>Konto od</dt>
        <dd>{data(konto.od, strefa)}</dd>
        <dt>Logowanie</dt>
        <dd>{sposoby || "brak"}</dd>
        {profil?.ok ? <WierszeProfilu p={profil.data} /> : null}
      </dl>

      <h3>Ustawienia profilu</h3>
      <UstawieniaProfilu profil={profil} />

      <h3>Zmiana nazwy</h3>
      <FormularzKonta akcja={zmienNazwe} etykieta="Zmiana nazwy" przycisk="Zapisz nazwę">
        <Pole
          formularz="profil"
          nazwa="nazwa"
          etykieta="Nazwa"
          autouzupelnianie="name"
          wartosc={konto.nazwa}
          maks={100}
        />
      </FormularzKonta>

      {email ? (
        <>
          <h3>Zmiana adresu e-mail</h3>
          <FormularzKonta
            akcja={zmienEmail}
            etykieta="Zmiana adresu e-mail"
            przycisk="Zmień adres"
            testId="zmiana-adresu"
          >
            <p className="drugorzedny">
              Zmiana wymaga potwierdzenia linkiem z obecnego adresu, a potem z nowego; do tego czasu
              konto używa obecnego adresu.
            </p>
            <Pole
              formularz="profil"
              nazwa="email"
              etykieta="Nowy adres e-mail"
              typ="email"
              autouzupelnianie="email"
              maks={254}
            />
          </FormularzKonta>
        </>
      ) : null}

      <div className="kino-strefa-usuwania stos-maly">
        <h3>Usunięcie konta</h3>
        <UsunKonto />
      </div>
    </div>
  );
}

export function SekcjaBezpieczenstwo({
  konto,
  strefa,
  email,
  google,
}: {
  konto: Konto;
  strefa: string;
  email: boolean;
  google: boolean;
}) {
  const inne = konto.sesje.filter((s) => !s.biezaca);
  return (
    <div className="stos" data-sekcja="bezpieczenstwo">
      <h3>Hasło</h3>
      {konto.haslo ? (
        <FormularzKonta
          akcja={zmienHaslo}
          etykieta="Zmiana hasła"
          przycisk="Zmień hasło"
          testId="zmiana-hasla"
        >
          <Pole
            formularz="zmiana"
            nazwa="obecne"
            etykieta="Obecne hasło"
            typ="password"
            autouzupelnianie="current-password"
            maks={HASLO_MAX}
          />
          <PolaNowegoHasla formularz="zmiana" />
          <p className="drugorzedny">Po zmianie pozostałe urządzenia zostają wylogowane.</p>
        </FormularzKonta>
      ) : email ? (
        <FormularzKonta
          akcja={ustawHaslo}
          etykieta="Ustawienie hasła"
          przycisk="Ustaw hasło"
          testId="ustawienie-hasla"
        >
          <p className="drugorzedny">
            Konto nie ma hasła (logowanie przez Google). Hasło pozwala logować się także adresem
            e-mail.
          </p>
          <PolaNowegoHasla formularz="ustawienie" />
          <PolePotwierdzenia formularz="ustawienie" haslo={false} totp={konto.totp} />
          <p className="drugorzedny">{SWIEZE}</p>
        </FormularzKonta>
      ) : (
        <p className="drugorzedny">
          Konto nie ma hasła; logowanie e-mailem jest wyłączone na tym serwerze.
        </p>
      )}

      <h3>Google</h3>
      <div className="stos-maly" data-google={konto.google ? "polaczone" : "brak"}>
        {konto.google ? (
          <>
            <p className="drugorzedny">
              Logowanie przez Google prowadzi do tego konta. Połączone konta Google:
            </p>
            <ul className="lista-kart" data-testid="konta-google">
              {konto.kontaGoogle.map((g, i) => (
                <li key={g.id} className="karta stos-maly">
                  <p>
                    <strong>Konto Google {konto.kontaGoogle.length > 1 ? i + 1 : ""}</strong>{" "}
                    <span className="drugorzedny">połączone {czas(g.od, strefa)}</span>
                  </p>
                  {konto.haslo && email ? (
                    <FormularzKonta
                      akcja={odlaczGoogle}
                      etykieta="Odłączenie konta Google"
                      przycisk="Odłącz Google"
                    >
                      <input type="hidden" name="konto" value={g.id} />
                    </FormularzKonta>
                  ) : null}
                </li>
              ))}
            </ul>
            {!konto.haslo ? (
              <p className="drugorzedny">
                Google to jedyny sposób logowania; odłączenie wymaga najpierw ustawienia hasła.
              </p>
            ) : !email ? (
              <p className="drugorzedny">
                Logowanie hasłem jest wyłączone na tym serwerze, więc Google zostaje jedynym
                działającym sposobem logowania i nie da się go odłączyć.
              </p>
            ) : null}
          </>
        ) : google ? (
          <>
            <p className="drugorzedny">
              Połączenie pozwala logować się do tego konta przez Google bez hasła. {SWIEZE}
            </p>
            <FormularzKonta
              akcja={polaczGoogle}
              etykieta="Połączenie z Google"
              przycisk="Połącz z Google"
              testId="polaczenie-google"
            >
              <PolePotwierdzenia formularz="google" haslo={konto.haslo} totp={konto.totp} />
            </FormularzKonta>
          </>
        ) : (
          <p className="drugorzedny">Logowanie przez Google jest wyłączone na tym serwerze.</p>
        )}
      </div>

      <h3>Weryfikacja dwuetapowa (TOTP)</h3>
      <p className="drugorzedny">
        Przy logowaniu hasłem panel poprosi dodatkowo o kod z aplikacji uwierzytelniającej.
        Logowanie przez Google i kluczem passkey ma własne zabezpieczenia.
      </p>
      {konto.totp ? (
        <div className="stos-maly" data-testid="totp-wlaczone">
          <p>Włączona.</p>
          <FormularzKonta
            akcja={wylaczTotp}
            etykieta="Wyłączenie weryfikacji dwuetapowej"
            przycisk="Wyłącz weryfikację dwuetapową"
            niebezpieczny
          >
            {konto.haslo ? (
              <Pole
                formularz="totp-wylacz"
                nazwa="haslo"
                etykieta="Hasło"
                typ="password"
                autouzupelnianie="current-password"
                maks={200}
              />
            ) : (
              <Pole
                formularz="totp-wylacz"
                nazwa="kod"
                etykieta="Kod z aplikacji (6 cyfr)"
                typ="text"
                autouzupelnianie="one-time-code"
                maks={10}
              />
            )}
          </FormularzKonta>
        </div>
      ) : (
        <WlaczenieTotp haslo={konto.haslo} />
      )}

      <h3>Klucze passkey</h3>
      <p className="drugorzedny">
        Logowanie bez hasła odciskiem palca, twarzą albo kluczem sprzętowym. Dodanie klucza wymaga
        logowania z ostatnich minut i potwierdzenia hasłem (konto bez hasła z weryfikacją
        dwuetapową: kodem z aplikacji).
      </p>
      <ul className="lista-kart" data-testid="passkeys">
        {konto.passkeys.map((k) => (
          <li key={k.id} className="karta stos-maly">
            <p>
              <strong>{k.nazwa}</strong>
            </p>
            <p className="drugorzedny">Dodany {czas(k.od, strefa)}</p>
            <FormularzKonta
              akcja={usunPasskey}
              etykieta={`Usunięcie klucza ${k.nazwa}`}
              przycisk="Usuń klucz"
            >
              <input type="hidden" name="id" value={k.id} />
            </FormularzKonta>
          </li>
        ))}
      </ul>
      <NowyPasskey haslo={konto.haslo} totp={konto.totp} />

      <h3>Aktywne sesje</h3>
      <p className="drugorzedny">
        Urządzenia, na których konto jest zalogowane. Nieznane urządzenie można wylogować; zmiana
        hasła wylogowuje wszystkie pozostałe.
      </p>
      <ul className="lista-kart" data-testid="sesje">
        {konto.sesje.map((s) => (
          <li key={s.id} className="karta stos-maly" data-biezaca={s.biezaca ? "tak" : "nie"}>
            <p>
              <strong>{s.urzadzenie}</strong>
              {s.biezaca ? " (to urządzenie)" : ""}
            </p>
            <p className="drugorzedny">
              Zalogowano {czas(s.od, strefa)} · ostatnio aktywna {czas(s.ostatnio, strefa)}
              {s.ip ? ` · adres ${s.ip}` : ""}
            </p>
            {s.biezaca ? null : (
              <FormularzKonta
                akcja={wylogujSesje}
                etykieta={`Wylogowanie sesji ${s.urzadzenie}`}
                przycisk="Wyloguj tę sesję"
              >
                <input type="hidden" name="sesja" value={s.id} />
              </FormularzKonta>
            )}
          </li>
        ))}
      </ul>
      {inne.length > 0 ? (
        <FormularzKonta
          akcja={wylogujInne}
          etykieta="Wylogowanie pozostałych sesji"
          przycisk="Wyloguj pozostałe urządzenia"
        />
      ) : null}
    </div>
  );
}

export async function SekcjaDane({
  strefa,
  zablokowane = false,
}: {
  strefa: string;
  /** konto zablokowane: podgląd i kopia danych bez usuwania pojedynczych strategii (API: 403;
   * recenzja panelu, R3); usunięcie całego konta zostaje w sekcji Profil */
  zablokowane?: boolean;
}) {
  const konto = await daneDlaApi();
  if (!konto) {
    return (
      <StanBrakDanych
        tytul="Sesja wygasła"
        powod="Dane konta pojawią się po ponownym zalogowaniu."
      />
    );
  }
  const [obserwowane, strategie, aktywa] = await Promise.all([
    pobierzObserwowane(konto),
    pobierzStrategie(konto),
    pobierzAktywa(),
  ]);
  const symbol = new Map(
    aktywa.ok ? aktywa.data.items.map((a) => [a.id, `${a.symbol} (${a.name})`]) : [],
  );
  return (
    <div className="stos" data-sekcja="dane">
      <h3>Obserwowane aktywa</h3>
      {!obserwowane.ok ? (
        <StanBledu blad={obserwowane.blad} sekcja="Obserwowane aktywa" />
      ) : obserwowane.data.assets.length === 0 ? (
        <p className="drugorzedny" data-stan="brak-obserwowanych">
          Lista obserwowanych jest pusta.
        </p>
      ) : (
        <ul className="lista" data-testid="obserwowane">
          {obserwowane.data.assets.map((id) => (
            <li key={id}>
              <Link href={`/aktywa/${id}`}>{symbol.get(id) ?? id}</Link>
            </li>
          ))}
        </ul>
      )}

      <h3>Zapisane strategie</h3>
      {!strategie.ok ? (
        <StanBledu blad={strategie.blad} sekcja="Zapisane strategie" />
      ) : strategie.data.items.length === 0 ? (
        <p className="drugorzedny" data-stan="brak-strategii">
          Brak zapisanych strategii.
        </p>
      ) : (
        <ul className="lista-kart" data-testid="strategie">
          {strategie.data.items.map((s) => (
            <li key={s.id} className="karta stos-maly">
              <p>
                <strong>{s.name}</strong>{" "}
                <span className="drugorzedny">
                  ({NAZWA_STRATEGII[s.strategy.type] ?? s.strategy.type}, zapisana{" "}
                  {data(s.created_at, strefa)})
                </span>
              </p>
              {s.paper ? (
                <KontoPapierowe id={s.id} nazwa={s.name} od={s.paper.started_at} strefa={strefa} />
              ) : null}
              {zablokowane ? null : (
                <FormularzKonta
                  akcja={usunStrategie}
                  etykieta={`Usunięcie strategii ${s.name}`}
                  przycisk="Usuń strategię"
                  niebezpieczny
                >
                  <input type="hidden" name="strategia" value={s.id} />
                  <label className="potwierdzenie">
                    <input type="checkbox" name="potwierdzam" value="tak" required /> Rozumiem, że
                    usunięcia strategii nie da się cofnąć
                  </label>
                </FormularzKonta>
              )}
            </li>
          ))}
        </ul>
      )}

      <h3>Kopia danych</h3>
      <p className="drugorzedny">
        Plik JSON z danymi konta: profil, sposoby logowania, sesje (bez tokenów), obserwowane aktywa
        i zapisane strategie. Co i jak długo jest przechowywane:{" "}
        <Link href="/prywatnosc">polityka prywatności</Link>.
      </p>
      <p>
        <a className="przycisk" href="/konto/eksport" download="goatcash-konto.json">
          Pobierz dane konta (JSON)
        </a>
      </p>
    </div>
  );
}
