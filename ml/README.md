# ml

Kod treningu i inferencji modeli ML jest w pakiecie `goatcash.ml`
(`services/platform/src/goatcash/ml`, roadmapa E8, ścieżka pracy). Trening uruchamia
skrypt `python -m goatcash.ml train` (lokalnie albo w workflow `ml-report.yml`), a wynik
(artefakt agenta `ml_forecaster` z manifestem i raport walk-forward) powstaje poza repo:
w katalogu `--out` albo jako artefakt przebiegu GitHub Actions. Ten katalog jest na
notatniki i materiały pomocnicze, bez danych i bez modeli (dane rynkowe i artefakty nie
trafiają do repozytorium).

Opis metod: `docs/praca/metody.md`, sekcja 5. Bramka: `docs/gates/G8p.md`.
