-- A research inspection's comparison summary (toomore/anoni-net-ws#559, re-inspection): kept only where the person
-- ticked 「之後想再檢一次」 when agreeing, so that the next research inspection of the device can be compared with it.
-- Per site (the domain a name was registered as, or an address): connections and bytes, and the hours of data. No
-- packets, times or ports. Made on the maintainers' computer and sealed there to their keys
-- (tools/research/research.py, `baseline make`), put here with `python -m app.admin research keep`; the portal stores
-- only ciphertext and never opens it.
--
-- By device, not by inspection: a new inspection replaces the row it was made from, and is the one it is for. It goes
-- after RESEARCH_BASELINE_DAYS, when the person deletes it or a research report of the device, and with the device or
-- the account.
ALTER TABLE device_inspections ADD COLUMN research_again boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT device_inspections_research_again CHECK (NOT research_again OR research);

CREATE TABLE research_baselines (
    device_id text PRIMARY KEY REFERENCES devices (id) ON DELETE CASCADE,
    -- the inspection it was made from, for `research list` to tell one waiting for it from one compared with it
    research_id text NOT NULL CHECK (research_id ~ '^[0-9a-f]{16}$'),
    sealed jsonb NOT NULL,
    kept_until date NOT NULL
);
