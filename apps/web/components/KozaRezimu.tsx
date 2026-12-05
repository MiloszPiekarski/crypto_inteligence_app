import { Koza, type RuchKozy } from "@/components/Koza";
import { rezim as etykietaRezimu } from "@/lib/etykiety";
import type { Regime } from "@/lib/typy";

/** Teren pod kozą = reżim rynku: zbocze w górę, w dół, płaskowyż, zęby zmienności, urwisko. */
const TEREN: Record<Regime, { linia: string; ruch: RuchKozy; x: number; y: number; opis: string }> =
  {
    trend_up: { linia: "M0 60 L200 22", ruch: "idzie", x: 92, y: 4, opis: "koza idzie pod górę" },
    trend_down: { linia: "M0 22 L200 60", ruch: "idzie", x: 62, y: 2, opis: "koza schodzi w dół" },
    range: { linia: "M0 48 L200 48", ruch: "stoi", x: 76, y: 10, opis: "koza stoi na płaskim" },
    high_volatility: {
      linia: "M0 50 L22 34 L44 54 L66 30 L88 50 L110 50 L132 30 L154 54 L176 34 L200 50",
      ruch: "drzy",
      x: 74,
      y: 12,
      opis: "koza balansuje między ostrymi zębami",
    },
    crisis: {
      linia: "M0 30 L96 30 L104 66 L200 66",
      ruch: "stoi",
      x: 40,
      y: -8,
      opis: "koza stoi nad urwiskiem",
    },
  };

export function KozaRezimu({ rezim }: { rezim: Regime }) {
  const t = TEREN[rezim];
  return (
    <div className="koza-rezimu" data-rezim={rezim}>
      <svg viewBox="0 0 200 72" className="koza-rezimu__teren" aria-hidden="true" focusable="false">
        <path d={t.linia} />
      </svg>
      <div className="koza-rezimu__koza" style={{ left: t.x, top: t.y }}>
        <Koza ruch={t.ruch} rozmiar={40} wLewo={rezim === "trend_down"} />
      </div>
      <span className="tylko-czytnik">
        Ilustracja reżimu „{etykietaRezimu(rezim)}”: {t.opis}.
      </span>
    </div>
  );
}
