#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""급등 조건 분석(2017~2026 업비트 일봉)에서 두 기간 모두 시장보다 나았던 조건을 매일 적용합니다.
조건 '조용히 고점 근처': 30일 최고가의 -5.4%~0, 90일 최고가의 -12%~0, 최근 30일 안에 하루 +15% 급등 없음
(하루 거래대금 5억 이상, 상장 60일 이상, 스테이블코인 제외). 끝난 일봉 기준.
신호가 나온 다음 날 시가에 사서 5일 뒤 종가에 판다고 보고, 실제 결과를 surge_hist.json 에 쌓아 성과로 보여 줍니다."""
import json, os, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(HERE, "surge_hist.json")
STATS = os.path.join(HERE, "surge_stats.json")
STABLE = {"KRW-USDT", "KRW-USDC", "KRW-USDS", "KRW-USD1", "KRW-USDE", "KRW-TUSD", "KRW-DAI", "KRW-BUSD"}
MIN_VALUE, MIN_AGE, HOLD, KEEP = 5e8, 60, 5, 90
FEE = 0.002


def feats(rows):
    """rows = cand 행 [날짜, 거래대금, 종가, 시가, 고가, 저가] (오래된 → 최신, 끝난 날만)"""
    if len(rows) < MIN_AGE + 1:
        return None
    c, v = rows[-1][2], rows[-1][1]
    hi30 = c / max(r[4] for r in rows[-31:-1]) - 1
    hi90 = c / max(r[4] for r in rows[-91:-1]) - 1
    prev = rows[-31:-1]
    was = sum(1 for a, b in zip(rows[-32:-2], prev) if a[2] and b[2] / a[2] - 1 >= .15)
    return {"c": c, "v": v, "hi30": hi30, "hi90": hi90, "was": was, "chg1": c / rows[-2][2] - 1 if rows[-2][2] else 0}


def signals(cand, markets):
    out = []
    for m, rows in cand.items():
        if m in STABLE or m not in markets or markets[m].get("warn"):
            continue
        f = feats(rows)
        if f and f["v"] >= MIN_VALUE and -.054 <= f["hi30"] <= 0 and -.12 <= f["hi90"] <= 0 and f["was"] == 0:
            out.append({"m": m, "name": markets[m]["name"], **{k: round(x, 4) for k, x in f.items() if k != "c"}, "c": f["c"]})
    return sorted(out, key=lambda x: -x["v"])


def btc_state(cand):
    b = [r[2] for r in cand.get("KRW-BTC", [])]
    if len(b) < 50:
        return None
    return {"ma50": round(b[-1] / (sum(b[-50:]) / 50) - 1, 4), "chg7": round(b[-1] / b[-8] - 1, 4)}


def update(cand, live, markets, tick):
    """매시간 실행. 오늘 신호 + 지난 신호들의 실제 결과(5일 보유)."""
    try:
        hist = json.load(open(HIST, encoding="utf-8"))
    except Exception:
        hist = {}
    if not hist:   # 처음 한 번: 지난 60일도 같은 방식으로 채워 바로 성과를 볼 수 있게
        for k in range(60, 0, -1):
            cut = {m: r[:-k] for m, r in cand.items() if len(r) > k}
            d0 = cut.get("KRW-BTC", [[None]])[-1][0]
            if d0:
                hist[d0] = {"items": [[x["m"], x["name"]] for x in signals(cut, markets)], "back": True}
    sig = signals(cand, markets)
    day = cand.get("KRW-BTC", [[None]])[-1][0]          # 신호 날짜 = 마지막으로 끝난 일봉
    if day and day not in hist:
        hist[day] = {"items": [[s["m"], s["name"]] for s in sig]}
    hist = dict(sorted(hist.items())[-KEEP:])
    # 시장 평균용: 거래대금 5억 이상 코인
    universe = [m for m, r in cand.items() if m not in STABLE and r and r[-1][1] >= MIN_VALUE]
    res = []
    for d, h in sorted(hist.items(), reverse=True):
        def path(m):
            rows = [r for r in cand.get(m, []) if r[0] > d]
            lv = live.get(m)
            return rows, lv
        items, mk = [], []
        for m, name in h["items"]:
            rows, lv = path(m)
            entry = rows[0][3] if rows else (lv[3] if lv and lv[0] > d else None)   # 다음 날 시가
            if not entry:
                continue
            done = len(rows) >= HOLD
            exitp = rows[HOLD - 1][2] if done else tick.get(m, {}).get("trade_price")
            items.append({"m": m, "name": name, "entry": entry, "r": round(exitp / entry - 1 - (FEE if done else 0), 4) if exitp else None, "done": done,
                          "days": min(len(rows), HOLD)})
        for m in universe:   # 같은 기간 시장 평균
            rows, lv = path(m)
            if len(rows) >= HOLD and rows[0][3]:
                mk.append(rows[HOLD - 1][2] / rows[0][3] - 1)
        rs = [i["r"] for i in items if i["r"] is not None]
        done = bool(items) and all(i["done"] for i in items)
        res.append({"d": d, "n": len(h["items"]), "items": items, "avg": round(statistics.mean(rs), 4) if rs else None,
                    "win": sum(1 for x in rs if x > 0), "done": done,
                    "mkt": round(statistics.mean(mk) - FEE, 4) if done and mk else None})
    json.dump(hist, open(HIST, "w", encoding="utf-8"), ensure_ascii=False)
    fin = [r for r in res if r["done"] and r["avg"] is not None]
    tot = {"days": len(fin), "avg": round(statistics.mean(r["avg"] for r in fin), 4) if fin else None,
           "mkt": round(statistics.mean(r["mkt"] for r in fin if r["mkt"] is not None), 4) if any(r["mkt"] is not None for r in fin) else None,
           "beat": sum(1 for r in fin if r["mkt"] is not None and r["avg"] > r["mkt"])}
    try:
        stats = json.load(open(STATS, encoding="utf-8"))
    except Exception:
        stats = None
    return {"day": day, "today": sig, "btc": btc_state(cand), "track": res[:30], "tot": tot, "stats": stats}


# ---------- 하루 +20% 급등 가능성 (surge_score.py, '코인 급등 조건 찾기' 분석 결과) ----------
HIST20 = os.path.join(HERE, "surge20_hist.json")


def update20(cand, live, markets, tick, top=20):
    import surge_score as S
    warn = set()   # 12/25 사용자 요청: 급등 목록에 유의 종목도 포함 (화면에 유 표시)
    rows = S.surge_list(cand, warn)
    day = max(r[-1][0] for r in cand.values() if r)
    try:
        hist = json.load(open(HIST20, encoding="utf-8"))
    except Exception:
        hist = {}
    if not hist:   # 처음 한 번: 지난 30일도 같은 방식으로 채워 바로 성과를 볼 수 있게
        for k in range(30, 0, -1):
            cut = {m: r[:-k] for m, r in cand.items() if len(r) > k}
            try:
                d0 = max(r[-1][0] for r in cut.values() if r)
                hist[d0] = [[x["m"], x["n"], cut[x["m"]][-1][2]] for x in S.surge_list(cut, warn)[:10]]
            except Exception:
                pass
    if day not in hist:
        hist[day] = [[x["m"], x["n"], cand[x["m"]][-1][2]] for x in rows[:10]]
    hist = dict(sorted(hist.items())[-30:])
    json.dump(hist, open(HIST20, "w", encoding="utf-8"), ensure_ascii=False)
    track = []
    for d, items in sorted(hist.items(), reverse=True):
        out = []
        for m, n, c in items:
            nx = next((r for r in cand.get(m, []) if r[0] > d), None)
            lv = live.get(m) if not nx else None
            if not nx and not (lv and lv[0] > d):
                out.append({"m": m, "n": n, "hi": None, "lo": None, "cl": None, "done": False})
                continue
            hi = (nx or lv)[4] / c - 1
            lo = (nx or lv)[5] / c - 1
            cl = (nx[2] if nx else tick.get(m, {}).get("trade_price", lv[2])) / c - 1
            out.append({"m": m, "n": n, "hi": round(hi, 4), "lo": round(lo, 4), "cl": round(cl, 4), "done": bool(nx)})
        # 같은 날 비교 대상 전체 (목록과 같은 기준: 거래대금 1억 이상, 스테이블·유의 제외)
        alln = allh = alll = 0
        for m, r in cand.items():
            if m in S.STABLE or m in warn or len(r) < S.MIN_DAYS:
                continue
            i = next((k for k, x in enumerate(r) if x[0] == d), None)
            if i is None or i + 1 >= len(r) or r[i][1] < S.MIN_VALUE or not r[i][2]:
                continue
            alln += 1; allh += r[i + 1][4] / r[i][2] - 1 >= .20; alll += r[i + 1][5] / r[i][2] - 1 <= -.15
        track.append({"d": d, "items": out, "hit": sum(1 for i in out if i["hi"] is not None and i["hi"] >= .20),
                      "crash": sum(1 for i in out if i["lo"] is not None and i["lo"] <= -.15),
                      "all": [alln, allh, alll], "done": all(i["done"] for i in out)})
    fin = [t for t in track if t["done"] and t["items"]]
    tot = {"days": len(fin), "n": sum(len(t["items"]) for t in fin), "hit": sum(t["hit"] for t in fin),
           "crash": sum(t["crash"] for t in fin), "alln": sum(t["all"][0] for t in fin),
           "allh": sum(t["all"][1] for t in fin), "alll": sum(t["all"][2] for t in fin)}
    keep = [x for x in rows[:top] if x["n"] >= 4] or rows[:5]
    for x in keep:
        x["name"] = markets.get(x["m"], {}).get("name", x["m"])
        x["c"] = cand[x["m"]][-1][2]
    return {"day": day, "list": keep, "signals": [[k, t, s] for k, t, s in S.SIGNALS], "base": S.BASE,
            "bycount": S.BY_COUNT, "track": track[:14], "tot": tot,
            "dist": {n: sum(1 for x in rows if x["n"] == n) for n in range(10)}}
