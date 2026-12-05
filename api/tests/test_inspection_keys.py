"""The public keys the portal takes for reports and summaries (app/inspections.py, PUBLIC_KEY): no database needed."""

import pytest
from conftest import key, pq_key

from app.inspections import PUBLIC_KEY, PUBLIC_KEY_MAX


def test_both_kinds_of_key_are_taken():
    assert PUBLIC_KEY.fullmatch(key())
    made = pq_key()
    assert len(made) == PUBLIC_KEY_MAX == 1959
    assert PUBLIC_KEY.fullmatch(made)


@pytest.mark.parametrize("text", [
    "nope",
    key()[:-1],
    key() + "\n",
    pq_key()[:-1],
    pq_key() + "q",
    pq_key().upper(),
    # characters bech32 leaves out
    "age1pq1" + "b" * 1952,
    "age1pq1" + "i" * 1952,
    # an age X25519 recipient, and a post-quantum key with a space in it for the analysis host to split
    "age1" + "q" * 58,
    pq_key()[:100] + " " + pq_key()[101:],
])
def test_anything_else_is_not(text):
    assert not PUBLIC_KEY.fullmatch(text)
