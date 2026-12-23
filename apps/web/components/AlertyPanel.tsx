import Link from "next/link";
import {
  dodajEmail,
  oznaczWszystkie,
  przelaczRegule,
  usunKanal,
  usunRegule,
  wlaczKanal,
  wypisz,
  zapiszUstawienia,
} from "@/app/alerty/akcje";
import { KodTelegramu, NowaRegula, WlaczPush } from "@/components/AlertyPanelFormularze";
import { FormularzKonta } from "@/components/FormularzKonta";
import { StanBledu, StanBrakDanych, StanPusty } from "@/components/Stany";
import {
  GODZINY,
  komunikatWypisania,
  NAZWY_KANALOW,
  nieprzeczytane,
  odnosnikAlertu,
  opisCiszy,
  opisReguly,
  opisWyciszenia,
  stanKanalu,
  TYPY_REGUL,
} from "@/lib/alerty";
import {
  type Blad,
  pobierzAktywa,
  pobierzKanalyAlertow,
  pobierzKluczPush,
  pobierzRegulyAlertow,
  pobierzSkrzynkeAlertow,
  pobierzUstawieniaAlertow,
  sprawdzWypisanie,
} from "@/lib/api";
import { czas, data } from "@/lib/format";
import { strefyCzasowe } from "@/lib/profil";
import { daneDlaApi } from "@/lib/sesja";

/** Sekcje widoku „Alerty” (E13, rozmowa 08): skrzynka, reguły, kanały, ustawienia i wypisanie
 * z e-maili. Komponenty serwera z klasami panelu (spojnosc.md, zasady 3, 6, 7): każda sekcja
 * ma stany ładowania (`loading.tsx`), pustej listy, błędu API i wygasłej sesji. Alert to fakt
 * z danych platformy, nie rekomendacja. */

export const STRONA_SKRZYNKI = 20;

const SESJA_WYGASLA = (
  <StanBrakDanych tytul="Sesja wygasła" powod="Alerty pojawią się po ponownym zalogowaniu." />
);

/** Błąd API sekcji; konto zablokowane (403) z opisem zamiast samego tytułu. */
function BladSekcji({ blad, sekcja }: { blad: Blad; sekcja: string }) {
  if (blad.status === 403) {
    return (
      <div className="stan stan--blad" role="alert" data-stan="zablokowane">
        <div className="stos-maly">
          <p className="stan__tytul">Konto zablokowane przez administratora</p>
          <p>Alerty są niedostępne. Kopia danych i usunięcie konta działają w „Moje konto”.</p>
        </div>
      </div>
    );
  }
  return <StanBledu blad={blad} sekcja={sekcja} />;
}

/** Skrzynka: alerty od najnowszego, nieprzeczytane wyróżnione napisem, strony po 20. */
export async function SekcjaSkrzynka({
  przed,
  strefa,
}: {
  przed: number | undefined;
  strefa: string;
}) {
  const konto = await daneDlaApi();
  if (!konto) return SESJA_WYGASLA;
  const skrzynka = await pobierzSkrzynkeAlertow(przed, STRONA_SKRZYNKI, konto);
  if (!skrzynka.ok) return <BladSekcji blad={skrzynka.blad} sekcja="Skrzynka alertów" />;
  const { items, next_before: dalej } = skrzynka.data;
  const nowe = items.filter((i) => i.read_at === null).length;
  return (
    <div className="stos" data-sekcja="skrzynka">
      {items.length === 0 ? (
        <StanPusty tytul={przed ? "Brak starszych alertów" : "Skrzynka jest pusta"}>
          <p>
            {przed
              ? "Wszystkie alerty mieszczą się na poprzednich stronach."
              : "Alerty pojawią się tutaj, gdy któraś reguła zadziała. Reguły ustawia się w sekcji „Reguły”."}
          </p>
        </StanPusty>
      ) : (
        <>
          <div className="rzad rzad--miedzy">
            <p data-testid="nieprzeczytane">{nieprzeczytane(nowe)}</p>
            {nowe > 0 ? (
              <FormularzKonta
                akcja={oznaczWszystkie}
                etykieta="Oznaczenie alertów jako przeczytane"
                przycisk="Oznacz wszystkie jako przeczytane"
                testId="oznacz-wszystkie"
              />
            ) : null}
          </div>
          <ul className="lista-kart" data-testid="skrzynka">
            {items.map((i) => {
              const link = odnosnikAlertu(i.link);
              return (
                <li
                  key={i.id}
                  className="karta stos-maly"
                  data-alert={i.id}
                  data-przeczytany={i.read_at ? "tak" : "nie"}
                >
                  <p>
                    {i.read_at ? null : (
                      <>
                        <span className="plakietka">nowy</span>{" "}
                      </>
                    )}
                    <strong>{i.title}</strong>
                  </p>
                  {i.body.split("\n").map((linia, n) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: wiersze treści alertu nie zmieniają kolejności
                    <p key={n}>{linia}</p>
                  ))}
                  <p className="drugorzedny">
                    {czas(i.triggered_at, strefa)}
                    {i.read_at ? ` · przeczytany ${czas(i.read_at, strefa)}` : " · nieprzeczytany"}
                    {link ? (
                      <>
                        {" · "}
                        <Link href={link}>Szczegóły</Link>
                      </>
                    ) : null}
                  </p>
                </li>
              );
            })}
          </ul>
        </>
      )}
      <nav className="rzad" aria-label="Strony skrzynki">
        {przed ? (
          <Link href="/alerty" className="przycisk przycisk--maly">
            Najnowsze alerty
          </Link>
        ) : null}
        {dalej ? (
          <Link href={`/alerty?przed=${dalej}`} className="przycisk przycisk--maly">
            Starsze alerty
          </Link>
        ) : null}
      </nav>
    </div>
  );
}

