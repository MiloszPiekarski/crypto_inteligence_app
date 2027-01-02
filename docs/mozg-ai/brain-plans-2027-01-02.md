# Jeden cel czy wyjście na raty (02.01.2027)

Workflow `brain-plans`, [przebieg 53310686904](https://github.com/MiloszPiekarski/crypto_inteligence_app/actions/runs/53310686904),
obraz `sha-f621082a`. Zgoda właściciela 02.01.2027 („Uruchom oba testy”). Te same transakcje policzone dwa razy:
z jednym celem i na raty (połowa pozycji w pół drogi do celu, potem stop idzie za ceną, ADR-0014 BA-18).

## Wynik: raty nie są lepsze w żadnej z ośmiu strategii. Zostaje jeden cel

Zasada była ustalona przed pomiarem: raty wchodzą tylko przy dodatniej różnicy i p ≤ 0,00625 na obu giełdach.

| Strategia                | OKX: transakcji | jeden cel | raty   | różnica | p     | Bybit: transakcji | jeden cel | raty   | różnica | p     |
| ------------------------ | --------------- | --------- | ------ | ------- | ----- | ----------------- | --------- | ------ | ------- | ----- |
| wybicie 1 min            | 83 053          | −0,068    | −0,073 | −0,0045 | 0,97  | 67 819            | −0,079    | −0,081 | −0,0020 | 0,79  |
| powrót do średniej 1 min | 255 986         | −0,264    | −0,260 | +0,0039 | 0,034 | 200 672           | −0,275    | −0,270 | +0,0050 | 0,034 |
| ściśnięcie 1 min         | 62 312          | −0,215    | −0,208 | +0,0078 | 0,065 | 49 422            | −0,228    | −0,220 | +0,0079 | 0,12  |
| carry, świece 1 min      | 3 467           | −0,007    | −0,011 | −0,0044 | 0,80  | 7 707             | −0,020    | −0,023 | −0,0029 | 0,72  |
| wybicie 1 h              | 9 069           | +0,036    | +0,020 | −0,0155 | 0,99  | 7 280             | +0,014    | +0,005 | −0,0084 | 0,94  |
| powrót do średniej 1 h   | 20 910          | −0,169    | −0,166 | +0,0032 | 0,37  | 16 699            | −0,151    | −0,157 | −0,0061 | 0,72  |
| ściśnięcie 1 h           | 4 674           | +0,006    | −0,025 | −0,0311 | 0,98  | 3 834             | −0,013    | −0,052 | −0,0392 | 0,99  |
| carry, świece 1 h        | 1 697           | +0,014    | +0,014 | −0,0005 | 0,53  | 2 757             | +0,012    | +0,011 | −0,0009 | 0,57  |

Liczby to średni wynik transakcji po kosztach w R (R = planowane ryzyko jednej transakcji). Tylko transakcje
sprzed okna dowodu, zamrożony okres nietknięty.

- Najbliżej były strategie minutowe „powrót do średniej” i „ściśnięcie”, ale zysk z rat (ok. 0,004–0,008 R) jest
  znikomy przy ich stracie (ok. 0,21–0,28 R).
- W strategiach godzinowych raty obcinają największe zyski: wybicie i ściśnięcie wypadają z nimi gorzej.
- Porównanie jest jedno na strategię i giełdę i zostało w rejestrze prób. Nie powtarzamy go z innymi liczbami.

## Co jeszcze widać w tej tabeli

Strata biurka na żywo zgadza się z tą tabelą. W pierwszym tygodniu 34 z 39 transakcji dały strategie minutowe, a one na długiej
historii tracą po kosztach na obu giełdach, najmocniej „powrót do średniej”. Strategie godzinowe są blisko zera;
na obu giełdach na plusie jest wybicie i carry, ale to plus mały i bez dowodu: jego istotności tu nie liczono.

Gdy pięć miejsc nie starcza dla wszystkich okazji, silnik bez dowodu przewagi wybiera dziś alfabetycznie według
coina. Propozycja do decyzji właściciela: strategie z ujemnym wynikiem na obu giełdach przestają zajmować miejsca
biurka i zostają tylko w dzienniku jako okazje. Dotyczy to wszystkich czterech minutowych i powrotu do średniej 1 h;
zostałyby wybicie, ściśnięcie i carry na godzinach, czyli dużo mniej transakcji. Zmiana reguł silnika wymaga niezależnej recenzji.
