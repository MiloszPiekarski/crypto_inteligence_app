# Polityka prywatności: zmiany przed betą produkcji (WERSJA ROBOCZA)

Obecna polityka (`apps/web/app/prywatnosc/page.tsx`, stan 12.12.2026) opisuje staging. Przed
otwarciem bety na produkcji trzeba w niej zmienić (pozycja G-17 listy gotowości; zmianę na
stronie robi rozmowa interfejsu albo ta rozmowa w uzgodnieniu, według
`docs/frontend-kinowy/spojnosc.md`):

1. **Administrator danych i kontakt:** dane z regulaminu (§1 ust. 2) zamiast „autor projektu”
   i zgłoszenia w repozytorium; zgłoszenie publiczne nie nadaje się do wniosków RODO
   z danymi osobowymi. [DO UZUPEŁNIENIA przez właściciela]
2. **Dostawca serwera produkcji:** według ADR-0015 (rekomendacja: Hetzner, Niemcy albo
   Finlandia, UE) obok Oracle (staging). [po decyzji o hostingu]
3. **Nowi odbiorcy, jeśli zostaną włączeni:** Better Stack (strona statusu, monitoring
   dostępności, bez danych użytkowników), Sentry (raporty błędów: adres IP i opis przeglądarki
   tylko przy błędzie; wyłączyć wysyłanie danych osobowych, `sendDefaultPii: false`). [E16-6,
E0-2]
4. **Analityka:** dziś „bez analityki”. Jeśli właściciel wybierze analitykę bez ciasteczek
   (G-19), opisać ją (dane zagregowane, bez identyfikatorów).
5. **Beta zamknięta:** jeśli zaproszenia idą e-mailem spoza Serwisu, opisać przetwarzanie adresu
   zaproszonej osoby.
6. **Data aktualizacji** i informacja o zmianach (regulamin, §9).
