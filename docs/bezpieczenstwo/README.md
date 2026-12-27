# Bezpieczeństwo, wydajność i odporność (E15, bramka G15)

| Plik                               | Co                                                                            | Kontrola                       |
| ---------------------------------- | ----------------------------------------------------------------------------- | ------------------------------ |
| [asvs-l2.yaml](asvs-l2.yaml)       | lista kontrolna OWASP ASVS 4.0.3 poziom 2: status, dowód, ważność i opis luki | `make asvs-check`              |
| [degradacja.md](degradacja.md)     | zachowanie przy awarii każdej zależności (oczekiwane według kodu, pomiar)     | pomiar w PR 2 rozmowy 09       |
| [dr.md](dr.md)                     | ćwiczenie DR: RTO i RPO (dowody cząstkowe i procedura ćwiczenia G15)          | pomiar na stagingu po 24.12    |
| [obciazenie.md](obciazenie.md)     | k6 beta × 10 na stagingu i profil przyczyny opóźnień (NF-02)                  | `load-test-staging.yml`        |
| [zap.md](zap.md)                   | pełny skan OWASP ZAP stagingu: alerty i ocena każdego                         | `load-test-staging.yml`        |
| [dane-osobowe.md](dane-osobowe.md) | mapa danych osobowych: gdzie leżą, kto ma dostęp, retencja, pseudonimizacja   | przegląd przy zmianie schematu |

SBOM: `make sbom-test` (źródła) i job obrazów w `.github/workflows/ci.yml` (artefakt
`sbom-<usługa>`). Runbooki incydentów: `docs/runbooks/README.md`. Model zagrożeń:
`docs/architektura/stride.md`. Stan prac: `docs/produkt/stan/09.md`.

Podsumowanie przeglądu ASVS wypisuje `make asvs-check` (liczby wymagań według statusu
i otwartych luk według ważności), więc nie powielamy go tutaj.
