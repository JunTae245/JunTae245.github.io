# -*- coding: utf-8 -*-
"""'오늘의 후보' 점수, 매일 기록(성적표), 과거 시뮬레이션.
build_site.py 가 불러 씁니다. 거래량을 가장 크게 보고, 과거 데이터에서 나쁜 결과가 많았던
'거래량 10배 이상 폭발'과 '이미 많이 오른 코인'은 점수를 낮춥니다."""
import json, os, statistics
from datetime import timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(HERE, "picks_hist.json")
MIN_VALUE = 5e8   # 24시간 거래대금 5억 원 이상만 후보
TOP = 15
# d5 = 최근 5일 거래대금 흐름 (최근 5일 평균 vs 그 전 20일 평균 + 5일 중 늘어난 날 수)
W_LIVE = {"vol": .25, "d5": .30, "hour": .15, "rank": .10, "streak": .05, "price": .08, "news": .07}
W_SIM = {"vol": .25, "d5": .30, "rank": .10, "streak": .05, "price": .10}


def vol_s(r):
    if r is None: return 0
    if r < 1: return 0
    if r < 2: return .35
    if r < 5: return 1
    if r < 10: return .6
    return .25


def price_s(p):
    if p < -.05: return 0
    if p < 0: return .3
    if p < .15: return 1
    if p < .25: return .6
    return .2


def r5_s(r):
    if r is None or r < 1: return 0
    if r < 1.3: return .4
    if r < 3: return 1
    if r < 6: return .6
    return .3


def five(vals):
    """vals = 완성된 일봉 거래대금(과거→최근). (5일 평균/그 전 20일 평균, 5일 중 전날보다 늘어난 날 수)"""
    if len(vals) < 10: return None, 0
    prev = vals[-25:-5]
    pa = sum(prev) / len(prev)
    up = sum(vals[i] > vals[i - 1] for i in range(len(vals) - 5, len(vals)))
    return (sum(vals[-5:]) / 5 / pa if pa > 0 else None), up


# 12/22 개편 (9년 데이터 비교 결과): 기존 점수 60% + 30일 최고가 근처 25% + 최근 30일 급등 없음 15%.
# 오늘 +15% 넘게 급등했거나 거래가 10배 넘게 터진 코인은 후보에서 뺌 (따라 사면 평균 손해였음).
def trend(c, price):
    """c = 완성 일봉(과거→최근). (30일 최고가 대비, 30일 안 하루 +15% 급등 횟수)"""
    last = c[-30:]
    hi = max(x[4] for x in last) if last else None
    was = sum(1 for a, b in zip(c[-31:-1], c[-30:]) if a[2] and b[2] / a[2] - 1 >= .15)
    return (price / hi - 1 if hi else None), was


def final_score(base, hi30, was):
    near = 0 if hi30 is None else max(0, min(1, 1 + hi30 / .15))
    return round(.6 * base + 25 * near + 15 * (was == 0), 1)


STABLE = {"KRW-USDT", "KRW-USDC", "KRW-USDS", "KRW-USD1", "KRW-USDE", "KRW-TUSD", "KRW-DAI", "KRW-BUSD"}


def excluded(f):
    return f.get("m") in STABLE or f.get("chg", 0) >= .15 or (f.get("ratio") or 0) >= 10


COMP = ("vol", "d5", "hour", "rank", "streak", "price", "news")


def comps(f):
    """점수 구성요소(0~1)."""
    h = f.get("hour")
    return {"vol": vol_s(f.get("ratio")), "rank": max(0, min(1, (f.get("rankUp") or 0) / 40)),
            "streak": min(f.get("streak", 0), 4) / 4, "price": price_s(f.get("chg", 0)),
            "d5": .7 * r5_s(f.get("r5")) + .3 * f.get("up5", 0) / 5,
            "hour": 0 if not h or h < 1 else min(h, 6) / 6, "news": (f.get("news", 0) + 1) / 2}


