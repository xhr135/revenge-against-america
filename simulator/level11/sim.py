#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《向美国复仇》第 11 关：巴拿马 1989–1990（简单难度）平衡模拟器。

规则口径与网页原型 prototype/level11-panama/index.html 保持一致（同一套行动表、
事件表、三张牌、绝境求生、尾声）。改数值时两边一起改，并重跑 run_all。

- T1 = 1988-01-01（诺列加巩固权力、开始备战），10 天/回合，共 76 回合。
  T4 含 1988-02-04 美方起诉，T8 含 1988-03-16 政变未遂，
  T50 含 1989-05-07 大选被宣布无效，T65 含 1989-10-03 吉罗尔迪政变，
  T72 含 1989-12-20 美军入侵（正义事业行动），T73 含 1989-12-24
  诺列加躲进教廷使馆，T74 含 1990-01-03 诺列加投降（本关历史锚点，
  玩家要活过它），T76 为 1990-01-20–29，活过 T76 即到 1990-01-31。
- 开局：金钱 50 / 民心 40 / 军事 35 / 外交 20，总统府防线 1/5。
- 每回合内政 + 军事 + 外交各选 1 个行动；卡牌不占行动点。
- 赢：活到 T76，统治者没被捕、没被推翻，首都没完全陷落。
- 输：金钱 <0、民心 <=0、军事 <0、外交 <0、T18 接受劝降、
  T72 没拿到化整为零牌美军入侵即摧毁指挥部、T73 既无运河杠杆
  又无教廷使馆被堵在总统府被捕、战役事件中军事过低导致防线崩溃。
- 绝境求生：一局一次，T76 禁用，只救金钱/民心崩盘（同前几关口径）。
- 尾声 T77-T80「逃往古巴建立流亡政府」：一次决断，军事定逃亡规模，
  外交定能不能保住成果；古巴公开接纳是尾声加分，不是赢的必要条件。
  尾声分不计入主线评级。
- 评级线按系列方法：低噪声近最优最高合计的 85%/70%（见 balance-report）。

用法：
    python3 sim.py --strategy balanced --games 3000 --seed 0
    python3 sim.py --all --games 3000 --seed 0 --json run_all_3k.json
