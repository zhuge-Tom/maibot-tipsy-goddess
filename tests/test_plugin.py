import asyncio
import logging
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tipsy-goddess"))
import re
from unittest.mock import AsyncMock

from plugin import PATTERN, Tipsy, intent

S = types.SimpleNamespace


async def test():
    with tempfile.TemporaryDirectory() as d:
        sent = AsyncMock()
        append = AsyncMock(return_value={"success": True})
        recent = AsyncMock(
            return_value={
                "messages": [
                    {
                        "message_info": {"user_info": {"user_id": "42"}},
                        "raw_message": [{"type": "text", "data": "QQ暗号棉花糖"}],
                    }
                ]
            }
        )
        llm = AsyncMock(return_value={"response": '{"index":0,"line":"棉花糖"}'})
        ctx = S(
            send=S(text=sent),
            logger=logging.getLogger(),
            paths=S(data_dir=Path(d)),
            maisaka=S(append_context=append),
            message=S(get_recent=recent),
            api=S(call=AsyncMock(return_value={"context": "测试人格"})),
            llm=S(generate=llm),
        )
        bot = Tipsy()
        bot._set_context(ctx)
        bot.set_plugin_config(
            {"owner_qq": "42", "persona": "测试人格", "plugin": {"config_version": "1.0.0"}}
        )
        await bot.on_load()
        assert not bot.sid
        for t, ans in [
            ("陪我玩酒鬼女神", "on"),
            ("来陪我玩酒鬼女神吧", "on"),
            ("去连接酒鬼女神", "on"),
            ("酒鬼女神连上没", "status"),
            ("退出酒鬼女神", "off"),
            ("不要连接酒鬼女神", "off"),
            ("上次酒鬼女神还记得吗", ""),
            ("/tipsy on", "on"),
        ]:
            assert re.fullmatch(PATTERN, t) and intent(t, False) == ans, (t, intent(t, False))
        evt = {
            "status": "human_chat",
            "ticket": "ticket",
            "options": [{"tool": "say_dialogue"}],
            "chats": ["游戏里暗号是什么"],
            "brief": "test",
        }
        ready = asyncio.Event()
        current = "waiting"
        calls = []
        gone = asyncio.Event()

        async def rpc(op, **kwargs):
            nonlocal current
            calls.append(op)
            if op == "status":
                if current == "unreachable":
                    raise ConnectionError()
                return {"status": current}
            if op == "start":
                return {"status": "joined", "sid": "abc"}
            if op == "next":
                if not ready.is_set():
                    return evt
                await gone.wait()
                return {"status": "disconnected"}
            if op == "act":
                assert kwargs["line"] == "棉花糖"
                ready.set()
                return {"status": "ack", "line": "棉花糖"}
            if op == "close":
                if current == "waiting":
                    current = "ready"
                return {"status": "idle"}

        bot.rpc = rpc
        kw = dict(
            stream_id="private42",
            user_id="42",
            platform="qq",
            message={
                "message_info": {"user_info": {"user_id": "42"}},
                "platform": "qq",
                "session_id": "private42",
                "raw_message": [{"type": "text", "data": "来陪我玩酒鬼女神"}],
            },
        )
        bad = dict(kw, group_id="g")
        assert (await bot.command(**bad))[-1] == 0
        assert (await bot.command(**dict(kw, user_id="43")))[-1] == 0
        assert (await bot.command(**kw))[-1] == 2
        await asyncio.wait_for(ready.wait(), 2)
        await asyncio.sleep(0.1)
        ctx.api.call.assert_not_awaited()
        assert "QQ暗号棉花糖" in str(llm.call_args) and "测试人格" in str(llm.call_args)
        assert "游戏里暗号" in str(append.call_args) and "棉花糖" in str(append.call_args)
        assert "modified_kwargs" not in await bot.recall("group", [])

        async def say(t):
            kw["message"]["raw_message"][0]["data"] = t
            assert re.fullmatch(PATTERN, t), t
            assert (await bot.command(**kw))[-1] == 2, t
            return sent.call_args.args[0]

        for t in (
            "你退出连接了吗",
            "你还在女神位上吗？",
            "你断开了吗",
            "现在还连着吗",
            "酒鬼女神退出了吗",
            "酒局状态",
        ):
            assert "还在女神位" in await say(t), t
        assert bot.sid and "close" not in calls
        current = "paused"
        assert "暂停" in await say("你退出连接了吗")
        current = "waiting"
        assert "离桌" in await say("先不玩了")
        assert not bot.sid
        assert calls.count("close") == 1
        assert "离桌" in await say("你退出连接了吗")
        assert "离桌" in str(append.call_args)
        current = "waiting"
        await say("来陪我玩酒鬼女神")
        current = "no_game"
        gone.set()
        await asyncio.wait_for(bot.task, 2)
        assert not bot.sid and calls.count("close") == 2
        assert "游戏连接已中断" in str(append.call_args)
        assert "游戏服务没连上" in await say("你退出连接了吗")
        for hook in [bot.planner_status, bot.recall]:
            content = await hook("private42", [{"content": "你还在女神位吗"}])
            assert "游戏服务没连上" in str(content)
        current = "unreachable"
        assert "无法确认" in await say("你退出连接了吗")
        assert "无法确认" in str(await bot.recall("private42", [{"content": "还在酒桌吗"}]))
        for t in ("不要退出酒鬼女神", "上次酒鬼女神退出了吗", "怎么退出酒鬼女神"):
            assert intent(t, True) not in ("on", "off")
        print(
            "PASS status / no accidental close / manual release / game close / private history / unknown"
        )
        await bot.on_load()
        assert "棉花糖" in str(await bot.recall("private42", [{"content": "酒鬼女神的暗号"}]))
        print(
            "PASS owner / group / start / QQ -> prompt / persona / game -> context / stop / persisted recall"
        )


asyncio.run(test())
