/** Stopka ze źródłami danych. Świece i wolumen pochodzą z OKX i Bybit; nazwy aktywów
 * (np. „Cosmos Hub”) z CoinGecko `/coins/markets` (zapis w `marketdata/config/universe.toml`),
 * więc stopka ma atrybucję „Data by CoinGecko” (roadmapa E12b, pkt 3; drugi audyt E12b, U3).
 * Bez dopisku o pracy inżynierskiej (decyzja właściciela 06.12.2026). Pilnuje tego test
 * w `komponenty.test.tsx`. */
export const ZRODLA_DANYCH = ["OKX", "Bybit"] as const;
export const COINGECKO = "https://www.coingecko.com/";

export function Stopka() {
  return (
    <footer className="stopka">
      <div className="ramka stopka__tresc drugorzedny">
        <p>
          Źródła danych rynkowych: {ZRODLA_DANYCH.join(" i ")} (publiczne API giełd). Nazwy aktywów:{" "}
          <a href={COINGECKO} rel="noreferrer">
            Data by CoinGecko
          </a>
          . Czasy w strefie czasu przeglądarki; dni danych dziennych w UTC.
        </p>
        <p>
          Wykres ceny: Lightweight Charts™,{" "}
          <a href="https://www.tradingview.com/" rel="noreferrer">
            TradingView
          </a>
          . Kod na licencji AGPL-3.0.
        </p>
      </div>
    </footer>
  );
}