"""
import argparse
import json
import random
import statistics
from collections import Counter
from datetime import date, timedelta

NUM_TURNS = 76
START_DATE = date(1988, 1, 1)
INITIAL = {"money": 50, "people": 40, "army": 35, "diplo": 20}
DEFENSE_START = 1
DEFENSE_MAX = 5

# ---------------------------------------------------------------- 行动表
# fx 顺序：money, people, army, diplo
ACTIONS = {
    "internal": [
        {"id": "tax",        "name": "运河通行费与商税",     "fx": (7, -2, 0, 0)},
        {"id": "relief",     "name": "赈济贫民与分发粮食",   "fx": (-6, 7, 0, 0)},
        {"id": "mobilize",   "name": "动员国防军与民兵",     "fx": (-4, 3, 1, 0)},
        {"id": "ration",     "name": "囤积粮食与药品",       "fx": (-4, 2, 1, 0)},
        {"id": "radio",      "name": "地下电台与组织网络",   "fx": (-3, 2, 0, 1)},
    ],
    "military": [
        {"id": "drill",       "name": "操练国防军",           "fx": (-3, 0, 3, 0)},
        {"id": "fortify",     "name": "加固总统府防线",       "fx": (-5, 1, 2, 0)},
        {"id": "disperse",    "name": "化整为零部署",         "fx": (-4, 1, 3, 0)},
        {"id": "patrol",      "name": "巡逻运河区",           "fx": (-3, 2, 3, 0)},
        {"id": "retreat",     "name": "预留使馆撤退通道",     "fx": (-3, 0, 1, 0)},
        {"id": "night_drill", "name": "运河区民兵夜训",       "fx": (-4, 1, 2, 0)},
    ],
    "diplo": [
        {"id": "contact_latin", "name": "联络拉美国家",       "fx": (-3, 0, 1, 3)},
        {"id": "un",          "name": "向联合国申诉",         "fx": (-4, 0, 2, 2)},
        {"id": "negotiate",   "name": "与美方试探谈判",       "fx": (2, -1, 0, 3)},
        {"id": "europe",      "name": "联络欧洲与古巴",       "fx": (-2, 3, 0, 2)},
        {"id": "intel",       "name": "情报网与假情报",       "fx": (-3, 0, 1, 2)},
        {"id": "nonaligned",  "name": "向不结盟运动申诉",     "fx": (-2, 2, 0, 1)},
    ],
}
ACTION_BY_ID = {a["id"]: a for cat in ACTIONS.values() for a in cat}
ACTION_CATEGORY = {a["id"]: cat for cat, acts in ACTIONS.items() for a in acts}


# ---------------------------------------------------------------- 行动随回合变化
# （复制第 1 关 v2.8 的结构：一个回合窗口常量块 + 三个函数
# action_unlocked / action_display_name / effective_fx。
# 第 1 章 T1–17 冻结，一字不动；尾声 T77–T80 不动；三张牌的前置、
# 窗口、代价、效果一字不动；开局四项、战争消耗、行动基础成本、
# 绝境求生规则一字不动。本节只改：新增行动 2 个、上锁窗口 1 个、
# 效果变化 3 个（每个窗口只改一个数字，只记差额）、改名 3 个。
# 不做腐烂规则：防线是本关唯一的 0–5 子进度，但它只在 T73 之前
# 决定隐藏牌能否打出（防线 ≤3），T73 之后不再决定任何结算；
# 入侵后的腐烂没有结算意义，入侵前的腐烂会直接冲淡“死守总统府
# vs 留使馆退路”的互斥选择，所以不做。）
#
# 分章（设计稿史实锚点）：1章 T1–17 冻结；2章 T18–29；3章 T30–49；
# 4章 T50–64；5章 T65–76。每章 ≥8 回合。
CHAPTERS = [
    (1, 1, 17, "巩固权力与美方起诉"),
    (2, 18, 29, "劝降与经济制裁"),
    (3, 30, 49, "制裁收紧与运河区增兵"),
    (4, 50, 64, "大选无效与美军增兵"),
    (5, 65, 76, "政变、入侵与使馆"),
]

# 第一层：新增行动（各带回合窗口 + 状态门槛）。
# night_drill「运河区民兵夜训」（军事，T30–49，军事 <70 才出现）：
#   史实：制裁收紧后国防军在运河区外围组织民兵夜训，
#   练队列、认街巷。严格弱于「化整为零部署」
#   （同为 −4 金/+1 民心，军事 +2 而不是 +3）。
# nonaligned「向不结盟运动申诉」（外交，T65–76，外交 <90 才出现）：
#   史实：1989 年底诺列加政权向不结盟运动求援、申诉美军入侵。
#   严格弱于「联络欧洲与古巴」（同为 −2 金，民心 +2 而不是 +3，
#   外交 +1 而不是 +2）。
NIGHT_DRILL_WINDOW = (30, 49)
NONALIGNED_WINDOW = (65, 76)

# 第一层：上锁窗口（只 1 个，3 回合）。
# drill「操练国防军」在 T74–76 上锁：美方最后通牒后美军全面封锁，
# 无法公开操练扩军；T76 之后即终局。
# 不锁任何一张牌前置所需的行动；军事列每回合至少留 4 个可选。
DRILL_LOCK_WINDOW = (74, 76)

# 第二层：效果变化（每个行动每个窗口只改一个数字，只记差额）。
# (窗口起, 窗口止, fx 下标, 差额)；fx 顺序：金钱/民心/军事/外交。
# relief：T30–49 民心 +7→+6（差额 −1）：制裁收紧切断部分赈济线。
# patrol：T50–64 军事 +3→+2（差额 −1）：大选无效后运河区美军增兵，
#   巡逻受压。
# disperse：T65–76 军事 +3→+2（差额 −1）：吉罗尔迪政变后游击部署点
#   暴露在美军火力下。
# 注意：三个变化都不动金钱（本关破产是第一大死因 45.7%），
# 不动外交 upkeep，T72–T73 之间不锁任何与拿牌有关的行动。
EFFECT_DELTAS = {
    "relief": (30, 49, 1, -1),
    "patrol": (50, 64, 2, -1),
    "disperse": (65, 76, 2, -1),
}

# 第三层：改名（名改了，数值一定也变了；窗口之外恢复原名）。
# 每个窗口 ≤2 个，全关累计 3 个。
RENAME_WINDOWS = {
    "relief": (30, 49, "制裁下的赈济"),
    "patrol": (50, 64, "增兵下的运河巡逻"),
    "disperse": (65, 76, "政变后的化整为零部署"),
}


def action_unlocked(action_id, turn, state=None):
    """该行动在该回合是否可选。state 为可选的状态快照
    （dict，含 money/people/army/diplo/defense 等键；不传则只按回合判断）。
    上锁的行动直接从列表消失，不能选、不能当兜底。"""
    if action_id == "night_drill":
        if not (NIGHT_DRILL_WINDOW[0] <= turn <= NIGHT_DRILL_WINDOW[1]):
            return False
        if state is not None and state.get("army", 0) >= 70:
            return False
        return True
    if action_id == "nonaligned":
        if not (NONALIGNED_WINDOW[0] <= turn <= NONALIGNED_WINDOW[1]):
            return False
        if state is not None and state.get("diplo", 0) >= 90:
            return False
        return True
    if action_id == "drill":
        if DRILL_LOCK_WINDOW[0] <= turn <= DRILL_LOCK_WINDOW[1]:
            return False
        return True
    return True


def action_display_name(action_id, turn):
    """该回合显示的行动名（窗口之外恢复原名；只改显示名，不改 id）。"""
    spec = RENAME_WINDOWS.get(action_id)
    if spec is not None and spec[0] <= turn <= spec[1]:
        return spec[2]
    return ACTION_BY_ID[action_id]["name"]


def effective_fx(action_id, turn):
    """返回该行动在该回合的 fx（基础 fx 的副本，只改一个数字）。
    窗口外恢复原值。"""
    fx = list(ACTION_BY_ID[action_id]["fx"])
    spec = EFFECT_DELTAS.get(action_id)
    if spec is not None and spec[0] <= turn <= spec[1]:
        fx[spec[2]] += spec[3]
    return tuple(fx)


def available_actions(turn, state=None):
    """每列当前回合可选的行动 id 列表（已扣掉上锁/未解锁的）。"""
    return {cat: [a["id"] for a in acts
                  if action_unlocked(a["id"], turn, state)]
            for cat, acts in ACTIONS.items()}

# 随机冲击（每回合掷一次）：(概率上限, id, fx)
SHOCKS = [
    (0.15, "canal_slump",   (-6, -2, 0, 0)),
    (0.25, "sanctions",     (-4, -2, 0, 0)),
    (0.32, "donations",     (5, 1, 0, 0)),
    (0.39, "volunteers",    (0, 1, 3, 0)),
    (0.47, "defection",     (0, -2, -4, 0)),
]

CARD_NAMES = {
    "guerrilla": "化整为零打游击（希望牌）",
    "canal": "运河杠杆",
    "nunciature": "教廷使馆（隐藏牌）",
}


def turn_date(turn):
    return START_DATE + timedelta(days=(turn - 1) * 10)


def upkeep(turn):
    """每回合消耗。简单难度：基础消耗轻，入侵后（T72 起）全面加重。
    外交消耗用奇偶回合取半档：76 回合里外交 ±1/回合就是 ±76，
    必须用 1.5 档起步、后期 2.5 档，才能让外交终局落在 50–70
    而不是封顶（第一版外交 −1 档，幸存者外交均值 97 封顶）。"""
    if turn >= 72:
        return (-3, -2, -2, -3)
    if turn >= 50:
        return (-3, -1, -1, -3 if turn % 2 == 0 else -2)
    return (-1, -1, -1, -2 if turn % 2 == 0 else -1)


class Game:
    def __init__(self, rng):
        self.rng = rng
        self.turn = 1
        self.money, self.people, self.army, self.diplo = (
            INITIAL["money"], INITIAL["people"], INITIAL["army"], INITIAL["diplo"])
        self.defense = DEFENSE_START
        self.mobilize_count = 0
        self.refused_offer = False
        self.contacts = 0
        self.trap_prep = 0
        self.cards = {"guerrilla": False, "canal": False, "nunciature": False}
        self.card_turns = {}
        self.encircled = False
        self.rescue_used = False
        self.rescue_turn = None
        self.alive = True
        self.death_turn = None
        self.death_cause = None
        self.action_counts = Counter()
        self.log = []

    # ------------------------------------------------------------ 工具
    def apply(self, fx):
        self.money += fx[0]
        self.people += fx[1]
        self.army += fx[2]
        self.diplo += fx[3]

    def clamp(self):
        self.money = min(100, self.money)
        self.people = min(100, self.people)
        self.army = min(100, self.army)
        self.diplo = min(100, self.diplo)

    def total(self):
        return self.money + self.people + self.army + self.diplo

    def state(self):
        return {
            "turn": self.turn, "date": turn_date(self.turn).isoformat(),
            "money": self.money, "people": self.people,
            "army": self.army, "diplo": self.diplo,
            "defense": self.defense,
            "mobilize_count": self.mobilize_count,
            "refused_offer": self.refused_offer,
            "contacts": self.contacts,
            "trap_prep": self.trap_prep,
            "cards": dict(self.cards),
            "rescue_used": self.rescue_used,
        }

    # ------------------------------------------------------------ 卡牌
    def card_ready(self, card):
        if self.cards[card]:
            return False
        if card == "guerrilla":
            # 内政动员成功 2 次 + 民心 >=50 + 拒绝一次劝降/和约提议
            return (self.mobilize_count >= 2
                    and self.people >= 50 and self.refused_offer)
        if card == "canal":
            # 已有化整为零 + 外交联络拉美国家 >=2 次
            # + 金钱足够买给养 + 民心 >=50
            return (self.cards["guerrilla"] and self.contacts >= 2
                    and self.money >= 50 and self.people >= 50)
        if card == "nunciature":
            # 隐藏牌：已有化整为零 + 提前预留使馆撤退通道 >=3 次
            # （该行动无即时回报）+ 故意不把总统府守到死（防线 <=3）
            # + 最晚在 T73 使馆结算前的行动阶段打出
            return (self.cards["guerrilla"] and self.trap_prep >= 3
                    and self.defense <= 3 and self.turn <= 73
                    and not self.encircled)
        return False

    def play_card(self, card):
        if not self.card_ready(card):
            return False
        self.cards[card] = True
        self.card_turns[card] = self.turn
        if card == "guerrilla":
            # 部队化整为零，游击队进山进城；美军补给线受威胁
            self.apply((-8, 15, 20, 0))
        elif card == "canal":
            # 运河通行权作筹码：美军不敢全面封锁；买给养花了一大笔
            self.apply((-12, 0, 20, 5))
        elif card == "nunciature":
            # 使馆通道备好，总统府不再是唯一退路
            self.apply((-3, -4, 5, 0))
        self.clamp()
        return True

    # ------------------------------------------------------------ 事件
    def battle(self, name, need_good, need_ok, good_fx, ok_fx, bad_fx,
               floor=None):
        """战役事件：按军事分三档。军事过低时防线崩溃直接输。"""
        if floor is not None and self.army < floor:
            self.encircled = True
            self.die("overrun")
            return "overrun"
        if self.army >= need_good:
            self.apply(good_fx)
            return "good"
        if self.army >= need_ok:
            fx = list(ok_fx)
            if self.cards["guerrilla"]:
                fx[2] += 2
            self.apply(tuple(fx))
            return "ok"
        self.apply(bad_fx)
        return "bad"

    def event(self, choice_refuse=True):
        """回合事件，在行动结算之后触发。返回事件 id 或 None。"""
        t = self.turn
        if t == 1:
            # 1988 年 1 月：诺列加巩固权力，美方施压升级
            self.apply((0, -2, 2, -2))
            return "consolidation"
        if t == 4:
            # 1988 年 2 月 4 日：美方以毒品罪名起诉诺列加
            self.apply((-4, -2, 0, -2))
            return "indictment"
        if t == 8:
            # 1988 年 3 月 16 日：政变未遂
            r = self.battle("march_coup", 45, 35, (0, 3, -2, 0),
                            (0, -2, -5, 0), (0, -5, -8, 0), floor=22)
            return "march_coup_" + r
        if t == 18:
            # 美方劝降：交出权力、流亡海外，换取安全。
            # 拒绝是化整为零牌的前提。
            if choice_refuse:
                self.refused_offer = True
                self.apply((0, 3, 0, -2))
                return "refuse_offer"
            self.die("surrendered")
            return "surrendered"
        if t == 30:
            # 经济制裁收紧
            self.apply((-4, -2, 0, 0))
            return "sanctions_tighten"
        if t == 40:
            # 运河区美军增兵
            r = self.battle("canal_buildup", 48, 38, (0, 3, -2, 0),
                            (0, -2, -5, 0), (0, -5, -8, 0), floor=25)
            return "canal_buildup_" + r
        if t == 50:
            # 1989 年 5 月 7 日：大选结果被宣布无效
            if self.people < 20 and self.money < 5:
                self.die("unrest")
                return "unrest"
            self.apply((0, -4, 0, -3))
            return "election_annulled"
        if t == 58:
            # 1989 年中：美军继续向巴拿马增兵
            r = self.battle("us_buildup", 52, 42, (0, 3, -2, 0),
                            (0, -2, -5, 0), (0, -6, -8, 0), floor=26)
            return "us_buildup_" + r
        if t == 65:
            # 1989 年 10 月 3 日：吉罗尔迪政变
            r = self.battle("giroldi_coup", 56, 44, (0, 3, -3, 0),
                            (0, -3, -6, 0), (0, -6, -9, 0), floor=28)
            return "giroldi_coup_" + r
        if t == 72:
            # 1989 年 12 月 20 日：美军入侵（正义事业行动）。
            # 没化整为零，指挥部在第一波空袭里就被端掉。
            if not self.cards["guerrilla"]:
                self.die("invaded")
                return "invaded"
            r = self.battle("invasion", 55, 40, (0, 4, -2, 0),
                            (0, -2, -5, 0), (0, -6, -8, 0), floor=30)
            return "invasion_" + r
        if t == 73:
            # 1989 年 12 月 24 日：教廷使馆关口。躲进使馆或靠运河谈判，
            # 否则被堵在总统府被捕。
            if self.cards["nunciature"]:
                if self.army < 20:
                    self.encircled = True
                    self.die("trap_failed")
                    return "trap_failed"
                self.apply((4, 8, -4, 5))
                return "nunciature_safe"
            if self.cards["canal"]:
                self.apply((0, 5, -5, 0))
                return "canal_holds"
            self.encircled = True
            self.die("captured")
            return "captured"
        if t == 74:
            # 1990 年 1 月 3 日：美方最后通牒（历史上诺列加这一天投降）
            if self.diplo >= 45:
                self.apply((3, 2, 0, 2))
                return "ultimatum_good"
            self.apply((0, -2, 0, -3))
            return "ultimatum_hard"
        if t == 76:
            # 美军最后清剿
            r = self.battle("final_push", 56, 44, (0, 3, -3, 0),
                            (0, -3, -6, 0), (0, -6, -9, 0), floor=30)
            return "final_push_" + r
        return None

    def die(self, cause):
        self.alive = False
        self.death_turn = self.turn
        self.death_cause = cause

    def check_fail(self):
        if not self.alive:
            return
        money_dead = self.money < 0
        people_dead = self.people <= 0
        if (money_dead or people_dead) and not self.rescue_used \
                and self.turn < NUM_TURNS:
            # 绝境求生（同前几关口径）
            self.rescue_used = True
            self.rescue_turn = self.turn
            if money_dead and people_dead:
                self.money = 0
                self.people = 1
            elif money_dead:
                self.money = 0
                self.people = max(1, self.people - 2)
            else:
                self.people = 1
                self.money = max(0, self.money - 2)
            money_dead = self.money < 0
            people_dead = self.people <= 0
        if money_dead:
            self.die("bankrupt")
        elif people_dead:
            self.die("people_collapse")
        elif self.army < 0:
            self.die("army_collapse")
        elif self.diplo < 0:
            self.die("diplo_collapse")

    # ------------------------------------------------------------ 回合
    def play_turn(self, picks, choice_refuse=True):
        """picks: {'internal': id, 'military': id, 'diplo': id}"""
        assert self.alive and self.turn <= NUM_TURNS
        # 回合窗口按回合开始时的状态判定（与 choose_actions / beam 一致）。
        turn_start = self.state()
        for cat in ("internal", "military", "diplo"):
            aid = picks[cat]
            if ACTION_CATEGORY.get(aid) != cat:
                raise ValueError(f"turn {self.turn}: {aid} is not a {cat} action")
            if not action_unlocked(aid, self.turn, turn_start):
                raise ValueError(
                    f"turn {self.turn}: {aid} is not unlocked")
            self.action_counts[aid] += 1
            fx = list(effective_fx(aid, self.turn))
            self.apply(tuple(fx))
            if aid == "fortify":
                self.defense = min(DEFENSE_MAX, self.defense + 1)
            elif aid == "mobilize":
                self.mobilize_count += 1
            elif aid == "retreat":
                self.trap_prep += 1
            elif aid == "contact_latin":
                self.contacts += 1
            elif aid == "patrol":
                if self.rng.random() < 0.25:
                    self.apply((0, 0, -5, 0))  # 巡逻队遇上美军伏击
                elif self.cards["guerrilla"]:
                    self.apply((2, 0, 0, 0))   # 游击队在，巡逻缴获更多
            elif aid == "negotiate":
                if self.rng.random() < 0.20:
                    self.apply((0, 0, 0, -4))  # 谈判谈崩
        # 卡牌持续效果
        if self.cards["guerrilla"] and self.turn % 4 == 0:
            if self.rng.random() < 0.7:
                self.apply((0, 1, 2, 0))       # 每回合可能有新游击队员加入
        if self.cards["canal"] and self.turn % 6 == 0:
            self.apply((-1, 0, 2, 0))          # 运河杠杆续供（要分给养）
        # 战争消耗
        self.apply(upkeep(self.turn))
        # 随机冲击
        roll = self.rng.random()
        for cap, _sid, fx in SHOCKS:
            if roll < cap:
                self.apply(fx)
                break
        # 历史事件
        self.event(choice_refuse=choice_refuse)
        self.check_fail()
        self.clamp()
        if self.alive:
            self.turn += 1

    # ------------------------------------------------------------ 尾声
    def epilogue(self, choice="escape"):
        """T77-T80 逃往古巴建立流亡政府：一次决断。返回 (评级, 尾声分)。
        古巴公开接纳是尾声加分：民心 >=50 且外交 >=45 时 +5。"""
        if choice == "consolidate":
            return ("全身而退", 0)
        # 军事定逃亡规模（本关军事分布：开局 35 + 化整为零 +20
        # + 运河杠杆 +20，阈值与第 9 关同口径 90/70/50）
        if self.army >= 90:
            scale = 3
        elif self.army >= 70:
            scale = 2
        elif self.army >= 50:
            scale = 1
        else:
            scale = 0
        # 外交定能不能保住成果
        if scale == 0:
            return ("空手而归", 0)
        if self.diplo >= 45:
            kept = scale
        elif self.diplo >= 25:
            kept = max(1, scale - 1)
        else:
            return ("到手又丢了", 0)
        score = kept * 5
        if self.people >= 50 and self.diplo >= 45:
            score += 5
            grade = {3: "整支队伍逃往古巴，卡斯特罗公开接纳",
                     2: "大部队伍逃往古巴，卡斯特罗公开接纳",
                     1: "一小队逃往古巴，卡斯特罗公开接纳"}[kept]
            return (grade, score)
        grade = {3: "整支队伍逃往古巴", 2: "大部队伍逃往古巴",
                 1: "一小队逃往古巴"}[kept]
        return (grade, score)


def grade(total, money, people, army, diplo, lines=(338, 278)):
    """评级线按系列方法定：补丁 1，束搜索最优 398 的 85%/70%
    向下取整 = 338/278。短板只降一档。"""
    hi, lo = lines
    if total >= hi:
        g = 2
    elif total >= lo:
        g = 1
    else:
        g = 0
    if money < 1 or people < 20 or army < 20 or diplo < 20:
        g = max(0, g - 1)
    return ("根基不稳", "勉强稳住", "根基已固")[g]


# ---------------------------------------------------------------- 打法
PERSONAS = {
    #               money people army diplo 噪声  抢牌  防线目标 使馆通道
    "balanced":       dict(w=(1.0, 1.1, 1.0, 0.9), noise=2.0, cards=True,  defense_target=3, trap=True),
    "guerrilla_first": dict(w=(0.95, 1.15, 1.05, 0.9), noise=1.7, cards=True,  defense_target=3, trap=True),
    "fortress":       dict(w=(1.05, 1.0, 1.0, 0.8), noise=2.1, cards=True,  defense_target=5, trap=False),
    "diplo_first":    dict(w=(1.1, 1.05, 0.85, 1.0), noise=2.3, cards=True,  defense_target=3, trap=False),
    "people_first":   dict(w=(1.05, 1.2, 0.9, 0.85), noise=2.1, cards=True,  defense_target=3, trap=True),
    "army_rush":      dict(w=(1.0, 1.05, 1.2, 0.8), noise=2.2, cards=True,  defense_target=4, trap=False),
    "no_cards":       dict(w=(1.0, 1.1, 1.0, 0.9), noise=2.0, cards=False, defense_target=3, trap=False),
}
REASONABLE = ["balanced", "guerrilla_first", "fortress",
              "diplo_first", "people_first", "army_rush"]


def choose_actions(game, persona, rng):
    cfg = PERSONAS[persona]
    picks = {}
    deficit = {
        "money": 1.8 if game.money < 20 else (0.6 if game.money > 70 else 1.0),
        "people": 1.9 if game.people < 40 else (0.6 if game.people > 75 else 1.0),
        "army": 1.5 if game.army < 48 else (0.55 if game.army > 80 else 1.0),
        "diplo": 1.4 if game.diplo < 30 else (0.5 if game.diplo > 75 else 0.9),
    }
    weights = [cfg["w"][i] * deficit[k]
               for i, k in enumerate(("money", "people", "army", "diplo"))]
    for cat, acts in ACTIONS.items():
        best, best_score = None, None
        for a in acts:
            if not action_unlocked(a["id"], game.turn, game.state()):
                continue
            fx = list(effective_fx(a["id"], game.turn))
            score = sum(weights[i] * fx[i] for i in range(4))
            # 战略加成：牌链、防线、使馆通道
            if cfg["cards"] and game.turn <= 72:
                if a["id"] == "mobilize" and game.mobilize_count < 2:
                    score += 12
                if a["id"] == "contact_latin" and game.contacts < 2:
                    score += 12
            if a["id"] == "fortify":
                if game.defense < cfg["defense_target"] and game.turn < 73:
                    score += 10 if game.turn > 30 else 5
                elif game.defense >= DEFENSE_MAX:
                    score -= 8
            if a["id"] == "retreat":
                if cfg["trap"] and game.trap_prep < 3 and 10 <= game.turn < 73:
                    score += 9
                elif game.trap_prep >= 3:
                    score -= 6
            score += rng.gauss(0, cfg["noise"])
            if best_score is None or score > best_score:
                best, best_score = a["id"], score
        if best is None:
            raise ValueError(f"turn {game.turn}: no unlocked {cat} action")
        picks[cat] = best
    return picks


def run_game(strategy, seed):
    rng = random.Random(seed)
    game = Game(rng)
    while game.alive and game.turn <= NUM_TURNS:
        if strategy == "random":
            avail = available_actions(game.turn, game.state())
            picks = {cat: rng.choice(avail[cat])
                     for cat in ("internal", "military", "diplo")}
            for card in ("guerrilla", "canal", "nunciature"):
                if game.card_ready(card) and rng.random() < 0.5:
                    game.play_card(card)
            refuse = rng.random() >= 0.1
        else:
            if PERSONAS[strategy]["cards"]:
                for card in ("guerrilla", "canal", "nunciature"):
                    if game.card_ready(card):
                        game.play_card(card)
            picks = choose_actions(game, strategy, rng)
            refuse = True
        game.play_turn(picks, choice_refuse=refuse)
    survived = game.alive and game.turn > NUM_TURNS
    result = {
        "strategy": strategy, "seed": seed, "survived": survived,
        "death_turn": game.death_turn, "death_cause": game.death_cause,
        "final": {"money": game.money, "people": game.people,
                  "army": game.army, "diplo": game.diplo},
        "total": game.total(),
        "cards": dict(game.cards), "card_turns": dict(game.card_turns),
        "defense": game.defense, "trap_prep": game.trap_prep,
        "rescue_used": game.rescue_used,
        "actions": dict(game.action_counts),
    }
    if survived:
        choice = "escape" if game.army >= 40 else "consolidate"
        g, score = game.epilogue(choice)
        result["epilogue"] = {"choice": choice, "grade": g, "score": score}
    return result


def summarize(strategy, games, seed0):
    results = [run_game(strategy, seed0 + i) for i in range(games)]
    survivors = [r for r in results if r["survived"]]
    deaths = [r for r in results if not r["survived"]]
    surv_actions = Counter()
    surv_action_counts = Counter()
    for r in survivors:
        surv_actions.update(r["actions"].keys())
        surv_action_counts.update(r["actions"])
    summary = {
        "strategy": strategy, "games": games,
        "survived": len(survivors),
        "survival_rate": round(len(survivors) / games, 4) if games else 0,
        "death_causes": dict(Counter(r["death_cause"] for r in deaths)),
        "median_death_turn": (statistics.median(
            [r["death_turn"] for r in deaths]) if deaths else None),
        "card_rates": {
            c: round(sum(1 for r in results if r["cards"][c]) / games, 4)
            for c in ("guerrilla", "canal", "nunciature")},
        "card_rates_survivors": {
            c: (round(sum(1 for r in survivors if r["cards"][c])
                      / len(survivors), 4) if survivors else None)
            for c in ("guerrilla", "canal", "nunciature")},
        "actions_in_survivors": sorted(surv_actions.keys()),
        "action_count_in_survivors": len(surv_actions),
        "survivor_action_counts": dict(sorted(surv_action_counts.items())),
        "survivor_total_mean": (round(statistics.mean(
            [r["total"] for r in survivors]), 1) if survivors else None),
        "survivor_total_max": (max(r["total"] for r in survivors)
                               if survivors else None),
        "survivor_final_mean": (
            {k: round(statistics.mean([r["final"][k] for r in survivors]), 1)
             for k in ("money", "people", "army", "diplo")}
            if survivors else None),
        "rescue_rate": round(
            sum(1 for r in results if r["rescue_used"]) / games, 4),
        "epilogue_grades": dict(Counter(
            r["epilogue"]["grade"] for r in survivors)),
    }
    return summary


def main():
    ap = argparse.ArgumentParser(description="第 11 关巴拿马模拟器")
    ap.add_argument("--strategy", default="balanced",
                    choices=list(PERSONAS) + ["random"])
    ap.add_argument("--all", action="store_true", help="跑全部打法")
    ap.add_argument("--games", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json", default=None, help="把汇总写入该 JSON 文件")
    ap.add_argument("--optimal", action="store_true",
                    help="低噪声近最优搜索：6 persona × 噪声 0.15/0.3/0.6 × 1000 局，"
                         "取幸存者最高合计，用于按 85%/70% 定评级线")
    args = ap.parse_args()

    if args.optimal:
        best = None
        best_info = None
        total_games = 0
        for persona in REASONABLE:
            for noise in (0.15, 0.3, 0.6):
                old = PERSONAS[persona]["noise"]
                PERSONAS[persona]["noise"] = noise
                for i in range(1000):
                    r = run_game(persona, 10000 + i)
                    total_games += 1
                    if r["survived"] and (best is None or r["total"] > best):
                        best = r["total"]
                        best_info = {"strategy": persona, "noise": noise,
                                     "seed": 10000 + i, "final": r["final"],
                                     "cards": r["cards"]}
                PERSONAS[persona]["noise"] = old
        hi = round(best * 0.85)
        lo = round(best * 0.70)
        print(json.dumps({"optimal_games": total_games, "optimal_total": best,
                          "best": best_info, "grade_lines": [hi, lo]},
                         ensure_ascii=False, indent=2))
        return

    strategies = (REASONABLE + ["no_cards", "random"]) if args.all \
        else [args.strategy]
    summaries = [summarize(s, args.games, args.seed) for s in strategies]
    reasonable = [s for s in summaries if s["strategy"] in REASONABLE]
    report = {"games_per_strategy": args.games, "seed": args.seed,
              "strategies": summaries}
    if reasonable:
        tot_games = sum(s["games"] for s in reasonable)
        tot_surv = sum(s["survived"] for s in reasonable)
        report["reasonable_aggregate"] = {
            "strategies": REASONABLE, "games": tot_games,
            "survived": tot_surv,
            "survival_rate": round(tot_surv / tot_games, 4),
            "card_rates": {
                c: round(sum(s["card_rates"][c] * s["games"]
                             for s in reasonable) / tot_games, 4)
                for c in ("guerrilla", "canal", "nunciature")},
            "actions_in_survivors": sorted(set().union(
                *[set(s["actions_in_survivors"]) for s in reasonable])),
        }
        report["reasonable_aggregate"]["action_count_in_survivors"] = len(
            report["reasonable_aggregate"]["actions_in_survivors"])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
