import Link from "next/link";
import { ustawZgode, zapiszProfil, zmienBlokade, zmienRole } from "@/app/konto/profil-akcje";
import { FormularzKonta } from "@/components/FormularzKonta";
import { Tabela } from "@/components/kino/Tabela";
import { StanBledu, StanBrakDanych } from "@/components/Stany";
import {
  pobierzAudyt,
  pobierzDqAdmin,
  pobierzKontaAdmin,
  pobierzZgody,
  type Wynik,
} from "@/lib/api";
import { czas, data } from "@/lib/format";
import {
  JEZYKI,
  NAZWA_MAKS,
  opisWpisu,
  PROFILE_RYZYKA,
  ROLE,
  ROLE_NADAWANE,
  STRONA_ADMINA,
  strefyCzasowe,
  ZGODY,
} from "@/lib/profil";
import { daneDlaApi } from "@/lib/sesja";
import type { AdminDqItem, AdminUser, Me } from "@/lib/typy";

/** Profil z API, zgody i panel administratora w „Moje konto” (pełny E6, rozmowa 02).
 * Komponenty serwera z klasami panelu (spojnosc.md, zasady 3, 6, 7); formularze to
 * `FormularzKonta` z akcjami z `app/konto/profil-akcje.ts`. */

const SESJA_WYGASLA = (
  <StanBrakDanych tytul="Sesja wygasła" powod="Dane konta pojawią się po ponownym zalogowaniu." />
);

/** Komunikat konta zablokowanego (nad sekcjami konta, w każdej sekcji). */
export function KontoZablokowane() {
  return (
    <div className="stan stan--blad" role="alert" data-stan="zablokowane">
      <div className="stos-maly">
        <p className="stan__tytul">Konto zablokowane przez administratora</p>
        <p>
          Obserwowane aktywa, strategie, funkcje AI i zmiana profilu są niedostępne. Działają
          podgląd konta, wycofanie zgód, kopia danych (sekcja „Dane”) i usunięcie konta (sekcja
          „Profil”).
        </p>
      </div>
    </div>
  );
}

/** Sekcja „Administrator” w sesji bez silnego logowania (ADR-0004 pkt 6: 2FA dla roli admin;
 * API odpowiada wtedy 403 na każdą operację administratora). */
export function AdminWymagaSilnegoLogowania({ haslo, totp }: { haslo: boolean; totp: boolean }) {
  return (
    <div className="stan" role="status" data-stan="silne-logowanie">
      <div className="stos-maly">
        <p className="stan__tytul">Panel administratora wymaga silnego logowania</p>
        <p>
          Ta sesja powstała bez drugiego składnika. Panel działa po zalogowaniu hasłem z kodem z
          aplikacji uwierzytelniającej, kluczem passkey albo przez Google.
          {haslo && !totp
            ? " Konto z hasłem: najpierw włącz weryfikację dwuetapową w sekcji „Bezpieczeństwo”."
            : ""}
        </p>
        <p>
          <Link href="/konto?sekcja=bezpieczenstwo">Przejdź do sekcji „Bezpieczeństwo”</Link>
        </p>
      </div>
    </div>
  );
}

const STATUS_DQ: Record<AdminDqItem["status"], string> = {
  down: "brak danych",
  stale: "nieaktualne",
  degraded: "niepełne",
  ok: "w porządku",
};

