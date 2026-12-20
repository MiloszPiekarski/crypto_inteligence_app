# Runbook: włączenie logowania Google i funkcji AI na staging

Rozszerzenie ścieżki pracy 07.12.2026 (ADR-0009, bramki G6p2 i G10p). Kod jest wdrożony
z **wyłączonym** logowaniem i AI. Bez sekretów:

- przycisk „Zaloguj przez Google” jest nieaktywny;
- narracje powstają z szablonów platformy;
- czat i generator pokazują komunikat o niedostępności.

Włączenie wymaga tylko sekretów właściciela, bez zmian w kodzie:

| Sekret                                                   | Gdzie                                   | Co włącza                                                                 |
| -------------------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------- |
| `google.GOOGLE_CLIENT_ID`, `google.GOOGLE_CLIENT_SECRET` | `infra/secrets/staging.enc.yaml` (SOPS) | `compose.login.yaml`: logowanie, konto, czat i generator dla zalogowanych |
| `llm.ANTHROPIC_API_KEY`                                  | `infra/secrets/staging.enc.yaml` (SOPS) | `compose.ai.yaml`: Narrator, Adwokat diabła, czat i generator na modelu   |
| `mail.RESEND_API_KEY`, `mail.GOATCASH_MAIL_FROM`         | `infra/secrets/staging.enc.yaml` (SOPS) | `compose.mail.yaml`: konta e-mailem i hasłem (sekcja 7), tylko z Google   |
| `ANTHROPIC_API_KEY`                                      | sekret środowiska GitHub `staging`      | jedno uruchomienie `llm-eval.yml` (dowód G10p z raportem kosztu)          |

Hasła kont bazy (`goatcash_users`, `goatcash_panel`) i sekret Better Auth tworzy `deploy.sh` na
serwerze (`infra/compose/staging/env.example/README.md`), bez udziału właściciela.

Zasady:

- wartości sekretów nigdy w czacie ani w repo (tylko Bitwarden, SOPS, sekrety GitHub);
- komendy sprawdzające wypisują tylko nazwy kluczy;
- wszystkie komendy zaczynają się od katalogu projektu.

## Koszt (przed krokiem 2)

- **Google OAuth:** bezpłatny (logowanie przez Google nie ma opłat za użytkownika).
- **Anthropic API:** płatne za użycie. Kod ma budżety dzienne w
  `services/platform/src/goatcash/llm/config/models.yaml`:
  - Narrator i Adwokat razem 0,05 USD/dzień (wcześniej 0,20; od wdrożenia po scaleniu
    12.12.2026, ADR-0009 (45));
  - czat 0,07 USD/dzień;
  - generator 0,03 USD/dzień;
  - łącznie najwyżej 0,15 USD/dzień; przy zapasie ok. 1 USD z limitu 10 USD to najwyżej
    ok. 7 dób w najgorszym razie.

  Po wyczerpaniu budżetu brama modeli przechodzi na szablony i komunikaty. Twardy limit
  łączny (zasada rozszerzenia: ≤ 10 USD **łącznie**, ADR-0009 „Zmiany”, wdrożenie) ustawia
  właściciel w konsoli: **kredyty przedpłacone 10 USD bez automatycznego doładowania**. Po
  ich wyczerpaniu API odrzuca wywołania, a panel przechodzi na szablony i komunikaty. Sam
  miesięczny limit workspace nie wystarcza, bo odnawia się co miesiąc.
- **`llm-eval`:** każdy przebieg z limitem w kodzie 1,5 USD (`--cap-usd 1.5` w `llm-eval.yml`,
  ADR-0009 (40)), osobny klucz unieważniany po uruchomieniu (krok 6). Stan 12.12.2026
  (audyt końcowy rozszerzenia): z limitu 10 USD zostaje ok. 1 USD, mniej niż limit jednego
  przebiegu i niż zapas 2 USD, więc kolejny przebieg tylko po decyzji właściciela
  (dokupienie kredytów albo zmiana limitu).
