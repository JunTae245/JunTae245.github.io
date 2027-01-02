"""자체 검진 (사용자 요청 12/23): 우리가 낸 추천의 실적을 지우지 않고 계속 쌓는 통합 기록 → site/perf_db.json.
매일 아침 확정 때(오전 8시 반쯤) 무엇을 추천했는지 남기고(snapshot), 그날 일봉(9시~다음 날 9시)이 끝나면 결과를 채점(evaluate).
  종합 추천 15개 · 오를 성향 TOP5 · 🔥 급등 상자 · ⚡ 장중 신호  vs  같은 날 전체 코인(거래대금 1억 이상)
채점: 추천 때 가격 대비 그날 최고가 +20% 이상(급등) · 최저가 -15% 이하(급락) · 종가 오름 · 종가 변화
그날 쓰던 점수 방식(ver)과 모델 재학습 기록을 같이 남겨서, 방식이 바뀐 뒤 성적이 좋아졌는지 볼 수 있게 함."""
import json, os
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "perf_db.json")
TYPES = [("pick", "종합 추천 15"), ("tend", "📈 오를 성향 5"), ("strong", "🔥 급등 상자"), ("intra", "⚡ 장중 신호"), ("mkt", "전체 코인 (비교 기준)")]
# 점수 방식이 바뀐 날 (화면 '학습·변경 기록'에도 나옴)
CHANGES = [
    ("2026-12-21", "거래량 점수 (5일 흐름 30 · 오늘 거래대금 25 · 1시간 몰림 15 …)"),
    ("2026-12-22", "다음 날 +20% 급등 확률 모델 도입 (급등 70 · 거래량 30)"),
    ("2026-12-23", "종합 추천 = 급등 30 · 오를 성향 30 · 거래량 40, 예측 시간 맞춤(9시 마감 직전 확정), 시총 큰 코인 제외"),
    ("2026-12-25", "유의 종목도 후보·급등에 포함 (사용자 요청)"),
]


def ver_of(d):
    v = CHANGES[0][1]
    for c, t in CHANGES:
        if d >= c:
            v = t
    return v


def _load():
    try:
        return json.load(open(PATH, encoding="utf-8"))
    except Exception:
        return {"snap": {}, "days": {}}