def score(f, w):
    comp = {"vol": vol_s(f.get("ratio")), "rank": max(0, min(1, (f.get("rankUp") or 0) / 40)),
            "streak": min(f.get("streak", 0), 4) / 4, "price": price_s(f.get("chg", 0)),
            "d5": .7 * r5_s(f.get("r5")) + .3 * f.get("up5", 0) / 5}
    if "hour" in w:
        h = f.get("hour")
        comp["hour"] = 0 if not h or h < 1 else min(h, 6) / 6
    if "news" in w:
        comp["news"] = (f.get("news", 0) + 1) / 2
    return round(100 * sum(comp[k] * w[k] for k in w) / sum(w.values()), 1)


def reasons(f):
    out, warn = [], []
    r = f.get("ratio")
    if r and r >= 1.5: out.append(f"거래대금 평소의 {r:.1f}배")
    if f.get("hour") and f["hour"] >= 2: out.append(f"최근 1시간 거래 {f['hour']:.1f}배 몰림")
    if (f.get("rankUp") or 0) >= 10: out.append(f"거래대금 순위 {f['rankUp']}계단 상승")
    if f.get("r5") and f["r5"] >= 1.3: out.append(f"최근 5일 거래대금 평소의 {f['r5']:.1f}배")
    if f.get("up5", 0) >= 4: out.append(f"5일 중 {f['up5']}일 거래 증가")
    if f.get("streak", 0) >= 2: out.append(f"{f['streak']}일 연속 거래량 증가")
    if f.get("chg", 0) > 0: out.append(f"가격 +{f['chg'] * 100:.1f}%")
    if f.get("newsTxt"): out.append(f["newsTxt"])
    if f.get("hi30") is not None and f["hi30"] >= -.08: out.append(f"30일 최고가 근처({f['hi30'] * 100:+.1f}%)")
    if f.get("was") == 0: out.append("최근 30일 급등 없이 오름")
    if r and r >= 10: warn.append("거래량이 10배 넘게 폭발한 코인은 과거에 다음 날 내린 경우가 많았어요")
    if f.get("chg", 0) >= .25: warn.append("이미 많이 올라 과열 주의")
    if f.get("warn"): warn.insert(0, "업비트 유의 종목이에요. 거래가 끝날 수 있어 위험이 커요")
    return out, warn


def _streak(vals):
    st = 0
    for i in range(len(vals) - 1, 0, -1):
        if vals[i] > vals[i - 1]: st += 1
        else: break
    return st


try:
    from upmodel import BIG   # 시가총액이 아주 큰 코인 (추천에서 뺌)
except Exception:
    BIG = set()


def proj_live(live, now):
    """진행 중인 오늘 일봉을 '다 끝났을 때' 모양으로: 거래대금을 지금 속도로 하루치 환산.
    모델은 '마감된 일봉 → 다음 일봉'을 배웠으니, 오후 5시~다음 날 9시(일봉이 8시간 넘게 진행)엔 이걸 붙여야
    다음 날(9시~다음 날 9시)을 예측하게 됨. 낮(9시~5시)엔 마감된 일봉 = 지금 진행 중인 하루를 예측."""
    if not live or now is None:
        return None
    el = (now.hour - 9) % 24 + now.minute / 60
    if el < 8:
        return None
    k = 24 / max(el, 1)
    return {m: [r[0], r[1] * k] + list(r[2:]) for m, r in live.items()}


