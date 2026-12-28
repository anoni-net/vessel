-- After `admin regions move` the old host keeps its devices connected until previous_until, but jobs only went to the
-- new one: a device deleted in between stayed connected through the old host. The region remembers the old host, and
-- each job that takes a device off or changes its speed is queued a second time for it (app/jobs.py, run_job). The two
-- are tried on their own, so an old host that no longer answers does not keep the device's row waiting.
ALTER TABLE regions ADD COLUMN previous_node_host text;
ALTER TABLE jobs ADD COLUMN previous boolean NOT NULL DEFAULT false;

-- a trigger, so that no place that queues a job can leave the old host out
CREATE FUNCTION queue_for_previous_host() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO jobs (region_id, device_id, action, previous)
    SELECT NEW.region_id, NEW.device_id, NEW.action, true FROM regions r
    WHERE r.id = NEW.region_id AND r.previous_node_host IS NOT NULL AND r.previous_until >= current_date;
    RETURN NULL;
END $$;
CREATE TRIGGER jobs_previous_host AFTER INSERT ON jobs FOR EACH ROW
    WHEN (NOT NEW.previous AND NEW.action IN ('remove', 'throttle', 'unthrottle'))
    EXECUTE FUNCTION queue_for_previous_host();
