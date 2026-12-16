import asyncio
import os
import runpy
import sys
import tempfile
from pathlib import Path

base = Path(__file__).resolve().parents[1] / "MaiBot"
mod = Path(os.environ.get("TIPSY_MOD_ROOT", base.parent / "tipsy-goddess-mcp")).resolve()
sys.path[:0] = [str(base), str(mod)]
import secrets

import bridge
import httpx

bridge.KEY = secrets.token_hex(32)
from mcp_server.mock_game import MockGameOptions, MockLuaGameBridge

os.chdir(mod)
tools = runpy.run_path(str(mod / "tests/e2e/test_e2e_dual_mcp.py"))


async def test():
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        d = Path(tmp)
        bridge.STOP = d / "stop.flag"
        ipc = d / "ipc"
        mock = MockLuaGameBridge(
            ipc, options=MockGameOptions(max_candles=2, seed=42, auto_native_ai_player=True)
        )
        await mock.start()
        try:
            async with tools["_spawn_real_mcp_server"](d, ipc, turn_timeout=35) as url:
                bridge.URL = url
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=bridge.app), base_url="http://localhost"
                ) as cli:

                    async def send(op, **kw):
                        res = await cli.post(
                            "/seat",
                            json={"op": op, **kw},
                            headers={"Authorization": "Bearer " + bridge.KEY},
                        )
                        return res.json()

                    assert (await cli.post("/seat", json={"op": "status"})).status_code == 403
                    print("unauthorized: denied", await send("status"), flush=True)
                    a = await send("start")
                    assert a.get("sid"), a
                    sid = a["sid"]
                    assert (await send("status", sid="wrong"))["status"] == "busy"
                    assert (await send("status", sid=sid))["status"] == "joining"
                    mock.inject_human_chat("暗号是青苹果", target_seat="goddess")
                    actions = set()
                    for i in range(14):
                        ev = await send("next", sid=sid)
                        assert (await send("status", sid=sid))["status"] in (
                            "your_turn",
                            "match_ended",
                            "human_chat",
                            "waiting",
                        )
                        print("event", ev["status"], ev.get("options"), ev.get("chats"), flush=True)
                        if ev["status"] == "waiting":
                            continue
                        tool = ev["options"][0]["tool"] if ev.get("options") else "end"
                        result = await send(
                            "act", sid=sid, ticket=ev["ticket"], index=0, line="青苹果呀"
                        )
                        print(result, flush=True)
                        assert result["status"] == "ack"
                        assert (await send("act", sid=sid, ticket=ev["ticket"], index=0))[
                            "status"
                        ] == "stale"
                        actions.add(tool)
                        if {
                            "say_dialogue",
                            "select_glass",
                            "propose_rule",
                        } <= actions or tool == "end":
                            break
                    print(
                        "actions",
                        actions,
                        await send("close", sid=sid),
                        await send("status"),
                        flush=True,
                    )
                    assert "select_glass" in actions
                    assert (await send("status"))["status"] == "ready"
                    bridge.URL = "http://127.0.0.1:1"
                    assert (await send("status"))["status"] == "no_game"
                    print("live health PASS")
        finally:
            await bridge.close()
            await mock.stop()


asyncio.run(test())
