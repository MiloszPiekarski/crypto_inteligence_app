#!/bin/sh
# Soak 24 h (E15-5, bramka G15) jako 48 kolejnych przebiegów k6 po 30 min w jednym odłączonym
# kontenerze `goatcash-k6-soak` (load-test-staging.yml, soak-start). Jeden przebieg 24 h nie
# mieści się w limicie pamięci kontenera (768 MiB): k6 trzyma w pamięci wszystkie próbki metryk
# Trend do podsumowania i progów, a przy ok. 480 żądaniach/s pamięć rosła ok. 10 MiB/min
# (soak 30.12.2026 przerwany po 1 h 13 min przy 646 MiB). Każda porcja ma własne progi
# i podsumowanie (`porcja-N.json`, `porcja-N.log`), kody wyjścia trafiają do `kody`;
# soak-wynik pokazuje progi każdej porcji. Między porcjami obciążenie spada na ok. 20–40 s
# (zejście 10 s, dokończenie iteracji, start k6, rozbieg 30 s), razem ok. 1,5% czasu; stan
# serwera narasta bez przerwy. Zaliczenie: `kody` ma 48 wierszy, wszystkie z kodem 0.
# GOMEMLIMIT (plik env z workflow) każe GC w Go sprzątać przed limitem kontenera.
set -u
n="${SOAK_PORCJE:-48}"
i=1
zly=0
while [ "$i" -le "$n" ]; do
  /k6/k6 run --quiet --summary-export "/k6/out/porcja-$i.json" -e "SOAK_PORCJA=$i" \
    /k6/beta10.js > "/k6/out/porcja-$i.log" 2>&1
  rc=$?
  echo "$i $rc $(date -u +%FT%TZ)" >> /k6/out/kody
  [ "$rc" -eq 0 ] || zly=1
  i=$((i + 1))
done
exit "$zly"
