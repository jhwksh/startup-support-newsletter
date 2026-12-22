"""3단계: 요약과 인사이트 노드.
고른 공고마다 원문 근거(evidence)에 적힌 사실만으로 칸을 채우고, 독자에게 어떤 의미인지 한 줄을 붙인다.
근거에 없는 칸은 '원문에서 확인 필요'로 둔다. 링크·마감 D-day는 모델이 아니라 코드가 붙인다.
"""
import json

from dotenv import load_dotenv
from openai import OpenAI

import config

load_dotenv(".env")

SYSTEM = (
    "너는 창업 지원사업 뉴스레터 편집자야.\n"
    f"독자: {config.READER}\n\n"
    "각 공고의 evidence(원문 근거)에 적힌 사실만으로 아래 칸을 한국어로 채워.\n"
    "what: 무슨 사업인지 한 문장.\n"
    "who: 지원 대상·자격(예비창업자 가능 여부, 업력, 연령 등).\n"
    "period: 접수(신청) 기간.\n"
    "support: 지원 내용(금액·혜택).\n"
    "closure: 폐업 이력이나 업종에 관한 조건. evidence의 [폐업 관련 문장]에 있는 내용만 쓴다.\n"
    "insight: 이 독자에게 이 공고가 어떤 의미인지 한 문장(왜 볼 만한지, 신청 전에 무엇을 확인해야 하는지). "
    "신청할 수 있다고 단정하지 말고, 자격 판단이 필요하면 '공고문에서 확인'이라고 써. "
    "insight는 '독자', '이 독자' 같은 말 없이 독자에게 직접 말하듯 부드러운 해요체로 써(예: '공간이 필요하면 볼 만해요. 대상 업력은 공고문에서 확인해 보세요.').\n"
    "규칙: evidence에 없는 숫자·날짜·기관·조건을 절대 덧붙이지 마. 칸에 쓸 내용이 evidence에 없으면 "
    "정확히 '원문에서 확인 필요'라고 써. 목록에 있는 id만 쓰고 모든 id에 답해."
)

KEYS = ["what", "who", "period", "support", "closure", "insight"]
SCHEMA = {
    "name": "drafts", "strict": True,
    "schema": {"type": "object", "additionalProperties": False, "required": ["items"],
               "properties": {"items": {"type": "array", "items": {
                   "type": "object", "additionalProperties": False, "required": ["id"] + KEYS,
                   "properties": {"id": {"type": "integer"}, **{k: {"type": "string"} for k in KEYS}}}}}},
}


def report_node(state: dict) -> dict:
    sel = state["selected"]
    tries = state.get("tries", 0) + 1
    if not sel:
        return {"drafts": [], "tries": tries}
    old = {d["id"]: d for d in state.get("drafts", [])}
    redo = set(state.get("bad", {})) if state.get("feedback") else set(range(len(sel)))
    redo = {int(i) for i in redo}
    items = [{"id": i, "evidence": a["evidence"]} for i, a in enumerate(sel) if i in redo]   # 다시 쓸 때는 문제 있던 공고만
    note = ""
    if state.get("feedback"):
        note = "\n\n지난번 검수에서 지적받은 점을 고쳐서 다시 써:\n" + state["feedback"]
    if not items:
        return {"drafts": list(old.values()), "tries": tries}
    resp = OpenAI().chat.completions.create(
        model=config.MODEL,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": json.dumps(items, ensure_ascii=False) + note}],
        response_format={"type": "json_schema", "json_schema": SCHEMA},
    )
    got = {x["id"]: x for x in json.loads(resp.choices[0].message.content)["items"]}
    drafts = []
    for i in range(len(sel)):
        if i in redo:
            drafts.append({"id": i, **{k: got.get(i, {}).get(k, "") for k in KEYS}})
        else:                                          # 통과한 요약은 그대로 둔다
            drafts.append(old[i])
    return {"drafts": drafts, "tries": tries}
