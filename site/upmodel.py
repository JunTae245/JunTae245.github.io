#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""'오늘의 후보' 오를 확률 모델 (12/22, 사용자 요청: 후보 목적 = 오를 가능성이 높은 코인).
업비트 2017~2026 일봉 전체로 학습: 같은 날 다른 코인들보다 다음 날(오전 9시 시가 → 다음 날 9시) 더 오를지.
2017~2023 으로 학습하고 2024~ 로 검증했을 때 상위 15개가 다음 날 오른 비율 46.8% (전체 43.8%, 예전 점수 41.5%),
다음 날 -10% 급락 2.7% (예전 점수 6.7%). 배포용 모델은 같은 설정으로 전체 기간을 학습.
필요: pandas, numpy, scikit-learn==1.10.0 (워크플로에서 설치)."""
import os, pickle
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "upmodel.pkl")
MIN_VALUE = 5e8
F = ['vr', 'v5', 'vup5', 'dry', 'chg1', 'chg3', 'chg7', 'chg30', 'hi30', 'hi90', 'lo30', 'ma20', 'ma60', 'vol20',
     'squeeze', 'pos', 'was', 'ratio', 'r5', 'rkup', 'streak', 'lv']
FR = [f + '_r' for f in F] + F
# 2024~ 검증에서 모델 값 구간별 실제 다음 날 오른 비율 (화면 표시용)
BINS = [(.0, .40, 37.5), (.40, .45, 42.4), (.45, .50, 44.4), (.50, .55, 45.1), (.55, .60, 45.3), (.60, 1.01, 49.0)]


def one(g):
    """한 코인의 일봉(date, open, high, low, close, value) → 그날 마감 때 알 수 있는 지표."""
    g = g.set_index("date").asfreq("D")
    g["market"] = g.market.ffill()
    o, h, l, c, v = g.open, g.high, g.low, g.close, g.value
    ma = lambda s, n: s.rolling(n).mean()
    g["vr"] = v / ma(v, 20).shift(1)
    g["v5"] = ma(v, 5) / ma(v, 20).shift(5)
    g["vup5"] = (v > v.shift(1)).rolling(5).sum()
    g["dry"] = ma(v, 5).shift(1) / ma(v, 60).shift(1)
    g["chg1"], g["chg3"], g["chg7"], g["chg30"] = (c / c.shift(n) - 1 for n in (1, 3, 7, 30))
    g["hi30"] = c / h.rolling(30).max().shift(1) - 1
    g["hi90"] = c / h.rolling(90, min_periods=60).max().shift(1) - 1
    g["lo30"] = c / l.rolling(30).min().shift(1) - 1
    g["ma20"], g["ma60"] = c / ma(c, 20) - 1, c / ma(c, 60) - 1
    r = (h - l) / c.shift(1)
    g["vol20"] = ma(r, 20)
    g["squeeze"] = ma(r, 5).shift(1) / ma(r, 30).shift(1)
    g["pos"] = ((c - l) / (h - l)).where(h > l)
    g["was"] = (c / c.shift(1) - 1 >= .15).astype(float).rolling(30).sum().shift(1)
    g["ratio"] = v / v.rolling(7).mean().shift(1)
    g["r5"] = ma(v, 5) / ma(v, 20).shift(5)
    inc = (v > v.shift(1)).astype(int)
    g["streak"] = inc.groupby((inc != inc.shift()).cumsum()).cumsum() * inc
    g["lv"] = np.log10(v.where(v > 0))
    return g[g.close.notna()].reset_index()


def frame(d):
    """d = DataFrame(market, date, open, high, low, close, value) → 지표 표 (rkup 포함)."""
    d = d.sort_values(["market", "date"])
    x = pd.concat([one(g) for _, g in d.groupby("market", sort=False)], ignore_index=True)
    x["rk"] = x.groupby("date").value.rank(ascending=False)
    x["rkup"] = x.groupby("market").rk.shift(1) - x.rk
    return x


def add_rel(x):
    for f in F:
        x[f + "_r"] = x.groupby("date")[f].rank(pct=True)
    return x


def up_rate(p):
    for a, b, r in BINS:
        if a <= p < b:
            return r
    return None


def predict(cand, live=None, use_live=True):
    """cand = {m: [[날짜, 거래대금, 종가, 시가, 고가, 저가], ...]}; live = 진행 중인 오늘 캔들.
    오늘 캔들(진행 중)을 그날 값으로 보고 계산 → {m: 모델 값(0~1)}"""
    m = pickle.load(open(MODEL, "rb"))
    rows = []
    for mk, rs in cand.items():
        rr = list(rs[-130:])
        if use_live and live and mk in live and (not rr or live[mk][0] > rr[-1][0]):
            rr.append(live[mk])
        for r in rr:
            rows.append((mk, r[0], r[3], r[4], r[5], r[2], r[1]))
    d = pd.DataFrame(rows, columns=["market", "date", "open", "high", "low", "close", "value"])
    d["date"] = pd.to_datetime(d.date)
    x = frame(d)
    last = x.date.max()
    x = x[(x.date == last) & (x.value >= MIN_VALUE)].copy()
    if len(x) < 20:
        return {}, None
    x = add_rel(x)
    p = m.predict_proba(x[FR])[:, 1]
    return dict(zip(x.market, p.round(4))), str(last.date())


# ---------- 12/22 밤: 사용자 요청으로 목표 변경 → 다음 날 장중 +20% 급등 확률 ----------
MODEL20 = os.path.join(HERE, "upmodel20.pkl")
# 사용자 요청 12/22: 시가총액이 엄청 큰 코인은 추천에서 뺌 (대략 세계 시총 20위 안, 업비트 상장분)
BIG = {"KRW-" + c for c in "BTC ETH XRP SOL DOGE ADA TRX BCH LINK XLM SUI AVAX HBAR SHIB DOT UNI NEAR APT ETC".split()}
STABLE = {"KRW-USDT", "KRW-USDC", "KRW-USDS", "KRW-USD1", "KRW-USDE", "KRW-TUSD", "KRW-DAI", "KRW-BUSD"}
# 2024~ 검증: 모델 값 구간별 실제 다음 날 급락(-15%) 비율 (급등 확률은 모델 값 그대로가 잘 맞음)
DN20 = [(.0, .02, .9), (.02, .05, 1.7), (.05, .10, 3.4), (.10, .15, 7.3), (.15, .20, 10.2), (.20, .30, 24.0), (.30, 1.01, 32.2)]


def dn_rate(p):
    return next((r for a, b, r in DN20 if a <= p < b), None)


def predict20(cand, live=None):
    """live 를 주면 진행 중인 오늘 일봉(아침 8시 50분쯤엔 거의 끝남)을 마지막 줄로 붙여서 계산. 안 주면 마감된 일봉으로 다음 일봉(9시~다음 날 9시) 고가가 오늘 종가보다 +20% 이상일 확률. → {m: 확률}"""
    pk = pickle.load(open(MODEL20, "rb"))
    m, FX = pk["m"], pk["FX"]
    rows = []
    for mk, rs in cand.items():
        rs = list(rs[-130:])
        if live and mk in live and (not rs or live[mk][0] > rs[-1][0]):
            rs.append(live[mk])
        for r in rs:
            rows.append((mk, r[0], r[3], r[4], r[5], r[2], r[1]))
    d = pd.DataFrame(rows, columns=["market", "date", "open", "high", "low", "close", "value"])
    d["date"] = pd.to_datetime(d.date)
    x = frame(d)
    g = x.groupby("market")
    x["dayhi"] = x.high / g.close.shift(1) - 1
    x["age"] = g.cumcount()
    last = x.date.max()
    base = x[(x.value >= 1e8) & (x.date == last)]
    x = x[(x.date == last) & (x.value >= 1e8) & ~x.market.isin(STABLE)].copy()
    b = x.set_index("market")
    btc = d[d.market == "KRW-BTC"].sort_values("date").close.values
    x["mkt_surge"] = (base.dayhi >= .2).mean()
    x["mkt_chg"] = base.chg1.median()
    x["btc7"] = btc[-1] / btc[-8] - 1 if len(btc) > 8 else np.nan
    x["btc_ma50"] = btc[-1] / btc[-50:].mean() - 1 if len(btc) >= 50 else np.nan
    x = add_rel(x)
    p = m.predict_proba(x[FX])[:, 1]
    return {k: float(v) for k, v in zip(x.market, p.round(4))}, str(last.date())
