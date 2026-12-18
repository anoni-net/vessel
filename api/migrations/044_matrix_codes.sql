-- Registration codes for the community's Matrix server, im.anoni.net (app/matrix_codes.py). The maintainer's host
-- fills the pool with single-use codes the homeserver issued; an account takes one, and the code is deleted here as it
-- is shown. The account keeps only that it took one, with no day, so nothing here ties a Vessel account to the Matrix
-- account made with the code. A code that expires unused is deleted by the worker.
CREATE TABLE matrix_codes (
    code       text PRIMARY KEY,
    expires_at timestamptz NOT NULL
);

ALTER TABLE accounts ADD COLUMN matrix_code_taken boolean NOT NULL DEFAULT false;

-- closed until the maintainer fills the pool and opens it: `admin settings matrix_codes_open true`
INSERT INTO settings (key, value) VALUES ('matrix_codes_open', 'false') ON CONFLICT (key) DO NOTHING;
