#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《向美国复仇》第 13 关：阿富汗 2001–2002（噩梦难度，额外关）平衡模拟器。

规则口径与网页原型 prototype/level13-afghanistan/index.html 保持一致
（同一套行动表、事件表、三张牌、绝境求生、尾声）。改数值时两边一起改，
并重跑 run_all。

- T1 = 2000-01-01（塔利班巩固政权、开始备战），10 天/回合，共 109 回合。
  T36 含 2000-12-19 联合国制裁，T43 含 2001-03 巴米扬大佛被毁，
  T62 含 2001-09-09 马苏德遇刺与 2001-09-11 九一一事件，
  T63 含 2001-09-20 美方最后通牒，T65 含 2001-10-07 美军入侵，
  T69 含 2001-11-13 喀布尔陷落，T71 含 2001-12-06 托拉博拉战役，
  T73 含 2001-12-22 过渡政府成立，T80 含 2002-03-02 蟒蛇行动，
  T90 含 2002-06-11 支尔格大会，T109 为 2002-12-16–25，
  活过 T109 即到 2002-12-31。
- 开局：金钱 25 / 民心 45 / 军事 40 / 外交 15，喀布尔防线 1/5。
- 每回合内政 + 军事 + 外交各选 1 个行动；卡牌不占行动点。
- 赢：活到 T109，统治者没被捕、没被推翻，首都没完全陷落。
- 输：金钱 <0、民心 <=0、军事 <0、外交 <0、T63 接受最后通牒、
  T65 没拿到退入山区牌美军入侵即摧毁指挥部、T71 既无部落联盟
  又无托拉博拉陷阱被堵在山外被捕、战役事件中军事过低导致防线崩溃。
- 绝境求生：一局一次，T109 禁用，只救金钱/民心崩盘（同前几关口径）。
- 尾声 T110-T113「山地伏击俘获美军巡逻队」：一次决断，军事定伏击规模，
  外交定能不能保住成果；部落公开庇护是尾声加分，不是赢的必要条件。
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

NUM_TURNS = 109
START_DATE = date(2000, 1, 1)
INITIAL = {"money": 25, "people": 45, "army": 40, "diplo": 15}
DEFENSE_START = 1
DEFENSE_MAX = 5

# ---------------------------------------------------------------- 行动表
# fx 顺序：money, people, army, diplo
ACTIONS = {
    "internal": [
        {"id": "tax",        "name": "商队税与集市税",     "fx": (8, -1, 0, 0)},
        {"id": "relief",     "name": "赈济灾民与分发粮食", "fx": (-6, 7, 0, 0)},
        {"id": "mobilize",   "name": "动员塔利班与民兵",   "fx": (-4, 3, 1, 0)},
        {"id": "ration",     "name": "囤积粮食与弹药",     "fx": (-4, 2, 1, 0)},
        {"id": "radio",      "name": "地下电台与部落网络", "fx": (-3, 2, 0, 1)},
    ],
    "military": [
        {"id": "drill",       "name": "操练部队",           "fx": (-3, 0, 3, 0)},
        {"id": "fortify",     "name": "加固喀布尔防线",     "fx": (-5, 1, 2, 0)},
        {"id": "disperse",    "name": "化整为零部署",       "fx": (-4, 1, 3, 0)},
        {"id": "patrol",      "name": "巡逻山区通道",       "fx": (-3, 2, 3, 0)},
        {"id": "ambush",      "name": "布设山地伏击",       "fx": (-3, 0, 1, 0)},
        {"id": "night_drill", "name": "山区民兵夜训",       "fx": (-4, 1, 2, 0)},
    ],
    "diplo": [
        {"id": "contact_tribes", "name": "联络部落长老",    "fx": (-3, 0, 1, 3)},
        {"id": "un",          "name": "向联合国申诉",       "fx": (-4, 0, 2, 2)},
        {"id": "negotiate",   "name": "与美方试探谈判",     "fx": (2, -1, 0, 3)},
        {"id": "neighbors",   "name": "联络邻国与巴基斯坦", "fx": (-2, 3, 0, 2)},
        {"id": "intel",       "name": "情报网与假情报",     "fx": (-3, 0, 1, 2)},
        {"id": "jirga_appeal", "name": "向支尔格大会申诉",  "fx": (-2, 2, 0, 1)},
    ],
}
ACTION_BY_ID = {a["id"]: a for cat in ACTIONS.values() for a in cat}
ACTION_CATEGORY = {a["id"]: cat for cat, acts in ACTIONS.items() for a in acts}


