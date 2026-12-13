-- A research inspection (toomore/anoni-net-ws#535, #559): an inspection the person turned on as a research one, for
-- which the analysis host also keeps the device's packets and Zeek's logs, sealed to the maintainers' keys.
-- research_id is the analysis host's name for what it keeps, set once the device confirmed and the mark was made.
-- The kept data lives as long as the row has it: deleting the row, by any path (the person deletes the report or the
-- device or the account, a new inspection replaces it, or it runs out), queues the data's deletion.
ALTER TABLE device_inspections
    ADD COLUMN research boolean NOT NULL DEFAULT false,
    ADD COLUMN research_id text CHECK (research_id ~ '^[0-9a-f]{16}$'),
    -- turned off before its end: what was kept was deleted then, and the page says so
    ADD COLUMN research_early boolean NOT NULL DEFAULT false;

-- what the worker is to delete on the analysis host. Removed once it is deleted.
CREATE TABLE research_deletions (
    research_id text PRIMARY KEY CHECK (research_id ~ '^[0-9a-f]{16}$')
);

CREATE FUNCTION note_research_deletion() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.research_id IS NOT NULL THEN
        INSERT INTO research_deletions (research_id) VALUES (OLD.research_id) ON CONFLICT DO NOTHING;
    END IF;
    RETURN OLD;
END $$;

CREATE TRIGGER device_inspections_research_deletion BEFORE DELETE ON device_inspections
    FOR EACH ROW EXECUTE FUNCTION note_research_deletion();

-- off until the privacy policy and the consent say what is kept; places are taken as research inspections start
INSERT INTO settings (key, value) VALUES ('research_open', 'false'), ('research_slots', '0') ON CONFLICT DO NOTHING;
