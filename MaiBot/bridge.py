"""Local goddess-only session. The remote bot can choose only an offered action."""

import asyncio
import hmac
import json
import logging
import os
import secrets
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp_server.mcp_client_cli import _extract_tool_payload
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:47651"
KEY = secrets.token_hex(32)  # ASGI in-process only; no HTTP listener
LOG = logging.getLogger("tipsy")
STOP = ROOT / "stop.flag"
state = {"status": "idle", "sid": "", "task": None, "queue": None, "last": 0}
lock = asyncio.Lock()


def choices(turn):
    options = []
    status = turn["status"]
    if status in ("human_chat", "async_commentary"):
        return [{"tool": "say_dialogue"}]
    if status == "match_ended":
        return []
    for entry in turn.get("legal_actions", []):
        tool = entry.get("tool")
        if tool in ("push_glass", "select_glass"):
            options.extend(
                dict(tool=tool, glass_index=i)
                for i in entry.get("valid_glass_indices", [])
                if type(i) is int and i in range(3)
            )
        elif tool == "propose_rule":
            ids = entry.get("valid_rule_ids") or entry.get("valid_rule_indices", [])
            options.extend(dict(tool=tool, rule_index_or_id=i) for i in ids)
        elif tool in ("peek", "pass_window"):
            options.append(dict(tool=tool))
        elif tool == "respond_deal":
            deal = (turn.get("deal") or {}).get("deal_id") or entry.get("deal_id")
            if deal:
                options.extend(
                    dict(tool=tool, deal_id=deal, decision=d) for d in ("reject", "accept")
                )
                offer = turn.get("deal") or {}
                price = offer.get("price", entry.get("price"))
                if type(price) is int and not offer.get("counter_price"):
                    options.append(
                        dict(tool=tool, deal_id=deal, decision="counter", counter_price=price + 10)
                    )
    if turn.get("decision_type") == "goddess_shuffle_window":
        if not any(x["tool"] == "pass_window" for x in options):
            options.append({"tool": "pass_window"})
    return options


def valid_view(view):
    return (
        view.get("perspective") == "goddess"
        and not view.get("omniscient_debug")
        and not view.get("takeover_paused")
    )


async def health(sid=None):
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=3.0) as client:
            h = (await client.get(URL + "/health")).raise_for_status().json()
    except httpx.ConnectError:
        return "no_game"
    if not h.get("bridge_connected"):
        return "bridge_down"
    if h.get("omniscient_debug"):
        return "debug"
    if h["seats"]["goddess"]["claimed"]:
        if sid and sid == state["sid"] and state["task"] and not state["task"].done():
            if not h["seats"]["goddess"]["engaged"]:
                return "joining"
            return state["status"]
        return "busy"
    return "ready"


async def call(client, tool, **params):
    result = await asyncio.wait_for(client.call_tool(tool, params), 9)
    if getattr(result, "isError", False):
        raise ValueError("MCP error " + tool)
    return _extract_tool_payload(result)