def live_picks(markets, tick, cand, hr, news, W=None, live=None, now=None):
    W = W or W_LIVE
    pl = proj_live(live, now)
    try:   # 12/22 밤: 후보 점수 = 다음 날 +20% 급등 확률 70% + 거래량 흐름 30% (upmodel.predict20)
        import upmodel
        UP, _ = upmodel.predict20(cand, pl)
    except Exception as e:
        print('급등 확률 모델 실패, 예전 점수 사용:', e)
        UP = {}
    try:   # 12/22 밤 사용자: 급등 가능성 + 오를 성향 두루 갖춘 종합 추천 → 오를 확률 모델도 같이
        G, _ = upmodel.predict(cand, pl, use_live=bool(pl))
    except Exception as e:
        print('오를 확률 모델 실패:', e)
        G = {}
    """지금 시점 후보. hr[m] = [최근 1시간 거래대금, 직전 24시간 시간당 평균]."""
    univ = [m for m in tick if len(cand.get(m, [])) >= 9 and tick[m]["acc_trade_price_24h"] >= MIN_VALUE]
    # 거래대금 순위: 지금(24시간) vs 어제(마지막 완성 일봉)
    now_rank = {m: i + 1 for i, m in enumerate(sorted(univ, key=lambda m: -tick[m]["acc_trade_price_24h"]))}
    y_rank = {m: i + 1 for i, m in enumerate(sorted(univ, key=lambda m: -cand[m][-1][1]))}
    nb = {}
    for n in (news or {}).get("items", []):
        for m in n.get("coins", []):
            s = n.get("stars", 0) * (1 if n.get("tone") == "호재" else -1 if n.get("tone") == "악재" else 0)
            if abs(s) > abs(nb.get(m, 0)): nb[m] = s
    feats = []
    for m in univ:
        c, t = cand[m], tick[m]
        vals = [x[1] for x in c]
        avg7 = sum(vals[-7:]) / 7
        f = {"m": m, "name": markets[m]["name"], "price": t["trade_price"], "v24": t["acc_trade_price_24h"],
             "ratio": t["acc_trade_price_24h"] / avg7 if avg7 > 0 else None,
             "chg": t["signed_change_rate"],
             "streak": _streak(vals) + (1 if t["acc_trade_price_24h"] > vals[-1] else 0) if t["acc_trade_price_24h"] > vals[-1] else 0,
             "rankUp": y_rank[m] - now_rank[m], "rank": now_rank[m],
             "d5": [[x[0], round(x[1])] for x in c[-6:]]}
        f["r5"], f["up5"] = five(vals)
        h = hr.get(m)
        if h and h[1] > 0: f["hour"] = h[0] / h[1]
        s = nb.get(m, 0)
        f["news"] = max(-1, min(1, s / 3))
        if s: f["newsTxt"] = ("호재" if s > 0 else "악재") + " 뉴스 " + "★" * abs(s)
        f["warn"] = markets[m]["warn"]
        f["hi30"], f["was"] = trend(c, t["trade_price"])
        f["base"] = score(f, W)
        f["score"] = final_score(f["base"], f["hi30"], f["was"])
        if UP:
            p = UP.get(m)
            f["up"] = p
            f["dn"] = upmodel.dn_rate(p) if p is not None else None
        if G.get(m) is not None:
            f["g"] = G[m]
            f["gRate"] = upmodel.up_rate(G[m])
        c = comps(f)
        f["comp"] = [round(c[k], 3) for k in COMP]
        f["why"], f["caution"] = reasons(f)
        if f.get("up") is not None:
            f["why"].insert(0, f"다음 날 +20% 급등 확률 {f['up'] * 100:.1f}% · -15% 급락 {f['dn']:.1f}% (전체 평균 1.9% · 1.3%)")
        if f.get("gRate"):
            f["why"].insert(1, f"오를 성향: 과거 비슷한 코인이 다음 날 오른 비율 {f['gRate']:.0f}% (전체 평균 45%)")
        feats.append(f)
    if UP:   # 날짜 안 순위로 합치기: 급등 확률 30% + 오를 성향 30% + 거래량 흐름(예전 점수) 40% (사용자 요청 12/23)
        rk = lambda key: {f["m"]: i / max(1, len(feats) - 1) for i, f in enumerate(sorted(feats, key=key))}
        rp, rg, rb = rk(lambda f: f.get("up") or 0), rk(lambda f: f.get("g") or 0), rk(lambda f: f["base"])
        wp, wg, wb = (.3, .3, .4) if G else (.6, 0, .4)   # 사용자 요청 12/23: 급등 30 + 오를 성향 30 + 거래량 40
        for f in feats:
            f["score"] = round(100 * (wp * rp[f["m"]] + wg * rg[f["m"]] + wb * rb[f["m"]]), 1) if f.get("up") is not None else 0
    for f in feats:
        f["big"] = f["m"] in BIG   # 기본 제외(시총 아주 큰 코인): build_site 가 후보에선 빼고, 화면의 '제외 코인' 칸에서 사용자가 다시 넣을 수 있게 따로 보냄
    ok = [f for f in feats if (f["m"] not in STABLE if UP else not excluded(f))]
    ok.sort(key=lambda f: -f["score"])
    keep = ("m", "name", "price", "v24", "ratio", "hour", "chg", "streak", "rankUp", "rank", "r5", "up5", "d5", "score", "why", "caution", "comp", "hi30", "was", "up", "dn", "base", "g", "gRate", "big", "warn")
    return [{k: (round(f[k], 4) if isinstance(f.get(k), float) else f.get(k)) for k in keep} for f in ok], len(univ)


