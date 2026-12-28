"use client";
import { useRouter } from "next/navigation";
import { useActionState, useEffect, useState } from "react";
import { dodajPush, dodajRegule, kodTelegramu, type StanKoduTelegramu } from "@/app/alerty/akcje";
import type { StanFormularza } from "@/app/konto/konto-akcje";
import { FormularzKonta } from "@/components/FormularzKonta";
import {
  kluczAplikacji,
  REZIMY,
  TYPY_REGUL,
  type TypReguly,
  WYCISZENIA,
  WYCISZENIE_DOMYSLNE,
} from "@/lib/alerty";
import { rezim } from "@/lib/etykiety";

/** Formularze widoku „Alerty” po stronie przeglądarki (E13, rozmowa 08): pola reguły zależne
 * od jej rodzaju, kod Telegrama i subskrypcja Web Push. Klasy panelu, bez własnych kolorów
 * i animacji (spojnosc.md, zasady 4 i 8); akcje serwera w `app/alerty/akcje.ts`. */

function Wybor({
  id,
  nazwa,
  etykieta,
  wartosc,
  opcje,
  zmiana,
  opis,
}: {
  id: string;
  nazwa: string;
  etykieta: string;
  wartosc?: string;
  opcje: readonly { wartosc: string; nazwa: string; wylaczona?: boolean }[];
  zmiana?: (w: string) => void;
  opis?: string;
}) {
  return (
    <div className="pole-formularza">
      <label htmlFor={id}>{etykieta}</label>
      <select
        id={id}
        name={nazwa}
        className="pole"
        {...(zmiana
          ? { value: wartosc, onChange: (e) => zmiana(e.target.value) }
          : { defaultValue: wartosc })}
        aria-describedby={opis ? `${id}-opis` : undefined}
      >
        {opcje.map((o) => (
          <option key={o.wartosc} value={o.wartosc} disabled={o.wylaczona}>
            {o.nazwa}
          </option>
        ))}
      </select>
      {opis ? (
        <p id={`${id}-opis`} className="drugorzedny">
          {opis}
        </p>
      ) : null}
    </div>
  );
}

function Liczba({
  id,
  nazwa,
  etykieta,
  wartosc,
  opis,
}: {
  id: string;
  nazwa: string;
  etykieta: string;
  wartosc: string;
  opis: string;
}) {
  return (
    <div className="pole-formularza">
      <label htmlFor={id}>{etykieta}</label>
      <input
        id={id}
        name={nazwa}
        type="text"
        inputMode="decimal"
        className="pole"
        autoComplete="off"
        defaultValue={wartosc}
        maxLength={20}
        aria-describedby={`${id}-opis`}
        required
      />
      <p id={`${id}-opis`} className="drugorzedny">
        {opis}
      </p>
    </div>
  );
}

