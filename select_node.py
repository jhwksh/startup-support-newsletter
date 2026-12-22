"""2단계: 선별 노드.
1차: 규칙으로 개인이 신청할 수 없는 공고(기관 모집, 포상, 결과 발표 등)를 이유와 함께 뺀다.
     빠진 공고라도 '모두의 창업'처럼 주목 사업이면 '곧 열릴 사업(예고)'에 따로 담는다.
2차: 남은 공고를 한 건씩 0~5점으로 매기고 이유를 남긴다(공고끼리 비교하지 않고 독자 기준으로만 판단).
     PICK_MIN_SCORE 이상 중 높은 순으로 최대 PICK_MAX건을 고른다. 없으면 0건.
"""
import json

from dotenv import load_dotenv
from openai import OpenAI

import config

load_dotenv(".env")

SYSTEM = (
    "너는 창업 지원사업 공고를 고르는 편집자야. 독자는 다음과 같아.\n"
    f"독자: {config.READER}\n"
    f"독자의 분야: {', '.join(config.INTEREST)}\n\n"
    "각 공고를 다른 공고와 비교하지 말고, 이 독자 기준으로만 0~5점을 매겨.\n"
    "5 = 정부·공공기관이 예비창업자 개인에게 사업화 자금(돈), 사무 공간(공유오피스·입주), 창업 교육 중 하나라도 주는 지원사업 모집. "
    "'모두의 창업'(예비창업패키지의 후속 사업)은 참가자를 '모집'하는 공고일 때만 5. "
    "진출자·선정자·결과 소식, 인터뷰, 행사 후기는 이름이 같아도 신청할 수 없으니 1.\n"
    "4 = 정부·공공기관의 창업 지원사업 모집으로 예비창업자가 신청할 수 있어 보이지만, 제목만으로는 돈·공간·교육을 주는지 확실하지 않음.\n"
    "3 = 업력 제한이 없어 신청할 여지는 있지만 돈·공간·교육 지원은 아닐 것 같은 모집.\n"
    "2 = 행사·밋업·멘토링만 하는 모집, 또는 이미 사업자가 있거나 업력이 있는 기업 대상.\n"
    "1 = 창업 정책 일반 소식(신청할 공고가 아님).\n"
    "0 = 관련 없음, 또는 기관·단체를 뽑는 공고.\n"
    "출처가 구글뉴스(RSS)인 기사는 공고 자체가 아니어서 신청 방법과 자격을 확인할 수 없으니 최대 3점이야. "
    "모집을 알리는 기사면 3, 그 밖의 기사는 1 이하.\n"
    "독자 본인이 신청자여야 해. 외국인 창업자용 비자·외국인 전용 프로그램처럼 독자가 신청자가 될 수 없는 공고는 0.\n"
    "제목과 요약에 적힌 것만 보고 판단해. 대상이 불분명하면 낮은 점수를 줘. "
    "목록에 있는 id만 쓰고 모든 id에 답해. reason은 한국어 한 줄."
)

SCHEMA = {
    "name": "scores", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["items"],
               "properties": {"items": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False, "required": ["id", "score", "reason"],
                   "properties": {"id": {"type": "integer"}, "score": {"type": "integer"},
                                  "reason": {"type": "string"}}}}}},
}


def rule_check(title: str) -> str:
    """규칙에 걸리면 탈락 이유를, 아니면 빈 글자를 돌려준다."""
    for word, why in config.RULE_DROP.items():
        if word in title:
            return f"규칙: '{word}' → {why}"
    return ""


def score_batch(batch: list[tuple[int, dict]]) -> dict[int, tuple[int, str]]:
    items = [{"id": i, "source": a["source"], "date": a["date"], "title": a["title"],
              "summary": a["summary"][:200]} for i, a in batch]
    resp = OpenAI().chat.completions.create(
        model=config.MODEL,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": json.dumps(items, ensure_ascii=False)}],
        response_format={"type": "json_schema", "json_schema": SCHEMA},
    )
    out, by_id = {}, dict(batch)
    for x in json.loads(resp.choices[0].message.content)["items"]:
        if x["id"] not in by_id:                       # 목록에 없는 번호는 버린다(지어낸 공고 방지)
            continue
        s, why = max(0, min(5, x["score"])), x["reason"]
        if by_id[x["id"]]["source"].startswith("구글뉴스") and s > NEWS_MAX:   # 뉴스는 공고가 아니므로 코드로 상한을 건다
            s, why = NEWS_MAX, f"{why} (뉴스라 {NEWS_MAX}점으로 제한)"
        out[x["id"]] = (s, why)
    return out


NEWS_MAX = 3


def select_node(state: dict) -> dict:
    arts, errors = state["articles"], list(state.get("errors", []))
    log, watch, todo = [], [], []
    for i, a in enumerate(arts):
        why = rule_check(a["title"])
        if why:
            log.append({**a, "score": "", "result": "규칙 탈락", "reason": why})
            if "기관" in why and any(w in a["title"] for w in config.WATCH):   # 기관 모집만 예고로 (결과 소식은 아님)
                watch.append(a)
        else:
            todo.append((i, a))

    scores: dict[int, tuple[int, str]] = {}
    for k in range(0, len(todo), config.SCORE_BATCH):         # 많으면 나눠서 매긴다
        batch = todo[k:k + config.SCORE_BATCH]
        try:
            scores.update(score_batch(batch))
        except Exception as ex:                               # 한 묶음이 실패해도 나머지는 계속
            errors.append(f"선별 점수 실패({k}~): {type(ex).__name__}")
    for i, a in todo:
        if i not in scores:                                   # 모델이 빠뜨린 공고도 기록에 남긴다
            log.append({**a, "score": "", "result": "점수 없음", "reason": "모델 응답에 없음"})

    ranked = sorted((i for i, _ in todo if i in scores),
                    key=lambda i: (-scores[i][0], arts[i]["source"] != "K-Startup(RSS)", arts[i]["date"][::-1]))
    official = lambda i: arts[i]["source"].startswith(config.OFFICIAL)
    picked = [i for i in ranked if scores[i][0] >= config.PICK_MIN_SCORE and official(i)][: config.POOL_MAX]
    for i in ranked:
        s, why = scores[i]
        if i in picked:
            result = "후보(원문 확인 전)"
        elif s >= config.PICK_MIN_SCORE and not official(i):
            result = "탈락(뉴스는 공고가 아님)"
        elif s >= config.PICK_MIN_SCORE:
            result = f"탈락(후보 {config.POOL_MAX}건 밖)"
        else:
            result = f"탈락({config.PICK_MIN_SCORE}점 미만)"
        log.append({**arts[i], "score": s, "result": result, "reason": why})
    selected = [{**arts[i], "score": scores[i][0], "reason": scores[i][1]} for i in picked]
    return {"selected": selected, "select_log": log, "watch": watch, "errors": errors}
