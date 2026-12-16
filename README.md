# MaiBot × 酒鬼女神

让 MaiBot 坐上《PUKEY GODDESS SHOT TRICK》的女神席位。你自己操作玩家，在 QQ 私聊邀请 Bot，用游戏内的 **T** 键接着聊。可以保留对局记忆、查询席位状态，结束后切回原版。

> 玩家需要自己的 Steam 游戏、Windows 电脑，以及运行 MaiBot 的 Linux 服务器。游戏 Mod 可能影响存档。首次使用前请另存一份原始存档，关闭游戏后再切换。

| 你想做什么 | 操作 |
|---|---|
| 邀请 | QQ 私聊「来陪我玩酒鬼女神」或 `/tipsy on` |
| 游戏里聊天 | 按 T 输入，F7 选择女神或双方 |
| 查询 | 「酒局状态」「你退出连接了吗」或 `/tipsy status` |
| 离桌 | 「先不玩了」「退出酒鬼女神」或 `/tipsy off` |
| 还原 | 完全退出游戏，运行 `2-还原原版.cmd` |

只接受绑定账号的纯文字私聊。首次连接时 Bot 默认离线。离桌会释放女神席位，电脑的 SSH 通道可以继续打开。若通道不可达，状态查询会提示无法确认。自由表达依靠中文规则匹配，未识别时可用上表中的指令。

## 工作方式

```text
Windows                                         Linux
Steam 游戏 ↔ UE4SS + 上游 Mod                     MaiBot ↔ QQ
                    ↕ 127.0.0.1:47651              ↕ 私有地址
              MaiBot/bridge.py  ← SSH →  server/relay.py
```

电脑端只连接女神接口，校验当前可选动作和回合。模型负责选杯、提规则、回复聊天和交易。台词可以匹配游戏自带的配音或语气声，未包含语音合成。无需把游戏 MCP 端口开放到公网。

## 1. 获取代码

Windows 和服务器分别克隆。服务器只需要本仓库，Windows 端还需要上游 Mod。请使用 Git 克隆，直接下载 ZIP 不包含子模块内容。

```sh
git clone https://github.com/zhuge-Tom/maibot-tipsy-goddess.git
cd maibot-tipsy-goddess
```

