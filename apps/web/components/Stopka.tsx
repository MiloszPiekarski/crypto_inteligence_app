import Link from "next/link";
import { useTranslations } from "next-intl";

/** Stopka z informacją o braku porady inwestycyjnej (F-37: zostaje na każdym widoku także po
 * zamknięciu baneru na górze, prośba właściciela 11.12.2026) i ze źródłami danych. Świece i wolumen pochodzą z OKX i Bybit; nazwy aktywów
 * (np. „Cosmos Hub”) z CoinGecko `/coins/markets` (zapis w `marketdata/config/universe.toml`),
 * więc stopka ma atrybucję „Data by CoinGecko” (roadmapa E12b, pkt 3; drugi audyt E12b, U3).
 * Bez dopisku o pracy inżynierskiej (decyzja właściciela 06.12.2026). Pilnuje tego test
 * w `komponenty.test.tsx`. */
export const ZRODLA_DANYCH = ["OKX", "Bybit"] as const;
/** Źródła sygnałów i trybu cienia (`marketdata/__main__.py`, `marketdata/_impl/external.py`);
 * audyt 19.12.2026 (C8, decyzja S46): stopka mówiła tylko o OKX i Bybit. */
export const ZRODLA_SYGNALOW = [
  "Binance",
  "Deribit",
  "Coinbase",
  "Coin Metrics Community",
  "DefiLlama",
  "Alternative.me",
] as const;
export const COINGECKO = "https://www.coingecko.com/";

export function Stopka() {
  const t = useTranslations("stopka");
  const porada = useTranslations("porada");
  const rama = useTranslations("rama");
  return (
    <footer className="stopka">
      <div className="ramka stopka__tresc drugorzedny">
        <div data-testid="porada-stopka" data-porada>
          <p>
            {porada("tekst")} <Link href="/metody">{rama("metody")}</Link>
          </p>
        </div>
        <p>
          {t("zrodla", { gieldy: ZRODLA_DANYCH.join(t("i")) })}{" "}
          <a href={COINGECKO} rel="noreferrer">
            Data by CoinGecko
          </a>
          {t("sygnaly", { zrodla: ZRODLA_SYGNALOW.join(", ") })}
        </p>
        <p>
          {t("wykres")}{" "}
          <a href="https://www.tradingview.com/" rel="noreferrer">
            TradingView
          </a>
          {t("licencja")}
        </p>
      </div>
    </footer>
  );
}
