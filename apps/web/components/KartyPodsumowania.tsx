import { KozaRezimu } from "@/components/KozaRezimu";
import { Podpowiedz } from "@/components/Podpowiedz";
import { rezim } from "@/lib/etykiety";
import type { Podsumowanie } from "@/lib/przeglad";

export function KartyPodsumowania({ p }: { p: Podsumowanie }) {
  const zOcena = p.pary - p.bezOceny;
  return (
    <section className="siatka" aria-label="Podsumowanie rynku">
      <div className="karta kol-3 stos-maly" data-testid="karta-rezim">
        <p className="etykieta-karty">
          Reżim rynku (BTC){" "}
          <Podpowiedz tresc="Stan rynku rozpoznany przez agenta Reżim dla BTC: trend wzrostowy, trend spadkowy, ruch boczny, wysoka zmienność albo kryzys." />
        </p>
        {p.rezimBtc ? (
          <>
            <p className="wartosc-glowna">{rezim(p.rezimBtc)}</p>
            <KozaRezimu rezim={p.rezimBtc} />
          </>
        ) : (
          <p className="drugorzedny">
            {p.rezimBtcZnany ? "agent Reżim nie podał stanu" : "brak aktualnej oceny BTC"}
          </p>
        )}
      </div>
      <div className="karta kol-3 stos-maly" data-testid="karta-ryzyko">
        <p className="etykieta-karty">Ryzyko (liczba par)</p>
        {zOcena === 0 ? (
          <p className="drugorzedny">brak aktualnych ocen</p>
        ) : (
          <dl className="licznik">
            <div>
              <dt>
                <span className="znacznik-ryzyka znacznik-ryzyka--niskie" aria-hidden="true" />
                niskie
              </dt>
              <dd className="liczby">{p.ryzyko.niskie}</dd>
            </div>
            <div>
              <dt>
                <span className="znacznik-ryzyka znacznik-ryzyka--podwyzszone" aria-hidden="true" />
                podwyższone
              </dt>
              <dd className="liczby">{p.ryzyko.podwyższone}</dd>
            </div>
            <div>
              <dt>
                <span className="znacznik-ryzyka znacznik-ryzyka--wysokie" aria-hidden="true" />
                wysokie
              </dt>
              <dd className="liczby">{p.ryzyko.wysokie}</dd>
            </div>
          </dl>
        )}
        {p.bezOceny > 0 && zOcena > 0 ? (
          <p className="drugorzedny">bez aktualnej oceny: {p.bezOceny}</p>
        ) : null}
      </div>
      <div className="karta kol-3 stos-maly" data-testid="karta-kierunek">
        <p className="etykieta-karty">Rosnące i spadające (24 h)</p>
        <dl className="licznik">
          <div>
            <dt className="kierunek-wzrost">▲ rosnące</dt>
            <dd className="liczby">{p.rosnace}</dd>
          </div>
          <div>
            <dt className="kierunek-spadek">▼ spadające</dt>
            <dd className="liczby">{p.spadajace}</dd>
          </div>
          <div>
            <dt className="kierunek-neutralny">■ bez zmiany</dt>
            <dd className="liczby">{p.bezZmiany}</dd>
          </div>
        </dl>
        {p.bezDanychZmiany > 0 ? (
          <p className="drugorzedny">brak danych o zmianie: {p.bezDanychZmiany}</p>
        ) : null}
      </div>
      <div className="karta kol-3 stos-maly" data-testid="karta-jakosc">
        <p className="etykieta-karty">
          Jakość danych{" "}
          <Podpowiedz tresc="Liczba par, dla których ostatnie świece przeszły kontrole jakości i są aktualne." />
        </p>
        <p className="wartosc-glowna">
          {p.daneAktualne}/{p.pary}
        </p>
        <p className="drugorzedny">par z danymi aktualnymi</p>
      </div>
    </section>
  );
}
