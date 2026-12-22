"""검수 시험: 일부러 틀린 요약을 넣어 검수가 걸러 내는지, 걸러진 요약을 어떻게 처리하는지 확인한다.

이 분야에서 가장 위험한 실수인 '틀린 마감일'과 '없는 지원금'을 넣는다.
 1) 코드 검사가 원문에 없는 날짜·금액을 잡는지
 2) 다시 쓸 기회가 남았으면 작성 노드로 돌려보내는지(route)
 3) 기회를 다 쓰면 그 요약을 빼고 제목·링크만 남긴 채 발행으로 넘어가는지
"""
import sys

import config
from verify_node import route, verify_node

sys.stdout.reconfigure(encoding="utf-8")

evidence = ("제목: 2026 예비창업 아카데미 교육생 모집\n"
            "접수기간: 2026-12-08 ~ 2026-12-27 23:59\n"
            "지원대상: 예비창업자\n"
            "지원내용: 창업 교육 및 멘토링")
article = {"source": "K-Startup(RSS)", "title": "2026 예비창업 아카데미 교육생 모집", "date": "2026-11-30",
           "link": "https://example.com/notice", "evidence": evidence, "deadline": "2026-12-27", "d_day": "D-5"}
wrong = {"id": 0, "what": "예비창업자 대상 창업 교육생 모집이다.", "who": "예비창업자",
         "period": "2027년 1월 15일까지",                       # 틀린 마감일
         "support": "1인당 사업화 자금 5000만원 지원",            # 원문에 없는 지원금
         "closure": "원문에서 확인 필요", "insight": "교육 과정이라 부담 없이 신청을 검토해 볼 만하다."}
state = {"selected": [article], "drafts": [wrong], "watch": [], "articles": [article], "select_log": [],
         "verify_log": [], "errors": [], "bad": {}}

print("[시험 1] 처음 쓴(1차) 요약에 틀린 마감일과 없는 지원금")
out = verify_node({**state, "tries": 1})
print("\n".join(out["verify_log"]))
print("다음 단계:", route({**state, **out, "tries": 1}), "← 기회가 남아 작성 노드로 돌려보냄")

print(f"\n[시험 2] 다시 써도 틀린 경우({config.MAX_TRIES}차, 기회 다 씀)")
out2 = verify_node({**state, **out, "tries": config.MAX_TRIES})
print(out2["verify_log"][-2] if len(out2["verify_log"]) > 1 else out2["verify_log"][-1])
print("다음 단계:", route({**state, **out2, "tries": config.MAX_TRIES}), "← 멈추지 않고 발행으로 넘어감")
line = next(l for l in out2["report"].splitlines() if "검수를 통과하지 못해" in l)
print("발행될 내용:", line.strip())
