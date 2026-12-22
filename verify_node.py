"""4단계: 자동 검수 노드.
이 분야에서 절대 틀리면 안 되는 것은 '날짜(마감)'와 '숫자(금액·업력)'다.
 1) 코드 검사: 요약에 나온 날짜와 숫자가 원문 근거에 없으면 문제로 잡는다(모델 없이, 확실한 검사).
 2) 모델 검사: 대상·조건·지원 내용이 근거에 없거나 과장됐는지 칸별로 대조한다.
문제가 있으면 작성 노드로 돌려보내 한 번 다시 쓰게 하고(config.MAX_TRIES),
끝까지 통과하지 못한 공고는 요약을 빼고 제목·링크·"원문 확인"만 남겨 발행한다(발행은 멈추지 않는다).
"""
import datetime
import json
import re

from dotenv import load_dotenv
from openai import OpenAI

import config

load_dotenv(".env")

FACT_KEYS = ["what", "who", "period", "support", "closure"]
UNKNOWN = "원문에서 확인 필요"

SYSTEM = (
    "너는 엄격한 사실 검수자야. 각 항목에는 원문 근거(evidence)와 요약 칸(claims)이 있어.\n"
    "what, who, period, support, closure 칸에 든 모든 사실(대상, 조건, 기간, 금액, 기관)이 evidence에서 확인되면 supported=true.\n"
    f"'{UNKNOWN}'이라고 쓴 칸은 문제가 아니다.\n"
    "insight 칸은 의견이어도 되지만, evidence에 없는 사실을 사실처럼 쓰거나 '신청할 수 있다'고 단정하면 문제다.\n"
    "문제가 하나라도 있으면 supported=false, problem에 어느 칸의 어떤 말이 근거 없는지 한국어로 적어.\n"
    "evidence의 문장을 요약하거나 줄여 쓴 것은 문제가 아니다. 문제가 없다고 판단하면 반드시 supported=true, problem은 빈 글자."
)
SCHEMA = {
    "name": "verdicts", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["items"],
               "properties": {"items": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False, "required": ["id", "supported", "problem"],
                   "properties": {"id": {"type": "integer"}, "supported": {"type": "boolean"},
                                  "problem": {"type": "string"}}}}}},
}


def dates(text: str) -> set[str]:
    """2027-01-13, 2027.1.13, 2027년 1월 13일 -> '20270113'으로 맞춰 비교한다."""
    out = set()
    for y, m, d in re.findall(r"(20\d\d)\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})", text):
        out.add(f"{y}{int(m):02d}{int(d):02d}")
    return out


def numbers(text: str) -> set[str]:
    return set(n.replace(",", "") for n in re.findall(r"\d[\d,.]*\d|\d", text))


def code_check(claim: str, evidence: str) -> str:
    problems = []
    extra_dates = sorted(dates(claim) - dates(evidence))
    if extra_dates:
        problems.append("원문에 없는 날짜: " + ", ".join(extra_dates))
    base = numbers(evidence) | {d[:4] for d in dates(evidence)}
    extra_nums = sorted(n for n in numbers(claim) - base if not any(n in d for d in dates(claim)))
    if extra_nums:
        problems.append("원문에 없는 숫자: " + ", ".join(extra_nums))
    return " / ".join(problems)


def build_report(state: dict, bad: dict[int, str]) -> str:
    sel, drafts = state["selected"], {d["id"]: d for d in state.get("drafts", [])}
    today = datetime.date.today().isoformat()
    lines = [f"# 오늘의 창업 지원사업 공고 ({today})", ""]
    if state.get("watch"):
        lines += ["## 곧 열릴 사업(예고)", "기관 모집 공고가 먼저 나왔어요. 참가자 모집 공고가 곧 뒤따를 수 있어요.", ""]
        for a in state["watch"]:
            lines += [f"- {a['title']} ({a['date']})", f"  {a['link']}"]
        lines.append("")
    lines += ["## 오늘의 공고", ""]
    if not sel:
        lines += ["(오늘은 조건에 맞는 공고가 없어요)", ""]
    for i, a in enumerate(sel):
        d = drafts.get(i, {})
        head = f"### {i + 1}. {a['title']}"
        lines += [head, f"{a['source']} · {a['date']}" + (f" · **{a['d_day']}** (마감 {a['deadline']})" if a["d_day"] else ""),
                  a["link"], ""]
        if i in bad or not d.get("what"):
            lines += ["(검수를 통과하지 못해 요약을 뺐어요. 원문에서 확인해 주세요.)", ""]
            continue
        lines += [f"- 무슨 사업: {d['what']}", f"- 지원 대상: {d['who']}", f"- 접수 기간: {d['period']}",
                  f"- 지원 내용: {d['support']}", f"- 폐업 이력·업종 조건: {d['closure']}",
                  f"- 나에게 의미: {d['insight']}", ""]
    log = state.get("select_log", [])
    n_rule = sum(1 for r in log if r["result"] == "규칙 탈락")
    lines += ["---", f"수집 {len(state.get('articles', []))}건 · 규칙으로 뺀 공고 {n_rule}건 · "
              f"점수 매긴 공고 {len(log) - n_rule}건 · 고른 공고 {len(sel)}건",
              "지원 자격은 반드시 공고문 원문에서 확인하세요. 이 뉴스레터는 공고를 모아 정리할 뿐 신청 가능 여부를 판단하지 않아요."]
    return "\n".join(lines)


def verify_node(state: dict) -> dict:
    sel, drafts = state["selected"], state.get("drafts", [])
    bad: dict[int, str] = {}
    note = ""
    to_check = []
    # 다시 쓴 뒤에는 문제 있던 공고만 다시 검사한다(이미 통과한 요약은 바뀌지 않았으므로).
    recheck = {int(i) for i in state.get("bad", {})} if state.get("tries", 1) > 1 else None
    for d in drafts:
        if recheck is not None and d["id"] not in recheck:
            continue
        ev = sel[d["id"]]["evidence"]
        claim = " ".join(d[k] for k in FACT_KEYS if d[k] != UNKNOWN)
        why = code_check(claim, ev)
        if why:
            bad[d["id"]] = why
        to_check.append({"id": d["id"], "evidence": ev, "claims": {k: d[k] for k in FACT_KEYS + ["insight"]}})
    if to_check:
        try:
            resp = OpenAI().chat.completions.create(
                model=config.MODEL,
                messages=[{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": json.dumps(to_check, ensure_ascii=False)}],
                response_format={"type": "json_schema", "json_schema": SCHEMA},
            )
            for v in json.loads(resp.choices[0].message.content)["items"]:
                if not v["supported"] and v["id"] not in bad:
                    bad[v["id"]] = v["problem"] or "원문에 근거 없는 내용"
        except Exception as ex:                       # 모델 검사가 실패하면 코드 검사 결과만으로 진행
            note = f" (모델 검사 실패 {type(ex).__name__}: 코드 검사만 적용)"
    log = list(state.get("verify_log", []))
    log.append(f"{state.get('tries', 1)}차 검수: {len(drafts)}건 중 {len(bad)}건 문제{note}")
    for i, why in bad.items():
        log.append(f"   - {sel[i]['title'][:40]} → {why}")
    feedback = "\n".join(f"id {i}: {why}" for i, why in bad.items())
    return {"report": build_report(state, bad), "feedback": feedback, "bad": bad, "verify_log": log}


def route(state: dict) -> str:
    """문제가 있고 다시 쓸 기회가 남았으면 작성으로, 아니면 발행으로."""
    if state.get("feedback") and state.get("tries", 0) < config.MAX_TRIES:
        return "report"
    return "publish"
