"""급등 놓친 이유 분석 (사용자 요청 12/23): 하루(오전 9시~다음 날 9시)에 전날 종가보다 +20% 넘게 오른 코인을 찾고,
우리 시스템이 그날 아침에 잡았는지(종합 추천 15위 안 · 급등 상자 · 장중 신호), 못 잡았다면 왜인지 자동으로 분류.
- 오늘(진행 중): 매시간 지금까지 +20% 넘은 코인
- 지난 날: 오전 9시 일봉 마감 뒤 첫 실행에서 확정해 site/miss_hist.json 에 60일 쌓음 → 최근 30일 통계
'학습': 놓친 사례도 일봉 데이터에 그대로 남아 매달 재학습(retrain.py)에 들어감. 여기서는 어떤 유형을 놓치는지 숫자로 보여 줌."""
import json, os
import upmodel
from picks import five, HIST

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "miss_hist.json")
SURGE = .20


def _feat(rows):
    """급등 전날까지 일봉으로 본 모습"""
    v = [r[1] for r in rows]
    f = {"n": len(rows)}
    if len(rows) >= 8:
        avg7 = sum(v[-8:-1]) / 7
        f["ratio"] = v[-1] / avg7 if avg7 > 0 else None
        f["chg1"] = rows[-1][2] / rows[-2][2] - 1 if rows[-2][2] else None
        f["r5"], f["up5"] = five(v)
        f["big30"] = sum(1 for a, b in zip(rows[-31:-1], rows[-30:]) if a[2] and b[4] / a[2] - 1 >= SURGE)
    f["v"] = v[-1] if v else 0
    return f


def _why(m, f, markets, rank, nrank, news, day):
    """못 잡은 이유 (짧은 말 목록, 첫 번째가 대표 이유)"""
    out = []
    if m in upmodel.BIG:
        out.append("시총 큰 코인이라 뺌")
    if m in upmodel.STABLE:
        out.append("스테이블코인")
    if f["n"] < 30:
        out.append("상장 30일 안 된 새 코인 (자료 부족)")
    if f.get("v", 0) < 1e8:
        out.append("전날 거래대금 1억 미만 (대상 밖)")
    if rank and rank <= 15 and not out:
        out.append(f"급등 확률은 높았지만(모델 {rank}위) 종합 점수에서 밀림 (거래량·오를 성향 점수가 낮음)")
    nw = [n for n in news if m in (n.get("coins") or []) and (n.get("date") or "") >= day]
    if nw:
        out.append("당일 뉴스: " + nw[0]["title"][:40])
    if f.get("ratio") is not None and f["ratio"] < 1.3:
        out.append(f"전날 거래량 평소 수준 ({f['ratio']:.1f}배)")
    if f.get("r5") is not None and f["r5"] < 1.2:
        out.append("최근 5일 거래 흐름 조용함")
    if f.get("chg1") is not None and abs(f["chg1"]) < .03:
        out.append("전날 가격 거의 안 움직임")
    if f.get("big30") == 0:
        out.append("최근 30일 급등 기록 없음")
    if rank:
        out.append(f"모델 순위 {rank}위/{nrank} (확률은 있었지만 다른 코인이 더 높았음)" if rank <= 60 else f"모델 순위 {rank}위/{nrank}")
    return out or ["뚜렷한 신호 없이 갑자기 오름"]


def _judge(day, rows_by_m, hi_by_m, markets, picks_day, strong_ms, intra_ms, news):
    """day 의 급등 코인 목록. rows_by_m[m] = 급등 전날까지 일봉, hi_by_m[m] = (그날 최고 상승률, 그날 지금/종가 상승률)"""
    cand = {m: r for m, r in rows_by_m.items() if len(r) >= 2}
    try:
        p, _ = upmodel.predict20(cand)
    except Exception as e:
        print("놓친 분석 모델 실패:", e)
        p = {}
    order = sorted(p, key=lambda m: -p[m])
    rk = {m: i + 1 for i, m in enumerate(order)}
    prk = {x[0]: i + 1 for i, x in enumerate(picks_day or [])}
    out = []
    for m, (hi, cl) in sorted(hi_by_m.items(), key=lambda kv: -kv[1][0]):
        if hi < SURGE or m in upmodel.STABLE:
            continue
        f = _feat(rows_by_m.get(m, []))
        caught = []
        if prk.get(m) and prk[m] <= 15:
            caught.append(f"종합 추천 {prk[m]}위")
        if m in strong_ms:
            caught.append("🔥 급등 상자")
        if m in intra_ms:
            caught.append("⚡ 장중 신호")
        x = {"m": m, "name": markets.get(m, {}).get("name", m), "hi": round(hi, 4), "cl": round(cl, 4), "p": round(p.get(m, 0), 4),
             "rank": rk.get(m), "caught": caught}
        if not caught:
            w = _why(m, f, markets, rk.get(m), len(rk), news, day)
            x["why"] = w
            x["main"] = w[0].split(" (")[0].split(":")[0]
            if prk.get(m):
                x["why"].insert(0, f"종합 추천 {prk[m]}위 (15위 밖)")
        out.append(x)
    return out, len(rk)