async def session(ready, queue):
    pending = None
    last_match = None
    current = None
    try:
        async with streamable_http_client(URL + "/mcp/goddess") as (rx, tx):
            async with ClientSession(rx, tx) as cli:
                await cli.initialize()
                state["status"] = "waiting"
                state["last"] = time.monotonic()
                ready.set_result(True)
                try:
                    while not STOP.exists():
                        try:
                            body, current = await asyncio.wait_for(queue.get(), timeout=30)
                        except TimeoutError:
                            state["status"] = "expired"
                            break
                        op = body["op"]
                        state["last"] = time.monotonic()
                        if op == "close" or STOP.exists():
                            state["status"] = "idle"
                            break
                        if op == "next":
                            if not pending:
                                turn = await call(
                                    cli, "wait_for_turn", timeout_seconds=2.5, wake_on_chat=True
                                )
                                status = turn.get("status")
                                view = turn.get("state") or {}
                                if status in ("bridge_disconnected", "seat_released") or view.get(
                                    "omniscient_debug"
                                ):
                                    state["status"] = "disconnected"
                                    break
                                if status in ("timeout", "takeover_paused"):
                                    if status == "timeout" and turn.get("human_chat"):
                                        status = turn["status"] = "human_chat"
                                if status in ("timeout", "takeover_paused"):
                                    state["status"] = (
                                        "paused" if status == "takeover_paused" else "waiting"
                                    )
                                    current.set_result({"status": state["status"]})
                                    continue
                                if not valid_view(view):
                                    state["status"] = "invalid"
                                    break
                                game = view.get("game", {})
                                if status == "match_ended" and last_match == (
                                    game.get("match_id"),
                                ):
                                    await asyncio.sleep(1)
                                    current.set_result({"status": "waiting"})
                                    continue
                                last_match = (
                                    (game.get("match_id"),) if status == "match_ended" else None
                                )
                                opts = choices(turn)
                                if not opts and status != "match_ended":
                                    LOG.warning(
                                        "Unmapped event %s %s", status, turn.get("decision_type")
                                    )
                                    state["status"] = "unsupported"
                                    break
                                data = dict(
                                    status=status,
                                    ticket=secrets.token_hex(12),
                                    options=opts,
                                    game={
                                        k: game.get(k)
                                        for k in (
                                            "match_id",
                                            "round_number",
                                            "turn_number",
                                            "phase",
                                        )
                                    },
                                    brief=str(turn.get("brief", ""))[:4600],
                                    chats=[
                                        str(m["text"])[:300] for m in turn.get("human_chat", [])
                                    ],
                                    winner=turn.get("winner"),
                                    deal=turn.get("deal"),
                                    remaining=turn.get("turn_deadline_seconds"),
                                )
                                pending = (data, view, turn.get("decision_id"))
                                state["status"] = status
                            current.set_result(pending[0])
                        elif op == "act":
                            if not pending or body.get("ticket") != pending[0]["ticket"]:
                                current.set_result({"status": "stale"})
                                continue
                            data, old, decision = pending
                            pending = None
                            index = body.get("index")
                            if not data["options"]:
                                current.set_result({"status": "ack"})
                                continue
                            if type(index) is not int or not 0 <= index < len(data["options"]):
                                current.set_result({"status": "invalid"})
                                continue
                            args = dict(data["options"][index])
                            tool = args.pop("tool")
                            check = (await call(cli, "get_state")).get("state") or {}
                            now = check.get("game", {})
                            if (
                                not valid_view(check)
                                or check.get("bridge_session_id") != old.get("bridge_session_id")
                                or now.get("match_id") != data["game"].get("match_id")
                                or (
                                    tool in ("select_glass", "propose_rule")
                                    and now.get("decision_id") != decision
                                )
                                or (
                                    tool in ("peek", "push_glass", "pass_window")
                                    and any(
                                        now.get(k) != data["game"].get(k)
                                        for k in ("round_number", "turn_number")
                                    )
                                )
                                or (
                                    tool == "push_glass"
                                    and not any(
                                        x.get("tool") == tool
                                        and args["glass_index"] in x.get("valid_glass_indices", [])
                                        for x in check.get("legal_actions", [])
                                    )
                                )
                            ):
                                current.set_result({"status": "stale"})
                                continue
                            line = "".join(
                                c
                                for c in str(body.get("line") or "")
                                if c.isprintable() and c not in "<>"
                            )[:18].strip()
                            if tool == "say_dialogue":
                                if not line:
                                    current.set_result({"status": "silent"})
                                    continue
                                args["text"] = line
                            elif tool not in ("peek", "pass_window") and line:
                                args["dialogue"] = line
                            # Keep each acknowledgement separate from waiting for the next event.
                            reply = await call(cli, tool, wait_next=False, **args)
                            ok = reply.get("ok") is True
                            if not ok:
                                LOG.warning("Rejected %s %s", tool, reply.get("error_code"))
                            current.set_result(
                                {
                                    "status": "ack" if ok else "rejected",
                                    "line": args.get("dialogue", args.get("text", ""))
                                    if ok
                                    else "",
                                }
                            )
                            await asyncio.sleep(0.22 if ok else 0.6)
                finally:
                    try:
                        await asyncio.wait_for(call(cli, "release_seat"), 3)
                    except Exception:
                        LOG.warning("MCP unavailable during release")
    except Exception as e:
        LOG.warning("Session ended %s", type(e).__name__)
        state["status"] = "disconnected"
    finally:
        if not ready.done():
            ready.set_result(False)
        if current and not current.done():
            current.set_result({"status": state["status"]})
        state.update(sid="", task=None, queue=None)


async def close():
    task = state["task"]
    if task:
        await state["queue"].put(({"op": "close"}, asyncio.get_running_loop().create_future()))
        try:
            await asyncio.wait_for(task, 6)
        except TimeoutError:
            LOG.warning("Close timeout")


