-- PostgreSQL starter migration. Run in a NEW development database.
-- Does not create a database, grant privileges, install extensions, or seed data.
BEGIN;

CREATE TABLE data_source (
  source_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL UNIQUE,
  source_type text NOT NULL CHECK (source_type IN ('excel','csv')),
  timezone text NOT NULL DEFAULT 'UTC',
  cadence text NOT NULL CHECK (cadence IN ('hourly','daily','weekly')),
  schema_config jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(schema_config) = 'object'),
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ingestion_run (
  ingestion_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_id bigint NOT NULL REFERENCES data_source(source_id),
  file_hash text NOT NULL CHECK (file_hash ~ '^[0-9a-f]{64}$'),
  storage_ref text NOT NULL,
  status text NOT NULL CHECK (status IN ('pending','running','succeeded','partial','failed')),
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  rows_read integer NOT NULL DEFAULT 0 CHECK (rows_read >= 0),
  rows_valid integer NOT NULL DEFAULT 0 CHECK (rows_valid >= 0),
  rows_rejected integer NOT NULL DEFAULT 0 CHECK (rows_rejected >= 0),
  error_message text,
  UNIQUE (source_id, file_hash),
  UNIQUE (ingestion_id, source_id),
  CHECK (rows_valid + rows_rejected <= rows_read),
  CHECK (finished_at IS NULL OR finished_at >= started_at)
);

CREATE TABLE ingestion_reject (
  reject_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  ingestion_id bigint NOT NULL REFERENCES ingestion_run(ingestion_id),
  row_number integer CHECK (row_number > 0),
  error_code text NOT NULL,
  safe_excerpt jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE metric (
  metric_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_id bigint NOT NULL REFERENCES data_source(source_id),
  code text NOT NULL,
  name text NOT NULL,
  unit text NOT NULL,
  aggregation text NOT NULL CHECK (aggregation IN ('sum','count','average','ratio','last')),
  frequency text NOT NULL CHECK (frequency IN ('hourly','daily','weekly')),
  direction text NOT NULL CHECK (direction IN ('higher_better','lower_better','neutral')),
  formula text NOT NULL,
  is_active boolean NOT NULL DEFAULT true,
  UNIQUE (source_id, code),
  UNIQUE (metric_id, source_id)
);

CREATE TABLE metric_series (
  series_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  metric_id bigint NOT NULL REFERENCES metric(metric_id),
  segment_key text NOT NULL,
  dimensions jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(dimensions) = 'object'),
  is_active boolean NOT NULL DEFAULT true,
  UNIQUE (metric_id, segment_key),
  UNIQUE (series_id, metric_id)
);

CREATE TABLE kpi_observation (
  observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  series_id bigint NOT NULL,
  metric_id bigint NOT NULL,
  source_id bigint NOT NULL,
  ingestion_id bigint NOT NULL,
  period_start timestamptz NOT NULL,
  value numeric(24,8) NOT NULL,
  sample_count integer CHECK (sample_count >= 0),
  revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
  is_current boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (series_id, metric_id) REFERENCES metric_series(series_id, metric_id),
  FOREIGN KEY (metric_id, source_id) REFERENCES metric(metric_id, source_id),
  FOREIGN KEY (ingestion_id, source_id) REFERENCES ingestion_run(ingestion_id, source_id),
  UNIQUE (series_id, period_start, revision),
  UNIQUE (observation_id, series_id)
);
CREATE UNIQUE INDEX uq_observation_current ON kpi_observation(series_id, period_start) WHERE is_current;