- **Wyłączenie w każdej chwili:** unieważnienie klucza w konsoli (od razu) albo usunięcie
  sekcji `llm` z SOPS i wdrożenie (sekcja „Wyłączenie”).

## 1. Klient OAuth Google (konsola Google Cloud, właściciel)

1. https://console.cloud.google.com/ → wybór projektu (albo „New project”, nazwa `goatcash`).
2. **APIs & Services → OAuth consent screen**:
   - User type **External**;
   - App name `GoatCash`;
   - support email i developer contact: adres właściciela;
   - Authorized domains: `goatcash.app`;
   - Scopes: `openid`, `email`, `profile` (bez innych);
   - Test users: konto Google właściciela.

   Tryb „Testing” wystarcza do pokazu (do 100 testowych użytkowników). „Publish app” dopiero na
   produkt.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type **Web application**, name `goatcash-staging`;
   - Authorized JavaScript origins: `https://app.goatcash.app`;
   - Authorized redirect URIs: **`https://app.goatcash.app/api/auth/callback/google`**
     (dokładnie tak, bez ukośnika na końcu).
4. Okno z Client ID i Client secret: oba do Bitwardena (wpis „GoatCash Google OAuth staging”).

Oczekiwany wynik: klient na liście Credentials z jednym redirect URI jak wyżej.
**STOP: napisz „klient Google gotowy”. Nie wklejaj ID ani sekretu do czatu.**

## 2. Klucz API Anthropic (konsola Anthropic, właściciel)

1. https://console.anthropic.com/ → **Settings → Workspaces → Create workspace**
   `goatcash-staging`.
2. **Settings → Billing:** kredyty przedpłacone **10 USD**, **automatyczne doładowanie
   (auto-reload) wyłączone**. To jest twardy limit łączny. **Koszt: 10 USD jednorazowo**
   (zakup kredytów jest płatnością; niewykorzystane kredyty zostają na koncie).
3. W workspace `goatcash-staging`: **Limits → Spend limit** = **10 USD** miesięcznie (drugi
   bezpiecznik).
4. **API keys → Create key** w workspace `goatcash-staging`, nazwa `goatcash-staging-api`.
   Wartość do Bitwardena (wpis „GoatCash Anthropic staging”). Klucz dla `llm-eval` tworzysz
   dopiero w kroku 6.

Oczekiwany wynik: kredyty 10 USD z wyłączonym auto-reload, klucz w workspace z limitem.
Stan faktyczny 08.12.2026: właściciel kupił **5 USD** kredytów bez auto-reload (niższy twardy
limit, zasada „≤ 10 USD łącznie” bez zmian; ADR-0009 „Zmiany”, pkt 29).
**STOP: napisz „klucz Anthropic gotowy, kredyty 10 USD bez auto-reload”. Nie wklejaj
klucza.**

## 3. Sekrety w SOPS (komputer właściciela)

```bash
cd ~/Documents/Millosz/crypto_app && git fetch origin && git checkout -b chore/staging-logowanie-ai origin/main
```

```bash
cd ~/Documents/Millosz/crypto_app && sops infra/secrets/staging.enc.yaml
```

W edytorze dopisz na końcu dwie sekcje (wartości wklejone z Bitwardena, bez cudzysłowów, w jednej
linii), zapisz i zamknij:

```yaml
google:
  GOOGLE_CLIENT_ID: <Client ID z kroku 1>
  GOOGLE_CLIENT_SECRET: <Client secret z kroku 1>
llm:
  ANTHROPIC_API_KEY: <klucz z kroku 2>
```

Sprawdzenie (wypisuje tylko nazwy kluczy i to, czy wartości mają format, którego wymaga
`deploy.sh`; bez wartości):

```bash
cd ~/Documents/Millosz/crypto_app && sops -d --output-type json infra/secrets/staging.enc.yaml | python3 -c 'import json,re,sys; d=json.load(sys.stdin); f={"GOOGLE_CLIENT_ID": r"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com", "GOOGLE_CLIENT_SECRET": r"GOCSPX-[A-Za-z0-9_-]+", "ANTHROPIC_API_KEY": r"sk-ant-[A-Za-z0-9_-]+"}; print({k: sorted(v) for k, v in d.items() if k in ("google", "llm")}, {k: bool(re.fullmatch(r, str(d[s].get(k, "")))) for s in ("google", "llm") for k, r in f.items() if k in d.get(s, {})})'
```

