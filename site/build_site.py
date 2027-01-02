#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""업비트 데이터를 모아 사이트 폴더(publish/)에 index.html + data.json 으로 저장.
GitHub Actions 가 매시간 실행해 GitHub Pages 로 올립니다. (분석 결과·차트용 캔들은 미리 계산, 현재 시세는 페이지가 업비트에서 바로 받음)"""
import json, os, shutil, sys, time, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "publish")
API = "https://api.upbit.com/v1"
KST = timezone(timedelta(hours=9))
_last = [0.0]


def get(path, params=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for a in range(6):
        w = 0.12 - (time.time() - _last[0])
        if w > 0:
            time.sleep(w)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "upbit-site-builder/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if a == 5:
                raise
            time.sleep(0.6 * (a + 1) if e.code == 429 else 0.5)
        except (urllib.error.URLError, TimeoutError):
            if a == 5:
                raise
            time.sleep(1)


def main():
    allm = get("/market/all", {"isDetails": "true"})
    markets = {}
    for m in allm:
        if m["market"].startswith("KRW-"):
            ev = m.get("market_event") or {}
            markets[m["market"]] = {"name": m["korean_name"],
                                    "warn": (m.get("market_warning", "NONE") != "NONE") or bool(ev.get("warning")),
                                    "caution": [k for k, v in (ev.get("caution") or {}).items() if v]}
    codes = list(markets)
    tick = {}
    for i in range(0, len(codes), 100):
        for t in get("/ticker", {"markets": ",".join(codes[i:i + 100])}):
            tick[t["market"]] = {k: t[k] for k in ("trade_price", "acc_trade_price_24h", "signed_change_rate", "trade_date_kst")}
    today = tick.get("KRW-BTC", {}).get("trade_date_kst", "")
    cand, live = {}, {}
    for n, m in enumerate(codes, 1):
        try:
            c = get("/candles/days", {"market": m, "count": 200})
        except Exception:
            cand[m] = []
            continue
        rowsx = [[x["candle_date_time_kst"][:10], round(x["candle_acc_trade_price"]), x["trade_price"],
                  x["opening_price"], x["high_price"], x["low_price"],
                  datetime.fromisoformat(x["candle_date_time_utc"]).replace(tzinfo=timezone.utc)] for x in reversed(c)]
        nowu = datetime.now(timezone.utc)
        cand[m] = [r[:6] for r in rowsx if r[6] + timedelta(days=1) <= nowu]   # 끝난 날만
        lv = [r[:6] for r in rowsx if r[6] + timedelta(days=1) > nowu]          # 진행 중인 오늘
        if lv:
            live[m] = lv[-1]
        if n % 100 == 0:
            print(f"{n}/{len(codes)}", flush=True)
    import picks as P
    # 1시간·4시간 캔들 (코인 차트용, hc/0~31.json 으로 나눠 저장) + 후보 점수용 1시간 몰림(hr)
    hr, hc = {}, {}
    for n, m in enumerate(codes, 1):
        one = {}
        for unit, key in ((60, "h1"), (240, "h4")):
            try:
                c = get(f"/candles/minutes/{unit}", {"market": m, "count": 200})
            except Exception:
                continue
            one[key] = [[int(datetime.fromisoformat(x["candle_date_time_kst"]).replace(tzinfo=timezone.utc).timestamp()),
                         round(x["candle_acc_trade_price"]), x["trade_price"], x["opening_price"], x["high_price"], x["low_price"]]
                        for x in reversed(c)]
            if unit == 60 and len(c) >= 26 and tick.get(m, {}).get("acc_trade_price_24h", 0) >= 3e8:
                v = [x["candle_acc_trade_price"] for x in c]   # 최신 → 과거, 0번은 진행 중
                hr[m] = [round(v[1]), round(sum(v[2:26]) / 24)]
        if one:
            hc[m] = one
        if n % 100 == 0:
            print(f"시간 캔들 {n}/{len(codes)}", flush=True)
    os.makedirs(os.path.join(OUT, "hc"), exist_ok=True)
    shards = [{} for _ in range(32)]
    for m, v in hc.items():
        shards[sum(map(ord, m)) % 32][m] = v
    for i, sh in enumerate(shards):
        with open(os.path.join(OUT, "hc", f"{i}.json"), "w", encoding="utf-8") as f:
            json.dump(sh, f, separators=(",", ":"))
    try:   # 뉴스·정보 탭: 업비트 공지 → news.json
        import fetch_news
        news = fetch_news.main(markets)
    except Exception as e:
        print("news 실패:", e)
        try:
            news = json.load(open(os.path.join(HERE, "news.json"), encoding="utf-8"))
        except Exception:
            news = {}
    json.dump(news, open(os.path.join(OUT, "news.json"), "w", encoding="utf-8"), ensure_ascii=False)
    import learn as LR
    W, wnote = LR.weights(P.W_LIVE)   # 쌓인 채점 결과로 조금씩 조정된 점수 비중
    allp0, nuniv = P.live_picks(markets, tick, cand, hr, news, W, live, datetime.now(KST))
    allp = [p for p in allp0 if not p.get("big")]          # 기본 제외 목록(시총 아주 큰 코인)은 후보·기록에서 뺌
    bigp = [p for p in allp0 if p.get("big")]              # 사용자가 제외 목록에서 빼면 화면이 다시 끼워 넣음
    now = datetime.now(KST)
    at = f"{now.month}월 {now.day}일 {now:%H:%M}"
    # 오전 8시 반~오후 5시는 확정 후보 유지, 오후 5시~다음날 오전 8시 반은 매시간 다시 선별
    plist, pinfo, rec = P.schedule(allp, now, at, tick, hc)
    record = P.record_and_score(rec, cand, tick)
    sim = P.simulate(cand)
    if sim and any(p.get('up') is not None for p in allp[:5]):   # 오를 확률 모델 검증 결과 (2017~2023 학습 → 2024~ 확인)
        sim['mix'] = {'up': .030, 'upAll': .019, 'dn': .019, 'dnAll': .015, 'rise': .463, 'riseAll': .454, 'cl': .0004, 'clAll': -.0015, 'surgeOnly': [.057, .040, .419, -.0042], 'riseOnly': [.009, .009, .498, .0013]}
    lrep = LR.report(W, wnote)
    try:   # 관심 탭 'AI 데이터': 계속 지켜볼 코인 자동 관리
        import aiwatch
        aiw = aiwatch.update(allp, pinfo, plist, markets, tick, news, lrep["days"], at)
    except Exception as e:
        print("aiwatch 실패:", e)
        aiw = None
    try:   # 급등 조건 분석: '조용히 고점 근처' 조건의 오늘 코인과 실제 성과
        import surge
        sg = surge.update(cand, live, markets, tick)
        try:
            sg["s20"] = surge.update20(cand, live, markets, tick)
        except Exception as e:
            print("surge20 실패:", e)
    except Exception as e:
        print("surge 실패:", e)
        sg = None
    try:   # 매일 아침 8시 30분 뒤 실행: 급등 가능성 매우 강한 코인 (site/strong.py)
        import strong
        stg = strong.update(cand, live, markets, tick, now, force=os.environ.get("FORCE_STRONG") == "1")
        if stg and (stg.get("at") == at) and not stg.get("early") and stg.get("alert"):   # 방금 아침 계산에서 확신 코인
            strong.notify([x for x in stg["list"] if x["sure"] and not x.get("big")], "오늘 아침 확신 급등 코인")
        if stg and (stg.get("at") == at) and not stg.get("early"):   # 매일 아침 요약 알림 (사용자 요청 12/27: 신호 없는 날도 매일 한 번)
            try:
                L = [x for x in stg.get("list", []) if not x.get("big")]
                top = [p for p in plist if not p.get("big")][:5]
                body = ("🔥 급등 가능성: " + (", ".join(f"{x['name']}{'(유의)' if x.get('warn') else ''} {x['p'] * 100:.0f}%" for x in L) if L else "오늘은 기준(20%) 넘는 코인 없음"))
                body += "\n⭐ 종합 추천: " + (", ".join(f"{i + 1}.{p['name']}" for i, p in enumerate(top)) if top else "-")
                body += "\n크게 오를 수 있는 만큼 크게 떨어지기도 해요."
                strong.push(f"오늘의 후보 ({now:%m/%d})", body, priority=4)   # 4 = 진동 + 화면에 뜸 (사용자: 진동으로 받고 싶음)
            except Exception as e:
                print("아침 요약 실패:", e)
        if os.environ.get("NTFY_TEST") == "1":
            strong.notify([{"name": "시험 알림 (실제 신호 아님)", "p": 0}], "업비트 사이트 알림 연결 확인")
        try:
            intra, new = strong.intraday(cand, live, markets, tick, now)
            stg = dict(stg or {}, intra=intra)
            strong.notify(new, "장중 급등 신호")
        except Exception as e:
            print("장중 신호 실패:", e)
    except Exception as e:
        print("strong 실패:", e)
        stg = None
    try:   # 급등 분석 탭: 오늘 급등한 코인을 우리가 잡았나, 못 잡았다면 왜 (site/miss.py)
        import miss
        if sg is not None:
            sg["miss"] = miss.update(cand, live, markets, tick, now, news)
    except Exception as e:
        print("놓친 분석 실패:", e)
    try:   # 코인 정보 탭: 시총·분류 (CoinGecko, 하루 한 번)
        import fetch_coininfo
        cinfo = fetch_coininfo.update(list(markets), force=os.environ.get("FORCE_COININFO") == "1")
    except Exception as e:
        print("코인 정보 실패:", e)
        try:
            cinfo = json.load(open(os.path.join(HERE, "coininfo.json"), encoding="utf-8"))
        except Exception:
            cinfo = None
    # 실시간 순위 탭: 지난 갱신 때 거래대금 순위 (순위 변동 비교용)
    rp = os.path.join(HERE, "rank_prev.json")
    try:
        prev = json.load(open(rp, encoding="utf-8"))
    except Exception:
        prev = {}
    ranks = {m: i + 1 for i, m in enumerate(sorted(tick, key=lambda m: -tick[m]["acc_trade_price_24h"]))}
    json.dump({"at": at, "r": ranks}, open(rp, "w", encoding="utf-8"))
    tend = sorted([p for p in allp0 if p.get("g") is not None], key=lambda p: -p["g"])[:25]   # 화면이 제외 목록 빼고 5개   # 오를 성향 TOP 5 (오를 확률 모델만)
    tend = [{k: p.get(k) for k in ("m", "name", "price", "g", "gRate", "v24", "chg", "big", "up", "dn", "ratio", "r5", "why")} for p in tend]
    perf_rep = None
    try:   # 자체 검진 탭: 추천 실적 통합 기록 (site/perf.py)
        import perf
        perf.snapshot(pinfo, tend, stg)
        ld = lambda f, dv: json.load(open(os.path.join(HERE, f), encoding="utf-8")) if os.path.exists(os.path.join(HERE, f)) else dv
        pdb = perf.evaluate(cand, ld("picks_hist.json", {}), ld("intra.json", {}), ld("miss_hist.json", {}))
        perf_rep = perf.report(pdb, ld("retrain_log.json", []), lrep)
    except Exception as e:
        print("자체 검진 실패:", e)
    data = {"at": at, "markets": markets, "tick": tick, "cand": cand, "live": live,
            "hr": hr, "picks": plist, "pinfo": pinfo, "learn": lrep, "aiw": aiw, "nuniv": nuniv, "record": record, "sim": sim,
            "prevRank": prev.get("r", {}), "prevAt": prev.get("at"), "surge": sg, "strong": stg, "tend": tend, "bigPicks": bigp, "bigList": sorted(P.BIG), "perf": perf_rep}
    import hashlib   # 화면 버전: 휴대폰 브라우저가 옛 화면을 기억하고 있으면 새 화면으로 바꾸게
    page = open(os.path.join(HERE, "upbit-volume.html"), encoding="utf-8").read()
    data["ver"] = hashlib.md5(page.encode("utf-8")).hexdigest()[:8]
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(page.replace("__PAGE_VER__", data["ver"]))
    shutil.copy(os.path.join(HERE, "lwc-5.1.0.js"), os.path.join(OUT, "lwc-5.1.0.js"))   # 차트 라이브러리를 사이트에 직접 둠 (외부 CDN 막혀도 차트 뜨게)
    if cinfo:
        json.dump(cinfo, open(os.path.join(OUT, "coininfo.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("저장:", OUT, data["at"], len(markets), "개 코인")
    try:  # 해외 선물(롱·숏·청산) 데이터
        import fetch_futures
        fetch_futures.main()
    except Exception as e:
        print("futures 실패:", e)


if __name__ == "__main__":
    main()
