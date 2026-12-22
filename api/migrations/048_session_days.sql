-- expires_at is moved on every visit, so its time of day told when the person was last here, to the microsecond, in a
-- database that keeps everything else to the day. New ones are written as a day (app/auth.py); bring the others along.
UPDATE sessions SET expires_at = date_trunc('day', expires_at, 'UTC');
-- the worker clears these ten minutes after they are set from now on (app/jobs.py)
UPDATE sessions SET verified_until = NULL WHERE verified_until <= now();
