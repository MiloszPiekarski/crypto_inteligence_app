# ADR-0015: Hosting produkcji (E16): wariant A albo B, adresy i oddzielenie od stagingu

- **Status:** przyjęta jako kierunek 28.12.2026: właściciel, pytany o wariant i kwotę,
  odpowiedział „zrob tak zeby efket byl jak najelpszy”, co asystent odczytał jako zgodę na
  rekomendowany **kierunek: wariant B (Hetzner Cloud CAX31 w UE), szacunek ok. 22–30 USD
  miesięcznie**. To **nie jest zgoda na wydatek**: zakup serwera, dodanie metody płatności,
  `terraform apply` i każde inne płatne uruchomienie wymagają osobnego, jednoznacznego „tak”
  właściciela z kwotą w chwili zakupu (twardy stop kosztowy, `CLAUDE.md`, „Tryb ścieżki
  produktu”, pkt 6; ustalenie z rozmową 01 z 28.12.2026). Zakup robi wyłącznie właściciel
- **Data:** 2026-12-20
- **Etap:** E16 (inwentaryzacja E16-1, E16-2)
- **Źródło:** roadmapa, karta E16 (zakres prac 1–2); `fundamenty.md`, sekcja 9 (koszty);
  ADR-0007 (staging, limity Always Free); ADR-0006 (executor bota); prompt rozmowy 10
  (`docs/produkt/rozmowy/10-produkcja-i-utrzymanie.md`)

## Kontekst

Karta E16 każe wybrać hosting produkcji „na podstawie wyników E15”: wariant **A** (Oracle
powiększony) albo **B** (VPS w UE). Od E16 roadmapa zakłada utrzymanie 60–140 USD miesięcznie,
z czego serwer to 0–30 USD, a reszta to głównie LLM (W3, osobna decyzja) i dane.

Fakty, które przesądzają o kształcie decyzji:

1. **Always Free Oracle jest w całości zajęty przez staging.** ADR-0007, punkt 1: limit A1 to
   1500 OCPU-godzin i 9000 GB-godzin miesięcznie, a maszyna staging 2 OCPU / 12 GB zużywa 1488
   i 8928. Dyski: 200 GB z 200 GB. Każda maszyna produkcyjna w Oracle jest więc **w całości
   płatna** (konto Pay As You Go), a druga A1 może dodatkowo trafić na brak pojemności
   w regionie Amsterdam (znany problem A1).
2. **Staging zostaje.** To środowisko testowe właściciela z sygnałami (ADR-0011) i miejsce
   pomiarów bramek (G20a do 24.12.2026, później G20b i dalsze). Wariant „produkcja w Always
   Free, staging wyłączony” odpada.
3. **Obrazy są arm64** (podpisane w GHCR, `ci.yml`), a cały stos działa w Docker Compose na
   jednym serwerze (ADR-0007). Produkcja ma być tym samym stosem, z osobną bazą, osobnymi
   sekretami (klucz age `production` jest już w `infra/secrets/.sops.yaml`) i ręcznym
   zatwierdzaniem wdrożeń.
4. **Bot w produkcji nie handluje.** Bot E14 pracuje wyłącznie w trybie papierowym i na
   testnecie, dopóki właściciel jawnie nie zdecyduje inaczej (`CLAUDE.md`, pkt 6); krok M7
   należy do Mózgu AI. Executor (ADR-0006, mikro-VM z OCI Vault) nie jest więc potrzebny na
   starcie produkcji.

## Warianty i koszt miesięczny

Kwoty orientacyjne z cenników dostawców; **potwierdza je właściciel przy zakupie** (Oracle
liczy za godzinę, Hetzner ma miesięczny limit opłaty i liczy za godzinę przy wcześniejszym
usunięciu). Wszystkie warianty zostawiają staging bez zmian.

