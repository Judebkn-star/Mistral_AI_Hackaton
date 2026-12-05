-- Schéma ClickHouse. Ordre : exécuter ce fichier en entier (idempotent).
CREATE DATABASE IF NOT EXISTS sentinelle;

-- Télémétrie normalisée, 1 ligne = 1 point toutes les 5 min.
-- A remplir depuis la table brute du resource pack (INSERT ... SELECT, voir 02_load.sql à écrire).
-- Les colonnes version/region/endpoint/host servent à l'enquête (découpage par dimension).
CREATE TABLE IF NOT EXISTS sentinelle.metrics_5m
(
    ts       DateTime,
    service  LowCardinality(String),
    metric   LowCardinality(String),            -- 'throughput' | 'latency_p95' | 'errors'
    version  LowCardinality(String) DEFAULT '',
    region   LowCardinality(String) DEFAULT '',
    endpoint LowCardinality(String) DEFAULT '',
    host     LowCardinality(String) DEFAULT '',
    value    Float64
)
ENGINE = MergeTree
PARTITION BY toDate(ts)
ORDER BY (service, metric, ts);

-- Prévisions : 1 ligne = 1 prévision d'une série pour un instant cible.
CREATE TABLE IF NOT EXISTS sentinelle.forecasts
(
    series_id    String,                         -- 'service|metric'
    service      LowCardinality(String),
    metric       LowCardinality(String),
    forecast_at  DateTime,                       -- heure à laquelle la prévision est faite
    target_ts    DateTime,                       -- instant prévu
    horizon_min  UInt16,
    q10          Float64,
    q50          Float64,
    q90          Float64,
    model        LowCardinality(String),         -- 'timestral' | 'fixed_threshold' | 'same_hour_yesterday'
    model_size   String                          -- taille du modèle (exigée par le jury)
)
ENGINE = MergeTree
ORDER BY (series_id, model, forecast_at, target_ts);

-- Sorties des agents (Orchestrateur, Critique, Juge).
CREATE TABLE IF NOT EXISTS sentinelle.agent_outputs
(
    ts          DateTime DEFAULT now(),
    incident_id String,
    agent       LowCardinality(String),
    output      String                           -- JSON fixe : action, fourchette, preuves, qui prévenir
)
ENGINE = MergeTree
ORDER BY (incident_id, ts);

-- Anomalie : score > 0 quand la valeur réelle sort de [q10, q90], normalisé par la largeur de la fourchette.
CREATE VIEW IF NOT EXISTS sentinelle.anomalies AS
SELECT
    m.ts AS ts, m.service AS service, m.metric AS metric, m.value AS value,
    f.q10 AS q10, f.q50 AS q50, f.q90 AS q90,
    greatest(m.value - f.q90, f.q10 - m.value, 0) / greatest(f.q90 - f.q10, 1e-9) AS score
FROM sentinelle.metrics_5m AS m
INNER JOIN sentinelle.forecasts AS f
    ON f.service = m.service AND f.metric = m.metric AND f.target_ts = m.ts
WHERE f.model = 'timestral';

-- Utilisateur des agents : lecture seule, limites de temps et de lignes.
-- Le mot de passe vient de l'env, jamais du dépôt : remplacer <AGENT_PASSWORD> à l'exécution.
CREATE USER IF NOT EXISTS agent_ro IDENTIFIED BY '<AGENT_PASSWORD>'
    SETTINGS readonly = 1, max_execution_time = 10, max_result_rows = 10000, max_rows_to_read = 50000000;
GRANT SELECT ON sentinelle.metrics_5m TO agent_ro;
GRANT SELECT ON sentinelle.forecasts TO agent_ro;
GRANT SELECT ON sentinelle.anomalies TO agent_ro;
-- agent_outputs est écrit par le back FastAPI (utilisateur séparé), pas par les agents.
