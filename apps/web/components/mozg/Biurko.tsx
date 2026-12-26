import { wyslijProsbe } from "@/app/mozg/akcje";
import { FormularzKonta } from "@/components/FormularzKonta";
import { Tabela } from "@/components/kino/Tabela";
import { AdminWymagaSilnegoLogowania } from "@/components/konto/Ustawienia";
import { OdswiezajEkran } from "@/components/mozg/OdswiezajEkran";
import { StanBledu, StanPusty } from "@/components/Stany";
import { pobierzBiurko, pobierzKonto } from "@/lib/api";
import {
  chwila,
  type Glosy,
  kwota,
  nazwaAgenta,
  nazwaStrategii,
  PROSBY,
  para,
  podzialGlosow,
  poziomy,
  stanProsby,
  wierszLimitu,
} from "@/lib/biurko";
import { cenaZLiczby, czas, liczba } from "@/lib/format";
import { pobierzKontoPanelu } from "@/lib/konto";
import { daneDlaApi } from "@/lib/sesja";
import type { BrainDesk } from "@/lib/typy";

// Biurko Mózgu AI (E21b, BA8; docs/mozg-ai/zespol-i-ekran.md): tylko dla administratora po
// silnym logowaniu. Gość i zwykłe konto nie widzą nic i panel nie pyta o te dane API.
// Handel jest wirtualny i bez dowodu przewagi, więc okazje nie są nazywane sygnałami.

const GOTOWOSC: Record<BrainDesk["status"], string> = {
  empty: "Mózg jeszcze nie zaczął",
  down: "Mózg nie działa",
  stopped: "Zatrzymany",
  guarded: "Wstrzymany przez strażnika",
  working: "Działa",
};

function Kierunek({ d }: { d: "long" | "short" }) {
  return d === "long" ? (
    <span className="kierunek-wzrost">▲ na wzrost</span>
  ) : (
    <span className="kierunek-spadek">▼ na spadek</span>
  );
}

function Wynik({ x }: { x: number | null }) {
  if (x === null) return <span className="drugorzedny">—</span>;
  if (x === 0) return <span className="liczby">{kwota(0)}</span>;
  return x > 0 ? (
    <span className="kierunek-wzrost liczby">▲ {kwota(x)}</span>
  ) : (
    <span className="kierunek-spadek liczby">▼ {kwota(-x)}</span>
  );
}

function Prosba({ rodzaj }: { rodzaj: "stop" | "reduce_risk" }) {
  return (
    <FormularzKonta
      akcja={wyslijProsbe}
      etykieta={PROSBY[rodzaj]}
      przycisk={PROSBY[rodzaj]}
      glowny={rodzaj === "stop"}
      testId={`prosba-${rodzaj}`}
    >
      <input type="hidden" name="rodzaj" value={rodzaj} />
      <p className="drugorzedny">
        {rodzaj === "stop"
          ? "Bez nowych pozycji. Otwarte zostają ze swoim stopem i celem."
          : "Limity spadają o połowę, najwyżej 3 razy na dobę. Powrót tylko poleceniem na serwerze i dopiero po 24 godzinach."}
      </p>
    </FormularzKonta>
  );
}