def update(cand, live, markets, tick, now, news=None):
    try:
        st = json.load(open(PATH, encoding="utf-8"))
    except Exception:
        st = {"days": {}}
    try:
        ph = json.load(open(HIST, encoding="utf-8"))
    except Exception:
        ph = {}
    items = (news or {}).get("items", [])
    try:
        sg = json.load(open(os.path.join(HERE, "strong.json"), encoding="utf-8"))
    except Exception:
        sg = {}
    try:
        it = json.load(open(os.path.join(HERE, "intra.json"), encoding="utf-8"))
    except Exception:
        it = {}
    last = max((r[-1][0] for r in cand.values() if r), default=None)
    # 1) 방금 마감된 날(last) 확정: 그 전날까지 일봉으로 예측했던 것과 비교
    if last and last not in st["days"]:
        rows = {m: r[:-1] for m, r in cand.items() if r and r[-1][0] == last}
        hi = {m: (r[-1][4] / r[-2][2] - 1, r[-1][2] / r[-2][2] - 1) for m, r in cand.items() if len(r) >= 2 and r[-1][0] == last and r[-2][2]}
        s_ms = {x["m"] for x in sg.get("list", [])} if sg.get("date") == last else set()
        i_ms = {x["m"] for x in it.get("list", [])} if it.get("day") == last else {x["m"] for x in it.get("hist", []) if x.get("day") == last}
        lst, n = _judge(last, rows, hi, markets, ph.get(last), s_ms, i_ms, items)
        st["days"][last] = {"list": lst, "n": n, "nall": len(hi)}
        st["days"] = {d: st["days"][d] for d in sorted(st["days"])[-60:]}
        json.dump(st, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    # 2) 오늘(진행 중): 지금까지 +20% 넘은 코인
    today = None
    if live:
        rows = {m: r for m, r in cand.items() if r and m in live and live[m][0] > r[-1][0]}
        if rows:
            today = next(iter(live.values()))[0]
            hi = {m: (live[m][4] / r[-1][2] - 1, live[m][2] / r[-1][2] - 1) for m, r in rows.items() if r[-1][2]}
            s_ms = {x["m"] for x in sg.get("list", [])} if sg.get("date") == today else set()
            i_ms = {x["m"] for x in it.get("list", [])} if it.get("day") == today else set()
            lst, n = _judge(today, rows, hi, markets, ph.get(today), s_ms, i_ms, items)
            today = {"day": today, "list": lst, "n": n, "nall": len(hi)}
    # 3) 최근 30일 통계
    ds = sorted(st["days"])[-30:]
    tot = {"days": len(ds), "surge": 0, "caught": 0, "pick": 0, "strong": 0, "reasons": {}, "rank60": 0}
    for d in ds:
        for x in st["days"][d]["list"]:
            tot["surge"] += 1
            if x["caught"]:
                tot["caught"] += 1
                tot["pick"] += any(c.startswith("종합") for c in x["caught"])
                tot["strong"] += any(not c.startswith("종합") for c in x["caught"])
            else:
                tot["reasons"][x["main"]] = tot["reasons"].get(x["main"], 0) + 1
                tot["rank60"] += bool(x.get("rank") and x["rank"] <= 60)
    tot["reasons"] = sorted(tot["reasons"].items(), key=lambda kv: -kv[1])
    past = [{"day": d, **st["days"][d]} for d in sorted(st["days"])[-7:][::-1]]
    return {"today": today, "past": past, "tot": tot}