Windows 请把仓库放在游戏所在盘的独立目录，避免放进游戏目录。需要 Git、PowerShell 和 [uv](https://docs.astral.sh/uv/)。在仓库根目录执行：

```powershell
git submodule update --init --recursive
```

## 2. Linux 服务器

适配 MaiBot 1.1.x、maibot-plugin-sdk 2.x、Maisaka 会话接口与 QQ 适配器。需已有可用的模型任务，默认选择 `planner`。建议使用能写入 MaiBot 插件目录的普通 SSH 账号，在 Linux 仓库根目录执行。安装程序使用 Python 3.10+ 标准库。

**直接运行 MaiBot** 时使用默认回环地址。把示例路径换成实际的插件根目录。

```sh
python3 server/install.py /path/to/MaiBot/plugins
```

**Docker 部署** 时，替换下面的容器名，确认挂载到容器插件目录的宿主机路径及对应的私有网络网关。将输出中对应的网关传给安装命令。不要同时运行两种安装方式。

```sh
docker inspect maibot --format '{{range .Mounts}}{{println .Source "->" .Destination}}{{end}}'
docker inspect maibot --format '{{range .NetworkSettings.Networks}}{{println .Gateway}}{{end}}'
python3 server/install.py /path/to/mounted/plugins --host <Docker网关IPv4>
```

安装时输入自己的 QQ 号。脚本创建 `tipsy-goddess/` 插件目录和当前用户的 `~/.local/share/maibot-tipsy/` 中继目录，生成随机令牌，已有安装不会被覆盖。确认 MaiBot 运行用户能读取插件文件和隐藏的 `.seat-token`，再重载插件或重启 MaiBot。端口默认 17852，可用 `--port` 修改。中继只在联机期间运行。

## 3. Windows 电脑

1. 用同一个 SSH 账号在本机终端正常登录一次服务器，核实主机指纹并退出。连接程序读取当前用户的 OpenSSH `known_hosts`，也支持将核实过的对应主机记录放在 `MaiBot/server.pub`。
2. 关闭游戏，确认没有其他 UE4SS 安装。把下面的路径替换为 Steam 游戏根目录，运行准备脚本。

```powershell
.\MaiBot\prepare.ps1 -GameRoot 'D:\SteamLibrary\steamapps\common\PUKEY_GODDESS_SHOT_TRICK'
```

脚本通过 uv 安装 Python 3.12 环境，下载并校验固定版本的 UE4SS，在隔离目录准备 Mod，保持原版状态。若下载失败，使用上游指定的 [UE4SS 压缩包](https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental2/UE4SS_v4.0.0-37-ge88ee20e.zip)，追加参数 `-ZipPath 'D:\Downloads\UE4SS.zip'`。

3. 编辑自动生成的 `MaiBot/client.toml`，填写自己的主机、端口和 SSH 用户名。默认在启动时输入密码，不把密码写入配置。使用 SSH Agent 时设置 `use_agent = true`。
4. 双击 `1-启用Mod和联机.cmd`，等待连接成功，保留窗口。启动游戏，在 F5 菜单选混沌或地狱模式，保持玩家自己操作，然后通过 QQ 私聊邀请 Bot。
5. `3-查看状态.cmd` 查看本机状态，`4-仅关闭联机.cmd` 保留 Mod 并结束通道。退出游戏后重新开局需要再次邀请。移动仓库会影响启动路径，请先还原原版。

## 4. 调整人格和记忆

服务端编辑已安装插件中的 `config.toml`，再重载插件。参见 [配置模板](tipsy-goddess/config.example.toml)。

| 字段 | 用法 |
|---|---|
| `owner_qq` | 唯一允许控制的 QQ 号，空值禁用控制 |
| `model` | MaiBot 中已配置的模型任务名 |
| `persona` | 你希望 Bot 使用的说话风格 |
| `persona_api` | 可留空。自定义接口接收 session_id、recipient_id、text，返回含 context 字符串的字典 |
| `sync_memory` | 默认 true。关闭后停止本插件的跨端记忆读写，已有记录需自行管理 |
| `relay_host`、`relay_port` | 与服务端中继目录的 relay.json 保持一致 |

开启记忆后，模型可参考最近最多 16 条私聊和 14 条游戏记录。插件会把已确认动作、台词、连接变化写入该私聊上下文，另外在 MaiBot 插件数据目录保留最近 100 条记录。聊天上下文会发送给你配置的模型服务。关闭同步仍需将当前局面与游戏内对话发给模型。发布问题报告时请隐藏账号、日志、令牌和存档。

## 5. 排查与测试

- **连不到电脑**：检查 SSH 登录使用的账号是否安装了中继、服务器的网关设置、令牌读取权限和本机窗口。不要把令牌直接发到聊天中。
- **游戏未就绪**：检查游戏内模式、本机状态脚本与 `%LOCALAPPDATA%\TipsyGoddessMCP\server.log`。
- **切换失败**：存档备份在 `MaiBot/backups/`。如果存在纯对战的未完成保护标记，先依据上游存档说明处理。还原脚本只移回本工具管理的加载器，不会回滚存档。
- **测试**：使用装有 maibot-plugin-sdk 的环境执行 `python tests/test_plugin.py`。Windows 准备完成后运行 `.\tipsy-goddess-mcp\.venv\Scripts\python.exe tests\test_bridge.py`。测试使用模拟对局和虚拟会话，不向真实 QQ 发送消息。

## 上游项目

游戏交互依赖 [yuchen-ya/tipsy-goddess-mcp](https://github.com/yuchen-ya/tipsy-goddess-mcp)，以 Git 子模块固定版本。请阅读其 [非商业许可](https://github.com/yuchen-ya/tipsy-goddess-mcp/blob/3363b120f84a2ce9f31c426adf638e698882ca98/LICENSE) 和 [第三方声明](https://github.com/yuchen-ya/tipsy-goddess-mcp/blob/3363b120f84a2ce9f31c426adf638e698882ca98/THIRD_PARTY_NOTICES.md)。本仓库不分发游戏本体、游戏语音、个人 Bot 数据或预配置密钥。
