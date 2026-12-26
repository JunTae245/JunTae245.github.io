# -*- coding: utf-8 -*-
"""'관심' 탭의 AI 데이터: 계속 지켜볼 코인을 스스로 넣고 빼는 목록.
신중하게: 확정 후보 상위나 여러 번 맞춘 코인은 바로 넣고, 그 밖의 신호는 몇 번 연속으로 나와야 넣습니다.
빼는 기준: 유의 종목·거래지원 종료 예정이면 바로, 넣은 뒤 -12% 하락이면 바로, 3일 동안 넣을 이유가 다시 안 나오면 뺍니다."""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "ai_watch.json")
MAX = 12            # 최대 개수
STOP = -.12         # 넣은 뒤 이만큼 내리면 뺌
IDLE_H = 72         # 이 시간 동안 이유가 없으면 뺌
MIN_V = 5e8         # 24시간 거래대금 5억 원 미만은 넣지 않음
HOT = .30           # 24시간 +30% 넘게 오른 코인은 새로 넣지 않음 (과열)


def _signals(allp, pinfo, plist, learn_days):
    """코인별 지금 나온 신호: {m: [(코드, 이유, 연속 필요 횟수)]}"""
    sig = {}
    add = lambda m, *x: sig.setdefault(m, []).append(x)
    if pinfo and pinfo.get("mode") == "final":
        for i, p in enumerate(plist[:5], 1):
            add(p["m"], "final", f"{pinfo['d'][5:].replace('-', '/')} 확정 후보 {i}위", 1)
    elif pinfo:
        for i, p in enumerate(plist[:5], 1):
            add(p["m"], "draft", f"다음 날 후보 선별 중 상위권({i}위)", 3)
    for p in allp:
        if (p.get("r5") or 0) >= 1.8 and (p.get("up5") or 0) >= 3 and p.get("v24", 0) >= 1e9 and p.get("chg", 0) < .25:
            add(p["m"], "flow", f"최근 5일 거래대금이 평소의 {p['r5']:.1f}배, 5일 중 {p['up5']}일 증가", 2)
    hits = {}
    for v in (learn_days or [])[:7]:
        for m, r in (v.get("items") or {}).items():
            if r is not None and r > 0: hits[m] = hits.get(m, 0) + 1
    for m, n in hits.items():
        if n >= 2: add(m, "hit", f"최근 7일 후보 중 {n}번 상승을 맞춤", 1)
    return sig


def update(allp, pinfo, plist, markets, tick, news, learn_days, at):
    try:
        st = json.load(open(FILE, encoding="utf-8"))
    except Exception:
        st = {}
    items, pend, log = st.get("items", {}), st.get("pending", {}), st.get("log", [])
    now = time.time()
    sig = _signals(allp, pinfo, plist, learn_days)
    delist = {d["m"] for d in (news or {}).get("delist", [])}
    score = {p["m"]: p["score"] for p in allp}
    bad = lambda m: markets.get(m, {}).get("warn") or m in delist

    def drop(m, why):
        it = items.pop(m)
        cur = tick.get(m, {}).get("trade_price")
        log.append({"m": m, "name": it["name"], "act": "out", "why": why, "at": at, "ts": now,
                    "ret": round(cur / it["price"] - 1, 4) if cur and it["price"] else None})

    # 1) 연속 횟수 갱신
    newp = {}
    for m, ss in sig.items():
        newp[m] = {c: pend.get(m, {}).get(c, 0) + 1 for c, _, _ in ss}
    pend = newp
    # 2) 이미 있는 코인: 이유 갱신 / 빼기
    for m in list(items):
        it = items[m]
        cur = tick.get(m, {}).get("trade_price")
        if m in sig:
            it["last"], it["now"] = now, [w for _, w, _ in sig[m]]
        else:
            it["now"] = []
        if bad(m):
            drop(m, "업비트 유의 종목 또는 거래지원 종료 예정")
        elif cur and it["price"] and cur / it["price"] - 1 <= STOP:
            drop(m, f"넣은 뒤 {STOP * 100:.0f}% 넘게 하락")
        elif now - it["last"] > IDLE_H * 3600:
            drop(m, "3일 동안 지켜볼 이유가 다시 나오지 않음")
        elif m not in tick:
            drop(m, "거래 목록에서 사라짐")
    # 3) 새로 넣기 (연속 횟수를 채운 신호만)
    for m, ss in sig.items():
        if m in items or bad(m) or m not in tick: continue
        t = tick[m]
        if t["acc_trade_price_24h"] < MIN_V or t["signed_change_rate"] >= HOT: continue
        ok = [w for c, w, need in ss if pend[m].get(c, 0) >= need]
        if not ok: continue
        items[m] = {"name": markets[m]["name"], "added": at, "ts": now, "last": now, "price": t["trade_price"],
                    "why": ok, "now": [w for _, w, _ in ss]}
        log.append({"m": m, "name": markets[m]["name"], "act": "in", "why": " · ".join(ok), "at": at, "ts": now})
    # 4) 너무 많으면: 지금 이유가 없는 코인부터, 점수 낮은 순으로 뺌
    while len(items) > MAX:
        m = min(items, key=lambda k: (bool(items[k]["now"]), score.get(k, 0), items[k]["ts"]))
        drop(m, f"관심 목록이 {MAX}개를 넘어 우선순위가 낮은 코인을 뺌")
    log = [x for x in log if now - x["ts"] < 7 * 86400][-60:]
    json.dump({"items": items, "pending": pend, "log": log}, open(FILE, "w", encoding="utf-8"), ensure_ascii=False)

    out = []
    for m, it in items.items():
        cur = tick.get(m, {}).get("trade_price")
        out.append({"m": m, "name": it["name"], "added": it["added"], "price": it["price"], "why": it["why"], "now": it["now"],
                    "ret": round(cur / it["price"] - 1, 4) if cur and it["price"] else None, "score": score.get(m),
                    "left": None if it["now"] else max(0, round((IDLE_H * 3600 - (now - it["last"])) / 3600))})
    out.sort(key=lambda x: (not x["now"], -(x["score"] or 0)))
    return {"items": out, "log": list(reversed(log)), "max": MAX, "stop": STOP, "idle": IDLE_H}