# ---------------------------------------------------------------- 行动随回合变化
# （复制第 1 关 v2.8 的结构：一个回合窗口常量块 + 三个函数
# action_unlocked / action_display_name / effective_fx。
# 第 1 章 T1–19 冻结，一字不动；尾声 T110–T113 不动；三张牌的前置、
# 窗口、代价、效果一字不动；开局四项、战争消耗、行动基础成本、
# 绝境求生规则一字不动。本节只改：新增行动 2 个、上锁窗口 1 个、
# 效果变化 3 个（每个窗口只改一个数字，只记差额）、改名 3 个。
# 不做腐烂规则：防线是本关唯一的 0–5 子进度，但它只在 T71 之前
# 决定隐藏牌能否打出（防线 ≤3），T71 之后不再决定任何结算；
# 入侵后的腐烂没有结算意义，入侵前的腐烂会直接冲淡“死守喀布尔
# vs 留山地退路”的互斥选择，所以不做。）
#
# 分章（设计稿史实锚点）：1章 T1–19 冻结；2章 T20–35；3章 T36–54；
# 4章 T55–64；5章 T65–79；6章 T80–109。每章 ≥8 回合。
CHAPTERS = [
    (1, 1, 19, "巩固政权与大旱之前"),
    (2, 20, 35, "北方联盟反攻与联合国制裁"),
    (3, 36, 54, "制裁与巴米扬"),
    (4, 55, 64, "前线拉锯与九一一"),
    (5, 65, 79, "入侵与托拉博拉"),
    (6, 80, 109, "蟒蛇行动与收尾"),
]

# 第一层：新增行动（各带回合窗口 + 状态门槛）。
# night_drill「山区民兵夜训」（军事，T36–54，军事 <70 才出现）：
#   史实：制裁与巴米扬时期，部落民兵夜间操练躲避侦察。
#   严格弱于「化整为零部署」（同为 −4 金/+1 民心，军事 +2 而不是 +3）。
# jirga_appeal「向支尔格大会申诉」（外交，T80–109，外交 <90 才出现）：
#   史实：蟒蛇行动后向支尔格大会与邻国使节申诉清剿误伤。
#   严格弱于「联络邻国与巴基斯坦」（同为 −2 金，民心 +2 而不是 +3，
#   外交 +1 而不是 +2）。
NIGHT_DRILL_WINDOW = (36, 54)
JIRGA_APPEAL_WINDOW = (80, 109)

# 第一层：上锁窗口（只 1 个，5 回合）。
# drill「操练部队」在 T73–77 上锁：过渡政府成立后整编，
# 常规操练暂停；T78 之后恢复。T55–T71 之间不锁任何牌前置行动；
# 军事列每回合至少留 4 个可选（加固/化整为零/巡逻/布设伏击）。
DRILL_LOCK_WINDOW = (73, 77)

# 第二层：效果变化（每个行动每个窗口只改一个数字，只记差额）。
# (窗口起, 窗口止, fx 下标, 差额)；fx 顺序：金钱/民心/军事/外交。
# disperse：T65–79 军事 +3→+2（差额 −1）：入侵后美军空中打击，
#   游击部署点暴露。
# patrol：T80–109 军事 +3→+2（差额 −1）：蟒蛇行动后美军清剿，
#   山区巡逻受压。
# relief：T36–54 民心 +7→+6（差额 −1）：制裁下粮食短缺，赈济线收紧。
# 注意：三个变化都不动金钱、不动外交 upkeep，不锁牌前置行动。
EFFECT_DELTAS = {
    "disperse": (65, 79, 2, -1),
    "patrol": (80, 109, 2, -1),
    "relief": (36, 54, 1, -1),
}

