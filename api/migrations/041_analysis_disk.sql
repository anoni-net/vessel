-- How full the analysis host's disk was when the worker last asked it (inspect/analyze.py, status), read while a device
-- inspection is running: a research inspection keeps that device's packets for 30 days after it ends
-- (toomore/anoni-net-ws#559), and deploy/health_warn.py warns before the disk fills. One row, kept up to date.
CREATE TABLE analysis_disk (
    only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row),
    used     real NOT NULL CHECK (used >= 0 AND used <= 1),  -- the share of the disk in use
    at       timestamptz NOT NULL
);
