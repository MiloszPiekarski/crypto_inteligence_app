# Raport S23: plan zakresu z granic dotknięcia (zlecenia z limitem), decyzja S42

Badanie zapisane przed kodem i wynikami: `docs/praca/preregistracja-s23.md`, commit `0c2c36d`.
Kod: `ml/sygnaly/s23_zakres.py` (badanie), `ml/sygnaly/s23_dodatkowe.py` (analizy po
kontroli), `ml/sygnaly/dane_s23_ocalale.py` (monety upadłe). Wyniki z każdą obserwacją:
`docs/praca/raport-sygnaly-s23/`.

**Wynik: „Brak sygnału” teraz, jeden kandydat do potwierdzenia na danych z przyszłości (S23b).**

- Według miary z preregistracji 2 z 4 hipotez przechodzą (R1 i R2: kupno z limitem na dolnej
  granicy dotknięcia), z trafnością dni 69% i 72%.
- Niezależna kontrola wykazała, że ta miara nie odpowiada portfelowi, który da się
  prowadzić. W mierze, którą da się prowadzić, 2026 r. jest ujemny. Przy ostrożnym
  wypełnieniu zleceń 5. percentyl spada poniżej zera.
- Nie pokazujemy więc tego jako sygnału. R2 dostaje jeden test na świecach od 17.12.2026,
  zapisany z góry w `docs/praca/preregistracja-s23b.md` (decyzja S43).

## Co sprawdzaliśmy

Codziennie o 00:00 UTC, dla każdej z 20 par:

- kup z limitem po dolnej granicy „w ciągu 24 h ani razu poniżej X” (R1: pewność 90%,
  R2: 95%) albo sprzedaj z limitem po górnej granicy (R3: 90%, R4: 95%);
- granice liczy procedura S10a, ta sama co na stronie;
- zamknij po cenie z chwili decyzji, jeśli cena do niej wróci, a w przeciwnym razie po
  24 h.

Koszt to 0,20% za transakcję. Okres: od 01.01.2021 do 16.12.2026.

Przyczyna ekonomiczna to premia za dostarczanie płynności tym, którzy muszą sprzedać
(kaskady likwidacji). Ryzyko: przebicie granicy zaczyna trend.

## Wynik według preregistracji

Obserwacja to dzień, liczony jako średnia par, w których zlecenie się wypełniło. Bootstrap
stacjonarny (blok 5, B 10 000, ziarno 23), Holm na m = 4.

| Hipoteza              | n dni | Trafność dni (Wilson 95%) | Średnio po kosztach | Wygrana / strata | p Holma | 5. percentyl | Przechodzi     |
| --------------------- | ----- | ------------------------- | ------------------- | ---------------- | ------- | ------------ | -------------- |
| R1 long, granica 90%  | 654   | 68,7% (65–72%)            | +1,30%              | +2,61% / −1,57%  | 0,0004  | +1,06%       | tak            |
| R2 long, granica 95%  | 331   | 71,9% (67–76%)            | +1,81%              | +3,21% / −1,78%  | 0,0004  | +1,32%       | tak            |
| R3 short, granica 90% | 1229  | 52,6% (50–55%)            | +0,43%              | +2,91% / −2,33%  | 0,0004  | +0,24%       | nie (trafność) |
| R4 short, granica 95% | 810   | 54,0% (51–57%)            | +0,47%              | +3,36% / −2,90%  | 0,0038  | +0,19%       | nie (trafność) |

Średnia dnia według lat (liczba dni w nawiasie):

| Hipoteza | 2021         | 2022         | 2023         | 2024         | 2025         | 2026         |
| -------- | ------------ | ------------ | ------------ | ------------ | ------------ | ------------ |
| R1       | +3,06% (92)  | +1,22% (102) | +1,00% (109) | +1,22% (117) | +0,99% (100) | +0,70% (134) |
| R2       | +5,00% (42)  | +1,70% (55)  | +0,88% (54)  | +1,81% (58)  | +1,57% (52)  | +0,85% (70)  |
| R3       | −0,07% (228) | +0,75% (186) | +0,71% (237) | +0,12% (211) | +0,74% (180) | +0,39% (187) |
| R4       | +0,19% (146) | +0,76% (122) | +0,85% (174) | −0,29% (136) | +1,03% (109) | +0,34% (123) |

Zlecenie wypełniało się w 9,9% (R1), 4,7% (R2), 9,5% (R3) i 4,6% (R4) dni-par, czyli tak
rzadko, jak obiecują granice. Powrót do ceny z chwili decyzji zdarzał się w 5–10%
wypełnień; reszta kończy się po 24 h.

## Kontrole poprawności

- **Niezależne przeliczenie:** osobny agent napisał całe badanie od nowa z samej
  preregistracji (granice conformal także), bez wglądu w `s23_zakres.py`. Wynik jest zgodny
  co do każdego dnia i liczby par dla R1–R4 (różnice ≤ 4·10⁻¹⁶). Zaglądania w przyszłość
  nie znalazł.
- **Testy** `services/platform/tests/signals/test_signals_s23_research.py` (12):
  - wypełnienie, cel i wyjście policzone ręcznie, także luka na otwarciu i powrót w świecy
    wejścia;
  - granice z właściwego koszyka i tylko z wyniku znanego w chwili decyzji;
  - brak zaglądania w przyszłość: zmiana świec od chwili decyzji nie zmienia granic, a po
    oknie nie zmienia wyniku dnia;
  - wszystkie 19 mutacji warunków brzegowych wykrytych.
