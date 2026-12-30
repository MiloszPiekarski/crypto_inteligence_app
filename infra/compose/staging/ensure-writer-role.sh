#!/usr/bin/env bash
# ensure-writer-role.sh KONTO TAG: konta logowania procesów, które zapisują w bazie
# (KONTO: ingest, worker, users, panel, alerts, learning, brain, news albo desk). Jawne uprawnienia do konkretnych tabel, bez członkostwa w rolach
# grupowych (zgłoszenie #155, decyzja właściciela 1.12.2026, E7): goatcash_app i goatcash_readonly
# widzą dane użytkowników (public."user", profiles, notification_channels) i tabele bota
# (INSERT do bot.order_intents, UPDATE bot.kill_switches), a ingest parsuje odpowiedzi giełd
# z internetu. Wcześniej (#141) ingest był członkiem obu ról grupowych.
#
#   goatcash_ingest (proces ingest i raport danych data-report.yml): dane rynkowe, DQ, punkty
#     kontrolne, outbox (zapis świec i publikacja candle.closed); od E19c (ADR-0011) funding
#     i open interest kontraktów wieczystych (`funding_rates`, `open_interest`); od S17
#     (decyzja S35) nowe źródła dla H2 (`ext_klines`: świece Binance i Coinbase, `ext_daily`:
#     Coin Metrics, DefiLlama, strach i chciwość; `ext_daily_values`: historia poprawek).
#   goatcash_worker (proces worker, E7): odczyt cen referencyjnych, zapis cech, rejestr agentów,
#     dowody, rozliczenia Ledgera, outbox (features.ready, evidence.published i od E9
#     assessment.updated); od E9 (decyzja właściciela 03.12.2026, P8) zapis ocen
#     (`assessments`) i odczyt statusu DQ pary do oceny ryzyka (`dq_status` z `instruments`);
#     od rozszerzenia 07.12.2026 (ADR-0009 pkt 6) zapis narracji do ocen (`narratives`);
#     od E19a (ADR-0011) Ledger sygnałów (`signals`: zapis planu, rozliczenie); od S14
#     (decyzja S32) dziennik prognoz (`forecast_ledger`: zapis, rozliczenie) i stan strażnika
#     (`forecast_guard`); od S16 (decyzja S34) dziennik trybu cienia (`shadow_ledger`: zapis
#     decyzji, rozliczenie); od S18 H2 w trybie cienia (odczyt `ext_klines`, `ext_daily`,
#     `ext_daily_values`, modele miesięczne `shadow_models`: zapis raz).
#   goatcash_users (proces api, rozszerzenie 07.12.2026, G6p2): dane kont zalogowanych
#     użytkowników (profil, obserwowane, zapisane strategie) i usunięcie konta (DELETE wiersza
#     `"user"`; kaskada kluczy obcych działa z prawami właściciela tabel, więc konto nie
#     potrzebuje praw do sesji i kont OAuth). Osobne konto od `goatcash_api` (tylko odczyt
#     danych rynkowych): wstrzyknięcie SQL w zapytaniach rynkowych (połączenie goatcash_api)
#     nie daje dostępu do danych kont. Nie chroni przed przejęciem całego procesu api, który
#     ma hasła obu kont (recenzja wdrożenia logowania, R11).
#   goatcash_alerts (zadanie alertów E13 w procesie worker za flagą GOATCASH_ALERTS_ENABLED,
#     rozmowa 08): reguły i ustawienia do odczytu, zapis stanu reguł, zdarzeń i dostarczeń,
#     adresy kanałów (konieczne do wysyłki: chat id, e-mail, adres push), język, rola
#     i blokada z profili; bez e-maili kont i bez DELETE. Konto na stagingu zakłada deploy.sh
#     dopiero przy włączeniu alertów (po G20a); limit 10 połączeń (proces trzyma 2).
#   goatcash_panel (proces web, logowanie Google przez Better Auth, rozszerzenie 07.12.2026,
#     G6p2): tylko tabele Better Auth (`user`, `session`, `account`, `verification`, `jwks`,
#     od pełnego E6 `two_factor` i `passkey`) i dopisywanie do `audit_log` (E6-7, bez odczytu),
#     bez danych rynkowych, profili i strategii. Zastępuje rolę grupową goatcash_auth z v0001
#     (bez członkostwa, #155). DELETE tylko tam, gdzie Better Auth usuwa wiersze panelu:
#     sesja (wylogowanie, wygaśnięcie), weryfikacja (stan OAuth po powrocie od Google, token
#     nowego hasła) i konto logowania (odłączenie Google w „Moje konto”, 08.12.2026);
#     usunięcie konta robi API kontem goatcash_users. Kolumny Better Auth mają nazwy camelCase
#     (od pełnego E6 lista kolumn je przyjmuje; GRANT używa quote_ident); UPDATE panelu tylko
#     na kolumnach (#230), INSERT na całych tabelach (identyfikatory nadaje Better Auth).
#     Wystarczalność listy sprawdza scripts/auth_schema_drift.py (Better Auth na Postgresie
#     tym kontem: użytkownik, konto OAuth, sesja, weryfikacja, klucze JWKS, podpis JWT).
#
# Lista: `tabela=PRAWO[(kolumna|kolumna)],...` (DELETE tylko na całej tabeli, tylko users); INSERT i UPDATE tylko na kolumnach, które kod
# zapisuje (recenzja #165, M4): przejęty proces nie przepisze zapisanego dowodu razem ze skrótem
# treści (zapis przed faktem, F-13), nie cofnie `created_at` i nie zmieni treści zdarzeń
# w outbox (tylko `published_at`). Kolumny z IDENTITY nie wymagają uprawnień do sekwencji.
#
# Po migracjach (tabele muszą istnieć; migracja tworząca tabelę od nowa zgubiłaby uprawnienie,
# więc są nadawane przy każdym wdrożeniu). Idempotentne, w jednej transakcji (psql -1: błąd
# asercji cofa też zmianę hasła i REVOKE). Najpierw odbiera wszystko (tabele i kolumny w public,
# bot i _timescaledb_internal, sekwencje, schematy, członkostwa od dowolnego nadającego), potem
# nadaje listę. Na końcu asercja, której naruszenie przerywa wdrożenie:
#   - członkostwo (konto w roli albo rola w koncie) albo atrybut uprzywilejowany;
#   - uprawnienie do tabeli albo kolumny spoza listy (także DELETE, TRUNCATE, REFERENCES,
#     TRIGGER, MAINTAIN od PG17) i jakakolwiek opcja GRANT (recenzja #165, M1, M2);
#   - w _timescaledb_internal wpis ACL konta, który nie jest uprawnieniem z listy na chunku
#     tabeli z listy albo na danych kompresji takiego chunka (X_compressed), z ograniczeniem
#     do kolumn (recenzja #165: I1; recenzja P3 po audycie E7);
#   - sekwencja, schemat bot, CREATE w schemacie, funkcja SECURITY DEFINER spoza rozszerzeń
#     z EXECUTE dla konta (recenzja, M3);
#   - własność obiektu albo uprawnienie do funkcji, bazy, parametru (pg_shdepend, cały klaster);
#   - brak któregokolwiek uprawnienia z listy.
#
# Limit połączeń konta (CONNECTION LIMIT): 10, a goatcash_worker 20. Proces worker trzyma 15
# połączeń (WORKER_DB_CONNECTIONS w goatcash/agents/__main__.py: 8, 3 narracji, Ledger
# sygnałów, kolejka powiadomień, dziennik carry i odczyt danych carry; 16 ze źródłem cen
# modelu sygnałów przy włączonym typie), a obok niego
# tym samym kontem działają raporty (agents-report.yml: 2, ml-report.yml: 1) i ponowne
# połączenie po zerwaniu; przy limicie 10 jedenastym połączeniem był odczyt dowodów narracji
# (lekcje 08.12.2026). Suma limitów kont (api 34 od drugiego procesu api, ingest, users, panel
# i od E13 alerts po 10, worker 20, od E11a learning 3: proces uczenia trzyma 1 połączenie, od E21
# brain 4, news 2 i desk 6) jest mniejsza niż max_connections z compose.yaml (120) minus połączenia
# zastrzeżone dla superużytkownika (test bazy test_worker_narrates_within_role_connection_limit).
#
# Hasło z ./env/<konto>-db.env (PGPASSWORD; tworzy je deploy.sh na serwerze), nie z repo.
# Plik czytany bez wykonywania (sed, nie `.`), hasło idzie do psql przez stdin (`\set`), nie
# w argumentach procesu (widocznych w `ps`), a sesja wyłącza zapis tekstu poleceń w logu
# serwera i w pg_stat_statements (wzorzec ensure-api-role.sh, recenzje E6: W1 i I1).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
KIND="${1:?Użycie: ensure-writer-role.sh ingest|worker|users|panel|alerts|learning|brain|news|desk sha-<commit>}"
TAG="${2:?Użycie: ensure-writer-role.sh ingest|worker|users|panel|alerts|learning|brain|news|desk sha-<commit>}"
CONNLIMIT=10
OUTBOX="event_outbox=SELECT,INSERT(event_id|type|schema_version|payload|occurred_at|correlation_id),UPDATE(published_at)"
case "$KIND" in
  ingest)
    GRANTS="assets=SELECT,INSERT(symbol|name|coingecko_id),UPDATE(name|coingecko_id)"
    GRANTS+=";instruments=SELECT,INSERT(exchange|symbol|kind|base_asset_id|quote_asset_id|active|price_tick|amount_step),UPDATE(active|price_tick|amount_step)"
    GRANTS+=";candles=SELECT,INSERT(instrument_id|timeframe|ts|open|high|low|close|volume|source)"
    GRANTS+=";candles_ref=SELECT,INSERT(asset_id|quote_asset_id|timeframe|ts|open|high|low|close|volume|sources|source),UPDATE(open|high|low|close|volume|sources|source|ingested_at)"
    GRANTS+=";dq_events=SELECT,INSERT(instrument_id|dataset|ts|kind|decision|details)"
    GRANTS+=";dq_status=SELECT,INSERT(dataset|instrument_id|status|completeness|last_ts),UPDATE(status|completeness|last_ts|updated_at)"
    GRANTS+=";ingest_checkpoints=SELECT,INSERT(job|pair|cursor_ts),UPDATE(cursor_ts|updated_at)"
    # E19c (ADR-0011): funding i open interest kontraktów wieczystych, zapis bez nadpisywania
    GRANTS+=";funding_rates=SELECT,INSERT(instrument_id|ts|rate|source)"
    GRANTS+=";open_interest=SELECT,INSERT(instrument_id|ts|open_interest|source)"
    # S9 (decyzja S25): premia kontraktów (basis) do carry, zapis bez nadpisywania
    GRANTS+=";premium_index=SELECT,INSERT(instrument_id|ts|premium|source)"
    # S12a (decyzja S28): premia kontraktów kwartalnych Binance, zapis bez nadpisywania; bez
    # SELECT (INSERT … ON CONFLICT DO NOTHING bez celu konfliktu go nie wymaga; recenzja D2)
    GRANTS+=";futures_basis=INSERT(exchange|contract|asset_id|quote_asset_id|expiry|ts|spot|future|source)"
    # S17 (decyzja S35): nowe źródła dla H2; świece zapisane raz (bez UPDATE, bez
    # ingested_at: chwila z bazy, CHECK świecy zamkniętej), SELECT: ostatnia zapisana świeca;
    # dane dzienne punktowo w czasie: INSERT bez first_seen_at i revised_at (ustawia baza),
    # UPDATE tylko bieżącej wartości (pierwszej i chwili jej zobaczenia nie da się zmienić)
    GRANTS+=";ext_klines=SELECT,INSERT(source|asset_id|quote|ts|open|high|low|close|volume|taker_buy)"
    GRANTS+=";ext_daily=SELECT,INSERT(source|series|asset|day|value|first_value),UPDATE(value)"
    # historia wartości dziennych tylko do dopisywania (wpis robi wyzwalacz `ext_daily` z prawami
    # konta, które zapisuje; bez seen_at: chwila z bazy; bez UPDATE i DELETE; recenzja S17, W1)
    GRANTS+=";ext_daily_values=INSERT(source|series|asset|day|value)"
    GRANTS+=";$OUTBOX"
    ;;
  worker)
    CONNLIMIT=20
    GRANTS="assets=SELECT;candles_ref=SELECT;instruments=SELECT;dq_status=SELECT"
    # E4-16: replay cech „jak wiedzieliśmy wtedy” czyta wersje ceny referencyjnej (migracja 0024)
    GRANTS+=";candles_ref_versions=SELECT"
    GRANTS+=";feature_sets=SELECT,INSERT(name|version|definition|code_version)"
    GRANTS+=";feature_values=SELECT,INSERT(feature_set_id|asset_id|quote_asset_id|feature|as_of|data_cutoff|value|status),UPDATE(value|status|data_cutoff|ingested_at)"
    GRANTS+=";agents=SELECT,INSERT(name|kind|description),UPDATE(kind|description|active)"
    GRANTS+=";evidence=SELECT,INSERT(public_id|agent_id|asset_id|quote_asset_id|horizon|as_of|data_cutoff|p_up|quantiles|regime_view|facts|invalidation|status|schema_version|agent_version|model_version|content_hash),UPDATE(status)"
    GRANTS+=";forecast_outcomes=SELECT,INSERT(evidence_id|settled_at|outcome_up|realized_return|brier|log_loss|pinball|covered_90|covered_50|status|reason|regime|content_hash)"
    # SELECT na ocenach: INSERT … ON CONFLICT … RETURNING wymaga SELECT na kolumnach celu
    # konfliktu i zwracanej (recenzja kont E9, U4); oceny i tak są publiczne przez API
    GRANTS+=";assessments=SELECT,INSERT(public_id|asset_id|quote_asset_id|horizon|as_of|p_up|quantiles|regime|evidence_ids|fusion_version|method|source_agent|risk_level|risk_reasons|messages|disagreement|missing_agents|rules_version|templates_version)"
    # Narracje (ADR-0009 pkt 6): zapis bez UPDATE (ON CONFLICT DO NOTHING: tekst raz zapisany
    # do oceny się nie zmienia), SELECT do decyzji o następnej narracji
    GRANTS+=";narratives=SELECT,INSERT(assessment_id|language|body|model|prompt_version|validated|role|source|fallback_reason|cost_micro_usd)"
    # Ledger sygnałów (E19a, ADR-0011): plan zapisany raz (bez UPDATE kolumn planu, pewności
    # i chwili decyzji), UPDATE tylko kolumn rozliczenia; SELECT: lista nierozliczonych
    GRANTS+=";signals=SELECT,INSERT(public_id|asset_id|quote_asset_id|side|signal_type|model_version|type_status|as_of|price|entry_low|entry_high|stop|target1|target2|entry_valid_until|close_by|confidence|expected_net),UPDATE(status|entry_at|entry_price|exit_at|exit_price|net)"
    # Powiadomienia (E19c): treść zapisana raz (bez UPDATE klucza i treści), UPDATE tylko
    # przejęcia i wyniku wysyłki
    GRANTS+=";notifications=SELECT,INSERT(event_key|channel|body|expires_at),UPDATE(claimed_at|sent_at|error|attempts)"
    # Carry (S9, decyzja S25): odczyt fundingu i premii do cech i rozliczenia; dziennik carry
    # jak Ledger: plan zapisany raz, UPDATE tylko kolumn rozliczenia
    GRANTS+=";funding_rates=SELECT;premium_index=SELECT"
    # E5-1 (fs-1, rozmowa 03) i agent Derivatives (E7 pełne, rozmowa 04): odczyt open
    # interest; tylko SELECT, zapis OI ma wyłącznie konto ingest
    GRANTS+=";open_interest=SELECT"
    GRANTS+=";carry_signals=SELECT,INSERT(public_id|asset_id|quote_asset_id|exchange|model_version|type_status|as_of|hours|close_by|confidence|expected_net|price|premium_entry),UPDATE(status|funding_sum|premium_exit|net|closed_at)"
    # Trening carry (S11, decyzja S30): model zapisany raz (bez UPDATE i DELETE, wyzwalacz
    # w bazie), SELECT: najnowszy model i ON CONFLICT (artifact_id) DO NOTHING RETURNING
    GRANTS+=";carry_models=SELECT,INSERT(artifact_id|manifest_sha256|trained_at|config|files)"
    # Dziennik prognoz (S14, decyzja S32): zapis prognozy raz (bez created_at: chwila zapisu
    # z bazy, CHECK w godzinie decyzji; bez on_grid: ustawia wyzwalacz), UPDATE tylko wyniku
    # rozliczenia (raz; settled_at ustawia wyzwalacz, recenzja S14, W2);
    # stan strażnika: INSERT … ON CONFLICT DO UPDATE kolumn wyniku (klucz bez UPDATE)
    GRANTS+=";forecast_ledger=SELECT,INSERT(asset_id|quote_asset_id|horizon_h|forecast_key|level|made_at|price|low|high|regime|macro|shown),UPDATE(status|observed)"
    GRANTS+=";forecast_guard=SELECT,INSERT(horizon_h|forecast_key|cases|hits|days|first_made_at|off|updated_at),UPDATE(cases|hits|days|first_made_at|off|updated_at)"
    # Tryb cienia (S16, decyzja S34): decyzja zapisana raz (bez created_at: chwila zapisu
    # z bazy, CHECK w godzinie decyzji; bez status, net, legs i settled_at przy zapisie),
    # UPDATE tylko wyniku rozliczenia (raz; settled_at i niezmienność treści: wyzwalacz)
    GRANTS+=";shadow_ledger=SELECT,INSERT(hypothesis|config_version|made_at|hold_h|cost|picks|excluded|model_id),UPDATE(status|net|legs)"
    # H2 w trybie cienia (S18): odczyt nowych źródeł (S17) do cech, treningu i rozliczenia
    # (wyzwalacz `shadow_ledger` sprawdza ceny ze świec kontem workera); model miesiąca
    # zapisany raz (bez UPDATE i DELETE, wyzwalacz w bazie), SELECT: odczyt i ON CONFLICT
    GRANTS+=";ext_klines=SELECT;ext_daily=SELECT;ext_daily_values=SELECT"
    GRANTS+=";shadow_models=SELECT,INSERT(hypothesis|config_version|month|features|model|calibration|n_fit|n_cal|sha256)"
    # Prognoza wahań (S27b, decyzja S47): decyzja zapisana raz (bez created_at: chwila zapisu
    # z bazy, CHECK przed 00:15 UTC dnia prognozy; bez r_next i settled_at), UPDATE tylko wyniku
    # rozliczenia (raz; settled_at i niezmienność treści: wyzwalacz)
    GRANTS+=";volatility_ledger=SELECT,INSERT(config_version|asset|target_day|made_at|r_today|xhat|side|status|late),UPDATE(status|r_next)"
    # Dziennik kwartalny (S26b): odczyt cen kontraktów (`futures_basis`, zapis ma konto ingest),
    # wpis zapisany raz (bez created_at: chwila zapisu z bazy, CHECK do 2 h po cenach i przed
    # wygaśnięciem; bez cen wyjścia i settled_at), UPDATE tylko rozliczenia (raz; wyzwalacz)
    GRANTS+=";futures_basis=SELECT"
    GRANTS+=";quarterly_ledger=SELECT,INSERT(exchange|contract|base|contract_type|expiry_at|as_of|spot|future|days|locked|annual|cost|status),UPDATE(status|spot_exit|future_exit|realized)"
    GRANTS+=";$OUTBOX"
    ;;
  users)
    # Profil: INSERT … ON CONFLICT DO NOTHING i SELECT; UPDATE tylko pól profilu, roli
    # i blokady (pełny E6, rozmowa 02), bez user_id i public_id (profilu nie da się przepiąć
    # na innego użytkownika, recenzja B, ustalenie 4); roli `admin` konto nie nadaje ani nie
    # odbiera (wyzwalacz z migracji 0020). Obserwowane: ON CONFLICT … DO UPDATE wymaga UPDATE
    # kolumny celu; RETURNING i WHERE: SELECT
    GRANTS="profiles=SELECT,INSERT(user_id|public_id),UPDATE(display_name|language|timezone|risk_profile|role|blocked_at|updated_at)"
    GRANTS+=";watchlists=SELECT,INSERT(public_id|user_id|name|asset_ids),UPDATE(asset_ids)"
    GRANTS+=";strategies=SELECT,INSERT(public_id|user_id|name|definition),UPDATE(name|definition),DELETE"
    # e-mail: lista kont w panelu administratora (pełny E6); od E13 także `emailVerified`
    # (kanał e-mail alertów zweryfikowany tylko przy potwierdzonym adresie konta)
    GRANTS+=";user=SELECT(id|email|emailVerified),DELETE"
    # symbol: aktywo reguły alertu (E13)
    GRANTS+=";assets=SELECT(asset_id|public_id|symbol)"
    # zgody (historia, bez UPDATE i DELETE; kasuje je tylko kaskada usunięcia konta) i dziennik
    # audytu (tylko dopisywanie i odczyt w panelu administratora; UPDATE i DELETE odrzuca też
    # wyzwalacz z v0001); blokada konta nie usuwa sesji (bez praw do `session`), API odpowiada
    # zablokowanemu kontu 403
    GRANTS+=";consents=SELECT,INSERT(user_id|kind|version|granted)"
    GRANTS+=";audit_log=SELECT,INSERT(actor|action|target|details)"
    # Alerty E13 (rozmowa 08, `goatcash/alerts/_impl/userstore.py`, router `/v1/alerts`):
    # reguły (bez UPDATE user_id, public_id i asset_id: reguły nie da się przepiąć na innego
    # użytkownika ani aktywo), stan reguły tylko usuwany przy zmianie warunku (zapisuje go
    # worker; recenzja PR 1, U4), kanały (UPDATE wyłączenia i licznika tylko przy ponownym
    # włączeniu, powiązaniu Telegrama i wypisaniu; adres bez UPDATE), ustawienia, kody
    # powiązania Telegrama (skrót kodu; UPDATE tylko used_at, bez DELETE: kasuje je kaskada
    # usunięcia konta), skrzynka (odczyt bez `payload` i `dedup_key`, UPDATE tylko read_at;
    # zdarzenia zapisuje worker). ON CONFLICT … DO UPDATE wymaga UPDATE kolumn celu; WHERE
    # i RETURNING: SELECT
    GRANTS+=";alert_rules=SELECT,INSERT(public_id|user_id|asset_id|condition|cooldown|active),UPDATE(condition|cooldown|active|updated_at),DELETE"
    GRANTS+=";alert_rule_state=SELECT(alert_rule_id),DELETE"
    GRANTS+=";notification_channels=SELECT,INSERT(public_id|user_id|kind|address|verified|language),UPDATE(verified|language|disabled_at|disabled_reason|failures),DELETE"
    GRANTS+=";alert_settings=SELECT,INSERT(user_id|timezone|quiet_from|quiet_to|hourly_limit|digest|digest_hour),UPDATE(timezone|quiet_from|quiet_to|hourly_limit|digest|digest_hour|updated_at)"
    GRANTS+=";telegram_link_codes=SELECT,INSERT(code_hash|user_id|expires_at|created_at)"
    GRANTS+=";alert_events=SELECT(alert_event_id|user_id|kind|triggered_at|read_at|messages),UPDATE(read_at)"
    ;;
  panel)
    # UPDATE tylko kolumn, które Better Auth zmienia (#230, recenzja wdrożenia logowania R10;
    # pełny E6): bez `"user".id`, `account."userId"`, `"accountId"` i `createdAt` (zapisem
    # UPDATE przejęty proces panelu nie przepnie konta logowania na innego użytkownika; INSERT
    # na całych tabelach zostaje, więc to obrona w głąb, nie granica: recenzja 02 C, R6).
    # `providerId`: Better Auth zapisuje go przy każdym logowaniu Google (`updateAccountOnSignIn`,
    # ta sama wartość; recenzja 02 C, R1)
    GRANTS="user=SELECT,INSERT,UPDATE(name|email|emailVerified|image|twoFactorEnabled|updatedAt)"
    GRANTS+=";account=SELECT,INSERT,UPDATE(providerId|accessToken|refreshToken|idToken|accessTokenExpiresAt|refreshTokenExpiresAt|scope|password|updatedAt),DELETE"
    GRANTS+=";session=SELECT,INSERT,UPDATE,DELETE"
    GRANTS+=";verification=SELECT,INSERT,UPDATE,DELETE"
    GRANTS+=";jwks=SELECT,INSERT"
    # TOTP i passkeys (pełny E6, migracja 0021): włączenie, kody zapasowe, licznik złych kodów
    # i blokada, wyłączenie (DELETE); passkey: zapis, licznik podpisów, nazwa, usunięcie
    GRANTS+=";two_factor=SELECT,INSERT,UPDATE(secret|backupCodes|verified|failedVerificationCount|lockedUntil),DELETE"
    GRANTS+=";passkey=SELECT,INSERT,UPDATE(name|counter),DELETE"
    # dziennik audytu (E6-7): zdarzenia bezpieczeństwa z panelu (logowanie, hasło, TOTP,
    # passkeys, sesje, Google); tylko dopisywanie czterech kolumn, bez odczytu (dziennik czyta
    # administrator przez API kontem goatcash_users), bez UPDATE i DELETE
    GRANTS+=";audit_log=INSERT(actor|action|target|details)"
    ;;
  alerts)
    # Alerty użytkowników (E13, rozmowa 08 ścieżki produktu; `goatcash.alerts`, zadanie w procesie
    # worker za flagą GOATCASH_ALERTS_ENABLED): osobne konto, bo goatcash_worker celowo nie widzi
    # danych użytkowników (#155: adresy kanałów, e-maile, profile). Odczyt ocen i cen do migawek;
    # reguły tylko do odczytu (zapisuje je API kontem goatcash_users); stan reguły, zdarzenie
    # i wiersz dostarczenia zapisane raz, UPDATE tylko kolumn wyniku wysyłki i stanu; kanał:
    # licznik błędów i wyłączenie, a przy powiązaniu Telegrama kodem nowy kanał (INSERT) i zużycie
    # kodu (UPDATE used_at). Bez DELETE. Uprawnienia sprawdza tests/alerts/test_alerts_role_db.py.
    GRANTS="assets=SELECT(asset_id|symbol);candles_ref=SELECT;assessments=SELECT"
    GRANTS+=";user=SELECT(id);profiles=SELECT(user_id|language|role|blocked_at);watchlists=SELECT(user_id|asset_ids)"
    GRANTS+=";alert_rules=SELECT;alert_settings=SELECT"
    GRANTS+=";alert_rule_state=SELECT,INSERT(alert_rule_id|state|updated_at),UPDATE(state|updated_at)"
    GRANTS+=";alert_events=SELECT,INSERT(alert_rule_id|user_id|kind|triggered_at|dedup_key|payload|messages)"
    GRANTS+=";deliveries=SELECT,INSERT(alert_event_id|channel_id|status|next_attempt_at),UPDATE(status|attempts|last_error|sent_at|lease_until|next_attempt_at)"
    GRANTS+=";notification_channels=SELECT,INSERT(public_id|user_id|kind|address|verified|language),UPDATE(failures|disabled_at|disabled_reason)"
    GRANTS+=";telegram_link_codes=SELECT,UPDATE(used_at);alert_cursor=SELECT,INSERT(name|value),UPDATE(value)"
    ;;
  learning)
    # Proces uczenia E11a (rozmowa 06 ścieżki produktu; `python -m goatcash.learning`, usługa
    # `learning` w compose.yaml): rozliczone sygnały E19 jako zbiór uczący. Konto to rola
    # `goatcash_learning` z migracji 0030 (tu dostaje logowanie i hasło; skrypt zdejmuje jej
    # uprawnienia z migracji i nadaje tę listę). Odczyt planu i rozliczenia sygnałów, symboli
    # aktywów (para) i cen referencyjnych (reżim w chwili decyzji); wyniki tylko dopisywane
    # (INSERT kolumn bez `outcome_id` i `created_at`, bez UPDATE i DELETE: także wyzwalacz
    # z 0030). Bez tabel ryzyka, zleceń i danych użytkowników (G11a, F-24). Uprawnienia sprawdza
    # tests/learning/test_learning_collector_db.py.
    CONNLIMIT=3
    GRANTS="signals=SELECT(signal_id|signal_type|side|as_of|exit_at|status|net|price|entry_low|entry_high|stop|target1|close_by|confidence|expected_net|asset_id|quote_asset_id)"
    GRANTS+=";assets=SELECT(asset_id|symbol);candles_ref=SELECT"
    GRANTS+=";trade_outcomes=SELECT,INSERT(source|strategy_id|pair|side|decision_at|exit_at|regime|features|net_return|label)"
    ;;
  brain)
    # Mózg AI (E21a, ADR-0014 BA-17): proces parsuje odpowiedzi giełdy z internetu, więc widzi
    # tylko swój dziennik i głosy agentów: odczyt i dopisywanie (bez created_at: chwila z zegara bazy; bez UPDATE
    # i DELETE, których i tak nie przepuszcza wyzwalacz). Połączenia: pętla, prośby
    # właściciela, `replay` i polecenie `owner`.
    CONNLIMIT=4
    GRANTS="brain_ledger=SELECT,INSERT(portfolio|seq|kind|prev_digest|body|digest)"
    # Głosy agentów (E21b, BA6): dopisywanie przy okazjach i ostatni odczyt pary (nadpisywany;
    # SELECT na kluczu wymaga ON CONFLICT). Zapisanych głosów proces nie czyta ani nie zmienia.
    GRANTS+=";brain_evidence=INSERT(portfolio|seq|card|digest|body)"
    GRANTS+=";brain_team=SELECT,INSERT(symbol|as_of|body),UPDATE(as_of|body)"
    # Prośby z panelu (BA8): odczyt i oznaczenie jako wykonane; nowej prośby proces nie doda
    GRANTS+=";brain_requests=SELECT,UPDATE(done_at|outcome|seq)"
    # Rekordy newsów (część 3): tylko odczyt, więc proces decyzji nie wystawi sobie rekordu
    GRANTS+=";brain_news=SELECT"
    # Dane dzienne dla agentów „nastroje” i „stablecoiny” (publiczne indeksy, bez zapisu)
    GRANTS+=";ext_daily=SELECT(source|series|asset|day|value)"
    ;;
  news)
    # Analityk newsów (E21b, BA6, część 3): czyta obcy tekst z internetu i ma klucz modelu, więc
    # umie tylko dopisać rekord newsa i sprawdzić, czy news już jest (SELECT klucza wymaga też
    # ON CONFLICT). Zapisanych rekordów nie czyta, nie zmienia i nie usuwa.
    CONNLIMIT=2
    GRANTS="brain_news=SELECT(key),INSERT(key|source|title|published_at|received_at|body)"
    ;;
  desk)
    # Ekran biurka (E21b, BA8; proces api): odczyt dziennika, głosów i próśb oraz dopisanie prośby.
    # Limit 6: każdy z 2 procesów api (E15 N3) trzyma odczyt, wyszukiwanie i prośbę.
    # Osobne od goatcash_api, żeby błąd w publicznych zapytaniach rynkowych nie dawał dostępu do
    # dziennika. Konto nie umie wznowić handlu, zmienić limitu ani oznaczyć prośby jako wykonanej.
    CONNLIMIT=6
    GRANTS="brain_ledger=SELECT;brain_evidence=SELECT;brain_team=SELECT"
    GRANTS+=";brain_requests=SELECT,INSERT(kind|requested_by)"
    ;;
  *) echo "nieznane konto: $KIND (ingest, worker, users, panel, alerts, learning, brain, news albo desk)"; exit 1 ;;
