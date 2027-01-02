# -*- coding: utf-8 -*-
"""'오늘의 후보' 채점과 학습 데이터.
매일 오후 5시가 지나면 그날 확정 후보(오전 8시 확정)가 오전 8시 → 오후 5시에 올랐는지(맞춤) 내렸는지(못 맞춤) 채점하고,
같은 시간 전체 코인의 결과와 점수 구성요소도 함께 site/learn_db.json 에 쌓습니다.
쌓인 데이터에서 '어떤 요소가 높은 코인이 실제로 시장보다 잘 올랐나'를 보고 후보 점수 비중을 조금씩 조정합니다."""
import json, os, statistics
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "learn_db.json")
KEEP = 180          # 학습 데이터 보관 일수
MIN_DAYS = 5        # 이만큼 쌓이기 전에는 비중을 바꾸지 않음
FULL_DAYS = 30      # 이만큼 쌓이면 조정 폭이 최대
COMP = ("vol", "d5", "hour", "rank", "streak", "price", "news")
NAMES = {"vol": "오늘 거래대금(평소 대비)", "d5": "최근 5일 거래 흐름", "hour": "최근 1시간 몰림", "rank": "거래대금 순위 상승",
         "streak": "연속 거래 증가", "price": "가격 흐름", "news": "뉴스"}


def _load():
    try:
        return json.load(open(DB, encoding="utf-8"))
    except Exception:
        return {"days": {}}


def _ts(d, h):
    """hc 캔들 시각(KST 시각을 UTC 로 취급한 초)."""
    y, mo, dd = map(int, d.split("-"))
    return int(datetime(y, mo, dd, h, tzinfo=timezone.utc).timestamp())


def _ret(rows, t8, t17):
    o = c = None
    for r in rows or []:
        if r[0] == t8: o = r[3]          # 오전 8시 시가
        if r[0] == t17: c = r[2]         # 오후 4시 캔들 종가 = 오후 5시 가격
    return c / o - 1 if o and c else None


def evaluate(fin, hc, top=15):
    """fin = 확정 후보 상태. 채점이 끝나면 True (오후 5시 가격이 아직 없으면 False)."""
    d = fin["d"]
    t8, t17 = _ts(d, 8), _ts(d, 16)   # 사용자 요청(12/22): 오후 5시로 당김
    if _ret(hc.get("KRW-BTC", {}).get("h1"), t8, t17) is None:
        return False
    feats = fin.get("feats") or {}
    rets = {}
    for m in (feats or hc):
        r = _ret(hc.get(m, {}).get("h1"), t8, t17)
        if r is not None: rets[m] = r
    if not rets: return False
    mkt = statistics.mean(rets.values())
    picks = []
    for i, p in enumerate(fin["picks"][:top], 1):
        r = _ret(hc.get(p["m"], {}).get("h1"), t8, t17)
        picks.append([p["m"], p["name"], i, None if r is None else round(r, 4), feats.get(p["m"])])
    db = _load()
    db["days"][d] = {"mkt": round(mkt, 4), "picks": picks,
                     "rows": [[round(rets[m], 4)] + feats[m] for m in rets if m in feats]}
    db["days"] = dict(sorted(db["days"].items())[-KEEP:])
    json.dump(db, open(DB, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return True


def _effects(db):
    """요소별: 그 요소가 높은 코인(상위 1/3)과 낮은 코인(하위 1/3)의 '시장 대비 초과 수익' 차이."""
    rows = [(r[0] - v["mkt"], r[1:]) for v in db["days"].values() for r in v.get("rows", [])]
    eff = {}
    for k, name in enumerate(COMP):
        xs = sorted(x[1][k] for x in rows)
        if len(xs) < 30: eff[name] = None; continue
        lo, hi = xs[len(xs) // 3], xs[2 * len(xs) // 3]
        if hi <= lo: eff[name] = 0.0; continue
        a = [e for e, c in rows if c[k] >= hi]
        b = [e for e, c in rows if c[k] <= lo]
        eff[name] = round(statistics.mean(a) - statistics.mean(b), 4) if a and b else 0.0
    return eff, len(rows)


def weights(base):
    """쌓인 데이터로 조정한 점수 비중. (비중, 설명용 정보)"""
    db = _load()
    nd = sum(1 for v in db["days"].values() if v.get("rows"))
    eff, n = _effects(db)
    note = {"days": nd, "rows": n, "eff": eff, "base": base}
    if nd < MIN_DAYS:
        return dict(base), note
    blend = min(nd, FULL_DAYS) / FULL_DAYS
    w = {}
    for k, v in base.items():
        e = eff.get(k) or 0
        w[k] = v * max(.5, min(1.6, 1 + blend * e / .02))   # 초과 수익 2%p 차이면 최대 +100% x blend
    s = sum(w.values())
    return {k: round(v / s * sum(base.values()), 4) for k, v in w.items()}, note


def report(W, note):
    """화면용 요약."""
    db = _load()
    days, allp = [], []
    for d, v in sorted(db["days"].items(), reverse=True):
        ps = [p for p in v["picks"] if p[3] is not None]
        hits = [p for p in ps if p[3] > 0]
        days.append({"d": d, "mkt": v["mkt"], "n": len(ps), "hit": len(hits),
                     "beat": sum(p[3] > v["mkt"] for p in ps), "avg": round(statistics.mean(p[3] for p in ps), 4) if ps else None,
                     "items": {p[0]: p[3] for p in v["picks"]}})
        allp += [(p, v["mkt"]) for p in ps]
    tot = {"n": len(allp), "hit": sum(p[3] > 0 for p, _ in allp), "beat": sum(p[3] > m for p, m in allp)}
    # 맞춘 후보 vs 못 맞춘 후보의 평균 요소 (요소 기록이 있는 날만)
    hv = [p[4] for p, _ in allp if p[4] and p[3] > 0]
    mv = [p[4] for p, _ in allp if p[4] and p[3] <= 0]
    avg = lambda L: [round(statistics.mean(x[k] for x in L), 3) for k in range(len(COMP))] if L else None
    return {"days": days[:30], "tot": tot, "hitAvg": avg(hv), "missAvg": avg(mv), "nHit": len(hv), "nMiss": len(mv),
            "comp": list(COMP), "names": NAMES, "eff": note["eff"], "nd": note["days"], "rows": note["rows"],
            "minDays": MIN_DAYS, "fullDays": FULL_DAYS, "base": note["base"], "w": W}
