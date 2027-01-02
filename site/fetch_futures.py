#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OKX 비트코인 선물 공개 데이터 → publish/futures.json
롱·숏 비율(전체 계정 / 상위 트레이더 계정·포지션), 미결제약정, 테이커 매수·매도, 펀딩비, 청산 물량.
청산은 매번 지난 기록에 이어 붙여(liq_hist.json) 7일치를 유지합니다.
바이낸스·바이비트는 이 서버 위치에서 접속이 거부돼 OKX만 씁니다."""
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "publish", "futures.json")
HIST = os.path.join(HERE, "liq_hist.json")
API = "https://www.okx.com/api/v5"
KST = timezone(timedelta(hours=9))
CT_VAL = 0.01  # BTC-USDT-SWAP 계약 1개 = 0.01 BTC


def get(path, **params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    for a in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 upbit-site-builder"})
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode("utf-8"))
            if d.get("code") == "0":
                return d["data"]
            raise RuntimeError(d.get("msg"))
        except Exception:
            if a == 3:
                raise
            time.sleep(1 + a)


def series(path, n=48, **p):
    d = get(path, **p)
    return [[int(x[0])] + [float(v) for v in x[1:]] for x in d[:n]][::-1]  # 오래된 → 최신


def liquidations(since_ms):
    """since_ms 이후 체결된 BTC-USDT 무기한 청산을 모두 가져옴 (최근 → 과거로 페이지)."""
    out, after = [], None
    for _ in range(120):
        p = dict(instType="SWAP", instFamily="BTC-USDT", state="filled", limit=100)
        if after:
            p["after"] = after
        d = get("/public/liquidation-orders", **p)
        det = d[0]["details"] if d else []
        if not det:
            break
        for x in det:
            ts = int(x["ts"])
            if ts > since_ms:
                out.append((ts, x["posSide"], float(x["sz"]) * CT_VAL * float(x["bkPx"]), float(x["bkPx"])))
        mn = min(int(x["ts"]) for x in det)
        if mn <= since_ms:
            break
        after = mn
        time.sleep(0.12)
    return out


def main():
    now = int(time.time() * 1000)
    try:
        hist = json.load(open(HIST, encoding="utf-8"))
    except Exception:
        hist = {"last": 0, "hours": {}, "big": []}
    since = max(hist.get("last", 0), now - 24 * 3600 * 1000)
    new = liquidations(since)
    hours = hist.get("hours", {})
    for ts, side, usd, px in new:
        h = str(ts // 3600000 * 3600000)
        b = hours.setdefault(h, [0.0, 0.0])
        b[0 if side == "long" else 1] += usd
    cut = now - 7 * 24 * 3600 * 1000
    hours = {k: v for k, v in hours.items() if int(k) >= cut}
    big = [b for b in hist.get("big", []) if b[0] >= now - 24 * 3600 * 1000] + [[ts, side, round(usd), px] for ts, side, usd, px in new]
    big = sorted(big, key=lambda b: -b[2])[:12]
    last = max([hist.get("last", 0)] + [n[0] for n in new])
    json.dump({"last": last, "hours": hours, "big": big, "since": hist.get("since") or since}, open(HIST, "w", encoding="utf-8"))

    tk = get("/market/ticker", instId="BTC-USDT-SWAP")[0]
    fr = get("/public/funding-rate", instId="BTC-USDT-SWAP")[0]
    fh = get("/public/funding-rate-history", instId="BTC-USDT-SWAP", limit=21)
    data = {
        "at": datetime.now(KST).strftime("%-m월 %-d일 %H:%M"),
        "source": "OKX (BTC-USDT 무기한 선물)",
        "price": float(tk["last"]), "open24": float(tk["open24h"]), "high24": float(tk["high24h"]), "low24": float(tk["low24h"]),
        "acct": series("/rubik/stat/contracts/long-short-account-ratio", 48, ccy="BTC", period="1H"),
        "acctD": series("/rubik/stat/contracts/long-short-account-ratio", 30, ccy="BTC", period="1D"),
        "topAcct": series("/rubik/stat/contracts/long-short-account-ratio-contract-top-trader", 48, instId="BTC-USDT-SWAP", period="1H"),
        "topPos": series("/rubik/stat/contracts/long-short-position-ratio-contract-top-trader", 48, instId="BTC-USDT-SWAP", period="1H"),
        "oi": series("/rubik/stat/contracts/open-interest-volume", 48, ccy="BTC", period="1H"),
        "taker": series("/rubik/stat/taker-volume", 48, ccy="BTC", instType="CONTRACTS", period="1H"),
        "funding": {"rate": float(fr["fundingRate"]), "next": int(fr["fundingTime"])},
        "fundHist": [[int(x["fundingTime"]), float(x["realizedRate"] or x["fundingRate"])] for x in fh][::-1],
        "liq": sorted([[int(k), round(v[0]), round(v[1])] for k, v in hours.items()]),
        "liqSince": hist.get("since") or since,
        "liqBig": big,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(data, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("futures:", data["at"], "청산", len(new), "건 추가")


if __name__ == "__main__":
    main()
