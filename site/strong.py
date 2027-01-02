"""매일 아침 8시 50분쯤: '급등 가능성 매우 강한 코인' (사용자 요청 12/22).
업비트 일봉은 오전 9시에 바뀌니, 8시 30분 뒤 실행에서 거의 끝난 오늘 일봉까지 넣어 다음 일봉(9시~다음 날 9시)의 +20% 급등 확률을 계산.
기준 (2024~ 검증, 처음 보는 기간):
  매우 강함 = 확률 20% 이상 → 실제 급등 21.6% / 급락(-15%) 26.3% / 종가 평균 -2.3%  (전체 평균 1.9% / 1.3%)
  확신(알림) = 확률 35% 이상 → 실제 급등 33.3% / 급락 33.3% / 종가 평균 -4.5%  (약 4%의 날에만 나옴)
결과는 site/strong.json 에 저장, 다음 날 아침까지 그대로 보여 줌."""
import json, os
from datetime import timedelta
import upmodel

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "strong.json")
STRONG, SURE, MAXN = .20, .35, 5
TIER = {"strong": {"p": STRONG, "up": 21.6, "dn": 26.3, "cl": -2.3}, "sure": {"p": SURE, "up": 33.3, "dn": 33.3, "cl": -4.5}}


def update(cand, live, markets, tick, now, force=False):
    try:
        st = json.load(open(PATH, encoding="utf-8"))
    except Exception:
        st = {}
    today = f"{now:%Y-%m-%d}"
    morning = now.hour == 8 and now.minute >= 30
    late = now.hour == 9 and now.minute < 40 and st.get("date") != today   # 실행이 늦어진 날
    if not (force or morning or late or not st):
        return st
    use_live = live if now.hour == 8 else None   # 9시가 넘으면 어제 일봉이 이미 마감됨
    up, _ = upmodel.predict20(cand, use_live)
    lst = []
    for m, p in sorted(up.items(), key=lambda kv: -kv[1]):
        if p < STRONG or sum(not x["big"] for x in lst) >= MAXN:
            break
        t = tick.get(m, {})
        lst.append({"m": m, "name": markets.get(m, {}).get("name", m), "p": round(p, 4), "sure": p >= SURE, "big": m in upmodel.BIG, "warn": bool(markets.get(m, {}).get("warn")),
                    "price": t.get("trade_price"), "v24": t.get("acc_trade_price_24h")})
    st = {"date": today if now.hour >= 8 else st.get("date", today), "at": f"{now.month}월 {now.day}일 {now:%H:%M}",
          "list": lst, "alert": [x["m"] for x in lst if x["sure"] and not x["big"]], "tier": TIER, "early": not (morning or late)}
    json.dump(st, open(PATH, "w", encoding="utf-8"), ensure_ascii=False)
    return st


# ---------- 장중 신호 (사용자 요청 12/22 밤) ----------
# 매시간 실행 때 진행 중인 오늘 일봉(거래대금은 지금 속도로 하루치 환산)으로 같은 모델을 돌려
# 확률이 '확신'(35%) 이상으로 새로 올라온 코인을 장중 신호로 올림. 낮 12시 전(일봉 3시간 미만)은 흔들려서 안 봄.
# 아직 과거 검증이 안 된 방식이라, 잡힌 뒤 다음 날 오전 9시까지 최고가·최저가를 기록해 실제 결과를 쌓음.
INTRA = os.path.join(HERE, "intra.json")
INTRA_P = .40   # 사용자 요청 12/22: 장중엔 확실한 신호가 매우 높은 코인만 (과거 2024~ 이 수준: 급등 35.6%, 급락 33.3%, 2.5%의 날에만)


