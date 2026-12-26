#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""국내외 중요 뉴스(news_rss.py) + 업비트 공지 → news.json (뉴스·정보 탭).
매시간 자동 실행. 공지 제목으로 별(중요도)·호재/악재·관련 코인·거래지원 종료 일정을 정합니다.
공지를 못 받으면 지난 news.json 을 그대로 둡니다."""
import json, os, re, urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "news.json")
KST = timezone(timedelta(hours=9))
LIST = "https://api-manager.upbit.com/api/v1/announcements?os=web&page={p}&per_page=20&category=all"
LINK = "https://upbit.com/service_center/notice?id={id}"
KEEP_DAYS = 7


def fetch(page):
    req = urllib.request.Request(LIST.format(p=page), headers={
        "User-Agent": "Mozilla/5.0 (compatible; upbit-volume-site)", "Accept": "application/json",
        "Origin": "https://upbit.com", "Referer": "https://upbit.com/"})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8"))
    data = d.get("data") or {}
    return (data.get("notices") or []) + (data.get("fixed_notices") or [])


def classify(t):
    """제목 → (별, 분위기, 요약)"""
    if "거래지원 종료" in t:
        return 3, "악재", "업비트가 이 코인의 거래지원을 끝낸다고 알렸어요. 종료 시각 전에 꼭 확인하세요."
    if "유의 종목" in t or "유의종목" in t:
        if "해제" in t:
            return 3, "호재", "거래 유의 종목에서 풀렸어요. 거래지원 종료 걱정이 줄었다는 뜻이에요."
        if "연장" in t:
            return 3, "주의", "거래 유의 종목 기간이 늘어났어요. 아직 거래지원이 끝날 수 있어요."
        return 3, "악재", "거래 유의 종목으로 지정됐어요. 정해진 기간 뒤에 거래지원이 끝날 수 있어요."
    if "신규 거래지원" in t or "디지털 자산 추가" in t or "마켓 추가" in t:
        return 3, "호재", "업비트에 새로 거래가 열리는 코인이에요. 처음엔 가격이 크게 출렁일 수 있어요."
    if "입출금" in t and ("중단" in t or "일시" in t):
        return 1, "주의", "입금이나 출금이 잠시 막혀요. 거래는 보통 그대로 돼요."
    if "에어드랍" in t or "에어드롭" in t:
        return 1, "호재", "보유자에게 코인을 나눠 주는 이벤트 관련 공지예요."
    if "네트워크" in t or "업그레이드" in t or "하드포크" in t:
        return 1, "중립", "코인 네트워크 작업 관련 공지예요."
    return 1, "중립", "업비트 공지예요. 자세한 내용은 원문을 확인하세요."


def coins_in(t, markets):
    out = []
    for s in re.findall(r"\(([A-Z0-9]{1,15})\)", t):
        m = "KRW-" + s
        if m in markets and m not in out:
            out.append(m)
    return out


def delist_at(t, listed):
    """'... 거래지원 종료 안내 (1/18 15:00)' → 2027-01-18T15:00:00+09:00"""
    x = re.search(r"\((\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})\)", t)
    if not x:
        return None
    mo, d, h, mi = map(int, x.groups())
    y = listed.year + (1 if mo < listed.month else 0)
    return datetime(y, mo, d, h, mi, tzinfo=KST).isoformat()


def main(markets):
    try:
        old = json.load(open(FILE, encoding="utf-8"))
    except Exception:
        old = {"items": [], "delist": []}
    try:
        notices = fetch(1) + fetch(2)
    except Exception as e:
        print("업비트 공지 실패:", e)
        notices = []
    now = datetime.now(KST)
    cut = (now - timedelta(days=KEEP_DAYS)).date().isoformat()
    # 지난 RSS 항목은 매번 새로 고름 (그 외 항목은 7일 보관)
    items = {i["id"]: i for i in old.get("items", []) if i.get("date", "") >= cut and i.get("kind") != "rss"
             and not (i.get("source") == "업비트 공지" and i.get("stars") == 1 and not i.get("coins"))}
    try:
        import news_rss
        for i in news_rss.collect(markets):
            items[i["id"]] = i
    except Exception as e:
        print("뉴스 RSS 실패:", e)
    delist = {x["m"]: x for x in old.get("delist", [])}
    for n in notices:
        t = n.get("title") or ""
        try:
            listed = datetime.fromisoformat(n.get("first_listed_at") or n.get("listed_at")).astimezone(KST)
        except Exception:
            continue
        if listed.date().isoformat() < cut and "거래지원 종료" not in t:
            continue
        stars, tone, summ = classify(t)
        cs = coins_in(t, markets)
        url = LINK.format(id=n.get("id"))
        if "거래지원 종료" in t and cs:
            at = delist_at(t, listed)
            if at:
                for m in cs:
                    delist[m] = {**delist.get(m, {}), "m": m, "at": at, "url": url}
        if listed.date().isoformat() < cut:
            continue
        if stars == 1 and not cs:   # 코인과 상관없는 일반 공지는 빼기
            continue
        items[f"upbit-{n.get('id')}"] = {"id": f"upbit-{n.get('id')}", "date": listed.date().isoformat(),
                                         "stars": stars if cs or stars == 1 else max(1, stars - 1), "tone": tone,
                                         "coins": cs, "title": t, "summary": summ, "source": "업비트 공지", "url": url}
    keep = now - timedelta(days=1)
    dl = [x for x in delist.values() if datetime.fromisoformat(x["at"]) > keep]
    out = {"updated": f"{now.month}월 {now.day}일 {now:%H:%M}",
           "items": sorted(items.values(), key=lambda i: (i.get("date", ""), i.get("stars", 0)), reverse=True)[:45],
           "delist": sorted(dl, key=lambda x: x["at"])}
    json.dump(out, open(FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("공지", len(notices), "개 확인 · 뉴스", len(out["items"]), "개 · 종료 일정", len(dl), "개")
    return out


if __name__ == "__main__":
    main({})