Oczekiwany wynik:
`{'google': ['GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET'], 'llm': ['ANTHROPIC_API_KEY']} {'GOOGLE_CLIENT_ID': True, 'GOOGLE_CLIENT_SECRET': True, 'ANTHROPIC_API_KEY': True}`.
`False` przy którejś zmiennej oznacza, że `deploy.sh` nie włączy tej funkcji (zwykle spacja albo
cudzysłów przy wklejaniu).
**STOP: wklej mi ten wynik.**

## 4. PR z sekretami i wdrożenie

```bash
cd ~/Documents/Millosz/crypto_app && git add infra/secrets/staging.enc.yaml && git commit -m "chore(staging): sekrety logowania Google i funkcji AI (SOPS)" && git push -u origin chore/staging-logowanie-ai
```

```bash
cd ~/Documents/Millosz/crypto_app && gh pr create --base main --title "chore(staging): sekrety logowania Google i funkcji AI" --body "Sekcje google i llm w SOPS (runbook docs/runbooks/logowanie-i-ai-staging.md)." --label E12c
```

Oczekiwany wynik: PR z jednym zmienionym plikiem `infra/secrets/staging.enc.yaml`, CI zielone
(`ci-ok`, `gate-guard`). Scalenie (squash) uruchamia `deploy-staging` na `main`.
**STOP: wklej mi numer PR; sprawdzę CI i wdrożenie przez API GitHuba.**

W logu kroku „wdrożenie” `deploy-staging` muszą być linie:

- `logowanie Google: włączone (compose.login.yaml)`;
- `funkcje AI na modelu: włączone (compose.ai.yaml)`;
- `konto goatcash_users: gotowe …` i `konto goatcash_panel: gotowe …`;
- `== wdrożono sha-…`.

## 5. Sprawdzenie w przeglądarce (właściciel)

1. https://app.goatcash.app/konto → **Zaloguj przez Google** → wybór konta testowego. Oczekiwane:
   powrót na `/konto`, imię i e-mail na stronie.
2. https://app.goatcash.app/zapytaj → pytanie „Jak wygląda ocena BTC?”. Oczekiwane: odpowiedź
   z odnośnikami do dowodów albo jawna odmowa (nie błąd serwera).
3. Strona aktywa (np. BTC z przeglądu) → sekcja narracji. Oczekiwane: po najbliższej ocenie
   (do godziny) źródło „model”, wcześniej „szablon platformy”.
4. https://app.goatcash.app/laboratorium → generator: „Przecięcie EMA 9 i 21 na Ethereum, stop
   loss 4%, ostatnie pół roku”. Oczekiwane: podgląd reguł i przycisk potwierdzenia; test rusza
   dopiero po potwierdzeniu. Zdanie o strategii spoza E11 (np. RSI) daje jawną odmowę, nie
   błąd.
5. `/konto` → **Wyloguj**. Oczekiwane: przycisk logowania wraca.

**STOP: napisz, które punkty działają; przy błędzie zrzut ekranu (bez danych konta Google).**

## 6. Jedna ewaluacja G10p na prawdziwym modelu

W konsoli Anthropic (workspace `goatcash-staging`) **API keys → Create key**, nazwa
`goatcash-llm-eval` (osobny klucz, żeby sekret w GitHubie nie dawał stałego dostępu do budżetu
serwera). Sekret środowiska GitHub (wartość wpisujesz w terminalu, nie w czacie):

```bash
cd ~/Documents/Millosz/crypto_app && gh secret set ANTHROPIC_API_KEY --env staging
```

```bash
cd ~/Documents/Millosz/crypto_app && gh workflow run llm-eval.yml --ref main
```