- **Ponowne uruchomienie** dało identyczny `wynik.json`.

## Co pokazała kontrola: wynik jest słabszy, niż mówi tabela

To analizy po wyniku, spoza preregistracji. Nie zmieniają wyniku formalnego, ale zmieniają
to, co z nim robimy.

1. **Miara z preregistracji nie odpowiada portfelowi, który da się prowadzić** (mój błąd
   w projekcie preregistracji).
   - Średnia dnia waży każdą transakcję przez 1/n, a liczbę wypełnień n znamy dopiero po
     końcu dnia.
   - Dni spokojne z jednym wypełnieniem dają średnio dużo, a dni krachu z 8–20 wypełnieniami
     naraz mało, ale liczą się tak samo.
   - Ta sama waga robi z shortów (R3, R4) dodatnią średnią, choć na transakcję tracą.
2. **Miary, które da się zrealizować** (`raport-sygnaly-s23/dodatkowe-20-par.json`):

   | Hipoteza | Na transakcję: średnio / trafność / p5 | Kapitał 1/N: średnio dnia / trafność / p5 | 1/N w 2026 r. | Na transakcję, zapas 0,5% |
   | -------- | -------------------------------------- | ----------------------------------------- | ------------- | ------------------------- |
   | R1       | +0,47% / 54,8% / +0,23%                | +0,156% / 68,7% / +0,035%                 | −0,049%       | +0,13% (p5 −0,16%)        |
   | R2       | +0,89% / 57,7% / +0,48%                | +0,277% / 71,9% / +0,078%                 | −0,046%       | +0,60% (p5 +0,12%)        |
   | R3       | −0,28% / 48,2% / −0,44%                | −0,046% / 52,6% / −0,079%                 | −0,039%       | −0,74%                    |
   | R4       | −0,33% / 49,1% / −0,58%                | −0,041% / 54,0% / −0,077%                 | −0,058%       | −0,78%                    |
   - **Kapitał 1/N:** kapitał dzielony z góry na N części, N to liczba par z decyzją
     (znana o 00:00). Trafność dni jest taka sama jak w preregistracji, bo znak sumy jest
     znakiem średniej; średnia jest 6–8 razy mniejsza.
   - **Zapas 0,5%:** tylko pary, w których cena zeszła co najmniej 0,5% za granicę, bo
     zlecenie w kolejce mogło się nie wypełnić przy dotknięciu „na włos”. Przy tym
     wypełnieniu p5 portfela 1/N jest ujemne dla R1 (−0,10%) i R2 (−0,04%).
3. **Przewaga słabnie.**
   - Na transakcję R2 daje +2,70% w 2021 r., potem od +0,20% do +1,71% w latach 2022–2025
     i −0,18% w 2026 r.
   - Najlepszy 1% transakcji daje 28% zysku R2 i 39% zysku R1.
4. **Efekt ocalałych nie tłumaczy wyniku** (`dodatkowe-38-monet.json`,
   `wynik-38-monet.json`).
   - Dołożyliśmy 18 monet, które w latach 2021–2022 były w czołówce, a potem upadły albo
     zostały wycofane: LUNA (do upadku), SRM, FTT, XMR, WAVES, EOS, MATIC, ICP i inne.
   - R2 daje wtedy +0,99% na transakcję (p5 +0,61%) i +0,240% dnia przy 1/N
     (p5 +0,061%).
   - 24-godzinne okno ogranicza stratę na jednym upadku, a w 2026 r. wynik zostaje ujemny.
5. **Pojedyncze knoty.** Część najlepszych transakcji to wypełnienie w jednym krótkim
   knocie, na przykład XLM 15.06.2026 (−21% w świecy na rosnącym rynku). Prawdziwa
   płynność tak głęboko jest wątpliwa.
6. **Shorty wymagają kontraktów,** a świece są ze spotu. Odpadają i tak, bo tracą na
   transakcję.

## Wniosek

- Kupno z limitem daleko pod ceną, z wyjściem po 24 h, miało w latach 2021–2025 realną
  przewagę po kosztach, także z monetami, które upadły.
- W 2026 r. ta przewaga zniknęła w każdej mierze, którą da się prowadzić. Przy ostrożnym
  wypełnieniu nie ma pewności przewagi (p5 < 0).
- Według zasady W1 i warunku właściciela nie pokazujemy więc tego jako sygnału.

Co dalej (decyzja S43):

1. **S23b:** R2 dostaje jeden test na świecach od 17.12.2026 do 31.07.2027 tym samym kodem
   (`docs/praca/preregistracja-s23b.md`). Warunek: co najmniej 30 dni z wypełnieniem,
   p5 > 0 w mierze 1/N, trafność dni ≥ 60% i zysk na transakcję także przy zapasie 0,5%.
   Dla świec, których nikt nie poprawia, to jest równoważne trybowi cienia bez workera.
2. **Przy potwierdzeniu:** tryb cienia na żywo (jak S20), potem decyzja właściciela
   i recenzja.
3. **Na stronie:** karta S23 w „Co sprawdziliśmy” z wynikiem „Brak sygnału” i powodem.
