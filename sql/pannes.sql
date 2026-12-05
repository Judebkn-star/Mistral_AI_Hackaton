-- Les 3 pannes injectées dans le rejeu (docs/CONTRATS.md §4). Même effet que backend/sentinelle/db/scenarios.py.
-- Chaque bloc : un INSERT dans le « direct » (requests_5m) depuis l'historique, pour ts dans [{t0}, {t1}),
-- plus l'événement du changement. Paramètres : {t0:DateTime}, {t1:DateTime}. Rien ne dit aux agents ce qui est cassé.

-- ===== 1. payment_v23 : paiement cassé après le déploiement v2.3 =====
INSERT INTO sentinelle.events (ts, service, kind, version, detail) SELECT {t0:DateTime}, 'payment', 'deploy', 'v2.3', 'Déploiement payment v2.3';
INSERT INTO sentinelle.requests_5m (ts, service, endpoint, version, region, host, requests, errors, p95_ms)
SELECT ts, service, endpoint,
    if(service = 'payment' AND host IN ('payment-1', 'payment-2'), 'v2.3', version) AS version, region, host, requests,
    toUInt32(multiIf(service = 'payment' AND host IN ('payment-1', 'payment-2') AND endpoint = '/charge', round(requests * 0.35),
                     service = 'checkout', round(requests * 0.20), errors)) AS errors,
    p95_ms
FROM sentinelle.requests_5m_history WHERE ts >= {t0:DateTime} AND ts < {t1:DateTime};

-- ===== 2. cart_slow : le panier ralentit (pool Redis 50 -> 5) =====
INSERT INTO sentinelle.events (ts, service, kind, version, detail) SELECT {t0:DateTime}, 'cart', 'config', '', 'Config cart : pool Redis 50 → 5';
INSERT INTO sentinelle.requests_5m (ts, service, endpoint, version, region, host, requests, errors, p95_ms)
SELECT ts, service, endpoint, version, region, host, requests, errors,
    toFloat32(multiIf(service = 'cart', p95_ms * 4, service = 'checkout', p95_ms * 1.5, p95_ms)) AS p95_ms
FROM sentinelle.requests_5m_history WHERE ts >= {t0:DateTime} AND ts < {t1:DateTime};

-- ===== 3. spike_after_deploy : pic de trafic juste après un déploiement =====
INSERT INTO sentinelle.events (ts, service, kind, version, detail) SELECT {t0:DateTime}, 'frontend', 'deploy', 'v5.1', 'Déploiement frontend v5.1';
INSERT INTO sentinelle.requests_5m (ts, service, endpoint, version, region, host, requests, errors, p95_ms)
SELECT ts, service, endpoint,
    if(service = 'frontend' AND host IN ('frontend-1', 'frontend-2'), 'v5.1', version) AS version, region, host,
    toUInt32(if(ts >= {t0:DateTime} + INTERVAL 5 MINUTE AND service IN ('frontend', 'checkout'), requests * 3, requests)) AS requests,
    toUInt32(if(ts >= {t0:DateTime} + INTERVAL 5 MINUTE, multiIf(service = 'frontend', round(errors * 6), service = 'checkout', round(errors * 3), errors), errors)) AS errors,
    toFloat32(if(ts >= {t0:DateTime} + INTERVAL 5 MINUTE AND service = 'frontend', p95_ms * 2.5, p95_ms)) AS p95_ms
FROM sentinelle.requests_5m_history WHERE ts >= {t0:DateTime} AND ts < {t1:DateTime};
