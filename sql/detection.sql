-- Détection : score d'anomalie quand la valeur réelle sort de la fourchette de Timestral.
-- Mêmes règles que backend/sentinelle/db/queries.py (score_of, is_out, detect).
--   rps : hors bande des deux côtés ; error_rate et p95_ms : seulement au-dessus de q90.
--   score = écart à la bande / largeur de la bande.   Incident = 2 points de suite avec score > 0.5.
-- Paramètres : {from:DateTime}, {to:DateTime}. Source : sentinelle.metrics_5m (vue) + sentinelle.forecasts.
WITH
bands AS (  -- dernière prévision connue pour chaque point
    SELECT service, metric, ts, argMax(q10, made_at) AS q10, argMax(q50, made_at) AS q50, argMax(q90, made_at) AS q90
    FROM sentinelle.forecasts WHERE ts >= {from:DateTime} AND ts <= {to:DateTime}
    GROUP BY service, metric, ts
),
scored AS (
    SELECT m.service AS service, m.metric AS metric, m.ts AS ts, m.value AS value, b.q10 AS q10, b.q50 AS q50, b.q90 AS q90,
        greatest(b.q90 - b.q10, 1e-9 + 0.02 * abs(b.q50)) AS width,
        multiIf(m.metric = 'rps', greatest(m.value - b.q90, b.q10 - m.value), m.value - b.q90) / width AS raw
    FROM sentinelle.metrics_5m AS m
    INNER JOIN bands AS b ON b.service = m.service AND b.metric = m.metric AND b.ts = m.ts
    WHERE m.ts >= {from:DateTime} AND m.ts <= {to:DateTime}
)
SELECT service, metric, ts, value, q10, q50, q90, score, incident FROM (
    SELECT service, metric, ts, value, q10, q50, q90, raw,
        greatest(raw, 0) AS score,
        -- 2 points de 5 min CONSÉCUTIFS : la fenêtre porte sur tous les points, le filtre vient après
        raw > 0.5 AND any(raw) OVER (PARTITION BY service, metric ORDER BY ts ROWS BETWEEN 1 PRECEDING AND 1 PRECEDING) > 0.5 AS incident
    FROM scored
)
WHERE raw > 0
ORDER BY ts, score DESC;
