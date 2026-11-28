"""``event.stamp_epoch`` outlives the anni's start by 30 minutes.

vetsmod's outline and aggressive tickers run until T+30m and stop on a null
stamp, so the stamp has to stay populated after the start while ``announced``
flips false at T. The boundaries are written as a literal ``30 * 60`` rather
than ``SNAPSHOT_STAMP_GRACE_SECONDS`` on purpose: the number has to equal
vetsmod's ``AnniWindows.HOT_WINDOW_AFTER_SECONDS``, and nothing else checks
that across the two repos.
"""

from __future__ import annotations

import time

from app.db.lifecycle import get_active_event
from app.domain.snapshot import _wire_stamp_epoch, assemble_snapshot
from app.services.state import AppState

T = 10_000
AFTER = 30 * 60  # vetsmod AnniWindows.HOT_WINDOW_AFTER_SECONDS


def test_future_stamp_is_sent():
    assert _wire_stamp_epoch(T, now=T - 1) == T


def test_stamp_is_sent_from_the_start_to_the_inclusive_edge():
    assert _wire_stamp_epoch(T, now=T) == T
    assert _wire_stamp_epoch(T, now=T + AFTER) == T


def test_stamp_is_null_past_the_edge():
    assert _wire_stamp_epoch(T, now=T + AFTER + 1) is None


def test_unknown_stamp_stays_null():
    assert _wire_stamp_epoch(None, now=T) is None


async def _event_block(seeded, seconds_since_start: int) -> dict:
    event = await get_active_event()
    event.stamp_epoch = int(time.time()) - seconds_since_start
    snap = await assemble_snapshot(seeded["players"]["Wenweia"], event, AppState())
    return snap["event"]


async def test_snapshot_mid_fight_keeps_the_stamp_but_not_announced(seeded):
    """T+10m: the stamp is still sent; ``announced`` is false, so vetsmod's
    renderers still take their not-announced branch and the prediction is
    present as before."""
    block = await _event_block(seeded, 10 * 60)
    assert block["stamp_epoch"] is not None
    assert block["announced"] is False
    assert block["prediction"] is not None


async def test_snapshot_past_the_window_nulls_the_stamp(seeded):
    block = await _event_block(seeded, AFTER + 60)
    assert block["stamp_epoch"] is None
    assert block["announced"] is False