esac
ENV_FILE="./env/$KIND-db.env"
PASS="$(sed -n 's/^PGPASSWORD=//p' "$ENV_FILE" | head -n 1)"
case "$PASS" in
  "" | *[!0-9a-f]*) echo "$ENV_FILE: PGPASSWORD musi być niepusty i mieć tylko [0-9a-f]"; exit 1 ;;
esac
{
  printf '\\set pass %s\n' "$PASS"
  printf '\\set account goatcash_%s\n' "$KIND"
  printf '\\set connlimit %s\n' "$CONNLIMIT"
  printf '\\set grants %s\n' "$GRANTS"
  cat <<'SQL'
SET client_min_messages = warning;
SET log_min_messages = panic;
SET log_min_error_statement = panic;
SET log_statement = none;
SET log_min_duration_statement = -1;
SET log_min_duration_sample = -1;
SET log_transaction_sample_rate = 0;
SET pg_stat_statements.track_utility = off;
SELECT set_config('goatcash.account', :'account', true) AS account_set \gset
CREATE TEMP TABLE writer_grants ON COMMIT DROP AS
SELECT split_part(e, '=', 1) AS rel, p AS spec, substring(p FROM '^[A-Z]+') AS priv,
       string_to_array(substring(p FROM '\((.*)\)'), '|') AS cols
FROM string_to_table(:'grants', ';') AS e, string_to_table(split_part(e, '=', 2), ',') AS p;
-- dozwolone: prawo do tabeli z listy (kolumna NULL: na całej tabeli; inaczej na tej kolumnie)
CREATE FUNCTION pg_temp.writer_allowed(r text, p text, col text) RETURNS boolean
LANGUAGE sql STABLE AS $f$
    SELECT EXISTS (
        SELECT FROM writer_grants g
        WHERE g.rel = r AND g.priv = p
          AND (g.cols IS NULL OR (col IS NOT NULL AND col = ANY (g.cols))))
$f$;
DO $$
BEGIN
    IF EXISTS (
        SELECT FROM writer_grants g
        WHERE (g.spec !~ '^(SELECT|INSERT|UPDATE)(\([A-Za-z0-9_|]+\))?$'
               AND NOT (g.spec = 'DELETE'
                        AND current_setting('goatcash.account') IN ('goatcash_users', 'goatcash_panel')))
           OR g.rel !~ '^[a-z_]+$'
           OR to_regclass(format('public.%I', g.rel)) IS NULL
           OR EXISTS (SELECT FROM unnest(g.cols) AS c (name)
                      WHERE NOT EXISTS (SELECT FROM pg_attribute a
                                        WHERE a.attrelid = format('public.%I', g.rel)::regclass
                                          AND a.attname = c.name AND NOT a.attisdropped))
    ) THEN
        RAISE EXCEPTION 'lista uprawnień: tylko SELECT, INSERT, UPDATE (users i panel także DELETE) na istniejących tabelach i kolumnach public';
    END IF;
END $$;
SELECT format('CREATE ROLE %I LOGIN', :'account')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'account') \gexec
SELECT format('ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION '
              'NOBYPASSRLS INHERIT CONNECTION LIMIT %s PASSWORD %L', :'account',
              :'connlimit'::int, :'pass') \gexec
