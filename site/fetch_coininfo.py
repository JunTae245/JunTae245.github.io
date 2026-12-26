"""코인 정보 탭 (사용자 요청 12/23): 시가총액·순위·공급량·최고가 + 분류(디파이·밈·AI 등).
업비트엔 이런 정보가 없어서 CoinGecko 공개 API(무료, 키 없음)에서 하루 한 번 받음 → site/coininfo.json.
업비트 심볼 ↔ CoinGecko: 시총 상위 1000개 중 같은 심볼이면 시총이 가장 큰 것으로 맞춤 (드물게 다른 코인과 섞일 수 있음).
분류는 아래 순서대로 처음 맞는 하나 (여러 분류에 속하면 전부 tags 에 남김)."""
import json, os, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "coininfo.json")
API = "https://api.coingecko.com/api/v3"
CATS = [("meme-token", "밈"), ("artificial-intelligence", "AI"), ("gaming", "게임"), ("real-world-assets-rwa", "RWA(실물자산)"),
        ("decentralized-finance-defi", "디파이"), ("layer-2", "레이어2"), ("layer-1", "레이어1"), ("metaverse", "메타버스"),
        ("oracle", "오라클"), ("storage", "저장소"), ("privacy-coins", "개인정보 보호"), ("payment-solutions", "결제"),
        ("exchange-based-tokens", "거래소 코인"), ("stablecoins", "스테이블코인")]
KST = timezone(timedelta(hours=9))


def get(path):
    for i in range(5):
        try:
            req = urllib.request.Request(API + path, headers={"Accept": "application/json", "User-Agent": "upbit-site/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise
        except OSError:
            pass
        time.sleep(20 * (i + 1))   # 무료 API 한도: 잠깐 쉬고 다시
    raise RuntimeError(path)


def markets(extra=""):
    return get(f"/coins/markets?vs_currency=krw&order=market_cap_desc&per_page=250&price_change_percentage=7d,30d{extra}")


def update(upbit_markets, force=False):
    try:
        old = json.load(open(PATH, encoding="utf-8"))
    except Exception:
        old = {}
    if not force and old.get("ts", 0) > time.time() - 20 * 3600:
        return old
    syms = {m[4:].lower(): m for m in upbit_markets}
    best, cat_ids = {}, {}
    for page in range(1, 6):   # 시총 상위 1250개
        for c in markets(f"&page={page}"):
            s = (c.get("symbol") or "").lower()
            if s in syms and (s not in best or (c.get("market_cap") or 0) > (best[s].get("market_cap") or 0)):
                best[s] = c
        time.sleep(7)
    for cid, name in CATS:
        try:
            for c in markets(f"&category={cid}"):
                cat_ids.setdefault(c["id"], []).append(name)
        except Exception as e:
            print("분류 실패:", cid, e)
        time.sleep(7)
    out = {}
    for s, c in best.items():
        tags = cat_ids.get(c["id"], [])
        out[syms[s]] = {"id": c["id"], "cg": c.get("name"), "rank": c.get("market_cap_rank"), "mcap": c.get("market_cap"), "fdv": c.get("fully_diluted_valuation"),
                        "circ": c.get("circulating_supply"), "total": c.get("total_supply"), "max": c.get("max_supply"),
                        "ath": c.get("ath"), "athChg": c.get("ath_change_percentage"), "athDate": (c.get("ath_date") or "")[:10],
                        "c7": c.get("price_change_percentage_7d_in_currency"), "c30": c.get("price_change_percentage_30d_in_currency"),
                        "vol": c.get("total_volume"), "cat": tags[0] if tags else "기타", "tags": tags}
    if len(out) < 50:   # 거의 못 받았으면 예전 것 유지
        print("코인 정보 너무 적음, 예전 것 유지:", len(out))
        return old
    now = datetime.now(KST)
    res = {"ts": time.time(), "at": f"{now.month}월 {now.day}일 {now:%H:%M}", "cats": [n for _, n in CATS] + ["기타"], "coins": out}
    json.dump(res, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("코인 정보:", len(out), "개")
    return res