/** Status jakości danych giełd (karta E6, zakres pkt 9): najgorsze najpierw. */
function JakoscDanych({
  dq,
  strefa,
}: {
  dq: Wynik<{ items: AdminDqItem[]; counts: Record<string, number> }>;
  strefa: string;
}) {
  return (
    <>
      <h3>Jakość danych</h3>
      {!dq.ok ? (
        <StanBledu blad={dq.blad} sekcja="Jakość danych" />
      ) : dq.data.items.length === 0 ? (
        <p className="drugorzedny" data-stan="brak-dq">
          Brak ocen jakości danych (proces zbierania jeszcze ich nie zapisał).
        </p>
      ) : (
        <>
          <p className="drugorzedny" data-testid="dq-podsumowanie">
            Brak danych: {dq.data.counts.down ?? 0} · nieaktualne: {dq.data.counts.stale ?? 0} ·
            niepełne: {dq.data.counts.degraded ?? 0} · w porządku: {dq.data.counts.ok ?? 0}
          </p>
          {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
          <section className="przewijanie" tabIndex={0} aria-label="Jakość danych, przewijana">
            <Tabela data-testid="dq">
              <thead>
                <tr>
                  <th scope="col">Giełda</th>
                  <th scope="col">Para</th>
                  <th scope="col">Dane</th>
                  <th scope="col">Stan</th>
                  <th scope="col">Kompletność</th>
                  <th scope="col">Ostatnia świeca</th>
                </tr>
              </thead>
              <tbody>
                {dq.data.items.map((d) => (
                  <tr key={`${d.exchange}-${d.symbol}-${d.kind}-${d.dataset}`} data-dq={d.status}>
                    <td>{d.exchange}</td>
                    <td>
                      {d.pair} <span className="drugorzedny">({d.kind})</span>
                    </td>
                    <td>
                      <code>{d.dataset}</code>
                    </td>
                    <td>{STATUS_DQ[d.status]}</td>
                    <td>
                      {d.completeness === null ? "brak" : `${Math.round(d.completeness * 100)}%`}
                    </td>
                    <td>{d.last_ts ? czas(d.last_ts, strefa) : "brak"}</td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
          </section>
        </>
      )}
    </>
  );
}

/** Konto we wpisie dziennika: bieżący e-mail (API łączy go przy odczycie; dziennik go nie
 * przechowuje), a bez niego (konto usunięte, wpis właściciela z bazy) publiczny identyfikator.
 * Identyfikator zostaje w podpowiedzi. */
function KontoWpisu({ id, email }: { id: string; email?: string | null }) {
  if (!email) return <code>{id}</code>;
  return <span title={id}>{email}</span>;
}

/** Wiersze profilu z API w liście danych konta (sekcja „Profil”, `dl.dane-konta`). */
export function WierszeProfilu({ p }: { p: Me }) {
  return (
    <>
      <dt>Nazwa wyświetlana</dt>
      <dd>{p.display_name ?? "brak (używana jest nazwa konta)"}</dd>
      <dt>Rola</dt>
      <dd>{ROLE[p.role]}</dd>
      <dt>Język</dt>
      <dd>{JEZYKI[p.language]}</dd>
      <dt>Strefa czasowa</dt>
      <dd>{p.timezone}</dd>
      <dt>Profil ryzyka</dt>
      <dd>{p.risk_profile ? PROFILE_RYZYKA[p.risk_profile] : "nie wybrano"}</dd>
    </>
  );
}

/** Zmiana profilu z API: nazwa wyświetlana, język, strefa czasowa, profil ryzyka. */
export function UstawieniaProfilu({ profil }: { profil: Wynik<Me> | null }) {
  if (profil === null) return SESJA_WYGASLA;
  if (!profil.ok) return <StanBledu blad={profil.blad} sekcja="Ustawienia profilu" />;
  const p = profil.data;
  const klucz = JSON.stringify([p.display_name, p.language, p.timezone, p.risk_profile]);
  if (p.blocked) {
    return <p className="drugorzedny">Zmiana profilu jest niedostępna przy zablokowanym koncie.</p>;
  }
  return (
    <div className="stos-maly">
      <FormularzKonta
        akcja={zapiszProfil}
        etykieta="Ustawienia profilu"
        przycisk="Zapisz profil"
        testId="profil-api"
      >
        {/* klucz z wartości profilu: po zapisie pola powstają od nowa z nowymi wartościami
            domyślnymi (React po akcji formularza przywraca wartości domyślne, a `select`
            bierze `defaultValue` tylko przy pierwszym renderze) */}
        <div key={klucz} className="formularz">
          <div className="pole-formularza">
            <label htmlFor="profil-api-nazwa">Nazwa wyświetlana (opcjonalna)</label>
            <input
              id="profil-api-nazwa"
              name="nazwa"
              type="text"
              className="pole"
              autoComplete="nickname"
              defaultValue={p.display_name ?? ""}
              maxLength={NAZWA_MAKS}
              aria-describedby="profil-api-nazwa-opis"
            />
            <p id="profil-api-nazwa-opis" className="drugorzedny">
              Najwyżej {NAZWA_MAKS} znaków; puste pole usuwa nazwę wyświetlaną.
            </p>
          </div>
          <div className="pole-formularza">
            <label htmlFor="profil-api-jezyk">Język</label>
            <select id="profil-api-jezyk" name="jezyk" className="pole" defaultValue={p.language}>
              {Object.entries(JEZYKI).map(([k, nazwa]) => (
                <option key={k} value={k}>
                  {nazwa}
                </option>
              ))}
            </select>
          </div>
          <div className="pole-formularza">
            <label htmlFor="profil-api-strefa">Strefa czasowa</label>
            <select id="profil-api-strefa" name="strefa" className="pole" defaultValue={p.timezone}>
              {strefyCzasowe(p.timezone).map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div className="pole-formularza">
            <label htmlFor="profil-api-ryzyko">Profil ryzyka</label>
            <select
              id="profil-api-ryzyko"
              name="ryzyko"
              className="pole"
              defaultValue={p.risk_profile ?? ""}
            >
              <option value="">nie wybrano</option>
              {Object.entries(PROFILE_RYZYKA).map(([k, nazwa]) => (
                <option key={k} value={k}>
                  {nazwa}
                </option>
              ))}
            </select>
          </div>
        </div>
      </FormularzKonta>
    </div>
  );
}

/** Sekcja „Zgody”: stan każdej zgody z wersją tekstu; udzielenie i wycofanie. */
export async function SekcjaZgody({
  strefa,
  zablokowane,
}: {
  strefa: string;
  zablokowane: boolean;
}) {
  const konto = await daneDlaApi();
  if (!konto) return SESJA_WYGASLA;
  const zgody = await pobierzZgody(konto);
  if (!zgody.ok) {
    return (
      <div className="stos" data-sekcja="zgody">
        <StanBledu blad={zgody.blad} sekcja="Zgody" />
      </div>
    );
  }
  return (
    <div className="stos" data-sekcja="zgody">
      <p className="drugorzedny">
        Każda odpowiedź zapisuje się z datą i wersją tekstu zgody; zgodę można wycofać w każdej
        chwili. Szczegóły: <Link href="/prywatnosc">polityka prywatności</Link>.
      </p>
      <ul className="lista-kart" data-testid="zgody">
        {zgody.data.items.map((z) => {
          const opis = ZGODY[z.kind];
          const stan = z.current
            ? "udzielona"
            : z.granted
              ? "udzielona na poprzednią wersję tekstu"
              : z.at
                ? "wycofana"
                : "brak odpowiedzi";
          const udziel = !z.current;
          return (
            <li key={z.kind} className="karta stos-maly" data-zgoda={z.kind}>
              <h3>{opis.nazwa}</h3>
              <p>{opis.opis}</p>
              <p data-testid={`stan-zgody-${z.kind}`}>
                <strong>Stan: {stan}</strong>
                {z.at ? <span className="drugorzedny"> ({czas(z.at, strefa)})</span> : null}
              </p>
              <p className="drugorzedny">Wersja tekstu: {z.current_version}</p>
              {udziel && zablokowane ? (
                z.granted ? (
                  <FormularzZgody kind={z.kind} wersja={z.current_version} udziel={false} />
                ) : (
                  <p className="drugorzedny">
                    Udzielenie zgody jest niedostępne przy zablokowanym koncie.
                  </p>
                )
              ) : (
                <FormularzZgody kind={z.kind} wersja={z.current_version} udziel={udziel} />
              )}
              {/* zgoda na poprzednią wersję tekstu: wycofanie zawsze dostępne (RODO, art. 7
                  ust. 3; recenzja panelu, R4) */}
              {udziel && z.granted && !zablokowane ? (
                <FormularzZgody
                  kind={z.kind}
                  wersja={z.current_version}
                  udziel={false}
                  testId={`zgoda-${z.kind}-wycofanie`}
                />
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function FormularzZgody({
  kind,
  wersja,
  udziel,
  testId,
}: {
  kind: keyof typeof ZGODY;
  wersja: string;
  udziel: boolean;
  testId?: string;
}) {
  return (
    <FormularzKonta
      akcja={ustawZgode}
      etykieta={`${udziel ? "Udzielenie" : "Wycofanie"} zgody: ${ZGODY[kind].nazwa}`}
      przycisk={udziel ? "Udziel zgody" : "Wycofaj zgodę"}
      testId={testId ?? `zgoda-${kind}`}
    >
      <input type="hidden" name="rodzaj" value={kind} />
      <input type="hidden" name="wersja" value={wersja} />
      <input type="hidden" name="udziel" value={udziel ? "tak" : "nie"} />
    </FormularzKonta>
  );
}

function KontoAdmina({ u, strefa }: { u: AdminUser; strefa: string }) {
  const admin = u.role === "admin";
  return (
    <li className="karta stos-maly" data-konto={u.email}>
      <p>
        <strong>{u.email}</strong>
      </p>
      <p className="drugorzedny">
        Rola: {ROLE[u.role]} · {u.blocked ? "zablokowane" : "aktywne"} · konto od{" "}
        {data(u.created_at, strefa)}
      </p>
      {admin ? (
        <p className="drugorzedny">
          Konto administratora: rolę i blokadę zmienia tylko właściciel w bazie.
        </p>
      ) : (
        <div className="rzad">
          <FormularzKonta
            akcja={zmienRole}
            etykieta={`Rola konta ${u.email}`}
            przycisk="Zapisz rolę"
            testId="zmiana-roli"
          >
            <input type="hidden" name="uzytkownik" value={u.id} />
            {/* klucz z roli: po zapisie lista wyboru pokazuje rolę z API (jak w profilu) */}
            <div key={u.role} className="pole-formularza">
              <label htmlFor={`rola-${u.id}`}>Rola</label>
              <select id={`rola-${u.id}`} name="rola" className="pole" defaultValue={u.role}>
                {ROLE_NADAWANE.map((r) => (
                  <option key={r} value={r}>
                    {ROLE[r]}
                  </option>
                ))}
              </select>
            </div>
          </FormularzKonta>
          <FormularzKonta
            akcja={zmienBlokade}
            etykieta={`${u.blocked ? "Odblokowanie" : "Blokada"} konta ${u.email}`}
            przycisk={u.blocked ? "Odblokuj konto" : "Zablokuj konto"}
            testId="blokada"
          >
            <input type="hidden" name="uzytkownik" value={u.id} />
            <input type="hidden" name="zablokuj" value={u.blocked ? "nie" : "tak"} />
          </FormularzKonta>
        </div>
      )}
    </li>
  );
}

/** Sekcja „Administrator” (tylko dla roli `admin` z `GET /v1/me`; API i tak sprawdza rolę):
 * konta z rolą i blokadą oraz dziennik audytu, oba ze stronicowaniem kursorem w adresie. */
export async function SekcjaAdmin({
  strefa,
  po,
  przed,
  mojeId,
}: {
  strefa: string;
  po: string | undefined;
  przed: number | undefined;
  /** publiczny identyfikator konta z `/v1/me` (jak `actor` w dzienniku) */
  mojeId: string | null;
}) {
  const konto = await daneDlaApi();
  if (!konto) return SESJA_WYGASLA;
  const [konta, audyt, dq] = await Promise.all([
    pobierzKontaAdmin(po, STRONA_ADMINA, konto),
    pobierzAudyt(przed, STRONA_ADMINA, konto),
    pobierzDqAdmin(konto),
  ]);
  const adres = (zmiana: Record<string, string | number | undefined>) => {
    const q = new URLSearchParams({ sekcja: "admin" });
    for (const [k, w] of Object.entries({ po, przed, ...zmiana })) {
      if (w !== undefined) q.set(k, String(w));
    }
    return `/konto?${q.toString()}`;
  };
  return (
    <div className="stos" data-sekcja="admin">
      <p className="drugorzedny">
        Zmiana roli i blokada trafiają do dziennika audytu. Blokada odcina konto od funkcji
        wymagających logowania od razu; konto zablokowane może nadal wycofać zgody, pobrać kopię
        danych i usunąć konto.
      </p>
      <h3 id="lista-kont-admin" tabIndex={-1}>
        Konta
      </h3>
      {!konta.ok ? (
        <StanBledu blad={konta.blad} sekcja="Konta" />
      ) : konta.data.items.length === 0 ? (
        <p className="drugorzedny" data-stan="brak-kont">
          {po ? "Na tej stronie nie ma już kont." : "Brak kont."}
        </p>
      ) : (
        <ul className="lista-kart" data-testid="konta-admin">
          {konta.data.items.map((u) => (
            <KontoAdmina key={u.id} u={u} strefa={strefa} />
          ))}
        </ul>
      )}
      {po || (konta.ok && konta.data.next_cursor) ? (
        <nav className="rzad" aria-label="Strony listy kont">
          {po ? (
            <Link
              className="przycisk przycisk--maly"
              data-poczatek-listy="lista-kont-admin"
              href={adres({ po: undefined })}
            >
              Pierwsza strona kont
            </Link>
          ) : null}
          {konta.ok && konta.data.next_cursor ? (
            <Link
              className="przycisk przycisk--maly"
              data-poczatek-listy="lista-kont-admin"
              href={adres({ po: konta.data.next_cursor })}
            >
              Następne konta
            </Link>
          ) : null}
        </nav>
      ) : null}

      <JakoscDanych dq={dq} strefa={strefa} />

      <h3 id="dziennik-admin" tabIndex={-1}>
        Dziennik audytu
      </h3>
      <p className="drugorzedny">
        Konta we wpisach: bieżący adres e-mail konta (dziennik adresów nie zapisuje, więc po zmianie
        adresu starsze wpisy pokazują nowy); konto usunięte: sam identyfikator.
      </p>
      {!audyt.ok ? (
        <StanBledu blad={audyt.blad} sekcja="Dziennik audytu" />
      ) : audyt.data.items.length === 0 ? (
        <p className="drugorzedny" data-stan="brak-wpisow">
          Dziennik audytu jest pusty.
        </p>
      ) : (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Dziennik audytu, przewijany">
          <Tabela data-testid="audyt">
            <thead>
              <tr>
                <th scope="col">Kiedy</th>
                <th scope="col">Zdarzenie</th>
                <th scope="col">Kto</th>
                <th scope="col">Którego konta dotyczy</th>
              </tr>
            </thead>
            <tbody>
              {audyt.data.items.map((w) => (
                <tr key={w.id}>
                  <td>{czas(w.at, strefa)}</td>
                  <td>{opisWpisu(w)}</td>
                  <td>
                    <KontoWpisu id={w.actor} email={w.actor_email} />
                    {mojeId && w.actor === mojeId ? " (to konto)" : ""}
                  </td>
                  <td>{w.target ? <KontoWpisu id={w.target} email={w.target_email} /> : "brak"}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      )}
      {przed || (audyt.ok && audyt.data.next_cursor) ? (
        <nav className="rzad" aria-label="Strony dziennika audytu">
          {przed ? (
            <Link
              className="przycisk przycisk--maly"
              data-poczatek-listy="dziennik-admin"
              href={adres({ przed: undefined })}
            >
              Najnowsze wpisy
            </Link>
          ) : null}
          {audyt.ok && audyt.data.next_cursor ? (
            <Link
              className="przycisk przycisk--maly"
              data-poczatek-listy="dziennik-admin"
              href={adres({ przed: audyt.data.next_cursor })}
            >
              Starsze wpisy
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}