CREATE TABLE detection_rule (
  rule_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  metric_id bigint NOT NULL REFERENCES metric(metric_id),
  rule_name text NOT NULL,
  version integer NOT NULL DEFAULT 1 CHECK (version > 0),
  method text NOT NULL CHECK (method IN ('rolling_z','iqr','threshold','isolation_forest')),
  parameters jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(parameters) = 'object'),
  baseline_window integer NOT NULL CHECK (baseline_window > 0),
  min_history integer NOT NULL CHECK (min_history > 0 AND min_history <= baseline_window),
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (metric_id, rule_name, version),
  UNIQUE (rule_id, metric_id)
);
CREATE UNIQUE INDEX uq_rule_active_version ON detection_rule(metric_id, rule_name) WHERE is_active;

CREATE TABLE detection_run (
  detection_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rule_id bigint NOT NULL,
  series_id bigint NOT NULL,
  metric_id bigint NOT NULL,
  window_start timestamptz NOT NULL,
  window_end timestamptz NOT NULL,
  input_hash text NOT NULL CHECK (input_hash ~ '^[0-9a-f]{64}$'),
  algorithm_version text NOT NULL,
  status text NOT NULL CHECK (status IN ('pending','running','succeeded','insufficient_history','failed')),
  parameters_snapshot jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(parameters_snapshot) = 'object'),
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  observations_scanned integer NOT NULL DEFAULT 0 CHECK (observations_scanned >= 0),
  anomalies_found integer NOT NULL DEFAULT 0 CHECK (anomalies_found >= 0),
  error_message text,
  FOREIGN KEY (rule_id, metric_id) REFERENCES detection_rule(rule_id, metric_id),
  FOREIGN KEY (series_id, metric_id) REFERENCES metric_series(series_id, metric_id),
  UNIQUE (rule_id, series_id, window_start, window_end, input_hash, algorithm_version),
  UNIQUE (detection_id, rule_id, series_id, metric_id),
  CHECK (window_end > window_start),
  CHECK (anomalies_found <= observations_scanned),
  CHECK (finished_at IS NULL OR finished_at >= started_at)
);

CREATE TABLE anomaly_event (
  anomaly_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  detection_id bigint NOT NULL,
  rule_id bigint NOT NULL,
  series_id bigint NOT NULL,
  metric_id bigint NOT NULL,
  observation_id bigint NOT NULL,
  actual numeric(24,8) NOT NULL,
  expected numeric(24,8),
  lower_bound numeric(24,8),
  upper_bound numeric(24,8),
  score double precision,
  change_pct numeric(20,6),
  direction text NOT NULL CHECK (direction IN ('above','below','multivariate')),
  severity smallint NOT NULL CHECK (severity BETWEEN 1 AND 3),
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','acknowledged','resolved','dismissed')),
  detected_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (detection_id, rule_id, series_id, metric_id)
    REFERENCES detection_run(detection_id, rule_id, series_id, metric_id),
  FOREIGN KEY (observation_id, series_id) REFERENCES kpi_observation(observation_id, series_id),
  UNIQUE (observation_id, rule_id),
  UNIQUE (anomaly_id, metric_id),
  CHECK (lower_bound IS NULL OR upper_bound IS NULL OR lower_bound <= upper_bound)
);

CREATE TABLE anomaly_evidence (
  evidence_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  anomaly_id bigint NOT NULL REFERENCES anomaly_event(anomaly_id),
  factor text NOT NULL,
  unit text NOT NULL,
  actual numeric(24,8),
  baseline numeric(24,8),
  delta numeric(24,8),
  method text NOT NULL,
  source_ref jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(source_ref) = 'object'),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ai_summary (
  summary_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  anomaly_id bigint NOT NULL REFERENCES anomaly_event(anomaly_id),
  provider text NOT NULL,
  model text NOT NULL,
  prompt_version text NOT NULL,
  input_hash text NOT NULL CHECK (input_hash ~ '^[0-9a-f]{64}$'),
  summary_text text NOT NULL,
  validation_status text NOT NULL CHECK (validation_status IN ('validated','fallback','rejected')),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (anomaly_id, provider, model, prompt_version, input_hash),
  UNIQUE (summary_id, anomaly_id)
);

