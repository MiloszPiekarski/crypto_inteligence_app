# Raport zbierania danych, 7 dni do 2026-12-24 17:38 UTC

## Werdykt progów G20a

| Kryterium                      | Wynik |
| ------------------------------ | ----- |
| week_of_data                   | ✅    |
| ws_coverage_99                 | ✅    |
| no_unfilled_candle_gaps        | ✅    |
| ws_equals_rest                 | ✅    |
| latency_p99_under_5s           | ✅    |
| process_cpu_p95_under_60       | ✅    |
| host_cpu_p95_under_70          | ✅    |
| projection_12m_under_70pct     | ✅    |
| archive_readable               | ✅    |
| archive_no_drops               | ✅    |
| liquidations_on_both_exchanges | ✅    |
| history_3y                     | ✅    |

## Liczby

- minuty statystyk procesu: 10051 z 10080
- wiadomości: {'okx': 15712101, 'bybit': 10728372}, błędy parsowania: {}, uszkodzone pliki: [], złe wiersze: 0
- opóźnienie odbioru p50 / p99: 120 / 673.0 ms (p99 próbki 422, p99 minutowych p99 potoku 673.0, maks. 33806.0)
- CPU procesu p95: 21.89% rdzenia, CPU serwera p95: 66.22%, RSS maks.: 188.9375 MB
- godziny z CPU serwera ≥ 60% (minuty, maks.): [{'hour': '2026-12-22 05', 'minutes': 59, 'max': 100.0}, {'hour': '2026-12-22 20', 'minutes': 59, 'max': 99.79}, {'hour': '2026-12-22 21', 'minutes': 58, 'max': 99.9}, {'hour': '2026-12-23 14', 'minutes': 57, 'max': 99.7}, {'hour': '2026-12-23 15', 'minutes': 55, 'max': 99.82}, {'hour': '2026-12-23 22', 'minutes': 53, 'max': 99.83}, {'hour': '2026-12-22 04', 'minutes': 52, 'max': 99.98}, {'hour': '2026-12-22 07', 'minutes': 46, 'max': 67.36}, {'hour': '2026-12-22 08', 'minutes': 43, 'max': 99.8}, {'hour': '2026-12-22 22', 'minutes': 34, 'max': 99.86}, {'hour': '2026-12-23 13', 'minutes': 34, 'max': 73.23}, {'hour': '2026-12-22 06', 'minutes': 27, 'max': 99.78}, {'hour': '2026-12-24 00', 'minutes': 27, 'max': 99.17}, {'hour': '2026-12-22 19', 'minutes': 26, 'max': 73.21}, {'hour': '2026-12-23 00', 'minutes': 20, 'max': 90.7}, {'hour': '2026-12-23 16', 'minutes': 19, 'max': 99.91}, {'hour': '2026-12-24 09', 'minutes': 14, 'max': 64.88}, {'hour': '2026-12-19 00', 'minutes': 13, 'max': 99.37}, {'hour': '2026-12-20 00', 'minutes': 13, 'max': 87.94}, {'hour': '2026-12-23 21', 'minutes': 13, 'max': 65.93}, {'hour': '2026-12-23 23', 'minutes': 13, 'max': 99.87}, {'hour': '2026-12-18 00', 'minutes': 11, 'max': 70.06}, {'hour': '2026-12-22 00', 'minutes': 11, 'max': 66.89}, {'hour': '2026-12-21 00', 'minutes': 10, 'max': 66.02}]
- miejsce: 0.84 GB dziennie, historia 5.37 GB, prognoza 12 mies. 43.35 GB = 41.253381960389646% wolumenu (retencja archiwum surowego: 30 dni; w tym Parquet 0.01 GB dziennie, decyzja M42)
- likwidacje: {'okx': 20847, 'bybit': 27619} (OKX to próbka, decyzja M29); próbkowanie (bez powtórzeń: liczba, sekundy z likwidacją jednej pary, maks. na sekundę, sekundy z kilkoma, najmniejszy odstęp w parze): {'bybit': {'count': 27619, 'seconds': 13210, 'max_per_second': 111, 'multi_seconds': 3790, 'min_gap_ms': 0}, 'okx': {'count': 20847, 'seconds': 17194, 'max_per_second': 9, 'multi_seconds': 3099, 'min_gap_ms': 0}}
- likwidacje OKX z REST a WebSocket (pełne zdarzenia, ile doszło też kanałem): {'rest': 31508, 'ws_matched': 10987, 'ws_share': 0.3487}
- newsy (nowe wpisy na źródło, decyzja M36): {'bybit-announcements': 5138, 'coindesk': 1579, 'cointelegraph': 3148, 'decrypt': 3700, 'okx-announcements': 2051, 'okx-status': 4, 'theblock': 2039}
- archiwum Parquet (decyzja M38, dni ze znacznikiem): {'2026-12-17': {'version': 2, 'rows': {'book_1m': 55080, 'candles_1m': 57625, 'derivatives_1m': 44880, 'liquidations': 8167, 'tickers_1m': 2754, 'trades_1m': 49893}, 'complete': False, 'messages': 7409402, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 2419, 'trades_duplicates': 0, 'trades_late': 980}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}, '2026-12-18': {'version': 2, 'rows': {'book_1m': 57600, 'candles_1m': 60312, 'derivatives_1m': 57440, 'liquidations': 8145, 'tickers_1m': 2880, 'trades_1m': 51197}, 'complete': True, 'messages': 7618701, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 2220, 'trades_duplicates': 0, 'trades_late': 0}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}, '2026-12-19': {'version': 2, 'rows': {'book_1m': 57600, 'candles_1m': 60313, 'derivatives_1m': 57440, 'liquidations': 5268, 'tickers_1m': 2880, 'trades_1m': 50468}, 'complete': True, 'messages': 7007708, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 3293, 'trades_duplicates': 0, 'trades_late': 0}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}, '2026-12-20': {'version': 2, 'rows': {'book_1m': 57600, 'candles_1m': 60312, 'derivatives_1m': 57405, 'liquidations': 5386, 'tickers_1m': 2880, 'trades_1m': 48762}, 'complete': True, 'messages': 6825571, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 3237, 'trades_duplicates': 0, 'trades_late': 0}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}, '2026-12-21': {'version': 2, 'rows': {'book_1m': 57600, 'candles_1m': 60367, 'derivatives_1m': 57520, 'liquidations': 5333, 'tickers_1m': 2880, 'trades_1m': 49254}, 'complete': True, 'messages': 6840623, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 3203, 'trades_duplicates': 0, 'trades_late': 0}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}, '2026-12-22': {'version': 2, 'rows': {'book_1m': 57600, 'candles_1m': 60268, 'derivatives_1m': 57400, 'liquidations': 10925, 'tickers_1m': 2880, 'trades_1m': 51022}, 'complete': True, 'messages': 8013991, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 1957, 'trades_duplicates': 1, 'trades_late': 0}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}, '2026-12-23': {'version': 2, 'rows': {'book_1m': 57600, 'candles_1m': 60186, 'derivatives_1m': 57323, 'liquidations': 4775, 'tickers_1m': 2880, 'trades_1m': 50172}, 'complete': True, 'messages': 6945710, 'losses': {'book_dropped': 0, 'book_samples_late': 0, 'book_snapshots_late': 2135, 'trades_duplicates': 0, 'trades_late': 477}, 'duplicate_keys': {'book_1m': 0, 'candles_1m': 0, 'derivatives_1m': 0, 'liquidations': 0, 'tickers_1m': 0, 'trades_1m': 0}}}

