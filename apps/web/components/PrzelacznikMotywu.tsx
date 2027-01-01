import { useTranslations } from "next-intl";
import type { Motyw } from "@/lib/motyw";

/** Przełącznik trybu jasny/ciemny w nagłówku sceny, obok wyboru języka (E12-6). Komponent
 * serwerowy: zwykły formularz POST do `/motyw` (ciasteczko `motyw`, powrót na tę samą
 * stronę), więc nie dokłada JavaScriptu do przeglądarki (budżet JS G12p3) i działa także bez
 * skryptów. Wspólne klasy przycisku, bez własnego wyglądu (spojnosc.md). */
export function PrzelacznikMotywu({ motyw }: { motyw: Motyw }) {
  const t = useTranslations("motyw");
  const nowy: Motyw = motyw === "jasny" ? "ciemny" : "jasny";
  const opis = nowy === "jasny" ? t("opisJasny") : t("opisCiemny");
  return (
    <form method="post" action="/motyw" className="kino-motyw">
      <input type="hidden" name="motyw" value={nowy} />
      <button
        type="submit"
        className="przycisk przycisk--maly"
        aria-label={opis}
        title={opis}
        data-testid="przelacznik-motywu"
      >
        {nowy === "jasny" ? t("jasny") : t("ciemny")}
      </button>
    </form>
  );
}
