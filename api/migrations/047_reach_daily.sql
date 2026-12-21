-- How each node's hourly check of common sites (node/host/vessel-reach.py) came out, per UTC day, region and site:
-- how many checks the worker read and how many of them were ok, a challenge or blocked. reach_history keeps every
-- check for two days only; this keeps the counts for 400 days, for following over months which sites refuse a
-- city's exit address. A day with fewer than 24 checks is one the node missed or the worker could not read.
-- Sites and results only: nothing about any user.
CREATE TABLE reach_daily (
    day        date    NOT NULL,
    region_id  text    NOT NULL REFERENCES regions (id) ON DELETE CASCADE,
    site       text    NOT NULL,
    ok         integer NOT NULL DEFAULT 0,
    challenge  integer NOT NULL DEFAULT 0,
    blocked    integer NOT NULL DEFAULT 0,
    PRIMARY KEY (day, region_id, site)
);

INSERT INTO reach_daily (day, region_id, site, ok, challenge, blocked)
SELECT (checked_at AT TIME ZONE 'UTC')::date, region_id, site,
       count(*) FILTER (WHERE state = 'ok'), count(*) FILTER (WHERE state = 'challenge'),
       count(*) FILTER (WHERE state = 'blocked')
FROM reach_history GROUP BY 1, 2, 3;