# 第三层：改名（名改了，数值一定也变了；窗口之外恢复原名）。
# 每个窗口 ≤2 个，全关累计 3 个。
RENAME_WINDOWS = {
    "disperse": (65, 79, "化整为零躲避空袭"),
    "patrol": (80, 109, "清剿期的山区巡逻"),
    "relief": (36, 54, "制裁下的赈济"),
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
    if action_id == "jirga_appeal":
        if not (JIRGA_APPEAL_WINDOW[0] <= turn <= JIRGA_APPEAL_WINDOW[1]):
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
    (0.15, "drought",      (-6, -2, 0, 0)),
    (0.25, "sanctions",    (-4, -2, 0, 0)),
    (0.32, "donations",    (5, 1, 0, 0)),
    (0.39, "volunteers",   (0, 1, 3, 0)),
    (0.47, "defection",    (0, -2, -4, 0)),
]

CARD_NAMES = {
    "retreat": "退入山区（希望牌）",
    "tribal": "部落联盟",
    "tora_bora": "托拉博拉陷阱（隐藏牌）",
}


def turn_date(turn):
    return START_DATE + timedelta(days=(turn - 1) * 10)


def upkeep(turn):
    """每回合消耗。噩梦难度：109 回合里任何 ±1/回合的消耗都会被放大
    到 ±109。外交消耗用奇偶回合取半档：基础 1.5 档、T44 起 2.5 档、
    入侵后（T65 起）3 档，才能让外交终局落在 40–60 而不是封顶
    或崩盘（第 11 关的教训：外交 −1 档终局均值 97 封顶）。"""
    if turn >= 65:
        return (-3, -2, -2, -3 if turn % 2 == 0 else -2)
    if turn >= 44:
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
        self.cards = {"retreat": False, "tribal": False, "tora_bora": False}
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
        if card == "retreat":
            # 内政动员成功 2 次 + 民心 >=50 + 拒绝一次美方最后通牒
            return (self.mobilize_count >= 2
                    and self.people >= 50 and self.refused_offer)
        if card == "tribal":
            # 已有退入山区 + 外交联络部落 >=2 次
            # + 金钱足够买礼物和给养 + 民心 >=50
            return (self.cards["retreat"] and self.contacts >= 2
                    and self.money >= 40 and self.people >= 50)
        if card == "tora_bora":
            # 隐藏牌：已有部落联盟 + 提前布设山地伏击 >=3 次
            # （该行动无即时回报）+ 故意不把喀布尔防线守到死（防线 <=3）
            # + 最晚在 T71 托拉博拉结算前的行动阶段打出
            return (self.cards["tribal"] and self.trap_prep >= 3
                    and self.defense <= 3 and self.turn <= 71
                    and not self.encircled)
        return False

    def play_card(self, card):
        if not self.card_ready(card):
            return False
        self.cards[card] = True
        self.card_turns[card] = self.turn
        if card == "retreat":
            # 部队退入山区，游击战开始；美军补给线受威胁
            self.apply((-8, 15, 20, 0))
        elif card == "tribal":
            # 部落长老加入：买礼物和给养花了一大笔
            self.apply((-12, 0, 20, 5))
        elif card == "tora_bora":
            # 伏击圈备好，喀布尔不再是唯一退路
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
            if self.cards["retreat"]:
                fx[2] += 2
            self.apply(tuple(fx))
            return "ok"
        self.apply(bad_fx)
        return "bad"

    def event(self, choice_refuse=True):
        """回合事件，在行动结算之后触发。返回事件 id 或 None。"""
        t = self.turn
        if t == 1:
            # 2000 年 1 月：塔利班巩固政权，美方施压升级
            self.apply((0, -2, 2, -2))
            return "consolidation"
        if t == 12:
            # 2000 年春：大旱，灾民遍野
            self.apply((-3, -3, 0, 0))
            return "drought"
        if t == 20:
            # 2000 年 7 月：北方联盟在潘杰希尔一带反攻
            r = self.battle("north_offensive", 45, 35, (0, 3, -2, 0),
                            (0, -2, -5, 0), (0, -5, -8, 0), floor=22)
            return "north_offensive_" + r
        if t == 30:
            # 2000 年秋：干旱加剧，粮价飞涨
            self.apply((-4, -3, 0, 0))
            return "drought_worsens"
        if t == 36:
            # 2000 年 12 月 19 日：联合国安理会制裁塔利班
            self.apply((-4, -2, 0, -2))
            return "un_sanctions"
        if t == 43:
            # 2001 年 3 月：巴米扬大佛被毁，国际谴责
            self.apply((0, -4, 0, -3))
            return "bamiyan"
        if t == 55:
            # 2001 年夏：北方联盟与塔利班在前线拉锯
            r = self.battle("front_stalemate", 48, 38, (0, 3, -2, 0),
                            (0, -2, -5, 0), (0, -5, -8, 0), floor=25)
            return "front_stalemate_" + r
        if t == 62:
            # 2001 年 9 月 9 日马苏德遇刺，9 月 11 日九一一事件
            self.apply((0, -4, -2, -3))
            return "nine_eleven"
        if t == 63:
            # 2001 年 9 月 20 日：美方最后通牒——交出本·拉登，否则开战。
            # 拒绝是退入山区牌的前提。
            if choice_refuse:
                self.refused_offer = True
                self.apply((0, 3, 0, -2))
                return "refuse_offer"
            self.die("surrendered")
            return "surrendered"
        if t == 65:
            # 2001 年 10 月 7 日：美军入侵。
            # 没退入山区，指挥部在第一波空袭里就被端掉。
            if not self.cards["retreat"]:
                self.die("invaded")
                return "invaded"
            r = self.battle("invasion", 59, 44, (0, 4, -2, 0),
                            (0, -2, -5, 0), (0, -6, -8, 0), floor=30)
            return "invasion_" + r
        if t == 69:
            # 2001 年 11 月 13 日：喀布尔陷落
            r = self.battle("kabul_falls", 60, 48, (0, 3, -3, 0),
                            (0, -3, -6, 0), (0, -6, -9, 0), floor=28)
            return "kabul_falls_" + r
        if t == 71:
            # 2001 年 12 月 6 日：托拉博拉战役。美军进山围剿，
            # 陷阱或部落联盟能守住，否则被堵在山外被捕。
            if self.cards["tora_bora"]:
                if self.army < 20:
                    self.encircled = True
                    self.die("trap_failed")
                    return "trap_failed"
                self.apply((4, 8, -4, 5))
                return "tora_bora_safe"
            if self.cards["tribal"]:
                self.apply((0, 5, -5, 0))
                return "tribal_holds"
            self.encircled = True
            self.die("captured")
            return "captured"
        if t == 73:
            # 2001 年 12 月 22 日：过渡政府成立（卡尔扎伊）
            if self.diplo >= 45:
                self.apply((3, 2, 0, 2))
                return "interim_good"
            self.apply((0, -2, 0, -3))
            return "interim_hard"
        if t == 80:
            # 2002 年 3 月 2 日：蟒蛇行动，美军清剿沙希科特山谷
            r = self.battle("anaconda", 62, 50, (0, 3, -3, 0),
                            (0, -3, -6, 0), (0, -6, -9, 0), floor=30)
            return "anaconda_" + r
        if t == 90:
            # 2002 年 6 月 11 日：支尔格大会
            if self.people < 20 and self.money < 5:
                self.die("unrest")
                return "unrest"
            self.apply((0, -4, 0, -3))
            return "loya_jirga"
        if t == 100:
            # 2002 年秋：美军增兵清剿山区
            r = self.battle("sweep", 60, 48, (0, 3, -3, 0),
                            (0, -3, -6, 0), (0, -6, -9, 0), floor=30)
            return "sweep_" + r
        if t == 109:
            # 美军最后清剿
            r = self.battle("final_push", 62, 50, (0, 3, -3, 0),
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
            elif aid == "ambush":
                self.trap_prep += 1
            elif aid == "contact_tribes":
                self.contacts += 1
            elif aid == "patrol":
                if self.rng.random() < 0.25:
                    self.apply((0, 0, -5, 0))  # 巡逻队遇上美军伏击
                elif self.cards["retreat"]:
                    self.apply((2, 0, 0, 0))   # 游击队在，巡逻缴获更多
            elif aid == "negotiate":
                if self.rng.random() < 0.20:
                    self.apply((0, 0, 0, -4))  # 谈判谈崩
        # 卡牌持续效果
        if self.cards["retreat"] and self.turn % 4 == 0:
            if self.rng.random() < 0.7:
                self.apply((0, 1, 2, 0))       # 每回合可能有新游击队员加入
        if self.cards["tribal"] and self.turn % 6 == 0:
            self.apply((-1, 0, 2, 0))          # 部落联盟续供（要分给养）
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
    def epilogue(self, choice="ambush"):
        """T110-T113 山地伏击俘获美军巡逻队：一次决断。返回 (评级, 尾声分)。
        部落公开庇护是尾声加分：民心 >=50 且外交 >=45 时 +5。"""
        if choice == "consolidate":
            return ("全身而退", 0)
        # 军事定伏击规模（本关军事分布：开局 40 + 退入山区 +20
        # + 部落联盟 +20，阈值与第 9/11 关同口径 90/70/50）
        if self.army >= 90:
            scale = 3
        elif self.army >= 70:
            scale = 2
        elif self.army >= 50:
            scale = 1
        else:
            scale = 0
        # 外交定能不能保住成果。阈值按幸存者外交分布校准
        # （幸存者外交中位约 17、上四分位约 25）：沿用第 9/11 关
        # 的 45/25 会让七成幸存者“到手又丢了”，尾声失去区分度。
        if scale == 0:
            return ("空手而归", 0)
        if self.diplo >= 30:
            kept = scale
        elif self.diplo >= 15:
            kept = max(1, scale - 1)
        else:
            return ("到手又丢了", 0)
        score = kept * 5
        if self.people >= 50 and self.diplo >= 30:
            score += 5
            grade = {3: "俘获整支巡逻队，部落公开庇护",
                     2: "俘获大部巡逻队，部落公开庇护",
                     1: "俘获一小队，部落公开庇护"}[kept]
            return (grade, score)
        grade = {3: "俘获整支巡逻队", 2: "俘获大部巡逻队",
                 1: "俘获一小队"}[kept]
        return (grade, score)


def grade(total, money, people, army, diplo, lines=(339, 279)):
    """评级线按系列方法定：补丁 1，束搜索最优 399 的 85%/70%
    向下取整 = 339/279。短板只降一档。"""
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
    #               money people army diplo 噪声  抢牌  防线目标 伏击
    "balanced":       dict(w=(1.0, 1.1, 1.0, 0.9), noise=2.0, cards=True,  defense_target=3, trap=True),
    "mountain_first": dict(w=(0.95, 1.15, 1.05, 0.9), noise=1.7, cards=True,  defense_target=3, trap=True),
    "fortress":       dict(w=(1.05, 1.0, 1.0, 0.8), noise=2.1, cards=True,  defense_target=5, trap=False),
    "diplo_first":    dict(w=(1.1, 1.05, 0.85, 1.0), noise=2.3, cards=True,  defense_target=3, trap=False),
    "people_first":   dict(w=(1.05, 1.2, 0.9, 0.85), noise=2.1, cards=True,  defense_target=3, trap=True),
    "army_rush":      dict(w=(1.0, 1.05, 1.2, 0.8), noise=2.2, cards=True,  defense_target=4, trap=False),
    "no_cards":       dict(w=(1.0, 1.1, 1.0, 0.9), noise=2.0, cards=False, defense_target=3, trap=False),
}
REASONABLE = ["balanced", "mountain_first", "fortress",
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
            # 战略加成：牌链、防线、山地伏击
            if cfg["cards"] and game.turn <= 71:
                if a["id"] == "mobilize" and game.mobilize_count < 2:
                    score += 12
                if a["id"] == "contact_tribes" and game.contacts < 2:
                    score += 12
            if a["id"] == "fortify":
                if game.defense < cfg["defense_target"] and game.turn < 71:
                    score += 10 if game.turn > 30 else 5
                elif game.defense >= cfg["defense_target"]:
                    score -= 8
            if a["id"] == "ambush":
                if cfg["trap"] and game.trap_prep < 3 and 10 <= game.turn < 71:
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
            for card in ("retreat", "tribal", "tora_bora"):
                if game.card_ready(card) and rng.random() < 0.5:
                    game.play_card(card)
            refuse = rng.random() >= 0.1
        else:
            if PERSONAS[strategy]["cards"]:
                for card in ("retreat", "tribal", "tora_bora"):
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
        choice = "ambush" if game.army >= 40 else "consolidate"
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
            for c in ("retreat", "tribal", "tora_bora")},
        "card_rates_survivors": {
            c: (round(sum(1 for r in survivors if r["cards"][c])
                      / len(survivors), 4) if survivors else None)
            for c in ("retreat", "tribal", "tora_bora")},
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
    ap = argparse.ArgumentParser(description="第 13 关阿富汗模拟器")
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
                for c in ("retreat", "tribal", "tora_bora")},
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