/** Pola nowej reguły: rodzaj, aktywo i pola tego rodzaju (jak `parse_condition` w API). */
export function PolaReguly({ aktywa }: { aktywa: readonly { symbol: string; nazwa: string }[] }) {
  const [typ, setTyp] = useState<TypReguly>("price");
  const opis = TYPY_REGUL.find((t) => t.typ === typ)?.opis;
  const opcjeAktywow = [
    ...(typ === "news" ? [{ wartosc: "", nazwa: "Wszystkie obserwowane aktywa" }] : []),
    ...aktywa.map((a) => ({ wartosc: a.symbol, nazwa: `${a.symbol} (${a.nazwa})` })),
  ];
  return (
    <div className="formularz" data-typ-reguly={typ}>
      <Wybor
        id="regula-typ"
        nazwa="typ"
        etykieta="Rodzaj alertu"
        wartosc={typ}
        zmiana={(w) => setTyp(w as TypReguly)}
        opcje={TYPY_REGUL.map((t) => ({
          wartosc: t.typ,
          nazwa: t.dostepny ? t.nazwa : `${t.nazwa} (czeka na dane)`,
          wylaczona: !t.dostepny,
        }))}
        opis={opis ? `Alert, gdy ${opis}.` : undefined}
      />
      {/* klucz z rodzaju: lista aktywów z pozycją „wszystkie” tylko dla newsów */}
      <Wybor
        key={`aktywo-${typ === "news"}`}
        id="regula-aktywo"
        nazwa="aktywo"
        etykieta="Aktywo"
        wartosc={aktywa[0]?.symbol ?? ""}
        opcje={opcjeAktywow}
      />
      {typ === "price" ? (
        <>
          <Wybor
            id="regula-kierunek"
            nazwa="kierunek"
            etykieta="Kiedy"
            wartosc="above"
            opcje={[
              { wartosc: "above", nazwa: "cena wzrośnie powyżej progu" },
              { wartosc: "below", nazwa: "cena spadnie poniżej progu" },
            ]}
          />
          <Liczba
            id="regula-prog"
            nazwa="prog"
            etykieta="Próg ceny (USDT)"
            wartosc=""
            opis="Na przykład 100000 albo 0,52."
          />
        </>
      ) : null}
      {typ === "regime" ? (
        <Wybor
          id="regula-rezim"
          nazwa="rezim"
          etykieta="Stan rynku"
          wartosc=""
          opcje={[
            { wartosc: "", nazwa: "każda zmiana stanu" },
            ...REZIMY.map((r) => ({ wartosc: r, nazwa: `zmiana na „${rezim(r)}”` })),
          ]}
        />
      ) : null}
      {typ === "disagreement" ? (
        <Liczba
          id="regula-niezgoda"
          nazwa="niezgoda"
          etykieta="Próg niezgody modeli (0,01–1)"
          wartosc="0,3"
          opis="0 to pełna zgoda modeli, 1 to całkowicie różne oceny."
        />
      ) : null}
      {typ === "news" ? (
        <Wybor
          id="regula-waga"
          nazwa="waga"
          etykieta="Najmniejsza waga newsa"
          wartosc="3"
          opcje={[1, 2, 3, 4, 5].map((w) => ({ wartosc: String(w), nazwa: `${w} z 5` }))}
        />
      ) : null}
      {typ === "depeg" ? (
        <Liczba
          id="regula-odchylenie"
          nazwa="odchylenie"
          etykieta="Odejście od 1 USD (%)"
          wartosc="1"
          opis="Od 0,1% do 50%; dotyczy stablecoinów."
        />
      ) : null}
      <Wybor
        id="regula-wyciszenie"
        nazwa="wyciszenie"
        etykieta="Przerwa po alercie"
        wartosc={String(WYCISZENIE_DOMYSLNE)}
        opcje={WYCISZENIA.map((w) => ({ wartosc: String(w.s), nazwa: w.nazwa }))}
        opis="Przez ten czas ta sama reguła nie wyśle kolejnego alertu."
      />
    </div>
  );
}

/** Nowa reguła: formularz konta z polami zależnymi od rodzaju. */
export function NowaRegula({ aktywa }: { aktywa: readonly { symbol: string; nazwa: string }[] }) {
  return (
    <FormularzKonta
      akcja={dodajRegule}
      etykieta="Nowy alert"
      przycisk="Dodaj alert"
      glowny
      testId="nowa-regula"
    >
      <PolaReguly aktywa={aktywa} />
    </FormularzKonta>
  );
}

/** Jednorazowy kod powiązania czatu Telegrama (10 minut, w bazie tylko jego skrót). */
export function KodTelegramu() {
  const [stan, wyslij, wTrakcie] = useActionState<StanKoduTelegramu, FormData>(kodTelegramu, {
    rodzaj: "pusty",
  });
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  return (
    <form
      action={wyslij}
      className="formularz"
      aria-label="Kod powiązania Telegrama"
      data-testid="kod-telegramu"
      data-gotowy={gotowy ? "tak" : "nie"}
    >
      <button type="submit" className="przycisk" disabled={wTrakcie}>
        {stan.rodzaj === "kod" ? "Nowy kod" : "Pokaż kod powiązania"}
      </button>
      {stan.rodzaj === "kod" ? (
        <div className="stan stan--pusty stos-maly" role="status" data-stan="kod">
          <p>
            Kod: <code data-testid="kod">{stan.kod}</code>
          </p>
          {stan.link ? (
            <p>
              <a href={stan.link} rel="noreferrer">
                Otwórz bota GoatCash w Telegramie
              </a>{" "}
              (kod jest już w odnośniku).
            </p>
          ) : (
            <p>
              Wyślij botowi GoatCash w Telegramie wiadomość <code>/start {stan.kod}</code>.
            </p>
          )}
          <p className="drugorzedny">
            Kod jest jednorazowy i ważny do {stan.wazny}. Po powiązaniu czat pojawi się na liście
            kanałów (odświeżenie strony).
          </p>
        </div>
      ) : stan.rodzaj === "blad" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {stan.tekst}
        </p>
      ) : null}
    </form>
  );
}

