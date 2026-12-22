"""창업 지원사업 공고 뉴스레터: 그래프를 만들어 한 번 실행하고, 단계별 기록을 보여 준다.

수집 -> 선별 -> 원문 가져오기 -> 작성 -> 검수 -(문제 있고 기회 남음)-> 작성
                                              -(통과 또는 기회 다 씀)-> 발행
"""
import sys
from collections import Counter

from langgraph.graph import END, START, StateGraph

from collect import collect_node
from fetch_node import fetch_node
from publish_node import publish_node
from report_node import report_node
from select_node import select_node
from state import State
from verify_node import route, verify_node

sys.stdout.reconfigure(encoding="utf-8")

g = StateGraph(State)
g.add_node("collect", collect_node)
g.add_node("select", select_node)
g.add_node("fetch", fetch_node)
g.add_node("report", report_node)
g.add_node("verify", verify_node)
g.add_node("publish", publish_node)
g.add_edge(START, "collect")
g.add_edge("collect", "select")
g.add_edge("select", "fetch")
g.add_edge("fetch", "report")
g.add_edge("report", "verify")
g.add_conditional_edges("verify", route, {"report": "report", "publish": "publish"})
g.add_edge("publish", END)
app = g.compile()

if __name__ == "__main__":
    r = app.invoke({"articles": [], "errors": [], "select_log": [], "watch": [], "selected": [], "drafts": [],
                    "tries": 0, "feedback": "", "bad": {}, "report": "", "verify_log": []})

    print(f"[수집] 총 {len(r['articles'])}건")
    for src, n in Counter(a["source"] for a in r["articles"]).items():
        print(f"  {src}: {n}건")

    log = r["select_log"]
    print(f"\n[선별] 규칙 탈락 {sum(x['result'] == '규칙 탈락' for x in log)}건 · "
          f"점수 매김 {sum(x['score'] != '' for x in log)}건 · 선택 {len(r['selected'])}건")
    print("  점수 분포:", dict(sorted(Counter(x["score"] for x in log if x["score"] != "").items(), reverse=True)))
    print("  규칙 탈락 예:")
    for x in [x for x in log if x["result"] == "규칙 탈락"][:5]:
        print(f"    - {x['title'][:50]} → {x['reason']}")
    print("  점수 상위:")
    for x in sorted([x for x in log if x["score"] != ""], key=lambda x: -x["score"])[:8]:
        print(f"    [{x['score']}점 {x['result']}] {x['title'][:50]} → {x['reason']}")
    if r["watch"]:
        print("  곧 열릴 사업(예고):", [w["title"][:40] for w in r["watch"]])

    print("\n[원문 근거]")
    for a in r["selected"]:
        print(f"  - {a['title'][:45]} | 근거 {len(a['evidence'])}자 | 마감 {a['deadline'] or '?'} {a['d_day']}")

    print("\n[검수·발행 기록]")
    for line in r["verify_log"]:
        print(" ", line)
    if r["errors"]:
        print("\n[실패·참고]")
        for e in r["errors"]:
            print("  ", e)

    print("\n" + "=" * 50)
    print(r["report"])