def snapshot(pinfo, tend, strong):
    """확정된 날 한 번: 오를 성향 TOP5 · 급등 상자를 그때 가격과 함께 남김 (종합 추천은 picks_hist.json 에 이미 있음)"""
    db = _load()
    if not pinfo or pinfo.get("mode") != "final":
        return
    d = pinfo["d"]
    if d in db["snap"]:
        return
    db["snap"][d] = {"tend": [[x["m"], x.get("name"), x.get("price")] for x in (tend or []) if not x.get("big")][:5],
                     "strong": [[x["m"], x.get("name"), x.get("price")] for x in ((strong or {}).get("list") or []) if not x.get("big")]
                     if (strong or {}).get("date") == d else []}
    json.dump(db, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


def _score(items, rows):
    """items = [[m, name, 추천 때 가격]] → 결과 목록"""
    out = []
    for m, name, p0 in items:
        r = rows.get(m)
        if not r or not p0:
            continue
        out.append({"m": m, "name": name, "hi": round(r[4] / p0 - 1, 4), "lo": round(r[5] / p0 - 1, 4), "cl": round(r[2] / p0 - 1, 4)})
    return out


def _agg(lst):
    n = len(lst)
    if not n:
        return None
    return {"n": n, "up": round(sum(x["hi"] >= .2 for x in lst) / n, 4), "dn": round(sum(x["lo"] <= -.15 for x in lst) / n, 4),
            "rise": round(sum(x["cl"] > 0 for x in lst) / n, 4), "cl": round(sum(x["cl"] for x in lst) / n, 4)}


def evaluate(cand, picks_hist, intra_state, miss_hist):
    """일봉이 끝난 날 채점. cand 에 그날 행이 있으면 끝난 것."""
    db = _load()
    byday = {}
    for m, rs in cand.items():
        for r in rs[-15:]:
            byday.setdefault(r[0], {})[m] = r
    days = set(picks_hist) | set(db["snap"]) | {x.get("day") for x in intra_state.get("hist", []) if x.get("day")}
    changed = False
    for d in sorted(days):
        if d in db["days"] or d not in byday:
            continue
        rows = byday[d]
        T = {}
        T["pick"] = _score([[x[0], x[1], x[2]] for x in picks_hist.get(d, [])[:15]], rows)
        sn = db["snap"].get(d, {})
        T["tend"] = _score(sn.get("tend", []), rows)
        T["strong"] = _score(sn.get("strong", []), rows)
        T["intra"] = [{"m": x["m"], "name": x["name"], "hi": round(max(x.get("hi") or 0, rows[x["m"]][4]) / x["price"] - 1, 4) if x["m"] in rows else round((x.get("hi") or x["price"]) / x["price"] - 1, 4),
                       "lo": round((x.get("lo") or x["price"]) / x["price"] - 1, 4), "cl": round(rows[x["m"]][2] / x["price"] - 1, 4) if x["m"] in rows else 0}
                      for x in intra_state.get("hist", []) if x.get("day") == d and x.get("price") and not x.get("big")]
        T["mkt"] = [{"m": m, "name": "", "hi": r[4] / r[3] - 1, "lo": r[5] / r[3] - 1, "cl": r[2] / r[3] - 1} for m, r in rows.items() if r[1] >= 1e8 and r[3]]
        md = (miss_hist or {}).get("days", {}).get(d)
        db["days"][d] = {"ver": ver_of(d), "agg": {k: _agg(v) for k, v in T.items()},
                         "items": {k: v for k, v in T.items() if k != "mkt"},
                         "catch": [sum(1 for x in md["list"] if x["caught"]), len(md["list"])] if md else None}
        changed = True
    if changed:
        json.dump(db, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return db


def report(db, retrain_log, learn_rep):
    days = sorted(db["days"])

    def total(ds):
        out = {}
        for k, _ in TYPES:
            L = [db["days"][d]["agg"].get(k) for d in ds if db["days"][d]["agg"].get(k)]
            n = sum(a["n"] for a in L)
            out[k] = {"n": n, "days": len(L), **({f: round(sum(a[f] * a["n"] for a in L) / n, 4) for f in ("up", "dn", "rise", "cl")} if n else {})}
        c = [db["days"][d]["catch"] for d in ds if db["days"][d].get("catch")]
        out["catch"] = [sum(a for a, b in c), sum(b for a, b in c)]
        return out

    weeks = {}
    for d in days:
        y, w, _ = date.fromisoformat(d).isocalendar()
        weeks.setdefault(f"{y}-W{w:02d}", []).append(d)
    vers = {}
    for d in days:
        vers.setdefault(db["days"][d]["ver"], []).append(d)
    return {"types": TYPES, "all": total(days), "last7": total(days[-7:]),
            "weeks": [{"w": w, "from": ds[0], "to": ds[-1], **total(ds)} for w, ds in sorted(weeks.items())][-12:],
            "vers": [{"ver": v, "from": ds[0], "to": ds[-1], **total(ds)} for v, ds in vers.items()],
            "changes": CHANGES, "retrain": (retrain_log or [])[-6:],
            "learn": {k: (learn_rep or {}).get(k) for k in ("nd", "minDays", "base", "w", "eff", "names")},
            "log": [{"d": d, "ver": db["days"][d]["ver"], "agg": db["days"][d]["agg"], "catch": db["days"][d].get("catch"),
                     "items": db["days"][d]["items"]} for d in days[-14:][::-1]],
            "ndays": len(days), "since": days[0] if days else None}
