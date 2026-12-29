"""Which databases the browser tests may use. They delete everything in it."""
from urllib.parse import parse_qsl, urlsplit

LOCAL = ("localhost", "127.0.0.1", "::1")


def checked(url: str) -> str:
    """``url``, or an error if it could be anything else than a local test database.

    Options in the address are refused because PostgreSQL lets them replace the
    name and the host in front of them: ``…/tests_e2e?dbname=mentoroai``.
    """
    parts = urlsplit(url)
    refused = "The browser tests delete all data. "
    if not parts.path.lstrip("/").endswith("_e2e"):
        raise RuntimeError(refused + "Their database must be named *_e2e.")
    if parts.hostname not in LOCAL:
        raise RuntimeError(refused + "Their database must be on this computer (localhost).")
    if parse_qsl(parts.query, keep_blank_values=True) or parts.fragment:
        raise RuntimeError(refused + "The address of their database must have no options.")
    return url