def simulate(cand, days=120):
    """과거 각 날에 같은 방식(일봉으로 알 수 있는 것만)으로 TOP개를 골랐다면 다음 날·3일 뒤 결과는?"""
    dates = sorted({x[0] for c in cand.values() for x in c})[-(days + 4):]
    idx = {m: {x[0]: i for i, x in enumerate(c)} for m, c in cand.items()}
    res = []
    for di, d in enumerate(dates[:-3]):
        rows = []
        for m, c in cand.items():
            i = idx[m].get(d)
            if i is None or i < 8 or i + 3 >= len(c) or c[i][1] < MIN_VALUE: continue
            vals = [x[1] for x in c[:i + 1]]
            avg7 = sum(vals[-8:-1]) / 7
            r5, up5 = five(vals)
            hi30, was = trend(c[:i], c[i][2])
            rows.append((m, i, {"ratio": vals[-1] / avg7 if avg7 > 0 else None, "streak": _streak(vals), "r5": r5, "up5": up5,
                                "chg": c[i][2] / c[i - 1][2] - 1, "v": vals[-1], "vy": vals[-2], "hi30": hi30, "was": was}))
        if len(rows) < 30: continue
        ry = {m: k + 1 for k, (m, _, _) in enumerate(sorted(rows, key=lambda r: -r[2]["vy"]))}
        rt = {m: k + 1 for k, (m, _, _) in enumerate(sorted(rows, key=lambda r: -r[2]["v"]))}
        for m, i, f in rows:
            f["rankUp"] = ry[m] - rt[m]
            f["m"] = m
            f["score"] = final_score(score(f, W_SIM), f["hi30"], f["was"]) - (100 if excluded(f) else 0)
        r1 = lambda m, i: cand[m][i + 1][2] / cand[m][i][2] - 1
        r3 = lambda m, i: cand[m][i + 3][2] / cand[m][i][2] - 1
        top = sorted(rows, key=lambda r: -r[2]["score"])[:TOP]
        boom = sorted([r for r in rows if r[2]["ratio"] and r[2]["ratio"] >= 10], key=lambda r: -r[2]["ratio"])[:TOP]
        res.append({"d": d,
                    "p1": statistics.mean(r1(m, i) for m, i, _ in top), "p3": statistics.mean(r3(m, i) for m, i, _ in top),
                    "w1": sum(r1(m, i) > 0 for m, i, _ in top) / len(top),
                    "a1": statistics.mean(r1(m, i) for m, i, _ in rows), "a3": statistics.mean(r3(m, i) for m, i, _ in rows),
                    "aw1": sum(r1(m, i) > 0 for m, i, _ in rows) / len(rows),
                    "b1": statistics.mean(r1(m, i) for m, i, _ in boom) if boom else None})
    if not res: return None
    mean = lambda k: statistics.mean(x[k] for x in res if x[k] is not None)
    return {"days": len(res), "from": res[0]["d"], "to": res[-1]["d"],
            "pick1": mean("p1"), "pick3": mean("p3"), "pickWin1": mean("w1"),
            "all1": mean("a1"), "all3": mean("a3"), "allWin1": mean("aw1"), "boom1": mean("b1"),
            "beat1": sum(x["p1"] > x["a1"] for x in res) / len(res),
            "recent": [[x["d"], round(x["p1"], 4), round(x["a1"], 4)] for x in res[-30:]]}