function Stan({ b, strefa }: { b: BrainDesk; strefa: string }) {
  const dziala = b.status !== "down" && b.status !== "empty";
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-stan">
      <h2 id="biurko-stan" className="kino-h3">
        Biurko: {GOTOWOSC[b.status]}
      </h2>
      <p data-testid="biurko-zdanie" data-stan-mozgu={b.status}>
        {b.text}
      </p>
      <p className="drugorzedny">
        {b.last_cycle_ms === null
          ? "Nie ma jeszcze żadnej decyzji."
          : `Ostatnia decyzja: ${czas(chwila(b.last_cycle_ms), strefa)}.`}
        {b.stopped
          ? ` Zatrzymany ${b.stopped.source === "panel" ? "z panelu" : "na serwerze"}: ${czas(chwila(b.stopped.at_ms), strefa)}.`
          : ""}
      </p>
      <div className="rzad">
        <Prosba rodzaj="stop" />
        <Prosba rodzaj="reduce_risk" />
      </div>
      <details>
        <summary>Zatrzymaj i zamknij wszystkie pozycje</summary>
        <FormularzKonta
          akcja={wyslijProsbe}
          etykieta={PROSBY.stop_flatten}
          przycisk={PROSBY.stop_flatten}
          niebezpieczny
          testId="prosba-stop_flatten"
        >
          <input type="hidden" name="rodzaj" value="stop_flatten" />
          <label className="potwierdzenie">
            <input type="checkbox" name="potwierdzam" value="tak" required /> Rozumiem, że mózg
            zamknie wszystkie pozycje po bieżącej cenie i tego nie da się cofnąć
          </label>
        </FormularzKonta>
      </details>
      <p className="drugorzedny">
        Panel umie tylko zatrzymać mózg i zmniejszyć ryzyko. Wznowić pracę można wyłącznie
        poleceniem na serwerze.
      </p>
      {b.requests.length > 0 ? (
        <ul className="stos-maly" data-testid="biurko-prosby" aria-label="Ostatnie prośby">
          {b.requests.map((p) => (
            <li key={`${p.kind}-${p.at_ms}`}>
              {PROSBY[p.kind]}: <strong>{stanProsby(p, dziala)}</strong>{" "}
              <span className="drugorzedny">
                (wysłana {czas(chwila(p.at_ms), strefa)}
                {p.done_ms === null ? "" : `, zamknięta ${czas(chwila(p.done_ms), strefa)}`})
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

function Pozycje({
  m,
  stareOd,
  strefa,
}: {
  m: NonNullable<BrainDesk["money"]>;
  /** chwila ostatniej decyzji, gdy mózg nie działa: ceny są wtedy z przeszłości */
  stareOd: number | null;
  strefa: string;
}) {
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-wynik">
      <h2 id="biurko-wynik" className="kino-h3">
        Wynik i pozycje
      </h2>
      <p className="ostrzezenie" data-testid="biurko-wirtualne">
        Pieniądze {m.note}.
      </p>
      {stareOd === null ? null : (
        <p className="ostrzezenie" data-testid="biurko-stare-ceny">
          Mózg nie działa, więc ceny i wyniki są z chwili ostatniej decyzji:{" "}
          {czas(chwila(stareOd), strefa)}.
        </p>
      )}
      <dl className="liczniki">
        <div>
          <dt>Kapitał</dt>
          <dd>{kwota(m.equity)}</dd>
        </div>
        <div>
          <dt>Wynik po kosztach</dt>
          <dd>
            <Wynik x={m.all.net} />
          </dd>
        </div>
        <div>
          <dt>Zamknięte transakcje</dt>
          <dd>{liczba(m.all.trades, 0)}</dd>
        </div>
      </dl>
      {m.all.warning ? <p className="drugorzedny">Uwaga: {m.all.warning}.</p> : null}
      {m.positions.length === 0 ? (
        <p>Nie ma otwartych pozycji ani czekających zleceń.</p>
      ) : (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Pozycje, przewijane">
          <Tabela data-testid="biurko-pozycje">
            <thead>
              <tr>
                <th scope="col">Waluta</th>
                <th scope="col">Kierunek</th>
                <th scope="col">Strategia</th>
                <th scope="col">Otwarta</th>
                <th scope="col">Wejście</th>
                <th scope="col">{stareOd === null ? "Cena teraz" : "Ostatnia znana cena"}</th>
                <th scope="col">Stop</th>
                <th scope="col">Cel</th>
                <th scope="col">Wartość</th>
                <th scope="col">
                  {stareOd === null ? "Wynik, gdyby zamknąć teraz" : "Wynik przy tej cenie"}
                </th>
              </tr>
            </thead>
            <tbody>
              {m.positions.map((p) => (
                <tr key={`${p.symbol}-${p.direction}-${p.family}-${p.entry}`}>
                  <th scope="row">{para(p.symbol)}</th>
                  <td>
                    <Kierunek d={p.direction} />
                  </td>
                  <td>{nazwaStrategii(p.family)}</td>
                  <td>
                    {p.opened_ms === null
                      ? "czeka na cenę wejścia"
                      : czas(chwila(p.opened_ms), strefa)}
                  </td>
                  <td className="liczby">{cenaZLiczby(p.entry)}</td>
                  <td className="liczby">{p.price === null ? "—" : cenaZLiczby(p.price)}</td>
                  <td className="liczby">{cenaZLiczby(p.stop)}</td>
                  <td className="liczby">{cenaZLiczby(p.target)}</td>
                  <td className="liczby">{kwota(p.value)}</td>
                  <td>
                    <Wynik x={p.result} />
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      )}
    </section>
  );
}

function ListaGlosow({ tytul, glosy }: { tytul: string; glosy: Glosy["votes"] }) {
  if (glosy.length === 0) return null;
  return (
    <div className="stos-maly">
      <p className="etykieta-karty">
        {tytul} ({glosy.length})
      </p>
      <ul>
        {glosy.map((g) => (
          <li key={g.agent}>
            <strong>{nazwaAgenta(g.agent)}:</strong> {g.text}{" "}
            <span className="drugorzedny">({g.source})</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function BezDanych({ brak }: { brak: Glosy["missing"] }) {
  if (brak.length === 0) return null;
  return (
    <p className="drugorzedny">
      Bez danych: {brak.map((m) => `${nazwaAgenta(m.agent)} (${m.reason})`).join("; ")}.
    </p>
  );
}

function Okazja({ c, strefa }: { c: BrainDesk["chances"][number]; strefa: string }) {
  const g = c.votes ? podzialGlosow(c.votes) : null;
  return (
    <li className="karta stos-maly" data-okazja={c.id}>
      <p className="etykieta-karty">
        {nazwaStrategii(`${c.family}/${c.horizon}`)} · {czas(chwila(c.at_ms), strefa)}
      </p>
      <p>
        <strong>{para(c.symbol)}</strong> <Kierunek d={c.direction} />:{" "}
        <strong>{c.accepted ? "przyjęta" : "odrzucona"}</strong>
        {c.reasons.length > 0 ? ` (${c.reasons.join("; ")})` : ""}
      </p>
      <p className="drugorzedny liczby">{poziomy(c)}</p>
      {c.votes && g ? (
        <>
          <p data-testid="sceptyk">
            <strong>Sceptyk:</strong> {c.votes.skeptic.text}
          </p>
          <details>
            <summary>
              Głosy agentów: {g.za.length} za, {g.przeciw.length} przeciw, {g.obok.length} neutralne
            </summary>
            <div className="stos-maly">
              <ListaGlosow tytul="Za" glosy={g.za} />
              <ListaGlosow tytul="Przeciw" glosy={g.przeciw} />
              <ListaGlosow tytul="Neutralne" glosy={g.obok} />
              <BezDanych brak={c.votes.missing} />
            </div>
          </details>
        </>
      ) : (
        <p className="drugorzedny">Agenci nie zdążyli ocenić tej okazji.</p>
      )}
    </li>
  );
}

function Okazje({ b, strefa }: { b: BrainDesk; strefa: string }) {
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-okazje">
      <h2 id="biurko-okazje" className="kino-h3">
        Ostatnie okazje
      </h2>
      <p className="drugorzedny">
        Co znalazły skanery w ciągu doby i co zrobił z tym silnik. Agenci opisują sytuację, ale nie
        głosują nad decyzją: podejmuje ją silnik, a strażnik może ją zablokować. To nie są sygnały.
      </p>
      {b.idle.length > 0 ? <p>Ostatnia minuta bez nowej pozycji: {b.idle.join("; ")}.</p> : null}
      {b.chances.length === 0 ? (
        <StanPusty tytul="Brak okazji">
          <p>W dzienniku z ostatniej doby nie ma żadnej okazji.</p>
        </StanPusty>
      ) : (
        <ul className="lista-kart stos" data-testid="biurko-okazje-lista">
          {b.chances.map((c) => (
            <Okazja key={c.id} c={c} strefa={strefa} />
          ))}
        </ul>
      )}
    </section>
  );
}

function Zespol({ team, strefa }: { team: BrainDesk["team"]; strefa: string }) {
  if (team.length === 0) return null;
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-zespol">
      <h2 id="biurko-zespol" className="kino-h3">
        Zespół agentów: co widzi teraz
      </h2>
      {team.map((t) => (
        <details key={t.symbol} data-zespol={t.symbol}>
          <summary>
            {para(t.symbol)}: {t.readings.length} odczytów, {t.missing.length} bez danych (
            {czas(chwila(t.as_of_ms), strefa)})
          </summary>
          <ul>
            {t.readings.map((r) => (
              <li key={r.agent}>
                <strong>{nazwaAgenta(r.agent)}:</strong> {r.text}{" "}
                <span className="drugorzedny">({r.source})</span>
              </li>
            ))}
          </ul>
          <BezDanych brak={t.missing} />
        </details>
      ))}
    </section>
  );
}

function Limity({ limity }: { limity: BrainDesk["limits"] }) {
  if (limity.length === 0) return null;
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-limity">
      <h2 id="biurko-limity" className="kino-h3">
        Limity strażnika
      </h2>
      <p className="drugorzedny">
        Procenty to część kapitału. Po przekroczeniu limitu strażnik nie wpuszcza nowych pozycji.
      </p>
      <Tabela data-testid="biurko-limity-tabela">
        <thead>
          <tr>
            <th scope="col">Limit</th>
            <th scope="col">Zajęte</th>
            <th scope="col">Granica</th>
          </tr>
        </thead>
        <tbody>
          {limity.map(wierszLimitu).map((l) => (
            <tr key={l.nazwa}>
              <th scope="row">{l.nazwa}</th>
              <td className="liczby">
                {l.zajete}{" "}
                <meter min={0} max={1} value={l.udzial} aria-label={`Zajęta część: ${l.nazwa}`} />
              </td>
              <td className="liczby">{l.limit}</td>
            </tr>
          ))}
        </tbody>
      </Tabela>
    </section>
  );
}

function Strategie({ s }: { s: NonNullable<BrainDesk["money"]>["strategies"] }) {
  if (s.length === 0) return null;
  return (
    <section className="kino-panel stos" data-kino-panel aria-labelledby="biurko-strategie">
      <h2 id="biurko-strategie" className="kino-h3">
        Zdrowie strategii
      </h2>
      {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
      <section className="przewijanie" tabIndex={0} aria-label="Strategie, przewijane">
        <Tabela data-testid="biurko-strategie-tabela">
          <thead>
            <tr>
              <th scope="col">Strategia</th>
              <th scope="col">Transakcje</th>
              <th scope="col">Wynik po kosztach</th>
              <th scope="col">Przy dwa razy wyższych kosztach</th>
              <th scope="col">Średni wynik na jednostkę ryzyka</th>
            </tr>
          </thead>
          <tbody>
            {s.map((w) => (
              <tr key={w.name}>
                <th scope="row">{nazwaStrategii(w.name)}</th>
                <td className="liczby">{liczba(w.trades, 0)}</td>
                <td>
                  <Wynik x={w.net} />
                </td>
                <td>
                  <Wynik x={w.net_double_cost} />
                </td>
                <td>
                  <span className="liczby">
                    {w.plan_mean_r === null ? "—" : liczba(w.plan_mean_r, 2)}
                  </span>
                  {w.warning ? <span className="drugorzedny"> ({w.warning})</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </Tabela>
      </section>
    </section>
  );
}

export function EkranBiurka({ b, strefa }: { b: BrainDesk; strefa: string }) {
  return (
    <div className="stos" data-testid="biurko">
      <Stan b={b} strefa={strefa} />
      {b.money ? (
        <Pozycje
          m={b.money}
          stareOd={b.status === "down" ? b.last_cycle_ms : null}
          strefa={strefa}
        />
      ) : null}
      {b.status === "empty" ? null : <Okazje b={b} strefa={strefa} />}
      <Zespol team={b.team} strefa={strefa} />
      <Limity limity={b.limits} />
      {b.money ? <Strategie s={b.money.strategies} /> : null}
    </div>
  );
}

/** Biurko w zakładce „Mózg AI”: `null` dla gościa i konta bez roli administratora. */
export async function Biurko({ strefa }: { strefa: string }) {
  const konto = await daneDlaApi();
  if (!konto) return null;
  const profil = await pobierzKonto(konto);
  if (!profil.ok || profil.data.role !== "admin") return null;
  const sesja = await pobierzKontoPanelu();
  if (!sesja?.silneLogowanie)
    return (
      <div className="kino-panel" data-kino-panel>
        <AdminWymagaSilnegoLogowania haslo={sesja?.haslo ?? false} totp={sesja?.totp ?? false} />
      </div>
    );
  const wynik = await pobierzBiurko(konto);
  return (
    <>
      {wynik.ok ? (
        <EkranBiurka b={wynik.data} strefa={strefa} />
      ) : (
        <div className="kino-panel" data-kino-panel>
          <StanBledu blad={wynik.blad} sekcja="Biurko Mózgu AI" />
        </div>
      )}
      <OdswiezajEkran />
    </>
  );
}