CREATE TABLE alert_subscription (
  subscription_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  metric_id bigint NOT NULL REFERENCES metric(metric_id),
  recipient text NOT NULL,
  minimum_severity smallint NOT NULL CHECK (minimum_severity BETWEEN 1 AND 3),
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (metric_id, recipient),
  UNIQUE (subscription_id, metric_id)
);

CREATE TABLE alert_delivery (
  delivery_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  anomaly_id bigint NOT NULL,
  subscription_id bigint NOT NULL,
  metric_id bigint NOT NULL,
  summary_id bigint,
  status text NOT NULL CHECK (status IN ('queued','sending','sent','failed','suppressed')),
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  next_retry_at timestamptz,
  lease_until timestamptz,
  sent_at timestamptz,
  provider_message_id text,
  last_error text,
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (anomaly_id, metric_id) REFERENCES anomaly_event(anomaly_id, metric_id),
  FOREIGN KEY (subscription_id, metric_id) REFERENCES alert_subscription(subscription_id, metric_id),
  FOREIGN KEY (summary_id, anomaly_id) REFERENCES ai_summary(summary_id, anomaly_id),
  UNIQUE (anomaly_id, subscription_id),
  CHECK (status <> 'sent' OR sent_at IS NOT NULL)
);

CREATE TABLE event_review (
  review_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  anomaly_id bigint NOT NULL REFERENCES anomaly_event(anomaly_id),
  reviewer text NOT NULL,
  action text NOT NULL CHECK (action IN ('acknowledged','resolved','dismissed','reopened')),
  note text,
  reviewed_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX ix_ingestion_source_time ON ingestion_run(source_id, started_at DESC);
CREATE INDEX ix_reject_ingestion ON ingestion_reject(ingestion_id);
CREATE INDEX ix_observation_ingestion ON kpi_observation(ingestion_id);
CREATE INDEX ix_observation_series_time ON kpi_observation(series_id, period_start DESC);
CREATE INDEX ix_anomaly_status_severity ON anomaly_event(status, severity DESC, detected_at DESC);
CREATE INDEX ix_anomaly_series_time ON anomaly_event(series_id, detected_at DESC);
CREATE INDEX ix_evidence_anomaly ON anomaly_evidence(anomaly_id);
CREATE INDEX ix_summary_anomaly ON ai_summary(anomaly_id, created_at DESC);
CREATE INDEX ix_delivery_pending ON alert_delivery(next_retry_at, created_at) WHERE status IN ('queued','failed','sending');
CREATE INDEX ix_review_anomaly ON event_review(anomaly_id, reviewed_at DESC);

-- Read-only reporting interface for Power BI/Streamlit.
CREATE VIEW v_current_kpi AS
SELECT o.observation_id, m.metric_id, m.code, m.name AS metric_name, m.unit,
       m.frequency, m.direction, s.series_id, s.segment_key, s.dimensions,
       o.period_start, o.value, o.sample_count, o.revision, o.ingestion_id
FROM kpi_observation o
JOIN metric_series s ON s.series_id = o.series_id
JOIN metric m ON m.metric_id = s.metric_id
WHERE o.is_current;

CREATE VIEW v_anomaly_register AS
SELECT a.anomaly_id, a.metric_id, m.code, m.name AS metric_name, m.unit,
       s.series_id, s.segment_key, s.dimensions, o.period_start,
       a.actual, a.expected, a.lower_bound, a.upper_bound, a.change_pct,
       a.direction, a.severity, a.status, a.detected_at, a.score,
       o.is_current AS observation_is_current, r.method, r.version AS rule_version
FROM anomaly_event a
JOIN metric m ON m.metric_id = a.metric_id
JOIN metric_series s ON s.series_id = a.series_id
JOIN kpi_observation o ON o.observation_id = a.observation_id
JOIN detection_rule r ON r.rule_id = a.rule_id;

COMMIT;
