"""카드뉴스: 뉴스레터를 카드 그림(PNG)으로 그린다. AI 이미지 생성이 아니라 코드로 그려서 비용이 들지 않는다.
표지 1장 + 공고마다 1장. 4:5 비율(1080x1350).
"""
import datetime
import os
import platform

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
PAD = 80
BG = (250, 247, 242)          # 따뜻한 흰색
INK = (34, 34, 40)
SUB = (110, 110, 120)
LINE = (225, 220, 212)
ACCENT = (40, 92, 160)        # 남색
TAG = {"자금 지원": (214, 120, 40), "공간 지원": (46, 140, 110), "교육 지원": (120, 84, 170)}
SPACE_WORDS = ("공유오피스", "입주", "사무공간", "사무 공간", "사무실", "보육공간", "창업공간", "지정좌석")
EDU_WORDS = ("교육", "아카데미", "교육생", "캠프", "강의")
UNKNOWN = "원문에서 확인 필요"

FONT_CANDIDATES = {
    "regular": ["C:/Windows/Fonts/malgun.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
    "bold": ["C:/Windows/Fonts/malgunbd.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"],
}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES["bold" if bold else "regular"]:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    raise FileNotFoundError(f"한글 글꼴이 없어요({platform.system()}). 맑은 고딕이나 나눔고딕을 설치하세요.")


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int, max_lines: int) -> list[str]:
    """띄어쓰기 단위로 줄을 나눈다(낱말이 한 줄보다 길 때만 글자 단위로 자른다).
    넘치면 마지막 줄 끝을 '…'로 줄인다."""
    lines, cur = [], ""
    for word in text.replace("\n", " ").split():
        trial = f"{cur} {word}" if cur else word
        if f.getlength(trial) <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = ""
        while f.getlength(word) > width:               # 한 낱말이 너무 길면 글자로 자른다
            k = len(word)
            while k > 1 and f.getlength(word[:k]) > width:
                k -= 1
            lines.append(word[:k])
            word = word[k:]
        cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and f.getlength(lines[-1] + "…") > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def kind_of(funding: str) -> str:
    if funding in SPACE_WORDS:
        return "공간 지원"
    if funding in EDU_WORDS:
        return "교육 지원"
    return "자금 지원"


def dday_color(d_day: str) -> tuple:
    try:
        n = int(d_day.replace("D-", ""))
    except ValueError:
        return (200, 60, 60)                      # 오늘 마감 등
    return (200, 60, 60) if n <= 7 else ((214, 120, 40) if n <= 14 else ACCENT)


def pill(d: ImageDraw.ImageDraw, x: int, y: int, text: str, color: tuple, size: int = 34) -> int:
    f = font(size, bold=True)
    w = int(f.getlength(text)) + 44
    d.rounded_rectangle((x, y, x + w, y + size + 26), radius=(size + 26) // 2, fill=color)
    d.text((x + 22, y + 10), text, font=f, fill="white")
    return x + w + 16


def footer(d: ImageDraw.ImageDraw, text: str) -> None:
    d.line((PAD, H - 120, W - PAD, H - 120), fill=LINE, width=2)
    d.text((PAD, H - 95), text, font=font(28), fill=SUB)


def cover(path: str, n: int, watch: list[dict], today: str) -> None:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 470), fill=ACCENT)
    d.text((PAD, 120), today, font=font(40), fill=(200, 215, 240))
    d.text((PAD, 190), "오늘의 창업", font=font(96, True), fill="white")
    d.text((PAD, 305), "지원사업 공고", font=font(96, True), fill="white")
    y = 540
    d.text((PAD, y), f"신청할 만한 공고 {n}건", font=font(56, True), fill=INK)
    d.text((PAD, y + 80), "돈 · 공간 · 교육을 주는 정부·공공 사업만 골랐어요", font=font(34), fill=SUB)
    y += 190
    if watch:
        d.rounded_rectangle((PAD, y, W - PAD, y + 110 + 56 * min(3, len(watch))), radius=24, fill=(255, 255, 255),
                            outline=LINE, width=2)
        d.text((PAD + 36, y + 28), "곧 열릴 사업(예고)", font=font(36, True), fill=(200, 60, 60))
        yy = y + 90
        for a in watch[:3]:
            line = wrap(a["title"], font(30), W - 2 * PAD - 72, 1)[0]
            d.text((PAD + 36, yy), "· " + line, font=font(30), fill=INK)
            yy += 56
    footer(d, "카드를 넘겨 공고를 확인하세요 · 지원 자격은 꼭 공고문 원문에서 확인")
    img.save(path)