## Świece 1 min: WebSocket i REST

| Giełda | Para      | Rynek | Minuty      | Dziury | Z REST | Czeka | Nieuzupełnione | Porównane   | Maks. różnica OHLC | Niezgodne |
| ------ | --------- | ----- | ----------- | ------ | ------ | ----- | -------------- | ----------- | ------------------ | --------- |
| bybit  | AAVE-USDT | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | ADA-USDT  | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | APT-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| bybit  | ATOM-USDT | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| bybit  | AVAX-USDT | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | BCH-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| bybit  | BTC-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| bybit  | DOGE-USDT | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| bybit  | DOT-USDT  | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | ETC-USDT  | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| bybit  | ETH-USDT  | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |
| bybit  | FIL-USDT  | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |
| bybit  | LINK-USDT | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | LTC-USDT  | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |
| bybit  | NEAR-USDT | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | SOL-USDT  | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | TRX-USDT  | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| bybit  | UNI-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| bybit  | USDC-USDT | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | XLM-USDT  | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| bybit  | XRP-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | AAVE-USDT | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | ADA-USDT  | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| okx    | APT-USDT  | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |
| okx    | ATOM-USDT | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| okx    | AVAX-USDT | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |
| okx    | BCH-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | BTC-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | DOGE-USDT | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | DOT-USDT  | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |
| okx    | ETC-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | ETH-USDT  | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| okx    | FIL-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | LINK-USDT | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | LTC-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | NEAR-USDT | spot  | 10045/10077 | 32     | 32     | 0     | 0              | 10045/10045 | 0.0e+00            | 0         |
| okx    | SOL-USDT  | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| okx    | TRX-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | UNI-USDT  | spot  | 10046/10077 | 31     | 31     | 0     | 0              | 10046/10046 | 0.0e+00            | 0         |
| okx    | USDC-USDT | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| okx    | XLM-USDT  | spot  | 10047/10077 | 30     | 30     | 0     | 0              | 10047/10047 | 0.0e+00            | 0         |
| okx    | XRP-USDT  | spot  | 10048/10077 | 29     | 29     | 0     | 0              | 10048/10048 | 0.0e+00            | 0         |

