"""1단계: 수집 노드.
공식 RSS(K-Startup 사업공고, 중소벤처기업부 공지·보도자료)와 구글 뉴스 RSS에서 모아 하나의 목록으로 만든다.
공식 RSS는 제목과 링크만 주고 요약이 없다. 요약(근거)은 선별 뒤 '원문 가져오기'에서 채운다.
"""
import datetime
import html
import re
import urllib.parse

import feedparser

import config


def clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def date_of(entry) -> str:
    """'YYYY-MM-DD'로 맞춘다. 중기부 RSS는 '20261217103138' 같은 숫자 날짜를 쓴다."""
    t = entry.get("published_parsed")
    if t:
        return datetime.date(*t[:3]).isoformat()
    raw = entry.get("published", "")
    m = re.match(r"(\d{4})(\d{2})(\d{2})", raw)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


def parse(url: str) -> list:
    feed = feedparser.parse(url, agent=config.USER_AGENT)
    if feed.bozo and not feed.entries:
        raise RuntimeError(f"RSS를 읽지 못함: {feed.bozo_exception}")
    return feed.entries


def from_kstartup() -> list[dict]:
    out = []
    for e in parse(config.KSTARTUP_RSS):
        link = html.unescape(e.get("link", "")).replace("http://", "https://", 1)
        out.append({"source": "K-Startup(RSS)", "title": clean(e.get("title")), "summary": "",
                    "link": link, "date": date_of(e)})
    return out


def from_mss(name: str, url: str) -> list[dict]:
    cutoff = (datetime.date.today() - datetime.timedelta(days=config.MSS_DAYS)).isoformat()
    out = []
    for e in parse(url):
        d = date_of(e)
        if d and d < cutoff:          # 오래된 글은 버린다
            continue
        out.append({"source": f"{name}(RSS)", "title": clean(e.get("title")), "summary": "",
                    "link": html.unescape(e.get("link", "")), "date": d})
    return out


def from_news(query: str) -> list[dict]:
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(f"{query} when:{config.NEWS_WINDOW}")
           + "&hl=ko&gl=KR&ceid=KR:ko")
    out = []
    for e in parse(url)[: config.NEWS_LIMIT]:
        out.append({"source": "구글뉴스(RSS)", "title": clean(e.get("title")), "summary": clean(e.get("summary")),
                    "link": e.get("link", ""), "date": date_of(e)})
    return out


def collect_node(state: dict) -> dict:
    jobs = [("K-Startup", from_kstartup)]
    jobs += [(name, lambda n=name, u=url: from_mss(n, u)) for name, url in config.MSS_BOARDS.items()]
    jobs += [(f"뉴스:{q}", lambda q=q: from_news(q)) for q in config.NEWS_QUERIES]
    articles, errors = [], list(state.get("errors", []))
    for name, fn in jobs:
        try:
            articles += fn()
        except Exception as ex:                    # 한 소스가 실패해도 나머지는 계속
            errors.append(f"수집 실패 {name}: {type(ex).__name__} {ex}")
    seen, unique = set(), []                       # 같은 제목은 한 번만
    for a in articles:
        key = re.sub(r"\W", "", a["title"])[:40]
        if key and key not in seen:
            seen.add(key)
            unique.append(a)
    return {"articles": unique, "errors": errors}
