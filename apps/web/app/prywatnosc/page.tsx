import type { Metadata } from "next";
import Link from "next/link";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Spis } from "@/components/kino/Spis";
import { Tabela } from "@/components/kino/Tabela";
import { Karta } from "@/components/kino/Wskazniki";
import { Zdania } from "@/components/Zdania";
import { czasDanychSceny } from "@/lib/kino/czas";
import { wstaw, wstawElementy } from "@/lib/napisy";
import { slownik } from "@/lib/slownik";
import { strefaZadania } from "@/lib/strefa-serwer";

// Polityka prywatności (roadmapa: tabela „Kolejność prac” wiersz 11, E6 „Rozszerzenie
// 07.12.2026” pkt 4, E12c pkt 2; audyt końcowy rozszerzenia 09.12.2026, K1). Zakładka sceny
// jak Konto (przygaszona Panorama, same panele; `lib/kino/trasy.ts`), odnośnik w stopce sceny,
// przy rejestracji i w sekcji „Dane” konta. Treść opisuje stan kodu i wdrożenia staging:
// ADR-0004 „Zmiany” (konta, limity, usunięcie), ADR-0009 pkt 10 (LLM), runbooki kopii.
// Treść w słowniku (`prywatnosc`, PL i EN, E12, EN część 4); 31.12.2026 doszło ciasteczko
// `jezyk` z przełącznika języka (E12-5), którego lista wcześniej nie opisywała.
export async function generateMetadata(): Promise<Metadata> {
  const { s } = await slownik();
  return { title: s.prywatnosc.tytul };
}

const IKONY = ["rynek", "aktywo", "mozg", "skaner"] as const;
const SEKCJE = [
  "pr-skrot",
  "pr-administrator",
  "pr-dane",
  "pr-ai",
  "pr-odbiorcy",
  "pr-przegladarka",
  "pr-prawa",
] as const;

export default async function Prywatnosc() {
  const [czasDanych, { s }] = await Promise.all([
    Promise.all([strefaZadania(), slownik()]).then(([strefa, { jezyk }]) =>
      czasDanychSceny(strefa, undefined, jezyk),
    ),
    slownik(),
  ]);
  const t = s.prywatnosc;
  return (
    <div data-widok="prywatnosc" className="kino-tresc kino-tresc--czytanie">
      <header className="kino-tytul">
        <Pokoj
          typ="prywatnosc"
          napisy={{
            planBiura: s.rama.planBiura,
            doTresci: s.rama.doTresci,
            ilustracja: s.rama.ilustracja,
            sale: s.rama.sale,
          }}
        />
        <p className="kino-kicker">{t.kicker}</p>
        <h1 className="kino-h1">{t.tytul}</h1>
        <p className="kino-drugorzedny">{wstaw(t.lead, { data: t.data })}</p>
      </header>
      <Spis
        etykieta={s.aktywo.strona.spis}
        sekcje={SEKCJE.map((id, i) => [id, t.spis[i] ?? ""] as [string, string])}
      />

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-skrot"
      >
        <h2 id="pr-skrot">{t.skrot.h2}</h2>
        <div className="wynik-siatka wynik-prawa">
          {t.skrot.karty.map((k, i) => (
            <Karta key={k.tytul} ikona={IKONY[i] ?? "rynek"} tytul={k.tytul}>
              {k.tekst}
            </Karta>
          ))}
        </div>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-administrator"
      >
        <h2 id="pr-administrator">{t.administrator.h2}</h2>
        <p>
          {wstawElementy(t.administrator.tekst, {
            link: (
              <a href="https://github.com/MiloszPiekarski/crypto_inteligence_app" rel="noreferrer">
                {t.administrator.link}
              </a>
            ),
          })}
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
        <h2 id="pr-dane">{t.dane.h2}</h2>
        <Tabela data-testid="tabela-danych">
          <caption className="drugorzedny">{t.dane.podpis}</caption>
          <thead>
            <tr>
              {t.dane.kolumny.map((k) => (
                <th key={k} scope="col">
                  {k}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {t.dane.wiersze.map((w) => (
              <tr key={w[0]}>
                {w.map((k) => (
                  <td key={k}>{k}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </Tabela>
        <p className="drugorzedny">
          <Zdania tekst={t.dane.podstawa} />
        </p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-ai"
      >
        <h2 id="pr-ai">{t.ai.h2}</h2>
        <p>
          <Zdania tekst={t.ai.tekst} />
        </p>
        <p>{t.ai.narracje}</p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-odbiorcy"
      >
        <h2 id="pr-odbiorcy">{t.odbiorcy.h2}</h2>
        <ul className="lista">
          {t.odbiorcy.lista.map((o) => (
            <li key={o.nazwa}>
              <strong>{o.nazwa}</strong>
              {o.tekst}
            </li>
          ))}
        </ul>
        <p className="drugorzedny">{t.odbiorcy.uwaga}</p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-przegladarka"
      >
        <h2 id="pr-przegladarka">{t.przegladarka.h2}</h2>
        <ul className="lista" data-testid="lista-ciasteczek">
          {t.przegladarka.lista.map((c) => (
            <li key={c.kod}>{wstawElementy(c.tekst, { kod: <code>{c.kod}</code> })}</li>
          ))}
          <li>{t.przegladarka.pamiec}</li>
        </ul>
        <p className="drugorzedny">
          {wstawElementy(t.przegladarka.przedrostek, { kod: <code>__Secure-</code> })}
        </p>
        <p className="drugorzedny">{t.przegladarka.wszystkie}</p>
      </section>

      <section
        className="kino-panel kino-panel--czytanie stos"
        data-kino-panel
        aria-labelledby="pr-prawa"
      >
        <h2 id="pr-prawa">{t.prawa.h2}</h2>
        <ul className="lista">
          {t.prawa.lista.map((p) => (
            <li key={p.nazwa}>
              <strong>{p.nazwa}</strong>
              {p.tekst}
            </li>
          ))}
        </ul>
        <p>
          <Link href="/konto" className="przycisk">
            {t.prawa.konto}
          </Link>
        </p>
      </section>

      <MiejsceSceny miejsce="konto" dane={{ ryzyko: null, stozek: null, czasDanych }} />
    </div>
  );
}
