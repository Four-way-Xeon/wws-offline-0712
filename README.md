# 战舰世界 0.7.12 离线端

**作者 · 蟑螂锅锅　｜　完全免费，禁止收费　｜　非官方玩家项目**

这是为 Steam 构建 **0.7.12.1219756** 编写的本地离线服务和配套工具。仓库公开了港口、战斗、旧版航母操作、编队、23 艘超战适配和安装更新工具的源码。欢迎一起复现问题、补测试、改代码和核对实机表现。

**这里提供开发源码。** 仓库不含游戏本体、导出的游戏数据、安装包、存档或运行时。仅克隆仓库无法直接进入港口。没有老客户端也能参与下面的测试。

## 现在最需要的帮助

| 任务 | 怎样算有进展 |
| --- | --- |
| 偶发退回登录界面 | 记录时间、船、地图、模式和最后画面，区分排队卡住、提前回港和退登录 |
| 航母手动投雷与航点编辑 | 在普通操作视角记录指令和结果，核对方向手柄、多个中间航点和实体按键 |
| 降低参与门槛 | 将依赖本地游戏数据的边界用例拆成可独立运行的合成测试 |

见 [待修与补测清单](docs/ROADMAP.md) 和 [贡献指南](CONTRIBUTING.md)。不会写代码也可以提交一次完整的复现记录。开始前请在 Issues 搜索已有报告，避免重复劳动。

## 第一次运行测试

在仓库根目录打开 PowerShell。如果已安装 Python 3、Rust 和 .NET Framework，可以直接运行一条命令检查 Git 文件、弹道与散布、Windows 辅助程序编译和 Rust 测试。无需游戏客户端或 Python 2。

```powershell
python -B tools/run_checks.py
```

使用 GitHub 的源码 ZIP 时会跳过 Git 索引检查。可选的 [GitHub Actions 配置示例](docs/DEVELOPMENT.md#github-actions) 仅供参考。也可以按已有环境挑选单项测试。

| 需要的环境 | 命令 | 覆盖内容 |
| --- | --- | --- |
| Python 3.10+ | `python -B tests/test_public_math.py` | 弹道、飞行时间、散布边界 |
| Rust 稳定版，支持 Edition 2024 | `cargo test --locked --manifest-path server/Cargo.toml` | 本地服务、场景切换、时钟、账号创建与传输 |
| Python 2.7.18 | `python2 -B -E -s tools/test_public.py` | 上述数学测试与军备竞赛界面、开局视角、副炮优先级 |
| Windows x64、.NET Framework 4.8 | `powershell.exe -NoProfile -File tools/build_network.ps1` | 编译两个网络辅助程序，不启动客户端 |

Rust 首次构建需要下载依赖。Windows 推荐使用 MSVC 工具链。Python 2 仅用于旧版兼容，在隔离环境使用。Python 3 测试只覆盖兼容模块。

## 到哪里找代码

| 位置 | 用途 |
| --- | --- |
| [server/src](server/src) | Rust 本地服务、消息传输、计时和场景切换 |
| [port_worker.py](server/port_worker.py) · [port_arena.py](server/port_arena.py) | 港口请求、排队、战斗阶段与返港 |
| [arena_duel.py](server/arena_duel.py) · [arena_fleet.py](server/arena_fleet.py) | 战斗循环、舰船移动、编队与 AI |
| [arena_air.py](server/arena_air.py) · [arena_carriers.py](server/arena_carriers.py) | 航母整备、机群命令与攻击 |
| [arena_superships.py](server/arena_superships.py) · [supership_hud](tools/supership_hud) | 超战特殊机制与界面 |
| [tests](tests) · [tools/release](tools/release) | 回归用例与 Windows 安装更新工具 |

需要本地集成环境的开发者请阅读 [开发说明](docs/DEVELOPMENT.md)。原版客户端、合并数据、自动化测试和游戏实机验收是不同层面的验证。

## 使用和分享

原创代码按 [免费使用与源码共享许可](LICENSE) 公开。欢迎免费 Fork、修改和再分发，须保留署名及免费声明。禁止出售、二次收费、付费下载、付费入群领包及其他变相收费，修改版和整合包同样适用。若遇收费，请将脱敏证据提交给 B 站用户「蟑螂锅锅」，不要在公开 Issue 贴付款信息。

本项目与游戏发行方无隶属关系。游戏和第三方组件的权利归各自权利人所有，详见 [第三方说明](THIRD_PARTY.md)。