Oczekiwany wynik: przebieg `llm-eval` zielony, w podsumowaniu koszt ≤ 1,5 USD, artefakt
`llm-eval` (JSON z raportem i, od ADR-0009 (46), z tekstami opublikowanymi przez każdą rolę
w polu `published`).

Po przebiegu (dopiero gdy `gh run list --workflow llm-eval.yml` pokazuje `completed`; job,
który jeszcze nie wystartował, nie dostanie usuniętego sekretu): unieważnij klucz
`goatcash-llm-eval` w konsoli i usuń sekret:

```bash
cd ~/Documents/Millosz/crypto_app && gh secret delete ANTHROPIC_API_KEY --env staging
```

**STOP: wklej mi link do przebiegu.** Raport trafi do `docs/gates/G10p.md` jako dowód.

## 7. Poczta konta: rejestracja e-mailem (Resend, właściciel)

„Moje konto” z 08.12.2026 (ADR-0004 „Zmiany”) obsługuje rejestrację e-mailem i hasłem, nowe
hasło z linku i zmianę adresu. Wiadomości wysyła Resend (wybór właściciela 08.12.2026: darmowy
plan). Bez sekcji `mail` w SOPS panel ma tylko logowanie Google. Poczta działa tylko razem
z logowaniem Google (sekcje 1–4), bo baza kont i sieć wyjścia panelu są w `compose.login.yaml`.

**Koszt (przed założeniem konta):** asystent nie mógł otworzyć strony Resend z sesji w chmurze
(brak dostępu sieci do resend.com), więc **limitów darmowego planu nie sprawdził**. Przed
krokiem 1 otwórz https://resend.com/pricing i sprawdź:

- miesięczny i dzienny limit wiadomości w planie Free i liczbę domen;
- czy plan wymaga karty płatniczej;
- co się dzieje po przekroczeniu limitu: oczekiwane jest odrzucenie wysyłki, a nie opłata.

Jeśli plan wymaga karty albo nalicza opłaty po przekroczeniu limitu: **STOP, napisz mi
o tym przed założeniem konta**. Panel sam ogranicza liczbę wiadomości: 3 na adres i 10 na IP
na godzinę.

1. **Konto i domena (konsola Resend):** załóż konto na https://resend.com, potem **Domains →
   Add domain** → `goatcash.app` (region najbliżej serwera, jeśli jest wybór: UE).
   Resend pokaże rekordy DNS do dodania (zwykle MX i TXT/SPF na poddomenie wysyłki oraz TXT
   DKIM). Nazwy i wartości przepisz dokładnie z ekranu Resend, nie z tego runbooka.
2. **Rekordy w Cloudflare (DNS strefy `goatcash.app`):** dla każdego rekordu z kroku 1
   **Add record** z tym samym typem, nazwą i wartością, z proxy **wyłączonym** („DNS only”,
   szara chmurka). Rekordy MX i TXT nie zmieniają istniejących rekordów `app` i `api`.
   W Resend **Verify DNS records**. Oczekiwany wynik: domena „Verified” (zwykle kilka
   minut, czasem do kilku godzin).
   **STOP: napisz, czy domena jest zweryfikowana.**
3. **Klucz API (konsola Resend):** **API Keys → Create API key**, nazwa `goatcash-staging`,
   uprawnienie **Sending access** (tylko wysyłka, nie „Full access”), jeśli jest wybór
   domeny: `goatcash.app`. Klucz zaczyna się od `re_`. Zapisz go od razu w Bitwardenie
   (Resend pokazuje go raz).
