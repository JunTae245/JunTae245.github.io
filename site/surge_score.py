# -*- coding: utf-8 -*-
"""하루 +20% 급등 가능성 점수와 근거. 표준 라이브러리만 사용 (GitHub Actions에서 그대로 실행 가능).

입력 cand = {마켓: [[날짜, 거래대금, 종가, 시가, 고가, 저가], ...]}  과거→최근, 마감된 일봉만
      (사이트 data.json 의 cand 행과 같은 순서). warn = 빼고 싶은 마켓 모음(유의 종목 등, 선택).
사용: from surge_score import surge_list;  rows = surge_list(cand)
급등 = 다음 일봉(09시~다음날 09시) 고가가 전날 종가보다 20% 이상 높은 것.
통계 기간: 2017-09-25~2026-12-21. old = 2023년까지, new = 2024년부터. [사례 수, 급등 수, 급등 비율 %]"""
from datetime import date

MIN_VALUE = 1e8      # 마지막 일봉 거래대금 1억 원 이상
MIN_DAYS = 31        # 상장 30일 지난 코인
STABLE = {"KRW-USDT", "KRW-USDC", "KRW-USDS", "KRW-USD1", "KRW-USDE", "KRW-TUSD", "KRW-DAI", "KRW-BUSD"}

BASE = {"old": [134302, 4412, 3.3], "new": [177576, 3290, 1.9]}     # 아무 조건 없을 때
SIGNALS = [   # 키, 쉬운 설명, 통계
    ("chg1", "어제 하루 5% 이상 올랐어요", {"old": [16409, 1705, 10.4], "new": [15553, 909, 5.8]}),
    ("chg7", "최근 7일 동안 15% 이상 올랐어요", {"old": [17375, 1739, 10.0], "new": [13319, 759, 5.7]}),
    ("vr", "거래대금이 평소(20일 평균)의 2배 이상이에요", {"old": [16967, 1345, 7.9], "new": [18852, 1013, 5.4]}),
    ("wick", "장중에 크게 튀었다 내려온 흔적(윗꼬리 5% 이상)이 있어요", {"old": [19678, 1689, 8.6], "new": [18996, 1011, 5.3]}),
    ("mkt", "그날 급등한 코인이 시장의 5% 이상으로 많았어요", {"old": [27723, 2410, 8.7], "new": [12766, 629, 4.9]}),
    ("big2", "최근 30일 안에 하루 20% 급등이 2번 이상 있었어요", {"old": [30510, 2475, 8.1], "new": [23324, 1031, 4.4]}),
    ("range", "하루 가격 출렁임이 평균 10%를 넘어요", {"old": [43007, 2997, 7.0], "new": [29190, 1254, 4.3]}),
    ("v5", "최근 5일 거래대금이 그 전 20일의 2배 이상이에요", {"old": [21610, 1371, 6.3], "new": [25373, 1062, 4.2]}),
    ("big1", "최근 30일 안에 하루 20% 급등한 적이 있어요", {"old": [59091, 3372, 5.7], "new": [57944, 1920, 3.3]}),
]
# 켜진 신호 수별 결과. dn15 = 다음 날 장중 -15% 이하로 떨어진 비율(%), avg = 다음 날 종가 평균(%) (둘 다 2024년부터)
BY_COUNT = {
    0: {"old": [47308, 313, 0.7], "new": [84196, 581, 0.7], "dn15": 0.9, "avg": -0.2},
    1: {"old": [25609, 344, 1.3], "new": [37888, 509, 1.3], "dn15": 0.9, "avg": -0.1},
    2: {"old": [17853, 415, 2.3], "new": [21987, 489, 2.2], "dn15": 1.3, "avg": 0.0},
    3: {"old": [16236, 588, 3.6], "new": [16668, 513, 3.1], "dn15": 1.4, "avg": 0.0},
    4: {"old": [11124, 699, 6.3], "new": [8138, 390, 4.8], "dn15": 2.1, "avg": -0.1},
    5: {"old": [7050, 596, 8.5], "new": [4271, 299, 7.0], "dn15": 3.3, "avg": -0.3},
    6: {"old": [4353, 558, 12.8], "new": [2387, 226, 9.5], "dn15": 6.3, "avg": -0.8},
    7: {"old": [2483, 373, 15.0], "new": [1267, 151, 11.9], "dn15": 11.0, "avg": -1.3},
    8: {"old": [1472, 304, 20.7], "new": [613, 94, 15.3], "dn15": 18.6, "avg": -2.4},
    9: {"old": [814, 222, 27.3], "new": [161, 38, 23.6], "dn15": 30.4, "avg": -4.3},
}