async def rpc(req):
    if not KEY or not hmac.compare_digest(
        req.headers.get("authorization", "").encode(), ("Bearer " + KEY).encode()
    ):
        return JSONResponse({}, status_code=403)
    if int(req.headers.get("content-length", "9999")) > 2048:
        return JSONResponse({}, status_code=413)
    body = await req.json()
    op = body.get("op")
    async with lock:
        if op in ("start", "status"):
            if op == "start" and state["task"]:
                return JSONResponse({"status": "busy"})
            try:
                result = await health(body.get("sid") if op == "status" else None)
            except Exception:
                result = "unknown"
            if result != "ready" or op == "status":
                return JSONResponse({"status": result})
            ready = asyncio.get_running_loop().create_future()
            state.update(sid=secrets.token_hex(16), queue=asyncio.Queue())
            state["task"] = asyncio.create_task(session(ready, state["queue"]))
            try:
                if await asyncio.wait_for(asyncio.shield(ready), 6):
                    return JSONResponse({"status": "joined", "sid": state["sid"]})
            except TimeoutError:
                state["task"].cancel()
            return JSONResponse({"status": "disconnected"})
        if not state["sid"] or body.get("sid") != state["sid"]:
            return JSONResponse({"status": "offline"})
        if op == "close":
            await close()
            return JSONResponse({"status": "idle"})
        if op not in ("act", "next"):
            return JSONResponse({}, status_code=400)
        result = asyncio.get_running_loop().create_future()
        await state["queue"].put((body, result))
        try:
            return JSONResponse(await asyncio.wait_for(asyncio.shield(result), 12))
        except TimeoutError:
            return JSONResponse({"status": "disconnected"})


app = Starlette(routes=[Route("/seat", rpc, methods=["POST"])])


async def channel(client):
    """The SSH command accepts no user-supplied commands, just newline-delimited seat events."""
    _, rx, tx = client.exec_command("python3 -u ~/.local/share/maibot-tipsy/relay.py")
    ch = rx.channel
    ch.settimeout(8)
    hello = b""
    while len(hello) < 8:
        part = ch.recv(8 - len(hello))
        if not part:
            break
        hello += part
    if hello != b"TIPSY/1\n":
        raise RuntimeError("服务器游戏通道未就绪或已被占用")
    print(
        "电脑已连接。请保留此窗口，Bot 默认离线。打开游戏选混沌，在 QQ 私聊说「陪我玩酒鬼女神」。",
        flush=True,
    )
    (ROOT / "ready").write_text(str(os.getpid()), encoding="ascii")
    pending = b""
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as local:
            while not STOP.exists() and not ch.closed and client.get_transport().is_active():
                if not ch.recv_ready():
                    await asyncio.sleep(0.1)
                    continue
                pending += ch.recv(4096)
                if len(pending) > 4096:
                    raise ValueError("event too large")
                if b"\n" not in pending:
                    continue
                raw, pending = pending.split(b"\n", 1)
                reply = await local.post(
                    "/seat", json=json.loads(raw), headers={"Authorization": "Bearer " + KEY}
                )
                reply.raise_for_status()
                ch.sendall(reply.content + b"\n")
    finally:
        (ROOT / "ready").unlink(missing_ok=True)
        ch.close()
        await close()


def connect():
    import getpass
    import sys

    sys.path.append(str(ROOT / "deps"))
    import paramiko

    client = paramiko.SSHClient()
    known = ROOT / "server.pub"
    if not known.exists():
        known = Path.home() / ".ssh" / "known_hosts"
    client.load_host_keys(str(known))
    import tomllib

    cfg = tomllib.loads((ROOT / "client.toml").read_text("utf-8-sig"))["ssh"]
    if STOP.exists():
        raise RuntimeError("Stopped")
    host = cfg["host"]
    port = int(cfg.get("port", 22))
    keyhost = host if port == 22 else f"[{host}]:{port}"
    if keyhost not in client.get_host_keys():
        raise RuntimeError("Verify the host key in server.pub first")
    use_agent = bool(cfg.get("use_agent", False))
    client.connect(
        host,
        port=port,
        username=cfg["user"],
        password=None
        if use_agent
        else getpass.getpass("请输入服务器 SSH 密码（仅本次使用，输入时不显示）："),
        allow_agent=use_agent,
        look_for_keys=False,
        timeout=10,
    )
    client.get_transport().set_keepalive(12)
    return client


if __name__ == "__main__":
    logging.basicConfig(
        filename=ROOT / "bridge.log", level=logging.WARNING, format="%(asctime)s %(message)s"
    )
    try:
        with connect() as client:
            asyncio.run(channel(client))
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print("联机中断，请重新运行启用脚本。错误类型", type(exc).__name__)
        LOG.warning("Channel ended %s", type(exc).__name__)
        raise SystemExit(1)