STATE = os.path.join(HERE, "picks_state.json")
KEEP_DAYS = 7      # 지난 후보 순위 보관 일수
FINAL_H, FINAL_M, DRAFT_H = 8, 30, 17   # 오전 8시 30분 뒤 첫 실행(9시 일봉 마감 직전)에 확정, 오후 5시부터 다음 후보 선별


def schedule(all_picks, now, at, tick, hc=None):
    """후보 일정. 오전 8시 반~오후 5시: 확정된 후보를 그대로 보여 줌.
    오후 5시~다음날 오전 8시 반: 매시간 다시 계산(선별 중). 오전 8시 반 이후 첫 실행에서 그날 후보로 확정하고 기록.
    돌려주는 것: (보여 줄 후보 목록, 상태 정보, 기록할 (날짜, 후보) 또는 None)"""
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except Exception:
        st = {}
    today = now.strftime("%Y-%m-%d")
    by_m = {p["m"]: p for p in all_picks}
    rec = None
    if (now.hour, now.minute) >= (FINAL_H, FINAL_M) and now.hour < DRAFT_H:
        fin = st.get("final") or {}
        if fin.get("d") != today:
            try:
                hist = json.load(open(HIST, encoding="utf-8"))
            except Exception:
                hist = {}
            if today in hist:   # 이미 기록된 오늘 후보가 있으면(처음 바꿀 때) 그 순서를 그대로 씀
                ps = []
                for m, name, price, sc in hist[today]:
                    p = dict(by_m.get(m) or {"m": m, "name": name, "why": [], "caution": []})
                    p["price"], p["score"] = price, sc
                    ps.append(p)
                fin = {"d": today, "at": at, "picks": ps}
            else:
                ps = all_picks[:30]
                fin = {"d": today, "at": at, "picks": ps,
                       "feats": {p["m"]: p["comp"] for p in all_picks if p.get("comp")}}   # 채점·학습용 (전체 코인)
                rec = (today, ps)
            dr = st.get("draft") or {}
            fin["prev"] = dr.get("rank", {})
            st["final"] = fin
            st.pop("draft", None)
        shown = [dict(p) for p in fin["picks"]]
        info = {"mode": "final", "d": fin["d"], "at": fin["at"]}
    else:
        fin = st.get("final") or {}
        if fin and not fin.get("ev") and hc:
            import learn
            if learn.evaluate(fin, hc, TOP):   # 오전 8시 → 오후 5시 결과 채점, 학습 데이터에 쌓기
                fin["ev"] = at
        target = (now + timedelta(days=1) if now.hour >= DRAFT_H else now).strftime("%Y-%m-%d")
        dr = st.get("draft") or {}
        prev = dr.get("rank", {}) if dr.get("for") == target else {}
        shown = [dict(p) for p in all_picks[:30]]
        rank = {p["m"]: i + 1 for i, p in enumerate(shown)}
        st["draft"] = {"for": target, "at": at, "rank": rank, "n": (dr.get("n", 0) + 1) if prev else 1,
                       "start": dr.get("start", at) if prev else at}
        info = {"mode": "draft", "d": target, "at": at, "n": st["draft"]["n"], "start": st["draft"]["start"]}
        for p in shown:
            p["prevRank"] = prev.get(p["m"]) if prev else None
            p["isNew"] = bool(prev) and p["m"] not in prev
    for p in shown:   # 확정 뒤 가격 변화
        cur = tick.get(p["m"], {}).get("trade_price")
        if info["mode"] == "final" and cur and p.get("price"):
            p["since"] = round(cur / p["price"] - 1, 4)
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)
    return shown, info, rec


