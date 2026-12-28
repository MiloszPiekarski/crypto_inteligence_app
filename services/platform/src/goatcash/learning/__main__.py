"""Proces uczenia E11a (`python -m goatcash.learning`): wyniki rozliczonych sygnałów do
`trade_outcomes` co 10 minut, konto bazy `goatcash_learning` (`GOATCASH_DATABASE_URL`,
hasło w `PGPASSWORD`). Opis: `goatcash.learning._impl.collector`."""

from goatcash.learning._impl.collector import main

if __name__ == "__main__":
    main()