| Wariant                                                                                         | Maszyna                                                  | Koszt serwera (miesięcznie)                                                                                                                                                         | Kopie R2           | Razem infrastruktura |
| ----------------------------------------------------------------------------------------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------ | -------------------- |
| **A1:** Oracle A1 jak staging                                                                   | 2 OCPU / 12 GB arm64 + dysk 50 GB + wolumen 100 GB       | ok. 28 USD (744 h × 2 OCPU × ok. 0,01 USD + 744 h × 12 GB × ok. 0,0015 USD) + dyski ok. 4 USD                                                                                       | 0–2 USD (limit R2) | **ok. 32–34 USD**    |
| **A2:** Oracle A1 powiększony                                                                   | 4 OCPU / 24 GB arm64 + dyski jak wyżej                   | ok. 56 USD + dyski ok. 4 USD                                                                                                                                                        | 0–2 USD            | **ok. 60–62 USD**    |
| **B (rekomendacja):** Hetzner Cloud CAX31 w UE (Falkenstein albo Norymberga, DE; albo Helsinki) | 8 vCPU arm64 (Ampere) / 16 GB / 160 GB NVMe, 20 TB ruchu | 15,99–20,99 EUR netto według cennika z 2026 (podwyżka cen w 2026; obie kwoty pojawiają się w tabeli dostawcy); z VAT 23% dla osoby prywatnej ok. 20–26 EUR; adres IPv4 ok. 0,50 EUR | 0–2 USD            | **ok. 22–30 USD**    |
| **C:** produkcja w Always Free kosztem stagingu                                                 | —                                                        | 0 USD                                                                                                                                                                               | 0–2 USD            | odrzucony (pkt 2)    |