SELECT format('ALTER ROLE %I IN DATABASE %I RESET ALL', :'account', current_database()) \gexec
SELECT format('ALTER ROLE %I RESET ALL', :'account') \gexec
SELECT format('REVOKE ALL ON ALL TABLES IN SCHEMA public, bot FROM %I', :'account') \gexec
SELECT format('REVOKE ALL ON ALL TABLES IN SCHEMA _timescaledb_internal FROM %I', :'account')
WHERE EXISTS (SELECT FROM pg_namespace WHERE nspname = '_timescaledb_internal') \gexec
SELECT format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public, bot FROM %I', :'account') \gexec
SELECT format('REVOKE ALL ON SCHEMA public, bot FROM %I', :'account') \gexec
SELECT format('REVOKE %I FROM %I GRANTED BY %I', r.rolname, u.rolname, g.rolname)
FROM pg_auth_members m
JOIN pg_roles r ON r.oid = m.roleid
JOIN pg_roles u ON u.oid = m.member
JOIN pg_roles g ON g.oid = m.grantor
WHERE u.rolname = :'account' \gexec
-- członkowie konta (rola dziedziczyłaby jego prawa; `goatcash_learning` była rolą grupową
-- w migracji 0030, recenzja E11a, drobne 5): odebrane i sprawdzone w asercji
SELECT format('REVOKE %I FROM %I GRANTED BY %I', r.rolname, u.rolname, g.rolname)
FROM pg_auth_members m
JOIN pg_roles r ON r.oid = m.roleid
JOIN pg_roles u ON u.oid = m.member
JOIN pg_roles g ON g.oid = m.grantor
WHERE r.rolname = :'account' \gexec
SELECT format('GRANT %s%s ON public.%I TO %I', priv,
              CASE WHEN cols IS NULL THEN ''
                   ELSE format(' (%s)', (SELECT string_agg(quote_ident(c), ', ')
                                         FROM unnest(cols) AS c)) END,
              rel, :'account')
