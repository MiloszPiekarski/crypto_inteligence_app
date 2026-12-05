# Test z 3 osobami: instrukcja dla prowadzącego (E12b)

> **⏸ Ścieżka produktu:** w ścieżce pracy test się nie odbywa (decyzja właściciela
> 05.12.2026, ADR-0008). Instrukcja zostaje do wykorzystania w produkcie.

Cel: sprawdzić, czy sposób prezentacji wyników w panelu jest zrozumiały. Sprawdzamy panel,
nie uczestnika. Czas jednej sesji: około 30 minut.

## Przed sesją

1. Trzy osoby, w miarę możliwości różne: co najmniej jedna bez doświadczenia z rynkiem
   kryptowalut (persona „początkujący”, [../gui/persony.md](../gui/persony.md)).
2. Komputer z Chrome albo Edge, okno co najmniej 1280 px szerokości, adres
   `https://app.goatcash.app`.
3. Wydrukuj albo otwórz: [scenariusz.md](scenariusz.md) (czytasz zadania),
   [arkusz-moderatora.md](arkusz-moderatora.md) (jeden na osobę), [sus.md](sus.md)
   (jeden na osobę, wypełnia uczestnik).
4. Stoper (telefon wystarczy).
5. Nie zapisuj danych osobowych: uczestnik to U1, U2 albo U3.

## W trakcie

1. Przeczytaj wstęp ze scenariusza. Poproś o mówienie na głos, co uczestnik widzi i czego
   szuka.
2. Czytaj zadania dosłownie. Nie podpowiadaj nazw przycisków ani miejsc na ekranie.
3. Mierz czas od końca czytania zadania do odpowiedzi albo rezygnacji.
4. Gdy uczestnik utknie na ponad 2 minuty, możesz dać jedną wskazówkę; wynik to wtedy
   `wykonane z pomocą`. Limit zadania: 5 minut, potem `niewykonane`.
5. Wynik oceniasz według kryterium sukcesu z arkusza (to samo co w
   [../gui/zadania.md](../gui/zadania.md)).
6. Notuj dosłowne wypowiedzi tylko wtedy, gdy naprawdę padły.

## Po sesji

1. Daj kwestionariusz SUS; nie komentuj odpowiedzi.
2. Zapytaj o trzy rzeczy: co było najmniej jasne, co najbardziej pomogło, czy coś
   przeszkadzało (w tym animacje i elementy graficzne).
3. Wklej asystentowi wypełnione arkusze i odpowiedzi SUS (same dane, bez nazwisk).
   Asystent przepisze je do [../test-uzytkownikow.md](../test-uzytkownikow.md), policzy
   wynik SUS i uruchomi `make user-test-report-check`.