Źródła cen: Hetzner, strona „Cost-optimized” (https://www.hetzner.com/cloud/cost-optimized)
i komunikat o zmianie cen (https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/);
Oracle, cennik A1 (https://www.oracle.com/cloud/compute/arm/pricing) i lista cen
(https://www.oracle.com/europe/cloud/price-list/); limity Always Free: ADR-0007. Strona
Oracle nie zwraca automatom stawek, więc stawki A1 (ok. 0,01 USD za OCPU-godzinę i ok.
0,0015 USD za GB-godzinę) trzeba potwierdzić w konsoli (kalkulator kosztów) przed zakupem.

Koszt LLM (W3) i płatne dane nie są częścią tej decyzji; mają własne zgody.

## Decyzja (kierunek przyjęty 28.12.2026; wydatek wymaga osobnego „tak” z kwotą)

**Kierunek: wariant B, Hetzner Cloud CAX31 w UE, szacunek ok. 22–30 USD miesięcznie; rekomendacja asystenta przyjęta jako kierunek 28.12.2026. Zakup dopiero po osobnym „tak” właściciela z kwotą.**
Uzasadnienie:

- **najtaniej przy największym zapasie:** 8 vCPU / 16 GB to dwa razy więcej niż staging (który
  w tygodniu G20a ma p95 CPU 63,5% przy progu 70%) za mniej niż A1 2/12 i o połowę mniej niż A2;
- **brak loterii pojemności A1** i brak ryzyka, że produkcja „zje” limity Always Free stagingu
  (osobny dostawca = osobny rachunek, osobne limity);
- **rozdzielenie awarii:** blokada albo awaria konta Oracle nie kładzie naraz stagingu
  i produkcji; kopie produkcji są w R2 (Cloudflare), poza obydwoma dostawcami serwerów;
- **ten sam stos:** arm64, Ubuntu 24.04, Docker Compose, Tailscale, Ansible z `infra/ansible/`
  bez zmian ról; różni się tylko moduł Terraform (provider `hcloud` zamiast `oci`).

Koszty wariantu B, których nie ma w A: nowe konto u dostawcy (zakłada właściciel), nowy provider
Terraform z plikiem blokady, zapora Hetzner Cloud Firewall zamiast NSG (ta sama reguła: 443
tylko z zakresów Cloudflare, bez 22). Gdy właściciel woli jednego dostawcę, rekomendacja
zapasowa to **A1** (najmniejsza zmiana kodu: kopia modułu `infra/terraform/oci`).

### Wspólne dla obu wariantów (decyzja asystenta, zgoda ogólna właściciela 16.12.2026)

Te punkty nie kosztują i nie zależą od dostawcy; właściciel może je zmienić jednym zdaniem.

1. **Adresy w becie: `beta.goatcash.app` (panel) i `beta-api.goatcash.app` (API).** Staging
   zostaje pod `app.goatcash.app` i `api.goatcash.app` bez zmian (nie ruszamy stagingu w tygodniu
   G20a ani później bez potrzeby). Nazwy jednopoziomowe, bo darmowy certyfikat brzegowy
   Cloudflare (Universal SSL) obejmuje tylko `*.goatcash.app`, nie `*.*.goatcash.app`.
   Przeniesienie produkcji na `goatcash.app` przy GA (i ewentualnie stagingu na
   `staging*.goatcash.app`) to osobna decyzja przy GA (lista gotowości, E16-9).
2. **Osobno od stagingu:** osobna baza na osobnym serwerze, osobny bucket kopii
   `goatcash-production-backups` (repozytorium pgBackRest `/production`), osobny klucz age
   (`production.enc.yaml`), osobny klucz SSH wdrożeń i osobny tag Tailscale
   (`tag:goatcash-production`, ACL: tag CI produkcji tylko do tego węzła).
3. **Wdrożenie tylko ręczne z zatwierdzeniem:** `deploy-production.yml` uruchamiany ręcznie
   (`workflow_dispatch`, bez wejść) dla commitu, na którym stoi `main` w chwili uruchomienia, job w GitHub Environment `production`
   z wymaganym recenzentem (właściciel) i ograniczeniem do gałęzi `main`; ten sam podpisany
   obraz co staging (cosign, `ci.yml` z `main`); wymagane zielone `ci-ok` i udane `deploy-staging.yml` tego samego commitu. Sekrety chroni polityka środowiska (recenzent, gałąź `main`, bez obejścia przez administratora), nie kroki workflow.
4. **Bez executora i bez prawdziwego handlu** w produkcji do decyzji właściciela (pkt 4
   kontekstu, M7).
5. **Pliki produkcji to nakładka na staging, nie kopia:** `infra/compose/production/` zawiera
   tylko to, co się różni (`render.py`: podmiany adresów w Caddyfile i `compose.login.yaml`,
   bucket pgBackRest, etykieta środowiska OTel; plik adresów testu dymnego); reszta stosu jest wspólna, więc poprawka stagingu automatycznie
   trafia do produkcji przy kolejnym wdrożeniu.

## Rozważane alternatywy

| Opcja                           | Za                                                                | Przeciw                                                                                    |
| ------------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| A1: Oracle A1 2/12              | jeden dostawca, moduł Terraform prawie gotowy (kopia `oci`)       | ok. 32–34 USD za połowę zasobów B; ryzyko braku pojemności A1; wspólne konto ze stagingiem |
| A2: Oracle A1 4/24              | jak A1, więcej zasobów                                            | ok. 60–62 USD, cały budżet infrastruktury z roadmapy                                       |
| B: Hetzner CAX31 (rekomendacja) | najtaniej, najwięcej zasobów, osobny dostawca, ten sam stos arm64 | nowe konto i provider Terraform; brak OCI Vault (nie jest potrzebny bez executora)         |
| C: produkcja w Always Free      | 0 USD                                                             | wymaga wyłączenia stagingu (pkt 2 kontekstu)                                               |
| Produkcja na serwerze stagingu  | 0 USD                                                             | brak osobnej bazy wymaganej przez kartę E16; staging już blisko progu CPU                  |

## Konsekwencje

- **Po „tak” właściciela z wariantem i kwotą** asystent dodaje moduł Terraform
  `infra/terraform/production` dla wybranego wariantu (w tej sesji bez dostępu do rejestru
  Terraform, więc plik blokady providera powstaje w CI albo u właściciela), rekord DNS bety
  w `infra/terraform/cloudflare` i bucket R2; **`terraform plan`, `terraform apply`, DNS,
  konto u dostawcy, klucze age i sekrety produkcji robi właściciel** (runbook
  `docs/runbooks/produkcja.md`). Przewidywany plan dla wariantu B: ok. 8 zasobów do dodania
  (serwer, zapora, klucz SSH, klucz Tailscale, 2 rekordy DNS, certyfikat Origin CA, bucket R2),
  0 zmian, 0 usunięć; dokładne liczby poda `terraform plan` przed `apply`.
- **Przed pierwszym wdrożeniem** potrzebne są zmiany w modułach aplikacji (nie w plikach tej
  rozmowy, uzgodnienie przez rozmowę 01): adres panelu w CORS API jest stały
  (`http_api/security.py`, `APP_ORIGIN = "https://app.goatcash.app"`), panel ma stałe
  `noindex` dla stagingu (`apps/web/app/layout.tsx`), a nakładka logowania ma stały adres
  `https://app.goatcash.app` (`infra/compose/staging/compose.login.yaml`; w produkcji nadpisuje
  go nakładka produkcji). Bez tych zmian panel bety nie pobierze danych z API po stronie
  przeglądarki.
- Koszt infrastruktury produkcji: ok. 22–30 USD miesięcznie (B) w budżecie 0–30 USD na serwer
  z `fundamenty.md`, sekcja 9. Cofnięcie: usunięcie serwera (Hetzner liczy za godziny do limitu
  miesięcznego); dane produkcji są wtedy tylko w kopiach R2.
- Sprawdzenie, że decyzja była dobra: bramka G16 (30 dni bety, dostępność ≥ 99,5%) i przegląd
  kosztów co miesiąc (E17-5).