/** Reguły: lista z przełącznikiem i usunięciem, formularz nowej reguły. */
export async function SekcjaReguly({ strefa }: { strefa: string }) {
  const konto = await daneDlaApi();
  if (!konto) return SESJA_WYGASLA;
  const [reguly, aktywa] = await Promise.all([pobierzRegulyAlertow(konto), pobierzAktywa()]);
  if (!reguly.ok) return <BladSekcji blad={reguly.blad} sekcja="Reguły alertów" />;
  const lista = aktywa.ok
    ? aktywa.data.items.map((a) => ({ symbol: a.symbol, nazwa: a.name }))
    : [];
  const niedostepne = TYPY_REGUL.filter((t) => !t.dostepny);
  return (
    <div className="stos" data-sekcja="reguly">
      {reguly.data.items.length === 0 ? (
        <StanPusty tytul="Brak reguł">
          <p>Pierwszy alert dodaje formularz poniżej.</p>
        </StanPusty>
      ) : (
        <ul className="lista-kart" data-testid="reguly">
          {reguly.data.items.map((r) => {
            const opis = opisReguly(r);
            return (
              <li key={r.id} className="karta stos-maly" data-regula={r.id}>
                <p>
                  <strong>{opis}</strong>
                </p>
                <p className="drugorzedny">
                  {r.active ? "Włączony" : "Wyłączony"} · przerwa po alercie{" "}
                  {opisWyciszenia(r.cooldown_s)} · dodany {data(r.created_at, strefa)}
                </p>
                <div className="rzad">
                  <FormularzKonta
                    akcja={przelaczRegule}
                    etykieta={`${r.active ? "Wyłączenie" : "Włączenie"} alertu: ${opis}`}
                    przycisk={r.active ? "Wyłącz" : "Włącz"}
                    testId="przelacz-regule"
                  >
                    <input type="hidden" name="id" value={r.id} />
                    <input type="hidden" name="aktywna" value={r.active ? "nie" : "tak"} />
                  </FormularzKonta>
                </div>
                <div className="kino-strefa-usuwania">
                  <FormularzKonta
                    akcja={usunRegule}
                    etykieta={`Usunięcie alertu: ${opis}`}
                    przycisk="Usuń alert"
                    niebezpieczny
                    testId="usun-regule"
                  >
                    <input type="hidden" name="id" value={r.id} />
                    <label className="potwierdzenie">
                      <input type="checkbox" name="potwierdzam" value="tak" required /> Rozumiem, że
                      usunięcia alertu nie da się cofnąć
                    </label>
                  </FormularzKonta>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <h3>Nowy alert</h3>
      {lista.length === 0 ? (
        <StanBrakDanych
          tytul="Lista aktywów niedostępna"
          powod="Nowy alert można dodać, gdy lista aktywów wróci; istniejące reguły działają dalej."
        />
      ) : (
        <NowaRegula aktywa={lista} />
      )}
      <p className="drugorzedny" data-testid="rodzaje-niedostepne">
        Czekają na dane: {niedostepne.map((t) => t.nazwa).join(" i ")} (pojawią się, gdy platforma
        zacznie zapisywać te wyniki).
      </p>
    </div>
  );
}

/** Kanały: lista z zamaskowanym adresem i stanem, e-mail konta, Web Push, kod Telegrama. */
export async function SekcjaKanaly({ strefa }: { strefa: string }) {
  const konto = await daneDlaApi();
  if (!konto) return SESJA_WYGASLA;
  const [kanaly, klucz] = await Promise.all([pobierzKanalyAlertow(konto), pobierzKluczPush(konto)]);
  if (!kanaly.ok) return <BladSekcji blad={kanaly.blad} sekcja="Kanały powiadomień" />;
  const email = kanaly.data.items.find((k) => k.kind === "email");
  return (
    <div className="stos" data-sekcja="kanaly">
      {kanaly.data.items.length === 0 ? (
        <StanPusty tytul="Brak kanałów">
          <p>
            Bez kanału alerty trafiają tylko do skrzynki w panelu. Kanał dodają przyciski poniżej.
          </p>
        </StanPusty>
      ) : (
        <ul className="lista-kart" data-testid="kanaly">
          {kanaly.data.items.map((k) => (
            <li key={k.id} className="karta stos-maly" data-kanal={k.kind}>
              <p>
                <strong>{NAZWY_KANALOW[k.kind]}</strong>{" "}
                <span className="drugorzedny">{k.address}</span>
              </p>
              <p data-testid="stan-kanalu">{stanKanalu(k)}</p>
              <p className="drugorzedny">Dodany {data(k.created_at, strefa)}</p>
              {k.disabled ? (
                <div className="rzad">
                  <FormularzKonta
                    akcja={wlaczKanal}
                    etykieta={`Ponowne włączenie kanału: ${NAZWY_KANALOW[k.kind]}`}
                    przycisk="Włącz ponownie"
                    testId="wlacz-kanal"
                  >
                    <input type="hidden" name="id" value={k.id} />
                  </FormularzKonta>
                </div>
              ) : null}
              <div className="kino-strefa-usuwania">
                <FormularzKonta
                  akcja={usunKanal}
                  etykieta={`Usunięcie kanału: ${NAZWY_KANALOW[k.kind]}`}
                  przycisk="Usuń kanał"
                  niebezpieczny
                  testId="usun-kanal"
                >
                  <input type="hidden" name="id" value={k.id} />
                  <label className="potwierdzenie">
                    <input type="checkbox" name="potwierdzam" value="tak" required /> Rozumiem, że
                    usunięcia kanału nie da się cofnąć
                  </label>
                </FormularzKonta>
              </div>
            </li>
          ))}
        </ul>
      )}

      <h3>E-mail</h3>
      <p className="drugorzedny">
        Alerty idą na adres konta z „Moje konto”. Po zmianie albo potwierdzeniu adresu konta
        przycisk „Odśwież adres” zapisuje w kanale bieżący adres.
      </p>
      <FormularzKonta
        akcja={dodajEmail}
        etykieta={email ? "Odświeżenie adresu kanału e-mail" : "Dodanie kanału e-mail"}
        przycisk={email ? "Odśwież adres" : "Dodaj e-mail konta"}
        testId="kanal-email"
      >
        <input type="hidden" name="odswiez" value={email ? "tak" : "nie"} />
      </FormularzKonta>

      <h3>Powiadomienia w przeglądarce</h3>
      <p className="drugorzedny">
        Powiadomienie mówi tylko, że jest nowy alert; jego treść jest w skrzynce po zalogowaniu.
      </p>
      <WlaczPush
        klucz={klucz.ok ? klucz.data.key : null}
        powod={
          klucz.ok
            ? null
            : klucz.blad.status === 503
              ? "Powiadomienia w przeglądarce są wyłączone na tym serwerze."
              : "Klucz powiadomień jest chwilowo niedostępny; ponowna próba po odświeżeniu strony."
        }
      />

      <h3>Telegram</h3>
      <p className="drugorzedny">
        Kod łączy ten czat w Telegramie z kontem. Wypisanie: komenda /stop w czacie z botem.
      </p>
      <KodTelegramu />
    </div>
  );
}

function WyborGodziny({
  id,
  nazwa,
  etykieta,
  wartosc,
  brak,
}: {
  id: string;
  nazwa: string;
  etykieta: string;
  wartosc: number | null;
  brak?: string;
}) {
  return (
    <div className="pole-formularza">
      <label htmlFor={id}>{etykieta}</label>
      <select id={id} name={nazwa} className="pole" defaultValue={wartosc ?? ""}>
        {brak ? <option value="">{brak}</option> : null}
        {GODZINY.map((g) => (
          <option key={g.g} value={g.g}>
            {g.nazwa}
          </option>
        ))}
      </select>
    </div>
  );
}

/** Ustawienia: strefa, ciche godziny (para albo brak), limit na godzinę, podsumowanie dzienne. */
export async function SekcjaUstawienia() {
  const konto = await daneDlaApi();
  if (!konto) return SESJA_WYGASLA;
  const ustawienia = await pobierzUstawieniaAlertow(konto);
  if (!ustawienia.ok) return <BladSekcji blad={ustawienia.blad} sekcja="Ustawienia alertów" />;
  const u = ustawienia.data;
  const klucz = JSON.stringify(u);
  return (
    <div className="stos" data-sekcja="ustawienia">
      <dl className="dane-konta" data-testid="ustawienia-teraz">
        <dt>Strefa czasowa</dt>
        <dd>{u.timezone}</dd>
        <dt>Ciche godziny</dt>
        <dd>{opisCiszy(u.quiet_from, u.quiet_to)}</dd>
        <dt>Limit</dt>
        <dd>najwyżej {u.hourly_limit} na godzinę</dd>
        <dt>Podsumowanie dzienne</dt>
        <dd>{u.digest ? `o ${GODZINY[u.digest_hour]?.nazwa}` : "wyłączone"}</dd>
      </dl>
      <FormularzKonta
        akcja={zapiszUstawienia}
        etykieta="Ustawienia alertów"
        przycisk="Zapisz ustawienia"
        glowny
        testId="ustawienia-alertow"
      >
        {/* klucz z wartości: po zapisie pola powstają z nowymi wartościami (jak profil konta) */}
        <div key={klucz} className="formularz">
          <div className="pole-formularza">
            <label htmlFor="alerty-strefa">Strefa czasowa (godziny niżej)</label>
            <select id="alerty-strefa" name="strefa" className="pole" defaultValue={u.timezone}>
              {strefyCzasowe(u.timezone).map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <WyborGodziny
            id="alerty-cisza-od"
            nazwa="cisza-od"
            etykieta="Ciche godziny od"
            wartosc={u.quiet_from ?? null}
            brak="bez cichych godzin"
          />
          <WyborGodziny
            id="alerty-cisza-do"
            nazwa="cisza-do"
            etykieta="Ciche godziny do"
            wartosc={u.quiet_to ?? null}
            brak="bez cichych godzin"
          />
          <p className="drugorzedny">
            W cichych godzinach alerty czekają w skrzynce i wychodzą po ich końcu.
          </p>
          <div className="pole-formularza">
            <label htmlFor="alerty-limit">Najwyżej alertów na godzinę (1–60)</label>
            <input
              id="alerty-limit"
              name="limit"
              type="number"
              min={1}
              max={60}
              step={1}
              className="pole"
              defaultValue={u.hourly_limit}
              required
            />
          </div>
          <label className="potwierdzenie">
            <input type="checkbox" name="podsumowanie" value="tak" defaultChecked={u.digest} />{" "}
            Podsumowanie dzienne
          </label>
          <WyborGodziny
            id="alerty-godzina-podsumowania"
            nazwa="godzina-podsumowania"
            etykieta="Godzina podsumowania"
            wartosc={u.digest_hour}
          />
        </div>
      </FormularzKonta>
    </div>
  );
}

/** Wypisanie z alertów e-mail linkiem z wiadomości (bez logowania; U5 z recenzji PR 2):
 * sprawdzenie linku niczego nie zmienia, wypisuje dopiero przycisk. */
export async function PanelWypisania({ token }: { token: string | null }) {
  const sprawdzenie = token ? await sprawdzWypisanie(token) : null;
  return (
    <section
      className="kino-panel kino-panel--czytanie stos"
      data-kino-panel
      aria-labelledby="tytul-wypisania"
      data-testid="wypisanie"
    >
      <h2 id="tytul-wypisania">Wypisanie z alertów e-mail</h2>
      {sprawdzenie === null ? (
        <p className="stan stan--blad" role="alert" data-stan="zly-link">
          Ten link wypisania jest niepełny albo uszkodzony. Kanał e-mail można też wyłączyć po
          zalogowaniu, w zakładce Alerty.
        </p>
      ) : !sprawdzenie.ok ? (
        <p className="stan stan--blad" role="alert" data-stan="blad-wypisania">
          {komunikatWypisania(sprawdzenie.blad)}
        </p>
      ) : sprawdzenie.data.unsubscribed ? (
        <p className="stan stan--pusty" role="status" data-stan="wypisany">
          Ten adres jest już wypisany: alerty nie są na niego wysyłane. Ponowne włączenie: zakładka
          Alerty po zalogowaniu.
        </p>
      ) : (
        <>
          <p>
            Przycisk poniżej wyłącza wysyłanie alertów na adres e-mail z tego linku. Pozostałe
            kanały (Telegram, przeglądarka) i skrzynka w panelu działają dalej.
          </p>
          <FormularzKonta
            akcja={wypisz}
            etykieta="Wypisanie z alertów e-mail"
            przycisk="Wypisz z alertów e-mail"
            glowny
            testId="wypisz"
          >
            <input type="hidden" name="token" value={token ?? ""} />
          </FormularzKonta>
        </>
      )}
    </section>
  );
}
