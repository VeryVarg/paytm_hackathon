"""Wait for the database to say that a payment changed, instead of polling for it.

A trigger in db/live.sql sends one notification per statement on the channel `payments_changed`. Its payload
is a JSON list of [txn_id, merchant_id] pairs, or "all" when too many rows changed to list. `Listener.wait`
blocks until one arrives (or the time is up) and returns what changed. Notifications are sent for committed
changes and wait in the connection until read, so a change made while the worker is busy is not lost. If the
connection itself is lost, changes made meanwhile are NOT delivered: `ListenerLost` tells the caller to do a
full check against the database instead.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import psycopg

LOG = logging.getLogger("worker")
LISTEN_SQL = "listen payments_changed"
DRAIN_S = 0.05    # after the first notification, gather the ones that arrive right behind it


@dataclass(frozen=True)
class Change:
    """What changed. None means "unknown, assume everything": the caller must look at the database."""

    shops: frozenset[str] | None
    txn_ids: frozenset[int] | None


UNKNOWN = Change(shops=None, txn_ids=None)


class ListenerLost(RuntimeError):
    """The connection to the database was lost; changes made since the last wait may have been missed."""


def parse(payload: str) -> Change:
    """The rows named by one notification. Anything not understood is "unknown", never an error."""
    try:
        rows = json.loads(payload)
    except ValueError:
        return UNKNOWN
    if not isinstance(rows, list) or not all(_is_pair(row) for row in rows):
        return UNKNOWN
    return Change(frozenset(row[1] for row in rows), frozenset(row[0] for row in rows))


def _is_pair(row: object) -> bool:
    return (isinstance(row, list) and len(row) == 2 and isinstance(row[0], int)
            and not isinstance(row[0], bool) and isinstance(row[1], str))


def merge(changes: Iterable[Change]) -> Change:
    """One change covering all of `changes`. A part that is unknown in any of them stays unknown."""
    shops: frozenset[str] | None = frozenset()
    ids: frozenset[int] | None = frozenset()
    for change in changes:
        shops = None if shops is None or change.shops is None else shops | change.shops
        ids = None if ids is None or change.txn_ids is None else ids | change.txn_ids
    return Change(shops, ids)


class Listener:
    """A connection that LISTENs on `payments_changed`. `connect` must return an autocommit connection."""

    def __init__(self, connect: Callable[[], psycopg.Connection]) -> None:
        self._connect = connect
        self._conn: psycopg.Connection | None = None

    def _open(self) -> psycopg.Connection:
        conn = self._connect()
        conn.execute(LISTEN_SQL)
        self._conn = conn
        return conn

    def wait(self, timeout: float) -> Change | None:
        """The change that arrived within `timeout` seconds, or None if nothing did."""
        try:
            conn = self._conn if self._conn is not None else self._open()
            payloads = [n.payload for n in conn.notifies(timeout=timeout, stop_after=1)]
            if not payloads:
                conn.execute("select 1")   # a half-dead connection would otherwise look like a quiet one
                return None
            payloads += [n.payload for n in conn.notifies(timeout=DRAIN_S)]
        except psycopg.Error as exc:
            self.close()
            raise ListenerLost(f"{type(exc).__name__}: {exc}") from exc
        return merge(parse(payload) for payload in payloads)

    def close(self) -> None:
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except psycopg.Error:
                LOG.debug("listener connection was already closed")