FROM writer_grants ORDER BY rel, priv \gexec
DO $$
DECLARE
    acc CONSTANT text := current_setting('goatcash.account');
    me CONSTANT oid := acc::regrole;
    -- MAINTAIN istnieje od PG17 (staging); na starszym serwerze funkcja uprawnień by odmówiła
    table_privs CONSTANT text[] := ARRAY['DELETE', 'TRUNCATE', 'TRIGGER']
        || CASE WHEN current_setting('server_version_num')::int >= 170000
                THEN ARRAY['MAINTAIN'] ELSE ARRAY[]::text[] END;
    bad text;
BEGIN
    IF EXISTS (SELECT FROM pg_auth_members WHERE member = me OR roleid = me) OR (
        SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls
        FROM pg_roles WHERE oid = me
    ) THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienia (członkostwo albo atrybut)', acc;
    END IF;
    -- tabele, widoki i kolumny poza katalogami systemowymi i Timescale (tam PUBLIC ma SELECT;
    -- wpisy konta sprawdza osobna kontrola niżej i pg_shdepend): prawo = pozycja z listy,
    -- bez opcji GRANT; CASE: planista nie wywoła funkcji uprawnień dla obiektu innego rodzaju
    SELECT format('%I.%I.%I %s', n.nspname, c.relname, a.attname, p.priv) INTO bad
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
    CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'REFERENCES']) AS p (priv)
    WHERE n.nspname NOT IN ('information_schema') AND n.nspname NOT LIKE 'pg\_%'
      AND n.nspname NOT LIKE '\_timescaledb%' AND n.nspname NOT LIKE 'timescaledb\_%'
      AND CASE WHEN c.relkind NOT IN ('r', 'p', 'v', 'm', 'f') THEN false
               ELSE (has_column_privilege(me, c.oid, a.attnum, p.priv)
                     AND NOT (n.nspname = 'public'
                              AND pg_temp.writer_allowed(c.relname, p.priv, a.attname::text)))
                    OR has_column_privilege(me, c.oid, a.attnum, p.priv || ' WITH GRANT OPTION')
          END
    LIMIT 1;
    IF bad IS NULL THEN
        SELECT format('%I.%I %s', n.nspname, c.relname, p.priv) INTO bad
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        CROSS JOIN unnest(table_privs) AS p (priv)
        WHERE n.nspname NOT IN ('information_schema') AND n.nspname NOT LIKE 'pg\_%'
          AND n.nspname NOT LIKE '\_timescaledb%' AND n.nspname NOT LIKE 'timescaledb\_%'
          AND CASE WHEN c.relkind NOT IN ('r', 'p', 'v', 'm', 'f') THEN false
                   ELSE has_table_privilege(me, c.oid, p.priv)
                        -- DELETE z listy (tylko users i panel) na całej tabeli, bez opcji GRANT
                        AND NOT (n.nspname = 'public' AND p.priv = 'DELETE'
                                 AND pg_temp.writer_allowed(c.relname, 'DELETE', NULL)
                                 AND NOT has_table_privilege(me, c.oid,
                                                             'DELETE WITH GRANT OPTION')) END
        LIMIT 1;
    END IF;
    IF bad IS NOT NULL THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienie (%)', acc, bad;
    END IF;
    -- _timescaledb_internal (chunki hypertable i dane kompresji; Timescale przenosi tam GRANT
    -- z hypertable): każdy wpis ACL konta na tabeli albo kolumnie musi być prawem z listy (z
    -- ograniczeniem do kolumn) na chunku tabeli z listy (rodzic w pg_inherits) albo na danych
    -- kompresji takiego chunka (tabela X_compressed obok chunka X); bez opcji GRANT. Wiązanie
    -- po nazwie łapie przypadkowe nadanie; tabelę w tym schemacie tworzy tylko właściciel
    -- rozszerzenia albo superużytkownik (recenzja P3, audyt E7).
    SELECT format('_timescaledb_internal.%I%s %s', c.relname,
                  coalesce('.' || quote_ident(x.col), ''), x.privilege_type) INTO bad
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = '_timescaledb_internal'
    CROSS JOIN LATERAL (
        SELECT NULL::text AS col, e.privilege_type, e.is_grantable, e.grantee
        FROM aclexplode(c.relacl) AS e
        UNION ALL
        SELECT a.attname::text, e.privilege_type, e.is_grantable, e.grantee
        FROM pg_attribute a, aclexplode(a.attacl) AS e
        WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
    ) AS x
    LEFT JOIN LATERAL (
        SELECT pc.relname AS parent, pn.nspname AS parent_schema
        FROM pg_inherits i
        JOIN pg_class pc ON pc.oid = i.inhparent
        JOIN pg_namespace pn ON pn.oid = pc.relnamespace
        WHERE i.inhrelid = c.oid
        LIMIT 1
    ) AS par ON true
    WHERE x.grantee = me
      -- coalesce: tabela bez rodzica (NULL z LEFT JOIN) nie jest dozwolona
      AND (x.is_grantable OR NOT coalesce(
          (par.parent_schema = 'public'
           AND pg_temp.writer_allowed(par.parent, x.privilege_type, x.col))
          -- dane kompresji chunka X to tabela X_compressed bez dziedziczenia; X musi być
          -- chunkiem tabeli z listy, a prawo (i kolumna) prawem z listy dla tej tabeli
          OR (c.relname LIKE '%\_compressed' AND EXISTS (
              SELECT FROM pg_class src
              JOIN pg_inherits i ON i.inhrelid = src.oid
              JOIN pg_class pc ON pc.oid = i.inhparent
              JOIN pg_namespace pn ON pn.oid = pc.relnamespace AND pn.nspname = 'public'
              WHERE src.relnamespace = c.relnamespace
                AND src.relname = left(c.relname, -length('_compressed'))
                AND pg_temp.writer_allowed(pc.relname, x.privilege_type, x.col))), false))
    LIMIT 1;
    IF bad IS NOT NULL THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienie (%)', acc, bad;
    END IF;
    SELECT format('%I.%I', n.nspname, c.relname) INTO bad
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname NOT IN ('information_schema') AND n.nspname NOT LIKE 'pg\_%'
      AND n.nspname NOT LIKE '\_timescaledb%' AND n.nspname NOT LIKE 'timescaledb\_%'
      AND CASE WHEN c.relkind = 'S'
               THEN has_sequence_privilege(me, c.oid, 'USAGE, SELECT, UPDATE') ELSE false END
    LIMIT 1;
    IF bad IS NOT NULL THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienie (sekwencja %)', acc, bad;
    END IF;
    IF has_schema_privilege(me, 'bot', 'USAGE, CREATE') OR EXISTS (
        -- pg_temp_N bieżącej sesji: CREATE ma każdy z prawem TEMP do bazy (PUBLIC)
        SELECT FROM pg_namespace
        WHERE nspname NOT LIKE 'pg\_%' AND has_schema_privilege(me, oid, 'CREATE')
    ) THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienia (schemat)', acc;
    END IF;
    -- funkcja SECURITY DEFINER (EXECUTE domyślnie dla PUBLIC) działa z prawami właściciela,
    -- np. czyta dane użytkowników; funkcje rozszerzeń (Timescale) pomijamy
    SELECT p.oid::regprocedure::text INTO bad
    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
    WHERE p.prosecdef AND n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND NOT EXISTS (SELECT FROM pg_depend d
                      WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid
                        AND d.deptype = 'e')
      AND has_function_privilege(me, p.oid, 'EXECUTE')
    LIMIT 1;
    IF bad IS NOT NULL THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienie (funkcja SECURITY DEFINER %)', acc, bad;
    END IF;
    SELECT format('public.%I %s%s', g.rel, g.priv, coalesce(' ' || c.name, '')) INTO bad
    FROM writer_grants g
    LEFT JOIN LATERAL unnest(g.cols) AS c (name) ON true
    WHERE CASE WHEN g.cols IS NULL
               THEN NOT has_table_privilege(me, format('public.%I', g.rel)::regclass, g.priv)
               ELSE NOT has_column_privilege(me, format('public.%I', g.rel)::regclass, c.name,
                                             g.priv) END
    LIMIT 1;
    IF bad IS NOT NULL THEN
        RAISE EXCEPTION '%: brak uprawnienia z listy (%)', acc, bad;
    END IF;
    -- pg_shdepend (cały klaster): wyłącznie wpisy ACL do tabel z listy w tej bazie i do tabel
    -- w _timescaledb_internal (te sprawdza kontrola wyżej); żadnej własności, funkcji, bazy,
    -- parametru, uprawnień domyślnych ani obiektów katalogu i konfiguracji Timescale
    -- (_timescaledb_catalog, _timescaledb_config: zadania w tle).
    IF EXISTS (
        SELECT FROM pg_shdepend d
        WHERE d.refclassid = 'pg_authid'::regclass AND d.refobjid = me
          AND NOT (d.deptype = 'a' AND d.classid = 'pg_class'::regclass
                   AND d.dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
                   AND (d.objid IN (SELECT format('public.%I', rel)::regclass FROM writer_grants)
                        OR EXISTS (SELECT FROM pg_class c JOIN pg_namespace n
                                       ON n.oid = c.relnamespace
                                   WHERE c.oid = d.objid AND c.relkind = 'r'
                                     AND n.nspname = '_timescaledb_internal')))
    ) THEN
        RAISE EXCEPTION '%: nadmiarowe uprawnienia (własność, funkcja, baza albo parametr)', acc;
    END IF;
END $$;
SQL
} | GOATCASH_IMAGE_TAG="$TAG" docker compose exec -T postgres \
  psql -q -1 -v ON_ERROR_STOP=1 -U postgres -d postgres
echo "konto goatcash_$KIND: gotowe (jawne uprawnienia do tabel i kolumn z listy, bez ról grupowych)"
