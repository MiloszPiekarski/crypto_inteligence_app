# Runbook: skaner tokenów Solana na stagingu (E18, bramka G18)

Skaner (`/skaner` w panelu, `GET /v1/onchain/tokens/{mint}`) potrzebuje adresu RPC dostawcy
z kluczem. Bez niego API odpowiada 503 („skaner bez klucza RPC”), a strona pokazuje stan błędu.
Kod jest gotowy (#440, #470, #480, #506); ten runbook prowadzi od klucza do działającego skanera.

| Sekret                           | Gdzie                                   | Co włącza                                                         |
| -------------------------------- | --------------------------------------- | ----------------------------------------------------------------- |
| `solana.GOATCASH_SOLANA_RPC_URL` | `infra/secrets/staging.enc.yaml` (SOPS) | `compose.solana.yaml`: api z siecią `solana-egress` i skan tokenu |

Bez sekcji `solana` wdrożenie niczego nie zmienia: api nie ma wyjścia do internetu.

## 0. Koszt (przeczytaj przed rejestracją)

Plan darmowy Helius (stan z 20.12.2026: 0 zł, ok. 1 mln kredytów miesięcznie, 10 zapytań/s).
Asystent nie mógł sprawdzić cennika z sesji w chmurze, więc **przed założeniem konta sprawdź
na <https://www.helius.dev/pricing>, że plan Free kosztuje 0 zł i nie wymaga karty**.

**STOP**, jeśli rejestracja prosi o kartę albo plan Free nie istnieje: nic nie zakładaj
i napisz asystentowi. Plan płatny (np. Developer) to twarda stopa: tylko po Twoim „tak”
z kwotą.

Skaner sam pilnuje budżetu: najwyżej 80% kredytów planu w miesiącu UTC, 800 kredytów na skan,
2 skany naraz, 20 nowych skanów na konto i 60 łącznie na dobę, wynik w cache 10 minut. Po
wyczerpaniu limitu skan kończy się jako „niepełny” (nigdy „czysty”), a API zwraca 429.

Cofnięcie: usunięcie sekcji `solana` z SOPS (punkt 4) i unieważnienie klucza w panelu Helius.

## 1. Klucz (właściciel)

1. Załóż konto na <https://dashboard.helius.dev> (plan Free).
2. W panelu: **Endpoints** (albo **RPCs**) → skopiuj adres **Mainnet**. Wygląda tak:
   `https://mainnet.helius-rpc.com/?api-key=<klucz>`.
3. Nie wklejaj adresu nigdzie poza SOPS (ani w czacie, ani w zgłoszeniu: klucz jest częścią
   adresu).

## 2. Sekcja `solana` w SOPS (właściciel)

```bash
cd ~/Documents/Millosz/crypto_app && git switch main && git pull && git switch -c ci/E18-solana-klucz && sops infra/secrets/staging.enc.yaml
```

W edytorze dopisz na końcu (wcięcie dwie spacje, adres bez cudzysłowów):

```yaml
solana:
  GOATCASH_SOLANA_RPC_URL: https://mainnet.helius-rpc.com/?api-key=<klucz>
```

Zapisz i zamknij. Sprawdzenie formatu bez wypisywania wartości (oczekiwane:
`['GOATCASH_SOLANA_RPC_URL'] True`):

```bash
cd ~/Documents/Millosz/crypto_app && sops -d --output-type json infra/secrets/staging.enc.yaml | python3 -c 'import json,re,sys; t=json.load(sys.stdin).get("solana", {}); print(sorted(t), bool(re.fullmatch(r"https://[a-z0-9.-]+\.[a-z]{2,}/[A-Za-z0-9._~/?=&-]*", str(t.get("GOATCASH_SOLANA_RPC_URL", "")))))'
```

**STOP:** wklej asystentowi sam wynik tej komendy (bez wartości). `False` znaczy zły format
(np. `http://`, spacja, cudzysłów): popraw w `sops` i sprawdź ponownie.

## 3. Wdrożenie

```bash
cd ~/Documents/Millosz/crypto_app && git add infra/secrets/staging.enc.yaml && git commit -m "chore(E18): sekcja solana w SOPS (klucz RPC skanera)" && git push -u origin ci/E18-solana-klucz
```

PR na `main` z etykietą `E18` (kolejka `scalanie` jak inne PR-y; asystent może go
poprowadzić). Raz, przy pierwszej sekcji `solana`, uruchom też `ansible-staging`
(nowa wersja `goatcash-render-env` usuwa plik po usunięciu sekcji):

```bash
cd ~/Documents/Millosz/crypto_app && gh workflow run ansible-staging.yml --ref main
```

Po scaleniu w logu `deploy-staging` ma być: `skaner Solana: włączony (compose.solana.yaml)`.

## 4. Sprawdzenie i wyłączenie

- Zalogowany na `app.goatcash.app`: **Skaner Solana** → wklej adres mintu tokenu pump.fun →
  wynik z oceną, posiadaczami i stanem „pełny” albo „niepełny”. 503 znaczy brak klucza
  (sprawdź log wdrożenia), 429 wyczerpany limit dzienny.
- Wyłączenie: usuń sekcję `solana` z SOPS, PR, scalenie. W logu `deploy-staging` muszą być
  dwie linie: `goatcash-render-env: usunięto (brak sekcji w SOPS) env/solana.env` i
  `skaner Solana: wyłączony …`. Dopiero wtedy api nie ma klucza ani wyjścia do internetu.
  **STOP**, jeśli pierwszej linii brak: na serwerze jest stara wersja `goatcash-render-env`,
  a skaner działa dalej ze starym kluczem. Uruchom `ansible-staging` (komenda w punkcie 3)
  i ponownie `deploy-staging`, potem sprawdź log jeszcze raz.
- Skaner działa tylko przy włączonym logowaniu Google (skan jest wyłącznie dla zalogowanych);
  bez logowania log mówi `skaner Solana: wyłączony (wymaga logowania …)`.

## 5. Co dalej z bramką G18 (asystent)

Z kluczem na serwerze asystent przygotowuje trzy brakujące dowody G18 (raport bramki
`G18.md` w `docs/gates/`): porównanie odczytu posiadaczy z eksploratorem na 50 tokenach
(`python -m goatcash.onchain compare`), jakość oceny na 500 historycznych tokenach z regułą
twórcy obok (`… quality`) i 24 h ruchu z zużyciem kredytów < 80%. Źródło danych eksploratora
(rekomendacja: Solscan bez płatnego API) to decyzja właściciela. Proces strumienia premier
(`… stream`, flaga `GOATCASH_ONCHAIN_STREAM=1`) nie jest jeszcze uruchamiany na stagingu:
nowa usługa wymaga uzgodnienia z rozmową 01.
