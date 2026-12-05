-- À vérifier avec le schéma réel de la track 2 (noms de colonnes OpenTelemetry supposés).
-- Agrège les spans serveur en seaux de 5 minutes dans sentinelle.requests_5m_history.
INSERT INTO sentinelle.requests_5m_history (ts, service, endpoint, version, region, host, requests, errors, p95_ms)
SELECT
    toStartOfFiveMinutes(toDateTime(Timestamp))                               AS ts,
    ServiceName                                                               AS service,
    SpanName                                                                  AS endpoint,
    ResourceAttributes['service.version']                                     AS version,
    ResourceAttributes['cloud.region']                                        AS region,
    ResourceAttributes['host.name']                                           AS host,
    toUInt32(count())                                                         AS requests,
    toUInt32(countIf(StatusCode = 'Error' OR StatusCode = 'STATUS_CODE_ERROR')) AS errors,
    toFloat32(quantile(0.95)(Duration) / 1e6)                                 AS p95_ms   -- Duration en ns -> ms
FROM otel_traces
WHERE SpanKind IN ('Server', 'SPAN_KIND_SERVER')
GROUP BY ts, service, endpoint, version, region, host;
