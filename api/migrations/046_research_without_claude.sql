-- A research inspection read by the maintainers alone (toomore/anoni-net-ws#535, the spyware screening): the person
-- ticks 「不要經 Claude 判讀」 when agreeing, and the maintainers read the data and write the report themselves, sending
-- nothing of it to Anthropic's API. `research list` shows it to the maintainer who opens the data. Part of the consent
-- record, as research_again is.
ALTER TABLE device_inspections ADD COLUMN research_no_claude boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT device_inspections_research_no_claude CHECK (NOT research_no_claude OR research);