type StanPush =
  | { rodzaj: "gotowy" }
  | { rodzaj: "trwa" }
  | { rodzaj: "niedostepne"; tekst: string }
  | StanFormularza;

/** Opis braku Web Push w tej przeglądarce (bez workera panelu albo bez Push API). */
async function rejestracja(): Promise<ServiceWorkerRegistration | string> {
  if (
    typeof window === "undefined" ||
    !("serviceWorker" in navigator) ||
    !("PushManager" in window)
  )
    return "Ta przeglądarka nie obsługuje powiadomień Web Push.";
  const r = await navigator.serviceWorker.getRegistration();
  return r ?? "Powiadomienia w przeglądarce będą dostępne po aktualizacji aplikacji panelu.";
}

/** Subskrypcja Web Push: zgoda przeglądarki, `PushManager.subscribe` z kluczem z API, zapis
 * adresu subskrypcji jako kanału `web_push`. Treść alertu nie idzie przez usługę push (API). */
export function WlaczPush({ klucz, powod }: { klucz: string | null; powod: string | null }) {
  const router = useRouter();
  const [stan, setStan] = useState<StanPush>({ rodzaj: "gotowy" });
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);

  async function wlacz() {
    const k = klucz ? kluczAplikacji(klucz) : null;
    if (!k) {
      setStan({ rodzaj: "blad", tekst: "Serwer podał niepoprawny klucz powiadomień." });
      return;
    }
    setStan({ rodzaj: "trwa" });
    try {
      const r = await rejestracja();
      if (typeof r === "string") {
        setStan({ rodzaj: "niedostepne", tekst: r });
        return;
      }
      const zgoda = await Notification.requestPermission();
      if (zgoda !== "granted") {
        setStan({
          rodzaj: "blad",
          tekst:
            "Przeglądarka nie zezwoliła na powiadomienia; zgodę można zmienić w ustawieniach strony w przeglądarce.",
        });
        return;
      }
      const sub =
        (await r.pushManager.getSubscription()) ??
        (await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: k }));
      const wynik = await dodajPush(sub.endpoint);
      setStan(wynik);
      if (wynik.rodzaj === "ok") router.refresh();
    } catch {
      setStan({
        rodzaj: "blad",
        tekst: "Subskrypcja się nie udała; ponowna próba jest możliwa od razu.",
      });
    }
  }

  if (!klucz) {
    return (
      <p className="drugorzedny" data-stan="push-wylaczony">
        {powod ?? "Powiadomienia w przeglądarce są wyłączone na tym serwerze."}
      </p>
    );
  }
  return (
    <div className="stos-maly" data-testid="wlacz-push" data-gotowy={gotowy ? "tak" : "nie"}>
      <div>
        <button
          type="button"
          className="przycisk"
          onClick={wlacz}
          disabled={!gotowy || stan.rodzaj === "trwa"}
        >
          Włącz powiadomienia w tej przeglądarce
        </button>
      </div>
      {stan.rodzaj === "ok" ? (
        <p className="stan stan--pusty" role="status" data-stan="ok">
          {stan.tekst}
        </p>
      ) : stan.rodzaj === "blad" || stan.rodzaj === "niedostepne" ? (
        <p className="stan stan--blad" role="alert" data-stan={stan.rodzaj}>
          {stan.tekst}
        </p>
      ) : null}
    </div>
  );
}