def _values(rows):
    """마지막 일봉 기준 지표. 거래 없는 날이 끼어 있으면 그 지표는 None(신호 꺼짐)."""
    last = date.fromisoformat(rows[-1][0][:10]).toordinal()
    by = {last - date.fromisoformat(r[0][:10]).toordinal(): r for r in rows}   # 0=마지막 날, 1=하루 전 ...
    V, C, O, H, L = 1, 2, 3, 4, 5
    g = lambda i, k: by[i][k] if i in by else None

    def mean(xs):
        xs = list(xs)
        return sum(xs) / len(xs) if xs and None not in xs else None

    def div(a, b): return a / b if a is not None and b else None
    rng = [div(g(i, H) - g(i, L), g(i + 1, C)) if i in by else None for i in range(20)]
    c0, c1, c7 = g(0, C), g(1, C), g(7, C)
    big = sum(1 for i in range(30) if i in by and g(i + 1, C) and g(i, H) / g(i + 1, C) - 1 >= .20)
    return {"range": mean(rng), "big": big,
            "vr": div(g(0, V), mean(g(i, V) for i in range(1, 21))),
            "v5": div(mean(g(i, V) for i in range(5)), mean(g(i, V) for i in range(5, 25))),
            "chg1": c0 / c1 - 1 if c1 else None, "chg7": c0 / c7 - 1 if c7 else None,
            "hi1": g(0, H) / c1 - 1 if c1 else None,
            "wick": (g(0, H) - max(g(0, O), c0)) / c1 if c1 else None}


def surge_list(cand, warn=()):
    """점수 높은 순 목록. 각 항목: m, n(켜진 신호 수 0~9), sig(켜진 신호 키), why(쉬운 설명), val(지표 값), stat(BY_COUNT[n])."""
    day = max(r[-1][0] for r in cand.values() if r)      # 가장 최근 마감 일봉
    val = {m: _values(r) for m, r in cand.items() if r and m not in STABLE and r[-1][0] == day and r[-1][1] >= MIN_VALUE}
    his = [v["hi1"] for v in val.values()]
    mkt = sum(1 for h in his if h is not None and h >= .20) / len(his) if his else 0
    out = []
    for m, v in val.items():
        if len(cand[m]) < MIN_DAYS or m in warn:
            continue
        ge = lambda k, t: v[k] is not None and v[k] >= t
        on = {"range": v["range"] is not None and v["range"] > .10, "big1": v["big"] >= 1, "big2": v["big"] >= 2,
              "vr": ge("vr", 2), "v5": ge("v5", 2), "chg1": ge("chg1", .05), "chg7": ge("chg7", .15),
              "wick": ge("wick", .05), "mkt": mkt >= .05}
        sig = [k for k, _, _ in SIGNALS if on[k]]
        why = [t for k, t, _ in SIGNALS if on[k] and not (k == "big1" and on["big2"])]
        out.append({"m": m, "n": len(sig), "sig": sig, "why": why, "stat": BY_COUNT[len(sig)],
                    "val": {k: (round(x, 4) if isinstance(x, float) else x) for k, x in dict(v, mkt=mkt).items()}})
    out.sort(key=lambda x: (-x["n"], -(x["val"]["range"] or 0)))    # 같은 개수면 더 출렁이는 코인 먼저
    return out