def notice(path: str, no: int, a: dict, dr: dict | None) -> None:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 14), fill=ACCENT)
    x = pill(d, PAD, 60, f"{no}", INK)
    if a.get("d_day"):
        x = pill(d, x, 60, a["d_day"], dday_color(a["d_day"]))
    if a.get("funding"):
        k = kind_of(a["funding"])
        pill(d, x, 60, k, TAG[k])
    y = 160
    for line in wrap(a["title"], font(54, True), W - 2 * PAD, 3):
        d.text((PAD, y), line, font=font(54, True), fill=INK)
        y += 72
    y += 18
    d.line((PAD, y, W - PAD, y), fill=LINE, width=2)
    y += 34
    if not dr:                                          # 검수를 통과하지 못한 공고
        for line in wrap("요약이 검수를 통과하지 못해 뺐어요. 마감일과 링크만 남겼으니 원문에서 확인해 주세요.",
                         font(36), W - 2 * PAD, 4):
            d.text((PAD, y), line, font=font(36), fill=SUB)
            y += 52
    else:
        rows = [("지원 대상", dr["who"], 2), ("접수 기간", dr["period"], 2), ("지원 내용", dr["support"], 3)]
        if dr["closure"] and dr["closure"] != UNKNOWN:
            rows.append(("폐업·업종 조건", dr["closure"], 3))
        for label, val, max_lines in rows:
            if not val:
                continue
            d.text((PAD, y), label, font=font(30, True), fill=ACCENT)
            y += 46
            for line in wrap(val, font(34), W - 2 * PAD, max_lines):
                d.text((PAD, y), line, font=font(34), fill=INK)
                y += 48
            y += 22
        if dr.get("insight") and y < H - 330:           # 나에게 의미: 강조 상자
            lines = wrap(dr["insight"], font(32), W - 2 * PAD - 64, min(4, (H - 260 - y - 70) // 46))
            box_h = 70 + 46 * len(lines)
            d.rounded_rectangle((PAD, y, W - PAD, y + box_h), radius=24, fill=(255, 244, 228))
            d.text((PAD + 32, y + 20), "나에게 의미", font=font(30, True), fill=(180, 95, 20))
            yy = y + 64
            for line in lines:
                d.text((PAD + 32, yy), line, font=font(32), fill=INK)
                yy += 46
    end = f"마감 {a['deadline']}" if a.get("deadline") else "마감은 원문에서 확인"
    footer(d, f"{a['source'].replace('(RSS)', '')} · {end} · 원문 링크는 메일 본문에")
    img.save(path)


def make_cards(state: dict, out_dir: str) -> list[dict]:
    """카드 PNG를 만들고 [{'path', 'link'}] 목록을 돌려준다(표지는 link 없음)."""
    os.makedirs(out_dir, exist_ok=True)
    today = datetime.date.today().isoformat()
    sel = state.get("selected", [])
    drafts = {d["id"]: d for d in state.get("drafts", [])}
    bad = {int(i) for i in state.get("bad", {})}
    cards = [{"path": os.path.join(out_dir, "card_0_cover.png"), "link": ""}]
    cover(cards[0]["path"], len(sel), state.get("watch", []), today)
    for i, a in enumerate(sel):
        dr = drafts.get(i) if i not in bad and drafts.get(i, {}).get("what") else None
        p = os.path.join(out_dir, f"card_{i + 1}.png")
        notice(p, i + 1, a, dr)
        cards.append({"path": p, "link": a["link"], "title": a["title"]})
    return cards
