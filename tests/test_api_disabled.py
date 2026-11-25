"""api_disabled — the slow probe that may infer a hidden player is active.

Never fabricate online: WAPI's ``server`` is the world they last logged in
on and outlives the session, so only the ``online`` flag or a change between
probes counts as a sign of life.
"""

from __future__ import annotations

import pytest

from app.constants import BucketKind
from app.db.models import AnniEvent, AnniPlayer, BoardPlacement
from app.services import api_disabled
from app.services.state import AppState
from app.settings import Settings


@pytest.fixture(autouse=True)
def _reset_probe():
    api_disabled._probe.clear()
    yield
    api_disabled._probe.clear()


class _Wapi:
    def __init__(self, profile: dict) -> None:
        self.profile = profile

    async def get_json(self, path: str, *, priority: int = 0) -> dict:
        return self.profile


async def _hidden_on_board() -> str:
    """One board member with the epoch sentinel stored (API hidden)."""
    event = await AnniEvent.create(stamp_epoch=2_000_000_000, is_active=True)
    player = await AnniPlayer.create(mc_uuid="uuid-hidden", mc_username="Hidden")
    await BoardPlacement.create(
        event=event, player=player, bucket=BucketKind.UNASSIGNED, sort_index=0,
    )
    return player.mc_uuid


def _profile(*, online: bool, server: str | None) -> dict:
    return {
        "online": online,
        "server": server,
        "lastJoin": None,  # WAPI sends null for a hidden player
        "restrictions": {"onlineStatus": True},
    }


async def test_a_last_world_alone_is_not_activity(db, monkeypatch):
    """Regression (2026-11-25): an offline guild member with their API hidden
    showed as online all night, because WAPI's ``server: "NA20"`` (where they
    last logged in) was read as being online."""
    uuid = await _hidden_on_board()
    wapi = _Wapi(_profile(online=False, server="NA20"))
    monkeypatch.setattr(api_disabled, "get_wapi", lambda: wapi)

    state = AppState()
    await api_disabled._tick(state, Settings())
    await api_disabled._tick(state, Settings())

    assert uuid not in state.api_active_uuids


async def test_a_new_login_world_between_probes_is_activity(db, monkeypatch):
    uuid = await _hidden_on_board()
    wapi = _Wapi(_profile(online=False, server="NA20"))
    monkeypatch.setattr(api_disabled, "get_wapi", lambda: wapi)

    state = AppState()
    await api_disabled._tick(state, Settings())
    wapi.profile = _profile(online=False, server="EU4")  # logged in again
    await api_disabled._tick(state, Settings())

    assert uuid in state.api_active_uuids


async def test_an_explicit_online_is_activity(db, monkeypatch):
    uuid = await _hidden_on_board()
    monkeypatch.setattr(
        api_disabled, "get_wapi", lambda: _Wapi(_profile(online=True, server="EU4"))
    )

    state = AppState()
    await api_disabled._tick(state, Settings())

    assert uuid in state.api_active_uuids
