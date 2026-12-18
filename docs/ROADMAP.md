# 待修与补测清单

以下依据 2026 年 12 月 16 日开发记录整理。任务按能单独验证的结果拆分。有人能稳定复现，就已经对修复有帮助。

## 1 · 偶发退回登录界面

**状态**　原问题清单第 09 项仍缺稳定复现条件。排队卡在 24/24 或 16/16 的两个已处理场景要分别记录，避免合并为同一个故障。

- 写下时间和时区、版本、地图、舰船、模式、是否刚中断上一局，以及最后画面。记录总次数和出现次数。
- 在本地对照 `server/state/port-worker.log` 与客户端 `profile/python.log`，只提交脱敏后的关键行。确认当时服务是否退出、是否能重进。
- 开发入口为 [port_worker.py](../server/port_worker.py)、[port_arena.py](../server/port_arena.py) 和 [main.rs](../server/src/main.rs)。测试见 [test_arena_session.py](../tests/test_arena_session.py)、[test_arena_worker.py](../tests/test_arena_worker.py)。
- 验收需要修复前出现问题的步骤、修复后同条件多次复测、再排一局和重启后的结果。

## 2 · 旧版航母手动操作

**状态**　已有自动化覆盖和部分实机记录。以下场景仍需要普通操作视角的证据。

- 选中雷击机，手动指定攻击位置并调整方向，核对手柄预览、实际投放方向、命中与结算。分开记录自动和手动攻击。
- 实体按住 Shift 连下多个航点，再删除悬停的一个中间点。核对其余点、其他机群和母舰航线。再测试实体 Alt 手动攻击。
- 对照 [arena_air.py](../server/arena_air.py)、[native_rts_controls.py](../tools/native_rts_controls.py)、[test_arena_orders.py](../tests/test_arena_orders.py)。记录舰船和飞控配置，使用目标版本实际可用的编队。

## 3 · 无客户端也能参与

**适合首次贡献**　为 [弹道与散布测试](../tests/test_public_math.py) 增加边界条件，例如不同高度目标、接近最大射程的弹道、极小散布系数。使用自造参数，说明预期值依据。固定随机种子，保证重复运行结果一致。

**适合熟悉测试框架的贡献者**　从依赖整份舰船目录的用例中抽出一个纯逻辑场景。为它构造最小数据，在干净检出上运行；保留原有集成用例，另行对照实际目录。

## 4 · 超战和舰长技能回归

已有 23 艘超战的本地适配。新报告请附舰名、技能组合、装备、触发键、蓄力阶段、是否重训及重进战斗后的表现。分开验证实际伤害或装填时间、界面提示、可见特效与返港保存。入口为 [arena_skills.py](../server/arena_skills.py)、[arena_superships.py](../server/arena_superships.py) 和 [test_xi_superships.py](../tests/test_xi_superships.py)。