4. **SOPS:** tak jak w sekcji 3 (`sops infra/secrets/staging.enc.yaml`), dopisz na końcu:

   ```yaml
   mail:
     RESEND_API_KEY: <klucz z kroku 3>
     GOATCASH_MAIL_FROM: GoatCash <konto@goatcash.app>
   ```

   Sprawdzenie (tylko nazwy kluczy i zgodność z formatem wymaganym przez `deploy.sh`):

   ```bash
   cd ~/Documents/Millosz/crypto_app && sops -d --output-type json infra/secrets/staging.enc.yaml | python3 -c 'import json,re,sys; m=json.load(sys.stdin).get("mail", {}); print(sorted(m), bool(re.fullmatch(r"re_[A-Za-z0-9_]+", str(m.get("RESEND_API_KEY", "")))), bool(re.fullmatch(r"[^<>\"]{1,64} <[^\s<>@]+@[^\s<>@]+\.[A-Za-z]{2,}>", str(m.get("GOATCASH_MAIL_FROM", "")))))'
   ```

   Oczekiwany wynik: `['GOATCASH_MAIL_FROM', 'RESEND_API_KEY'] True True`.
   **STOP: wklej mi ten wynik.**
5. **Wdrożenie:** PR z jednym plikiem `infra/secrets/staging.enc.yaml`, jak w sekcji 4
   (gałąź `chore/staging-poczta`, etykieta `E12d`). W logu kroku „wdrożenie” `deploy-staging`
   musi być linia `konta e-mailem: włączone (compose.mail.yaml)`. Raz po scaleniu wersji
   z tą sekcją uruchom `gh workflow run ansible-staging.yml --ref main` (skrypt
   `goatcash-render-env` usuwa wtedy `env/mail.env` po usunięciu sekcji `mail`, sekcja
   „Wyłączenie”).
6. **Sprawdzenie w przeglądarce:**
   1. https://app.goatcash.app/konto?widok=rejestracja → nazwa, Twój drugi adres e-mail,
      hasło (co najmniej 10 znaków). Oczekiwane: komunikat o wysłanym linku i wiadomość
      „GoatCash: potwierdzenie adresu e-mail” w skrzynce (sprawdź też spam).
   2. Link z wiadomości → **Potwierdź adres e-mail**. Oczekiwane: zalogowanie i „Moje konto”.
   3. **Bezpieczeństwo → zmiana hasła**, potem wylogowanie i logowanie nowym hasłem.
   4. **Wyloguj** → **Nowe hasło** → ten sam adres. Oczekiwane: wiadomość z linkiem;
      po ustawieniu hasła drugi raz ten sam link już nie działa.

   **STOP: napisz, które punkty działają.**

## 8. Rola administratora (właściciel, pełny E6)

Panel administratora (`/v1/admin/*`, rozmowa 02 ścieżki produktu) wymaga roli `admin`
w bazie. API jej nie nadaje (nadaje tylko `user` i `pro_tester`), a wyzwalacz z migracji 0020
odrzuca taką zmianę kontem procesu api. Rolę nadaje właściciel raz, na serwerze staging, po
pierwszym zalogowaniu na swoje konto (wtedy istnieje profil). Bezpłatne, odwracalne
(`role = 'user'` tą samą komendą).

1. Zaloguj się na https://app.goatcash.app/konto (Google albo e-mail).
2. Na serwerze staging (adres e-mail wpisz swój; komenda nie wypisuje sekretów):

   ```bash
   docker exec -i "$(docker ps -qf name=postgres | head -n 1)" psql -U postgres -d postgres \
     -v ON_ERROR_STOP=1 -v email='TWOJ_ADRES@example.com' \
     -c "UPDATE profiles SET role = 'admin' WHERE user_id = (SELECT id FROM \"user\" WHERE email = :'email') RETURNING role"
   ```

   Oczekiwane: jedna linia `admin` i `UPDATE 1`. `UPDATE 0`: brak profilu (najpierw krok 1).

   **STOP: wklej wynik (bez adresu e-mail).**

**Bez Tailscale na komputerze właściciela (od 19.12.2026):** to samo robi workflow
`staging-admin.yml` (tylko ręcznie, środowisko `staging`, tylko `main`). Adres konta jest
w sekrecie środowiska, nie w wejściu workflow ani w logu (repo publiczne). Rola i wpis audytu
`rola_zmieniona` zmieniają się w jednej transakcji, a gdy adres nie pasuje do dokładnie
jednego konta z profilem, transakcja jest wycofana.

