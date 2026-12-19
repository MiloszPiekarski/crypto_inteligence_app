# Preregistracja: zasady (od 19.12.2026, decyzja S46)

Niezależny audyt planu (`docs/recenzje/sygnaly-e19-audyt-3.md`, B2) pokazał, że kolejność
commitów nie dowodzi kolejności pracy: w S19, S21 v2 i S24 kod i wynik pojawiły się 3–15 minut
po commicie preregistracji, więc z zewnątrz nie da się sprawdzić, że hipoteza powstała przed
danymi. Czas commitu ustawia autor; czas założenia zgłoszenia na GitHubie ustawia GitHub.

## Kolejność (każda nowa preregistracja)

1. Plik `docs/praca/preregistracja-sNN.md`: hipotezy, dane, miary, progi zaliczenia, korekta
   na wielokrotne testowanie (cała rodzina hipotez, także z poprzednich kroków tej samej
   ścieżki), co zrobimy przy „przechodzi” i przy „nie przechodzi”.
2. Commit samego pliku, wypchnięcie gałęzi.
3. **Zgłoszenie na GitHubie z odciskiem pliku, zanim powstanie kod pobierania i zanim pobierzemy
   dane:**

   ```bash
   cd ~/Documents/Millosz/crypto_app
   H=$(shasum -a 256 docs/praca/preregistracja-sNN.md | cut -c1-64)
   gh issue create --title "Preregistracja SNN" --label E19a \
     --body "SHA-256 docs/praca/preregistracja-sNN.md: $H (commit $(git rev-parse HEAD))"
   ```

   Czas założenia zgłoszenia (`createdAt` w `gh issue view <nr> --json createdAt`) jest
   zewnętrzną datą hipotezy.
4. Dopiero potem kod, dane i wynik. Raport podaje numer zgłoszenia, odcisk i czas; zmiana pliku
   po zgłoszeniu to errata z nowym zgłoszeniem, opisana w raporcie.

## Czego to nie załatwia

- Dane historyczne mogły być oglądane wcześniej przy innych krokach (ten sam okres 2021–2026);
  raport mówi wprost, które dane były już używane.
- Jeden agent pisze preregistrację, kod i raport. Wynik „przechodzi” w kroku, który może trafić
  do aplikacji, sprawdza niezależny recenzent przed wdrożeniem.
