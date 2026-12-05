-- Utilisateur lecture seule pour les agents (à lancer en administrateur sur ClickHouse Cloud).
-- Remplacer <MOT_DE_PASSE> ; ne jamais le committer.
CREATE SETTINGS PROFILE IF NOT EXISTS sentinelle_agent_profile
    SETTINGS readonly = 1, max_execution_time = 5, max_result_rows = 1000, result_overflow_mode = 'break';
CREATE USER IF NOT EXISTS sentinelle_agent IDENTIFIED BY '<MOT_DE_PASSE>' SETTINGS PROFILE 'sentinelle_agent_profile';
REVOKE ALL ON *.* FROM sentinelle_agent;
GRANT SELECT ON sentinelle.requests_5m TO sentinelle_agent;
GRANT SELECT ON sentinelle.metrics_5m  TO sentinelle_agent;
GRANT SELECT ON sentinelle.events      TO sentinelle_agent;
GRANT SELECT ON sentinelle.forecasts   TO sentinelle_agent;
GRANT SELECT ON sentinelle.anomalies   TO sentinelle_agent;
