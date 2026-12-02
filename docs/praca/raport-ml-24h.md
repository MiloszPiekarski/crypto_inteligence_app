# Raport walk-forward modelu ML, horyzont 24 h (E8, G8p)

**Stan: ⏳ brak wyników.** Raport powstaje z przebiegu workflow `ml-report.yml` na `main`
na prawdziwych danych staging (20 par od 2023-01-01). Workflow da się uruchomić dopiero po
scaleniu E8 (a E8 po G7p), za zgodą właściciela (decyzje 01.12.2026, karta E8 w roadmapie).
Wtedy w tym pliku znajdzie się raport z joba `ml-report` przepisany bez zmian, z ID przebiegu
i commitem, a obok porównanie z punktami odniesienia i agentami z E7 (lista „Po G7p”
w `docs/gates/G8p.md`). Do tego czasu nie ma tu żadnych liczb: wyniki rozpoznania na
świecach OKX z sesji asystenta służyły tylko strojeniu (czas, pamięć) i nie są wynikiem.

## Co będzie w raporcie (generuje `goatcash.ml`, `render`)

1. **Dane:** pary, okres, liczba wierszy (rozwojowe i zbiór zamknięty), odsetek wzrostów,
   hash świec (definicja jak `data_hash` E7), hash zbioru, wersja `fs-1p`, cechy w modelu
   i cechy odrzucone przez strażnika wycieku z powodem.
2. **Walidacja walk-forward:** początek zbioru zamkniętego (00:00 UTC), purging 24 h,
   przerwa embarga, foldy (okresy w UTC, liczności, Brier, AUC, ECE, pokrycie q10–q90 na
   wybranej kombinacji), wyniki siatki 8 kombinacji, wybrane parametry.
3. **Zbiór zamknięty** (jedyna ocena na nim): `ml_forecaster` względem punktów odniesienia
   (Brier, log-loss, AUC, ECE; pinball, pokrycie q10–q90 z celem 75–85%, q05–q95, q25–q75,
   szerokość przedziału 80%), osobno na prognozach z 00:00 UTC (metryki główne, bez
   nakładania) i na wszystkich godzinach (z adnotacją o nakładaniu się etykiet).
4. **Kalibracja:** koszyki ECE (średnie p i częstość wzrostów).
5. **Wnioski:** przewaga albo jawny „brak przewagi” (kierunek i kwantyle), agent
   eksperymentalny przy ECE > 0,05, pokrycie w celu albo poza nim.
6. **Ograniczenia:** nakładanie się etykiet, założenie wymienności w CQR, brak testu
   istotności i retreningu w czasie zbioru zamkniętego, tymczasowe punkty odniesienia E8.

Metody: `docs/praca/metody.md`, sekcja 5. Bramka: `docs/gates/G8p.md`.
