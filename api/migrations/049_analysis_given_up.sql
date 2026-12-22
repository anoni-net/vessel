-- How many captures of the last day the analysis host could not analyse and deleted (inspect/analyze.py, status), read
-- with its disk: the reports of the devices in them miss part of an hour, and deploy/health_warn.py says so.
ALTER TABLE analysis_disk ADD COLUMN given_up int NOT NULL DEFAULT 0 CHECK (given_up >= 0);
