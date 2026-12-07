# Recenzja: wyjątek Trivy dla docstringów SDK Anthropic (rozszerzenie 07.12.2026, część C)

Niezależny recenzent (osobny agent; obowiązkowy przy zmianie obsługi sekretów, tryb ścieżki
pracy pkt 5; zgoda ogólna właściciela 07.12.2026). Przedmiot: commit 8c0808c na gałęzi PR #229
(`.github/trivy-secret.yaml` z globalnym `allow-rules` po ścieżce, `TRIVY_SECRET_CONFIG`
w krokach Trivy, test w `scripts/tests/test_workflows.py`).

## Problem

Po dodaniu SDK `anthropic` (część C) skan obrazów platform i executor (Trivy, `exit-code 1`)
zgłosił CRITICAL „Google (gcp-service-account)” w 7 plikach SDK
(`/app/.venv/lib/python3.12/site-packages/anthropic/...`, moduł Managed Agents). Wbudowana
reguła dopasowuje sam napis `"type": "service_account"`, który SDK ma w docstringach.

## Jak recenzent sprawdzał

- Kod trivy-action przy przypiętym SHA (`ed142fd…`, `action.yaml`, `entrypoint.sh`).
- Trivy v0.70.0, tę wersję akcja v0.36.0 instaluje domyślnie. Suma SHA256 zgodna z `checksums.txt`.
- Obraz testowy `FROM scratch` z tymi samymi ścieżkami (6 plików `.py` z SDK 2.12.0 i `.pyc`)
  plus atrapy sekretów:
  - token w formacie GitHub PAT w pliku z wyjątku;
  - `/app/config/sa.json` z `"type": "service_account"`.
- Bez konfiguracji: dokładnie te same 7 plików co w CI, plus atrapy.
- Treść plików: we wszystkich 7 trafienie to tylko docstring. W reszcie `site-packages` reguła
  nie ma trafień. Fałszywy alarm potwierdzony.

## Ustalenia

| Nr  | Waga     | Ustalenie                                                                                                                                                                           |
| --- | -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R1  | ważne    | Globalny `allow-rules` po `path` wyłącza **wszystkie** reguły sekretów dla tych plików. Atrapa `github-pat` w pliku z wyjątku znikała ze skanu. Komentarz mówił tylko o regule GCP. |
| R2  | drobne   | Regex ścieżki to iloczyn katalogów, nazw i rozszerzeń (48 kombinacji), np. łapie `types/beta/__pycache__/agent_create_params.cpython-312.pyc`.                                      |
| R3  | bez uwag | `TRIVY_SECRET_CONFIG` w `env` kroku działa z trivy-action v0.36.0. Brakujący plik konfiguracji daje exit 1 (bezpieczna awaria).                                                     |
| R4  | ważne    | Test nie wykrywał rozszerzenia wyjątku, np. na `anthropic/.*\.py`.                                                                                                                  |
| R5  | drobne   | Test sprawdzał regex modułem `re`, a Trivy używa RE2.                                                                                                                               |
| R6  | drobne   | Test nie blokował innych dróg wyłączenia skanu: `scanners`, `skip-*`, `trivy.yaml` i `.trivyignore` w katalogu roboczym.                                                            |

Werdykt recenzenta: **akceptuję po poprawkach** (R1, R4).

Porównanie wariantów, wszystkie sprawdzone przez recenzenta na Trivy 0.70.0:

| Wariant                                                                            | GCP w 7 plikach | inny sekret w pliku z wyjątku | GCP gdzie indziej |
| ---------------------------------------------------------------------------------- | --------------- | ----------------------------- | ----------------- |
| A: `.trivyignore.yaml`, `secrets: id: gcp-service-account`, dokładne `paths` z `/` | pominięte       | wykryty                       | wykryty           |
| B: `disable-rules` + kopia reguły z własnym `allow-rules`                          | pominięte       | wykryty                       | wykryty           |
| C: `allow-rules.regex` po treści                                                   | nie działa      | –                             | –                 |

## Rozstrzygnięcia

| Nr  | Decyzja                                                                                                                                                                                                                                                                                                                               | Gdzie                                                  |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| R1  | Naprawione: wariant A. `.github/trivyignore.yaml` (tylko `gcp-service-account`, 7 dokładnych ścieżek z wiodącym `/`), wejście `trivyignores` w obu krokach Trivy, usunięte `.github/trivy-secret.yaml` i `TRIVY_SECRET_CONFIG`. Wariant A zamiast B: B wymagałby kopii wbudowanej reguły, która nie dostawałaby poprawek z upstreamu. | `.github/trivyignore.yaml`, `.github/workflows/ci.yml` |
| R2  | Rozwiązane przez R1: dokładne ścieżki, bez wzorców.                                                                                                                                                                                                                                                                                   | jw.                                                    |
| R3  | Bez zmian.                                                                                                                                                                                                                                                                                                                            | –                                                      |
| R4  | Naprawione: `test_trivy_ignore_is_narrow` wymaga jednego wpisu `gcp-service-account` i listy ścieżek **równej** 7 plikom (bez `*`, `?` i katalogów), bez innych sekcji.                                                                                                                                                               | `scripts/tests/test_workflows.py`                      |
| R5  | Rozwiązane przez R1: brak regexu.                                                                                                                                                                                                                                                                                                     | –                                                      |
| R6  | Naprawione: test wymaga dokładnego zestawu `with` kroków Trivy (bez `scanners`, `skip-*` i `trivy-config`) i braku `env`, a także braku plików konfiguracji Trivy w korzeniu repozytorium (`trivy.yaml`, `.trivyignore`, `.trivyignore.yaml`, `trivy-secret.yaml`).                                                                   | jw.                                                    |

Znana wada wariantu A (zapisana jawnie): dokumentacja Trivy oznacza `.trivyignore.yaml` jako
EXPERIMENTAL. Jeśli kolejna wersja Trivy zmieni format, wyjątek przestanie działać, wróci
alarm i CI będzie czerwone. Wyjątek się wtedy nie rozszerzy. Decyzja asystenta, zgoda ogólna
właściciela 07.12.2026.