## Historia (REST, Parquet)

Pary z danymi w roku:

- bybit:future:2026: 39
- bybit:perp:2020: 4
- bybit:perp:2021: 19
- bybit:perp:2022: 20
- bybit:perp:2023: 20
- bybit:perp:2024: 20
- bybit:perp:2025: 20
- bybit:perp:2026: 20
- bybit:spot:2021: 17
- bybit:spot:2022: 21
- bybit:spot:2023: 21
- bybit:spot:2024: 21
- bybit:spot:2025: 21
- bybit:spot:2026: 21
- okx:future:2020: 2
- okx:future:2021: 2
- okx:future:2022: 2
- okx:future:2023: 3
- okx:future:2024: 4
- okx:future:2025: 4
- okx:future:2026: 24
- okx:perp:2020: 18
- okx:perp:2021: 19
- okx:perp:2022: 20
- okx:perp:2023: 20
- okx:perp:2024: 20
- okx:perp:2025: 20
- okx:perp:2026: 20
- okx:spot:2020: 20
- okx:spot:2021: 20
- okx:spot:2022: 21
- okx:spot:2023: 21
- okx:spot:2024: 21
- okx:spot:2025: 21
- okx:spot:2026: 21

## Historia derywatów (funding i OI, decyzja M45)

| Giełda | Rodzaj  | Para      | Od         | Do         | Wiersze | Luki | Początek giełdy |
| ------ | ------- | --------- | ---------- | ---------- | ------- | ---- | --------------- |
| bybit  | funding | AAVE-USDT | 2021-05-13 | 2026-12-24 | 6154    | 0    | tak             |
| bybit  | funding | ADA-USDT  | 2021-03-18 | 2026-12-24 | 6323    | 0    | tak             |
| bybit  | funding | APT-USDT  | 2022-10-19 | 2026-12-24 | 4584    | 0    | tak             |
| bybit  | funding | ATOM-USDT | 2021-10-11 | 2026-12-24 | 5702    | 0    | tak             |
| bybit  | funding | AVAX-USDT | 2021-09-15 | 2026-12-24 | 5779    | 0    | tak             |
| bybit  | funding | BCH-USDT  | 2020-12-14 | 2026-12-24 | 6605    | 0    | tak             |
| bybit  | funding | BTC-USDT  | 2020-03-25 | 2026-12-24 | 7396    | 0    | tak             |
| bybit  | funding | DOGE-USDT | 2021-06-02 | 2026-12-24 | 6094    | 0    | tak             |
| bybit  | funding | DOT-USDT  | 2021-03-18 | 2026-12-24 | 6323    | 0    | tak             |
| bybit  | funding | ETC-USDT  | 2021-06-29 | 2026-12-24 | 6014    | 0    | tak             |
| bybit  | funding | ETH-USDT  | 2020-10-21 | 2026-12-24 | 6767    | 0    | tak             |
| bybit  | funding | FIL-USDT  | 2021-06-29 | 2026-12-24 | 6014    | 0    | tak             |
| bybit  | funding | LINK-USDT | 2020-10-21 | 2026-12-24 | 6767    | 0    | tak             |
| bybit  | funding | LTC-USDT  | 2020-10-21 | 2026-12-24 | 6767    | 0    | tak             |
| bybit  | funding | NEAR-USDT | 2021-10-11 | 2026-12-24 | 5702    | 0    | tak             |
| bybit  | funding | SOL-USDT  | 2021-06-29 | 2026-12-24 | 6374    | 0    | tak             |
| bybit  | funding | TRX-USDT  | 2021-08-31 | 2026-12-24 | 5824    | 0    | tak             |
| bybit  | funding | UNI-USDT  | 2021-03-18 | 2026-12-24 | 6323    | 0    | tak             |
| bybit  | funding | XLM-USDT  | 2021-08-31 | 2026-12-24 | 5824    | 0    | tak             |
| bybit  | funding | XRP-USDT  | 2021-05-13 | 2026-12-24 | 6154    | 0    | tak             |
| bybit  | oi_1h   | AAVE-USDT | 2021-05-13 | 2026-12-24 | 49230   | 0    | tak             |
| bybit  | oi_1h   | ADA-USDT  | 2021-03-18 | 2026-12-24 | 50577   | 0    | tak             |
| bybit  | oi_1h   | APT-USDT  | 2022-10-19 | 2026-12-24 | 36664   | 0    | tak             |
| bybit  | oi_1h   | ATOM-USDT | 2021-10-11 | 2026-12-24 | 45610   | 0    | tak             |
| bybit  | oi_1h   | AVAX-USDT | 2021-09-15 | 2026-12-24 | 46232   | 0    | tak             |
| bybit  | oi_1h   | BCH-USDT  | 2020-12-14 | 2026-12-24 | 52834   | 0    | tak             |
| bybit  | oi_1h   | BTC-USDT  | 2020-07-20 | 2026-12-24 | 56003   | 1    | tak             |
| bybit  | oi_1h   | DOGE-USDT | 2021-06-02 | 2026-12-24 | 48749   | 0    | tak             |
| bybit  | oi_1h   | DOT-USDT  | 2021-03-18 | 2026-12-24 | 50577   | 0    | tak             |
| bybit  | oi_1h   | ETC-USDT  | 2021-06-29 | 2026-12-24 | 48105   | 0    | tak             |
| bybit  | oi_1h   | ETH-USDT  | 2020-10-21 | 2026-12-24 | 54129   | 0    | tak             |
| bybit  | oi_1h   | FIL-USDT  | 2021-06-29 | 2026-12-24 | 48105   | 0    | tak             |
| bybit  | oi_1h   | LINK-USDT | 2020-10-21 | 2026-12-24 | 54129   | 0    | tak             |
| bybit  | oi_1h   | LTC-USDT  | 2020-10-21 | 2026-12-24 | 54129   | 0    | tak             |
| bybit  | oi_1h   | NEAR-USDT | 2021-10-11 | 2026-12-24 | 45610   | 0    | tak             |
| bybit  | oi_1h   | SOL-USDT  | 2021-06-29 | 2026-12-24 | 48105   | 0    | tak             |
| bybit  | oi_1h   | TRX-USDT  | 2021-08-17 | 2026-12-24 | 46926   | 0    | tak             |
| bybit  | oi_1h   | UNI-USDT  | 2021-03-18 | 2026-12-24 | 50577   | 0    | tak             |
| bybit  | oi_1h   | XLM-USDT  | 2021-08-17 | 2026-12-24 | 46926   | 0    | tak             |
| bybit  | oi_1h   | XRP-USDT  | 2021-05-13 | 2026-12-24 | 49230   | 0    | tak             |
| okx    | funding | AAVE-USDT | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | ADA-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | APT-USDT  | 2022-10-19 | 2026-12-24 | 4583    | 0    | tak             |
| okx    | funding | ATOM-USDT | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | AVAX-USDT | 2021-08-31 | 2026-12-24 | 5576    | 2    | tak             |
| okx    | funding | BCH-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | BTC-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | DOGE-USDT | 2021-08-31 | 2026-12-24 | 5490    | 2    | tak             |
| okx    | funding | DOT-USDT  | 2021-08-31 | 2026-12-24 | 5490    | 2    | tak             |
| okx    | funding | ETC-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | ETH-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | FIL-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | LINK-USDT | 2021-08-31 | 2026-12-24 | 5496    | 2    | tak             |
| okx    | funding | LTC-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | NEAR-USDT | 2021-08-31 | 2026-12-24 | 5496    | 2    | tak             |
| okx    | funding | SOL-USDT  | 2021-08-31 | 2026-12-24 | 5490    | 2    | tak             |
| okx    | funding | TRX-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | UNI-USDT  | 2021-08-31 | 2026-12-24 | 5496    | 2    | tak             |
| okx    | funding | XLM-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | funding | XRP-USDT  | 2021-08-31 | 2026-12-24 | 5499    | 2    | tak             |
| okx    | oi_1d   | AAVE-USDT | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | ADA-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | APT-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | ATOM-USDT | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | AVAX-USDT | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | BCH-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | BTC-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | DOGE-USDT | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | DOT-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | ETC-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | ETH-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | FIL-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | LINK-USDT | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | LTC-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | NEAR-USDT | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | SOL-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | TRX-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | UNI-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | XLM-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1d   | XRP-USDT  | 2023-12-31 | 2026-12-24 | 1090    | 0    | tak             |
| okx    | oi_1h   | AAVE-USDT | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | ADA-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | APT-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | ATOM-USDT | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | AVAX-USDT | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | BCH-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | BTC-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | DOGE-USDT | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | DOT-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | ETC-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | ETH-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | FIL-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | LINK-USDT | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | LTC-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | NEAR-USDT | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | SOL-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | TRX-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | UNI-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | XLM-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
| okx    | oi_1h   | XRP-USDT  | 2026-10-21 | 2026-12-24 | 1548    | 0    | tak             |
