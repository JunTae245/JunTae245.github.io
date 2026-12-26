# -*- coding: utf-8 -*-
"""업비트 원화 마켓 전체의 일봉을 상장일부터 끝까지 받아 CSV 한 개로 저장합니다.
사용법: python3 collect_history.py [저장파일.csv.gz]"""
import csv, gzip, json, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.upbit.com/v1"
GAP = 0.125        # 초당 8번 (업비트 한도 초당 10번보다 낮게)
_lock, _next = threading.Lock(), [0.0]


def get(path):
    for n in range(8):
        with _lock:
            wait = max(0, _next[0] - time.time())
            _next[0] = max(_next[0], time.time()) + GAP
        time.sleep(wait)
        try:
            req = urllib.request.Request(API + path, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504): raise
        except OSError:
            pass
        time.sleep(min(1 + n, 5))
    raise RuntimeError("업비트 응답 없음: " + path)


def history(market):
    rows, to = {}, None
    while True:
        c = get(f"/candles/days?market={market}&count=200" + (f"&to={to}" if to else ""))
        new = [x for x in c if x["candle_date_time_utc"][:10] not in rows]
        for x in new:
            rows[x["candle_date_time_utc"][:10]] = [market, x["candle_date_time_utc"][:10], x["opening_price"],
                x["high_price"], x["low_price"], x["trade_price"], round(x["candle_acc_trade_price"])]
        if len(c) < 200 or not new:
            break
        to = c[-1]["candle_date_time_utc"] + "Z"
    return [rows[d] for d in sorted(rows)]


def main(out):
    markets = [m["market"] for m in get("/market/all") if m["market"].startswith("KRW-")]
    with ThreadPoolExecutor(6) as ex:
        data = list(ex.map(history, markets))
    today = time.strftime("%Y-%m-%d", time.gmtime())   # 진행 중인 오늘 봉은 뺌
    with gzip.open(out, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["market", "date", "open", "high", "low", "close", "value"])
        n = 0
        for rows in data:
            for r in rows:
                if r[1] < today:
                    w.writerow(r); n += 1
    print(f"코인 {len(markets)}개, 일봉 {n:,}개 저장: {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "upbit_days.csv.gz")
