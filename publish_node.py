"""5단계: 발행 노드.
검수를 마친 뉴스레터를
 1) 항상 output/ 폴더에 파일로 저장하고 (선별 기록 CSV도 함께),
 2) Gmail 설정(GMAIL_USER, GMAIL_APP_PASSWORD, MAIL_TO)이 모두 있으면 메일로 보낸다.
설정이 없거나 보내기에 실패해도 실행은 멈추지 않고 기록만 남긴다.
"""
import csv
import datetime
import html
import json
import os
import smtplib
import time
import urllib.request
from email.message import EmailMessage

from dotenv import load_dotenv

import config
from cards import make_cards

load_dotenv(".env")

NEED = ("GMAIL_USER", "GMAIL_APP_PASSWORD", "MAIL_TO")


def to_html(md: str) -> str:
    """마크다운 뉴스레터를 읽기 편한 간단한 HTML로 바꾼다."""
    out = []
    for line in md.splitlines():
        s = html.escape(line).replace("**", "")
        if line.startswith("# "):
            out.append(f"<h2>{html.escape(line[2:])}</h2>")
        elif line.startswith("## "):
            out.append(f"<h3 style='margin-top:22px'>{html.escape(line[3:])}</h3>")
        elif line.startswith("### "):
            out.append(f"<p style='margin:16px 0 2px'><b>{html.escape(line[4:])}</b></p>")
        elif line.strip().startswith("http"):
            u = html.escape(line.strip())
            out.append(f"<div><a href='{u}'>원문 보기</a></div>")
        elif line.strip() == "---":
            out.append("<hr>")
        elif line.strip():
            out.append(f"<div>{s}</div>")
    return "<div style='font-family:sans-serif;line-height:1.6'>" + "\n".join(out) + "</div>"


def cards_html(cards: list[dict]) -> str:
    """카드 그림을 차례로 보여 주는 메일 본문. 카드 아래에 원문 링크를 단다."""
    parts = ["<div style='font-family:sans-serif;max-width:540px;margin:auto'>"]
    for k, c in enumerate(cards):
        parts.append(f"<img src='cid:card{k}' width='540' style='display:block;width:100%;border-radius:12px;margin:18px 0 6px'>")
        if c.get("link"):
            parts.append(f"<div style='text-align:center'><a href='{html.escape(c['link'])}'>원문 보기 ▸</a></div>")
    parts.append("<p style='color:#888;font-size:13px;margin-top:24px'>지원 자격은 반드시 공고문 원문에서 확인하세요.</p></div>")
    return "\n".join(parts)


def send_mail(subject: str, md: str, cards: list[dict] | None = None) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ["GMAIL_USER"], os.environ["MAIL_TO"]
    msg.set_content(md)
    if cards:                                          # 카드뉴스: 본문에 그림을 직접 넣는다(cid)
        msg.add_alternative(cards_html(cards), subtype="html")
        body = msg.get_payload()[1]
        for k, c in enumerate(cards):
            with open(c["path"], "rb") as fp:
                body.add_related(fp.read(), "image", "png", cid=f"<card{k}>")
    else:
        msg.add_alternative(to_html(md), subtype="html")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(os.environ["GMAIL_USER"].strip(), os.environ["GMAIL_APP_PASSWORD"].replace(" ", "").strip())
        s.send_message(msg)


def send_discord(md: str) -> int:
    """디스코드 웹훅으로 보낸다. 메시지 하나에 2000자까지라 줄 단위로 나눠 보낸다. 보낸 메시지 수를 돌려준다."""
    chunks, cur = [], ""
    for line in md.splitlines():
        if line.strip().startswith("http"):           # 링크는 미리보기가 커지지 않게 <>로 감싼다
            line = f"<{line.strip()}>"
        if len(cur) + len(line) + 1 > 1900:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    for c in chunks:
        req = urllib.request.Request(os.environ["DISCORD_WEBHOOK_URL"].strip(),
                                     data=json.dumps({"content": c}).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "User-Agent": "startup-newsletter/0.1"})
        urllib.request.urlopen(req, timeout=20).read()
        time.sleep(1)                                   # 너무 빨리 보내면 디스코드가 막는다
    return len(chunks)


def save_select_log(rows: list[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["결과", "점수", "이유", "출처", "날짜", "제목", "링크"])
        order = {"선택": 0}
        for r in sorted(rows, key=lambda r: (order.get(r["result"], 1), -(r["score"] if r["score"] != "" else -1))):
            w.writerow([r["result"], r["score"], r["reason"], r["source"], r["date"], r["title"], r["link"]])


def publish_node(state: dict) -> dict:
    errors = list(state.get("errors", []))
    today = datetime.date.today().isoformat()
    os.makedirs("output", exist_ok=True)
    path = os.path.join("output", f"newsletter-{today}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(state["report"])
    log_path = os.path.join("output", f"select_log-{today}.csv")
    save_select_log(state.get("select_log", []), log_path)
    log = list(state.get("verify_log", [])) + [f"저장: {path}", f"선별 기록: {log_path}"]
    cards = []
    try:                                                # 카드를 못 만들어도 글 뉴스레터로 계속 보낸다
        cards = make_cards(state, os.path.join("output", f"cards-{today}"))
        log.append(f"카드 {len(cards)}장 만듦: output/cards-{today}/")
    except Exception as ex:
        errors.append(f"카드 만들기 실패: {type(ex).__name__} {ex}")
        log.append("카드 만들기 실패 → 글 뉴스레터로 보냄")

    missing = [k for k in NEED if not os.getenv(k)]
    if not state.get("selected") and not state.get("watch") and not config.SEND_WHEN_EMPTY:
        log.append("메일 안 보냄: 오늘은 보낼 공고도 예고도 없어요(조용한 날)")
    elif missing:
        log.append("메일 안 보냄: 설정이 없어요 (" + ", ".join(missing) + ")")
    else:
        try:
            send_mail(f"오늘의 창업 지원사업 공고 {today}", state["report"], cards)
            log.append("메일 보냄")
        except Exception as ex:                        # 비밀 값이 에러에 섞이지 않게 종류만 적는다
            errors.append(f"발행 실패: {type(ex).__name__}")
            log.append("메일 보내기 실패: " + type(ex).__name__)

    empty = not state.get("selected") and not state.get("watch") and not config.SEND_WHEN_EMPTY
    if not os.getenv("DISCORD_WEBHOOK_URL"):
        log.append("디스코드 안 보냄: 웹훅 주소가 없어요")
    elif empty:
        log.append("디스코드 안 보냄: 오늘은 보낼 공고도 예고도 없어요(조용한 날)")
    else:
        try:
            n = send_discord(state["report"])
            log.append(f"디스코드 보냄 (메시지 {n}개)")
        except Exception as ex:                        # 웹훅 주소가 에러에 섞이지 않게 종류만 적는다
            errors.append(f"디스코드 발행 실패: {type(ex).__name__}")
            log.append("디스코드 보내기 실패: " + type(ex).__name__)
    return {"verify_log": log, "errors": errors}
