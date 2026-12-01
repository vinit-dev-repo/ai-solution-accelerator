"""Test-only stand-in for C06 ``Database.raw()``.

It gives K03 an open ``psycopg_pool.ConnectionPool`` on the test DSN. It is not C06 and
is used only by the integration tests of K03, until the real C06 PostgreSQL provider can
be used in this tier.
"""

from psycopg_pool import ConnectionPool


class StandInDatabase:
    def __init__(self, dsn: str) -> None:
        self._pool = ConnectionPool(dsn, min_size=1, max_size=4, open=True)

    def raw(self):
        return self._pool

    def close(self) -> None:
        self._pool.close()
