-- The lookups each node's resolver blocked that day, for following whether the filters do anything over time
-- (jobs.poll_usage): blocked counts the malware and scam lists, blocked_ads the ad list, as the devices' monthly
-- counts do. Per region and day, totals only: no device and no domain.
ALTER TABLE daily_stats
    ADD COLUMN blocked     bigint NOT NULL DEFAULT 0,
    ADD COLUMN blocked_ads bigint NOT NULL DEFAULT 0;
