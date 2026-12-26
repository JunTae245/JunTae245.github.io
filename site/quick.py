"""장중 급등 신호 빠른 확인 (10분마다, 사용자 요청 12/22 "신호가 잡히면 즉시 알림").
전체 분석(매시간, 몇 분 걸림) 대신 현재가 한 번만 받아 오늘 일봉을 만들고, 사이트에 올라가 있는 data.json 의 일봉 기록으로
같은 장중 신호 계산(strong.intraday)만 함. 새 신호가 있으면 data.json 의 strong.intra 를 바꿔 커밋(워크플로가 올림)."""
import json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KST = timezone(timedelta(hours=9))
sys.path.insert(0, HERE)
import strong


def get(path, params):
    q = "&".join(f"{k}={v}" for k, v in params.items())
    for i in range(4):
        try:
            with urllib.request.urlopen(f"https://api.upbit.com/v1{path}?{q}", timeout=20) as r:
                return json.load(r)
        except Exception:
            time.sleep(1 + i)
    raise RuntimeError(path)


def main():
    d = json.load(open(os.path.join(ROOT, "data.json"), encoding="utf-8"))
    markets, cand = d["markets"], d["cand"]
    now = datetime.now(KST)
    day = f"{now:%Y-%m-%d}" if now.hour >= 9 else f"{now - timedelta(days=1):%Y-%m-%d}"
    codes = list(markets)
    tick, live = {}, {}
    for i in range(0, len(codes), 100):
        for t in get("/ticker", {"markets": ",".join(codes[i:i + 100])}):
            m = t["market"]
            tick[m] = {k: t[k] for k in ("trade_price", "acc_trade_price_24h", "signed_change_rate", "trade_date_kst")}
            live[m] = [day, round(t["acc_trade_price"]), t["trade_price"], t["opening_price"], t["high_price"], t["low_price"]]
    intra, new = strong.intraday(cand, live, markets, tick, now)
    print(now, "새 신호:", [x["name"] for x in new])
    if new:
        d.setdefault("strong", {})
        d["strong"] = dict(d["strong"] or {}, intra=intra)
        d["intraAt"] = f"{now:%H:%M}"
        json.dump(d, open(os.path.join(ROOT, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        open(os.path.join(ROOT, ".quick_new"), "w").write("1")
        strong.notify([x for x in new if not x.get("big")], "장중 급등 신호")   # 12/25 고침: 빠른 확인이 먼저 잡으면 알림이 빠졌음


if __name__ == "__main__":
    main()
