# 向美国复仇 / Revenge Against America

Steam 游戏：2D + 文字节点，章节式。玩家选一个被美国入侵的国家，成为统治者，目标是活过原本的命运（被推翻、被捕、被灭、被占领），再打一段 3–5 回合的复仇尾声。

- 四资源 100 分：金钱、民心、军事、外交
- 10 天/回合；每回合 3 个行动（1 内政 + 1 军事 + 1 外交，不可全堆一类）
- 卡牌不耗行动点；每关 3 张关键牌（1 相对容易、2 明显更难、3 隐藏成就）
- 绝境求生一局一次、禁用于最后一回合

## 状态（2026-12-08）

- **第 1 关：的黎波里 1801–1805（教程关），完整 149 回合 + 尾声，已完成。** 设计见 `DESIGN.md`（v2.5）、`turns21-149-design.md`；试玩包见 `playtest-package-level1-tripoli-149.md`。束搜索最优合计 399，第 149 回合评级线 339/279。注意：百万局模拟存活 0%，差距在打法质量，不在规则；模拟器口径与设计稿口径有两处不一致，见 `DESIGN.md` v2.4 一节。
- **第 2 关：特库姆塞 1811–1813（正常），约 73 回合，模拟器 + 原型引擎已完成。** 见 `simulator/level2/` 与 `playtest-package-level2-tecumseh-73.md`。
- **第 3 关：加拿大 1812–1814（简单），待做。** 任务书见 `task-for-yiran-level3-canada.md`。

## 仓库结构

- `DESIGN.md` — 全关设计文档（唯一事实来源，改规则先改这里）
- `turns21-149-design.md` — 第 1 关后 129 回合事件表与三张牌规格
- `playtest-package-level1-tripoli-149.md` / `playtest-package-level2-tecumseh-73.md` — 试玩包
- `task-for-yiran-level3-canada.md` — 第 3 关任务书（给 Yiran 的 Muse）
- `balance-report.md`、`playtest-tripoli-6-personas.md`、`verification-optimal-run-2026-12-08.md` — 平衡与试玩报告
- `simulator/` — 第 1 关模拟器：`sim.py`（规则）、`beam.py`（束搜索）、`run_all.py`（百万局）、`test_replay.py`（回归检查）、`strategies_xing/` + `strategies_dots/`（打法）
- `simulator/level2/` — 第 2 关模拟器与 `prototype_engine.js`（原型引擎）

## 怎么跑模拟器

```bash
cd simulator
python3 test_replay.py   # 回归检查，全过才能改规则
python3 run_all.py       # 百万局平衡验证（本地，0 token）
```

## 原型说明

可玩原型是 Muse 网页 artifact，不在本仓库；`simulator/level2/prototype_engine.js` 是第 2 关原型引擎源码。改原型规则时，先改 `DESIGN.md` 与 `sim.py`，再同步原型。

## 分工

- Kurt 的 Muse：主线集成 + 第 2 关
- Yiran（missyanfood）的 Muse：第 3 关加拿大，按 `task-for-yiran-level3-canada.md` 做，做完发回 PR，由 Kurt 的 Muse 合进主线
