"""3단계 앞부분: 원문 가져오기 노드.
공식 RSS에는 요약이 없어서, 고른 공고만 원문 페이지를 가져와 근거(evidence)로 쓴다.
 - K-Startup: 접수기간·지원대상·창업업력·지원내용 같은 칸을 뽑는다.
 - 중소벤처기업부: 글 본문 앞부분을 쓴다.
 - 뉴스: 원문을 가져오지 않고 RSS가 준 요약만 쓴다(언론사마다 구조가 달라서).
 - 공고 안에 '폐업'이 나오는 줄은 따로 모은다(독자가 꼭 확인해야 하는 조건).
가져온 원문은 요약의 근거로만 쓰고, 그대로 옮겨 발행하지 않는다.
"""
import datetime
import html
import re
import urllib.request

import config

FIELDS = ["접수기간", "신청기간", "지원대상", "대상연령", "창업업력", "지원분야", "지원내용", "주관기관명", "문의처"]


def page_lines(url: str) -> list[str]:
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    raw = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", raw)).replace("\xa0", " ")
    return [l.strip() for l in text.splitlines() if l.strip()]


def kstartup_evidence(lines: list[str]) -> str:
    out = []
    for f in FIELDS:
        for k, l in enumerate(lines):
            if l == f and k + 1 < len(lines):            # 칸 이름 다음 줄(들)이 값이다
                val = [lines[k + 1]]
                if k + 2 < len(lines) and lines[k + 2] in ("~",) and k + 3 < len(lines):
                    val += ["~", lines[k + 3]]
                out.append(f"{f}: {' '.join(val)}")
                break
    return "\n".join(out)


def body_evidence(lines: list[str], title: str) -> str:
    start = next((k for k, l in enumerate(lines) if title[:15] and title[:15] in l), 0)
    return "\n".join(lines[start:start + 80])


def closure_lines(lines: list[str]) -> list[str]:
    return [l[:200] for l in lines if "폐업" in l][:5]


def deadline_of(evidence: str) -> str:
    m = re.search(r"(?:접수기간|신청기간)[^\n]*?~\s*(\d{4})[-.](\d{2})[-.](\d{2})", evidence)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


MONEY = re.compile(r"\d[\d,.]*\s*(?:천만|백만|만|억)?\s*원")


def funding_of(evidence: str) -> str:
    """원문에서 돈 지원의 근거를 찾는다. '지원내용' 칸이 있으면 그 칸만, 없으면 본문 전체를 본다.
    찾으면 그 말을, 못 찾으면 빈 글자를 돌려준다."""
    m = re.search(r"지원내용: (.*)", evidence)
    title = re.search(r"제목: (.*)", evidence)
    # 지원내용 칸이 '공고문 참고'뿐인 공고가 많아서 제목도 같이 본다(예: '창업보육센터 입주기업 모집').
    text = ((title.group(1) + " ") if title else "") + (m.group(1) if m else evidence)
    for w in config.FUNDING_WORDS:
        if w in text:
            return w
    money = MONEY.search(text)
    return money.group(0) if money else ""


def fetch_node(state: dict) -> dict:
    errors, selected = list(state.get("errors", [])), []
    log = [dict(r) for r in state.get("select_log", [])]
    for a in state["selected"]:
        ev, closure = "", []
        try:
            if a["source"].startswith("K-Startup"):
                lines = page_lines(a["link"])
                ev, closure = kstartup_evidence(lines), closure_lines(lines)
            elif a["source"].startswith("중소벤처기업부"):
                lines = page_lines(a["link"])
                ev, closure = body_evidence(lines, a["title"]), closure_lines(lines)
        except Exception as ex:                       # 원문을 못 가져와도 제목·요약으로 계속
            errors.append(f"원문 실패: {a['title'][:30]} ({type(ex).__name__})")
        evidence = f"제목: {a['title']}\n" + (f"RSS 요약: {a['summary']}\n" if a["summary"] else "") + ev
        if closure:
            evidence += "\n[폐업 관련 문장]\n" + "\n".join(closure)
        deadline = deadline_of(evidence)
        d_day = ""
        if deadline:                                   # 마감까지 남은 날은 모델이 아니라 코드가 계산한다
            left = (datetime.date.fromisoformat(deadline) - datetime.date.today()).days
            d_day = f"D-{left}" if left > 0 else ("오늘 마감" if left == 0 else "마감 지남")
        money = funding_of(evidence)                   # 2차 거르기: 원문에 돈 지원이 있어야 남긴다
        row = next((r for r in log if r["link"] == a["link"]), None)
        if not money:
            if row:
                row["result"], row["reason"] = "탈락(원문에 돈·공간 지원 없음)", row["reason"] + " / 원문 지원내용에 자금·금액·공간이 없음"
            continue
        if d_day == "마감 지남":
            if row:
                row["result"] = "탈락(마감 지남)"
            continue
        if len(selected) >= config.PICK_MAX:
            if row:
                row["result"] = f"탈락(최종 {config.PICK_MAX}건 밖)"
            continue
        if row:
            row["result"], row["reason"] = "선택", row["reason"] + f" / 원문 지원 근거: '{money}'"
        selected.append({**a, "evidence": evidence[: config.EVIDENCE_CUT], "deadline": deadline,
                         "d_day": d_day, "funding": money})
    return {"selected": selected, "errors": errors, "select_log": log}
