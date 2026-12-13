-- A research inspection's research report (toomore/anoni-net-ws#559): written by the maintainers on their computer,
-- sealed there to the key the person's browser made (tools/research/research.py, `seal`), and put here with
-- `python -m app.admin research deliver`. The portal stores only ciphertext, kept and deleted with the row, as the
-- inspection's report is.
ALTER TABLE device_inspections ADD COLUMN research_report jsonb,
    ADD CONSTRAINT device_inspections_research_report CHECK (research_report IS NULL OR (research AND status = 'ended'));