1. Zaloguj się na https://app.goatcash.app/konto (jak w kroku 1).
2. Sekret ze swoim adresem (komenda pyta o wartość, nie wpisuj jej w linii komend):

   ```bash
   cd ~/Documents/Millosz/crypto_app && gh secret set STAGING_ADMIN_EMAIL --env staging
   ```

3. Uruchomienie i wynik:

   ```bash
   cd ~/Documents/Millosz/crypto_app && gh workflow run staging-admin.yml --ref main -f akcja=nadaj-admina && sleep 15 && gh run watch "$(gh run list --workflow staging-admin.yml --limit 1 --json databaseId -q '.[0].databaseId')" --exit-status
   ```

   Oczekiwane: przebieg zielony, w zakładce Summary `zmienione=1 audyt=1 rola=admin`
   i `zatwierdzone`. `zmienione=0`: brak profilu (najpierw krok 1). Odebranie roli:
   `-f akcja=odbierz-admina`.

   **STOP: wklej mi numer przebiegu.**

**Silne logowanie administratora (od 19.12.2026, ADR-0004 pkt 6, „Zmiany” 19.12.2026):** sekcja
„Administrator” i `/v1/admin/*` działają tylko w sesji zalogowanej przez Google, kluczem
passkey albo hasłem z kodem z aplikacji (TOTP), nie starszej niż 12 godzin. Sesje sprzed
wdrożenia tej zmiany są słabe: po wdrożeniu wyloguj się i zaloguj ponownie jednym z tych
sposobów. Przy sesji z samego hasła sekcja „Administrator” mówi, co zrobić. Zmiana drugiego
składnika (TOTP, passkey, Google) na koncie administratora też wymaga takiej sesji.

Ten sam workflow z `-f akcja=uprawnienia-logow` wypisuje tryb i właściciela plików logów
kontenerów (#139), bez treści plików.

## Wyłączenie albo wycofanie

Warunek (jednorazowo, po scaleniu wersji z tym runbookiem): skrypt serwera
`goatcash-render-env` usuwa `env/google.env`, `env/llm.env` albo `env/mail.env`, gdy sekcji
nie ma w SOPS.
Trafia na serwer przez Ansible, więc raz uruchom:

```bash
cd ~/Documents/Millosz/crypto_app && gh workflow run ansible-staging.yml --ref main
```

Oczekiwany wynik: przebieg `ansible-staging` zielony. Bez tego stary skrypt zostawiłby plik
i funkcja zostałaby włączona po usunięciu sekcji (wtedy unieważnienie klucza w konsoli
wyłącza ją od razu).

- **Tylko AI:** usuń sekcję `llm` w `sops infra/secrets/staging.enc.yaml`, PR, scalenie. W logu
  wdrożenia: `funkcje AI na modelu: wyłączone`. Klucz unieważnij w konsoli Anthropic.
- **Logowanie:** usuń sekcję `google` jak wyżej. W logu: `logowanie Google: wyłączone`.
  Panel wraca do sieci `front` bez bazy i internetu, a endpointy kont dają 503. Konta i dane
  użytkowników zostają w bazie. Klienta OAuth usuń albo wyłącz w konsoli Google.
- **Tylko poczta konta:** usuń sekcję `mail` jak wyżej. W logu: `konta e-mailem: wyłączone`.
  Konta założone e-mailem zostają, ale bez logowania hasłem (wejdą przez Google na ten sam,
  potwierdzony adres). Klucz unieważnij w konsoli Resend (**API Keys**). Wiadomości w logach
  panelu: `poczta: dostawca odpowiedział <kod>` (bez adresów odbiorców).
- **Awaria logowania po wdrożeniu:** logi panelu na serwerze `docker compose logs web --tail 100`
  (katalog `/srv/goatcash/compose`; plik `.env` z `COMPOSE_FILE` wskazuje nakładki tego
  wdrożenia). Najczęstsze przyczyny:
  - `redirect_uri_mismatch`: zły URI w kroku 1.3;
  - `access_denied`: konto spoza „Test users”.
- Rotacja sekretów: `docs/runbooks/rotacja-sekretow.md`.