def intraday(cand, live, markets, tick, now):
    try:
        st = json.load(open(INTRA, encoding="utf-8"))
    except Exception:
        st = {"day": None, "list": [], "hist": []}
    day = f"{now:%Y-%m-%d}" if now.hour >= 9 else f"{(now - timedelta(days=1)):%Y-%m-%d}"   # 거래일(9시 시작)
    if st.get("day") != day:   # 새 거래일: 어제 신호 결과를 기록으로 옮김
        for x in st.get("list", []):
            st["hist"].append({k: x.get(k) for k in ("day", "t", "m", "name", "p", "price", "hi", "lo", "last")})
        st["hist"] = st["hist"][-200:]
        st["day"], st["list"] = day, []
    for x in st["list"]:   # 잡힌 뒤 가격 추적
        pr = tick.get(x["m"], {}).get("trade_price")
        if pr:
            x["hi"], x["lo"], x["last"] = max(x.get("hi", pr), pr), min(x.get("lo", pr), pr), pr
    new = []
    el = (now.hour - 9) % 24 + now.minute / 60   # 오늘 일봉이 진행된 시간
    if 3 <= el <= 23.5 and live:
        k = 24 / el
        lv = {m: [r[0], r[1] * k] + list(r[2:]) for m, r in live.items()}
        up, _ = upmodel.predict20(cand, lv)
        have = {x["m"] for x in st["list"]}
        for m, p in sorted(up.items(), key=lambda kv: -kv[1]):
            if p < INTRA_P:
                break
            if m in have:   # 12/25 사용자 요청: 유의 종목도 포함
                continue
            pr = tick.get(m, {}).get("trade_price")
            x = {"day": day, "t": f"{now:%H:%M}", "m": m, "name": markets.get(m, {}).get("name", m), "p": round(p, 4), "warn": bool(markets.get(m, {}).get("warn")),
                 "price": pr, "hi": pr, "lo": pr, "last": pr, "big": m in upmodel.BIG}
            st["list"].append(x)
            if not x["big"]:   # 알림은 기본 제외 목록(시총 아주 큰 코인) 빼고
                new.append(x)
    json.dump(st, open(INTRA, "w", encoding="utf-8"), ensure_ascii=False)
    h = [x for x in st["hist"] if x.get("price")]
    res = {"n": len(h), "hit": sum(1 for x in h if x["hi"] >= x["price"] * 1.2), "crash": sum(1 for x in h if x["lo"] <= x["price"] * .85)}
    return {"day": day, "list": st["list"], "res": res}, new


def notify(new, title):
    """알림: 저장소 맨 위 alert.json 에 남기면 워크플로가 GitHub 이슈로 올려 → 저장소 주인에게 GitHub 메일·앱 알림이 감.
    (사용자 요청: 설치 없이 바로. Claude 예약 작업은 1시간보다 자주 못 돌림.) ntfy_topic.txt 가 있으면 ntfy 로도 보냄."""
    if new:
        ap = os.path.join(os.path.dirname(HERE), "alert.json")
        try:
            al = json.load(open(ap, encoding="utf-8"))
        except Exception:
            al = []
        nm = lambda x: x['name'] + ("(유의)" if x.get("warn") else "")
        al.append({"title": title + ": " + ", ".join(f"{nm(x)} {x['p'] * 100:.0f}%" for x in new),
                   "body": "\n".join(f"- **{x['name']}** · 다음 날 +20% 확률 {x['p'] * 100:.1f}%" + (f" · 잡힐 때 가격 {x['price']:,}" if x.get('price') else '') for x in new)
                   + "\n\n과거(2024~) 이 수준 코인은 열 번 중 서너 번 +20% 급등했지만, 비슷하게 -15% 급락도 있었어요. 손절 기준 먼저!\n\nhttps://juntae245.github.io"})
        json.dump(al, open(ap, "w", encoding="utf-8"), ensure_ascii=False)
    try:
        topic = open(os.path.join(HERE, "ntfy_topic.txt"), encoding="utf-8").read().strip()
    except Exception:
        return
    if not topic or not new:
        return
    import urllib.request
    body = "\n".join(f"{x['name']}{' ⚠유의 종목' if x.get('warn') else ''} · 다음 날 +20% 확률 {x['p'] * 100:.0f}%" for x in new)
    body += "\n크게 오르는 만큼 크게 떨어지기도 해요. 손절 기준 먼저!"
    msg = {"topic": topic, "title": title, "message": body, "click": "https://juntae245.github.io", "tags": ["fire"], "priority": 5}   # 5 = 가장 높음: 긴 진동 + 화면에 뜸 (사용자 요청 12/25)
    req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:
        print("ntfy 실패:", e)


def push(title, body, priority=3, tags=("chart_with_upwards_trend",)):
    """ntfy 로 일반 알림 (매일 아침 요약 등). 사용자 요청 12/27: 신호가 없을 때도 앱이 살아 있는지 알 수 있게."""
    try:
        topic = open(os.path.join(HERE, "ntfy_topic.txt"), encoding="utf-8").read().strip()
    except Exception:
        return
    import urllib.request
    msg = {"topic": topic, "title": title, "message": body, "click": "https://juntae245.github.io", "tags": list(tags), "priority": priority}
    req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode("utf-8"), method="POST", headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=15)
    except Exception as e:
        print("ntfy 실패:", e)
