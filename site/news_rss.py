#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""국내외 코인 뉴스 RSS → 중요한 소식만 골라 news.json 항목으로.
AI 없이 제목·요약의 단어로 중요도(별)와 호재/악재를 정합니다. 무료로 매시간 돌아갑니다."""
import html, re, time, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; juntae245-upbit-site/1.0; +https://juntae245.github.io)"
# (이름, 주소, 한국어 여부)
FEEDS = [
    ("블록미디어", "https://www.blockmedia.co.kr/feed", True),
    ("구글뉴스", "https://news.google.com/rss/search?q=%EB%B9%84%ED%8A%B8%EC%BD%94%EC%9D%B8+when:2d&hl=ko&gl=KR&ceid=KR:ko", True),
    ("구글뉴스", "https://news.google.com/rss/search?q=%EA%B0%80%EC%83%81%EC%9E%90%EC%82%B0+OR+%EC%95%94%ED%98%B8%ED%99%94%ED%8F%90+when:2d&hl=ko&gl=KR&ceid=KR:ko", True),
    ("구글뉴스", "https://news.google.com/rss/search?q=%EC%97%85%EB%B9%84%ED%8A%B8+when:3d&hl=ko&gl=KR&ceid=KR:ko", True),
    ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", False),
    ("Cointelegraph", "https://cointelegraph.com/rss", False),
    ("Decrypt", "https://decrypt.co/feed", False),
    ("The Block", "https://www.theblock.co/rss.xml", False),
]

# 단어 → 점수. 합이 클수록 중요. (소문자로 비교)
BIG = ["해킹", "탈취", "hack", "exploit", "drained", "파산", "bankrupt", "상장폐지", "거래지원 종료", "delist",
       "etf 승인", "etf approv", "sec 승인", "기소", "indict", "fomc", "금리 인하", "금리 인상", "rate cut", "rate hike", "cuts rate", "cuts interest", "raises rate", "hikes rate",
       "기준금리", "업비트 상장", "upbit list", "신규 상장", "비상계엄", "전쟁", "war ", "관세", "tariff",
       "strategic bitcoin reserve", "비트코인 준비금", "출금 중단", "withdrawals halted", "사상 최고", "all-time high",
       "record high", "폭락", "crash", "급락", "plunge"]
MID = ["etf", "sec", "연준", "fed ", "fed's", "파월", "powell", "cpi", "물가", "규제", "regulat", "법안", "bill",
       "stablecoin", "스테이블코인", "블랙록", "blackrock", "바이낸스", "binance", "코인베이스", "coinbase", "상장", "listing",
       "언락", "unlock", "청산", "liquidat", "고래", "whale", "트럼프", "trump", "마이크로스트래티지", "strategy",
       "saylor", "세일러", "급등", "surge", "soar", "rally", "자금 유입", "inflow", "outflow", "유출", "금융위", "금감원",
       "가상자산", "업비트", "upbit", "빗썸", "bithumb", "테더", "tether", "리플", "xrp", "이더리움", "ethereum", "비트코인", "bitcoin"]
BAD = ["해킹", "탈취", "hack", "exploit", "drain", "파산", "bankrupt", "상장폐지", "거래지원 종료", "delist", "기소", "indict",
       "소송", "lawsuit", "sue", "폭락", "crash", "급락", "plunge", "하락", "drop", "fall", "slump", "유출", "outflow",
       "금리 인상", "rate hike", "출금 중단", "halt", "청산", "liquidat", "매도", "sell-off", "selloff", "전쟁", "관세", "tariff", "언락", "unlock"]
GOOD = ["승인", "approv", "급등", "surge", "soar", "rally", "rallies", "cuts rate", "상승", "jump", "rise", "gain", "사상 최고", "all-time high", "record high",
        "자금 유입", "inflow", "금리 인하", "rate cut", "상장", "listing", "launch", "출시", "매수", "buy", "준비금", "reserve", "partnership", "제휴"]
SKIP = ["시세]", "시황]", "뭐길래", "[요즘", "[인사]", "[부고]", "[칼럼]", "[기고]", "[사설]", "microsoft", "ai risks", "광고", "sponsored", "press release", "보도자료", "이벤트", "giveaway", "price prediction", "가격 예측", "전망:", "podcast", "weekly recap"]


def _text(el, tag):
    x = el.find(tag)
    return (x.text or "").strip() if x is not None and x.text else ""


def _clean(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    return re.sub(r"\s+", " ", s).strip()


def _date(s):
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=KST)
    return d.astimezone(KST)


def read_feed(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=15) as r:
        root = ET.fromstring(r.read())
    out = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        g = {c.tag.split("}")[-1]: c for c in it}
        title = _clean(g["title"].text if "title" in g else "")
        link = (g["link"].text or g["link"].get("href") or "").strip() if "link" in g else ""
        desc = _clean((g.get("description") if "description" in g else g.get("summary")).text if ("description" in g or "summary" in g) else "")
        when = _date((g["pubDate"].text if "pubDate" in g else g["published"].text if "published" in g else g["updated"].text if "updated" in g else "") or "")
        if title and link.startswith("https://") and when:
            out.append({"title": title, "url": link, "desc": desc, "at": when})
    return out


def _has(text, words):
    return [w for w in words if w in text]


def score(title, desc):
    t = (title + " " + desc[:300]).lower()
    tl = title.lower()
    if _has(tl, SKIP):
        return 0, None
    big, mid = _has(t, BIG), _has(t, MID)
    s = 3 * len(set(_has(tl, BIG))) + len(set(big)) + len(set(_has(tl, MID))) + 0.5 * len(set(mid))
    stars = 3 if s >= 6 else 2 if s >= 3.5 else 1 if s >= 2 else 0
    bad, good = len(_has(t, BAD)), len(_has(t, GOOD))
    tone = "악재" if bad > good else "호재" if good > bad else "주의" if big else "중립"
    return stars, tone


def coins_for(title, markets):
    out = []
    for m, k in markets.items():
        sym = m[4:]
        name = (k or {}).get("name", "") if isinstance(k, dict) else ""
        if (len(name) >= 3 and name in title) or (len(sym) >= 3 and re.search(r"(?<![A-Za-z])" + re.escape(sym) + r"(?![A-Za-z])", title)):
            out.append(m)
    for kw, m in (("비트코인", "KRW-BTC"), ("bitcoin", "KRW-BTC"), ("이더리움", "KRW-ETH"), ("ethereum", "KRW-ETH"),
                  ("리플", "KRW-XRP"), ("솔라나", "KRW-SOL"), ("solana", "KRW-SOL"), ("도지", "KRW-DOGE")):
        if kw in title.lower() and m in markets and m not in out:
            out.append(m)
    return out[:4] or ["KRW-BTC"]


def _grams(t):
    t = re.sub(r"[^0-9a-z가-힣]", "", t.lower())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _dup(g, gs):
    return any(len(g & h) / max(1, len(g | h)) > 0.33 for h in gs)


def _key(title):
    return re.sub(r"[^0-9a-z가-힣]", "", title.lower())[:24]


def collect(markets, days=3, limit=25):
    now = datetime.now(KST)
    picked, seen, log, grams = [], set(), [], []
    for src, url, ko in FEEDS:
        time.sleep(2)
        try:
            items = read_feed(url)
        except Exception as e:
            log.append(f"{src} 실패({str(e)[:40]})")
            continue
        n = 0
        for x in items:
            if x["at"] < now - timedelta(days=days) or x["at"] > now + timedelta(hours=1):
                continue
            stars, tone = score(x["title"], x["desc"])
            if stars < 2:
                continue
            name = src
            if src == "구글뉴스" and " - " in x["title"]:
                x["title"], name = x["title"].rsplit(" - ", 1)
                x["desc"] = ""
            k, g = _key(x["title"]), _grams(x["title"])
            if k in seen or _dup(g, grams):
                continue
            seen.add(k); grams.append(g)
            summ = x["desc"][:220] + ("…" if len(x["desc"]) > 220 else "")
            if not ko:
                summ = "해외 기사(영어)예요. " + summ
            picked.append({"id": f"rss-{x['at']:%m%d%H%M}-{k[:12]}", "date": x["at"].date().isoformat(), "at": x["at"].isoformat(),
                           "stars": min(3, stars), "tone": tone, "coins": coins_for(x["title"], markets), "title": x["title"],
                           "summary": summ or "아래 원문 보기를 누르면 기사 전체를 볼 수 있어요.", "source": name, "url": x["url"], "kind": "rss"})
            n += 1
        log.append(f"{src} {len(items)}개 중 {n}개")
        if items and not n:
            log.append("  예: " + " | ".join(f"{score(x['title'], x['desc'])[0]}:{x['title'][:40]}" for x in items[:4]))
    print("뉴스 RSS:", " · ".join(log))
    picked.sort(key=lambda i: (i["stars"], i["at"]), reverse=True)
    return picked[:limit]
