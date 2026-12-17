CREATE TABLE IF NOT EXISTS app_state (key text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS decisions (
    id text PRIMARY KEY,
    created_at timestamptz NOT NULL,
    scored_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    features jsonb NOT NULL,
    amount integer NOT NULL CHECK (amount > 0),
    score double precision NOT NULL CHECK (score BETWEEN 0 AND 1),
    review boolean NOT NULL,
    factors jsonb NOT NULL,
    version text NOT NULL,
    source text NOT NULL CHECK (source IN ('manual', 'demo')),
    label smallint CHECK (label IN (0, 1)),
    reviewed_at timestamptz
);
CREATE INDEX IF NOT EXISTS decisions_time_idx ON decisions(created_at DESC);

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='reports') THEN
        CREATE ROLE reports LOGIN PASSWORD 'viewer_demo';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO reports;
GRANT SELECT ON decisions TO reports;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO reports;
