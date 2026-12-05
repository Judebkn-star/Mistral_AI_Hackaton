-- Utilisateur des agents (docs/CONTRATS.md §3) : lecture seule, uniquement ces 5 tables.
-- Jamais *_history (le futur) ni sentinelle_admin (la réponse).
-- Remplacer <AGENT_PASSWORD> à l'exécution (valeur de CLICKHOUSE_AGENT_PASSWORD dans .env), jamais dans Git.
CREATE USER IF NOT EXISTS agent_ro IDENTIFIED BY '<AGENT_PASSWORD>'
    SETTINGS readonly = 1, max_execution_time = 5, max_result_rows = 200, result_overflow_mode = 'break', max_rows_to_read = 50000000;
ALTER USER agent_ro SETTINGS readonly = 1, max_execution_time = 5, max_result_rows = 200, result_overflow_mode = 'break', max_rows_to_read = 50000000;
GRANT SELECT ON sentinelle.requests_5m TO agent_ro;
GRANT SELECT ON sentinelle.metrics_5m TO agent_ro;
GRANT SELECT ON sentinelle.events TO agent_ro;
GRANT SELECT ON sentinelle.forecasts TO agent_ro;
GRANT SELECT ON sentinelle.anomalies TO agent_ro;
