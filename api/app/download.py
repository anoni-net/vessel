"""Read a download into memory up to a limit. The lists and the address table come from other people's servers, and the
backend keeps them in memory: one that grew without end would take the API down with it. ValueError past the limit, which
callers treat like any failed download and keep the copy they have."""

import zlib

# the largest list is about 12 MB, the address table about 11 MB packed and 55 MB unpacked (December 2026)
MAX_BYTES = 64 * 1024 * 1024
MAX_UNPACKED = 256 * 1024 * 1024


def read(response, limit: int | None = None) -> bytes:
    limit = MAX_BYTES if limit is None else limit
    data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"the download is over {limit} bytes")
    return data


def gunzip(data: bytes, limit: int | None = None) -> bytes:
    """A gzip file's content, stopping at the limit instead of unpacking first and measuring after."""
    limit = MAX_UNPACKED if limit is None else limit
    unpacker = zlib.decompressobj(wbits=31)
    out = unpacker.decompress(data, limit + 1)
    if len(out) > limit:
        raise ValueError(f"the download unpacks to over {limit} bytes")
    if not unpacker.eof:
        raise EOFError("the download was cut off")
    return out
