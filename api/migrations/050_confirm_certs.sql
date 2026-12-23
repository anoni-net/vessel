-- The confirmation page's certificate on each region's node (app/certs.py): when it began and ends, as the node last
-- said, when to look again, and why the last try failed. The key is on the node only.
CREATE TABLE confirm_certs (
    region_id  text PRIMARY KEY REFERENCES regions(id) ON DELETE CASCADE,
    -- the node it was read from: after a region moves host, the new one is asked at once
    node_host  text NOT NULL,
    not_before timestamptz,
    not_after  timestamptz,
    next_check timestamptz NOT NULL DEFAULT now(),
    last_error text
);
-- What the authority asks the portal for while it signs one (app/acme.py): public, and gone once it has asked.
CREATE TABLE acme_challenges (
    token      text PRIMARY KEY,
    answer     text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