def record_and_score(rec, cand, tick):
    """rec = (날짜, 후보) 이면 그날 확정 후보 상위 TOP개를 기록. 지난 KEEP_DAYS일 기록의 결과를 계산."""
    try:
        hist = json.load(open(HIST, encoding="utf-8"))
    except Exception:
        hist = {}
    if rec and rec[1] and rec[0] not in hist:
        hist[rec[0]] = [[p["m"], p["name"], p["price"], p["score"], round(p.get("v24") or 0)] for p in rec[1][:TOP]]
    try:   # 예전 기록엔 확정 때 거래대금이 없어서 상태 파일에서 채움
        fin = json.load(open(STATE, encoding="utf-8")).get("final") or {}
        fv = {q["m"]: q.get("v24") for q in fin.get("picks", [])}
        for row in hist.get(fin.get("d"), []):
            if len(row) == 4 and fv.get(row[0]):
                row.append(round(fv[row[0]]))
    except Exception:
        pass
    hist = dict(sorted(hist.items())[-KEEP_DAYS:])
    json.dump(hist, open(HIST, "w", encoding="utf-8"), ensure_ascii=False)

    def close_on(m, d):
        for x in cand.get(m, []):
            if x[0] == d: return x[2]
        return None

    out = []
    for d, ps in sorted(hist.items(), reverse=True):
        dates = sorted({x[0] for x in cand.get("KRW-BTC", []) if x[0] >= d})
        d1 = dates[0] if dates and dates[0] == d else None     # 그날 일봉이 끝났나
        d3 = dates[2] if len(dates) >= 3 else None
        items = []
        for row in ps:
            m, name, entry, sc = row[:4]
            v0 = row[4] if len(row) > 4 else None
            c1 = close_on(m, d1) if d1 else None
            c3 = close_on(m, d3) if d3 else None
            cur = tick.get(m, {}).get("trade_price")
            path = [[x[0], x[2], round(x[1])] for x in cand.get(m, []) if x[0] >= d][:7]   # 확정 뒤 하루하루 [날짜, 종가, 거래대금]
            items.append({"m": m, "name": name, "entry": entry, "score": sc, "v0": v0, "path": path,
                          "r1": c1 / entry - 1 if c1 else None, "r3": c3 / entry - 1 if c3 else None,
                          "now": cur / entry - 1 if cur else None})
        # 같은 날 시장 평균 (거래대금 5억 이상 코인의 그날 시가→종가)
        mk = None
        if d1:
            xs = [x[2] / x[3] - 1 for c in cand.values() for x in c if x[0] == d1 and x[1] >= MIN_VALUE and x[3]]
            mk = statistics.mean(xs) if xs else None
        val = lambda k: [i[k] for i in items if i[k] is not None]
        out.append({"d": d, "items": items, "avg1": statistics.mean(val("r1")) if val("r1") else None,
                    "avg3": statistics.mean(val("r3")) if val("r3") else None,
                    "avgNow": statistics.mean(val("now")) if val("now") else None, "mkt1": mk})
    return out


def hourly(get, codes):
    """최근 1시간 거래대금과 그 전 24시간 시간당 평균."""
    hr = {}
    for m in codes:
        try:
            c = get("/candles/minutes/60", {"market": m, "count": 26})
        except Exception:
            continue
        v = [x["candle_acc_trade_price"] for x in c]   # 최신 → 과거, 0번은 진행 중
        if len(v) >= 26:
            hr[m] = [round(v[1]), round(sum(v[2:26]) / 24)]
    return hr
