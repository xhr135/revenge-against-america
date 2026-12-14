# 向美国复仇 / Revenge Against America

A historical strategy game developed in the open. You rule a country invaded by the United States, starting in 1800, and your goal is to survive the fate history dealt it — overthrow, capture, annexation, occupation — then play a short revenge epilogue. 2D + text nodes, chapter-based, headed to Steam.

Steam 游戏：2D + 文字节点，章节式。玩家选一个被美国入侵的国家，成为统治者，目标是活过原本的命运（被推翻、被捕、被灭、被占领），再打一段 3–5 回合的复仇尾声。

- 四资源 100 分：金钱、民心、军事、外交（money / support / military / diplomacy）
- 10 天/回合；每回合 3 个行动（1 内政 + 1 军事 + 1 外交，不可全堆一类）
- 卡牌不耗行动点；每关 3 张关键牌（1 相对容易、2 明显更难、3 隐藏成就）
- 绝境求生一局一次、禁用于最后一回合

## 状态 / Status（2026-12-14）

**全部 14 关已合并进 main**（DESIGN.md v2.18），每关含设计文档、平衡报告、试玩包与可玩原型：

1. 的黎波里 Tripoli 1801（教程） · 2. 特库姆塞 Tecumseh 1811 · 3. 加拿大 Canada 1812 · 4. 阿尔及利亚 Algeria 1815 · 5. 墨西哥 Mexico 1846 · 6. 菲律宾 Philippines 1899 · 7. 古巴 Cuba 1906 · 8. 朝鲜 Korea 1950 · 9. 多米尼加 Dominican Republic 1965 · 10. 越南 Vietnam 1965 · 11. 巴拿马 Panama 1989 · 12. 伊拉克 Iraq 1991 · 13. 阿富汗 Afghanistan 2001 · 14. 利比亚 Libya 2011

- **平衡验证**：每关合并前由 Python 模拟器验证——75,000 局合理打法模拟、束搜索最优、回归测试全过，生存率与评级线写进各关平衡报告，数字可复现。
- **美术完成**：78 张定稿图（14 关场景/卡牌/尾声、封面、资源图标、卡背）+ Steam 胶囊图与库横幅。
- **进行中**：整局试玩与 Steam 打包。游戏尚未发行。

All 14 levels are merged into `main`. Every level is verified before merge by a Python balance simulator (75,000-game runs, beam search, regression tests), with survival rates and rating lines documented in its balance report. Art is complete (78 finalized images plus Steam capsules). Full-game playtesting and Steam packaging are in progress; the game is pre-release.

## 仓库结构 / Layout

- `DESIGN.md` — 全关设计文档（唯一事实来源，改规则先改这里）
- `DESIGN-level*.md` — 各关设计稿
- `balance-report*.md` — 各关平衡报告（模拟口径、生存率、评级线）
- `playtest-package-*.md` — 各关试玩包
- `simulator/` — 平衡模拟器：规则、束搜索、批量模拟、回归测试
- `prototype/` — 可玩原型
- `art/` — 定稿美术与 Steam 素材

## 怎么跑模拟器 / Running the simulator

```bash
cd simulator
python3 test_replay.py   # 回归检查，全过才能改规则
python3 run_all.py       # 批量平衡验证（本地运行）
```

改原型规则时，先改 `DESIGN.md` 与模拟器，再同步原型。

## 维护 / Maintenance

Primary maintainer: Kurt ([@xhr135](https://github.com/xhr135)) — design, PR review, balance verification, releases. Contributors build levels via pull requests; every PR is reviewed against the design spec and its balance numbers are independently re-checked before merge.

## 许可 / License

Source code (simulators, prototypes, tools) is released under the [MIT License](LICENSE). Game art, narrative text, and design documents are © 2026 Haoran Xu, all rights reserved, unless otherwise noted.
