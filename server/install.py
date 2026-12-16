"""Linux server installer. Run as the user who will log in via SSH."""

import argparse
import ipaddress
import json
import os
import re
import secrets
import shutil
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="在 Linux 上安装 MaiBot 酒鬼女神插件和用户级中继")
    parser.add_argument("plugins", type=Path, help="MaiBot 插件目录，Docker 请传宿主机挂载路径")
    parser.add_argument("--host", default="127.0.0.1", help="本机回环或 Docker 私有网关 IPv4")
    parser.add_argument("--port", type=int, default=17852)
    args = parser.parse_args()
    address = ipaddress.IPv4Address(args.host)
    if (
        not address.is_private
        or address.is_unspecified
        or address.is_link_local
        or not 1024 <= args.port <= 65535
    ):
        parser.error("请使用回环或私有 IPv4 地址，端口范围为 1024–65535")
    parent = args.plugins.expanduser().resolve(strict=True)
    source = Path(__file__).resolve().parent
    destination = parent / "tipsy-goddess"
    relay = Path.home() / ".local/share/maibot-tipsy"
    if not parent.is_dir() or destination.exists() or relay.exists():
        parser.error("目标目录无效或已安装，未覆盖原文件。")
    owner = input("允许控制游戏的私聊 QQ 号：").strip()
    if not re.fullmatch("[0-9]{5,12}", owner):
        parser.error("请输入 QQ 号")
    os.umask(0o077)
    token = secrets.token_hex(32)
    cfg = (source.parent / "tipsy-goddess/config.example.toml").read_text(encoding="utf-8")
    cfg = (
        cfg.replace('owner_qq = ""', f'owner_qq = "{owner}"')
        .replace('"127.0.0.1"', json.dumps(args.host))
        .replace("relay_port = 17852", f"relay_port = {args.port}")
    )
    with tempfile.TemporaryDirectory(dir=parent, prefix=".tipsy-") as temp:
        stage = Path(temp) / "tipsy-goddess"
        stage.mkdir()
        for f in ("plugin.py", "_manifest.json"):
            shutil.copyfile(source.parent / "tipsy-goddess" / f, stage / f)
        (stage / "config.toml").write_text(cfg, encoding="utf-8")
        (stage / ".seat-token").write_text(token, encoding="ascii")
        relay.mkdir(parents=True)
        (relay / "token").write_text(token, encoding="ascii")
        (relay / "relay.json").write_text(
            json.dumps(dict(host=args.host, port=args.port)), encoding="utf-8"
        )
        shutil.copyfile(source / "relay.py", relay / "relay.py")
        stage.rename(destination)
    print("安装完成。确认 MaiBot 进程可以读取插件目录，然后重新加载插件。")
    print("插件目录", destination)
    print("中继目录", relay)


if __name__ == "__main__":
    main()
