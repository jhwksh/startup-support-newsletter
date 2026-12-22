"""그래프 안에서 노드끼리 주고받는 데이터(상태)."""
from typing import TypedDict


class State(TypedDict):
    articles: list[dict]    # 수집한 공고·기사
    errors: list[str]       # 실패나 참고 기록
    select_log: list[dict]  # 선별 기록: 공고마다 점수·이유 또는 탈락 이유
    watch: list[dict]       # 곧 열릴 사업(예고)
    selected: list[dict]    # 고른 공고(원문 근거 evidence 포함)
    drafts: list[dict]      # 작성 노드가 쓴 요약
    tries: int              # 작성한 횟수
    feedback: str           # 검수가 지적한 점(없으면 빈 글자)
    bad: dict               # 검수를 통과하지 못한 항목 번호 -> 이유
    report: str             # 최종 뉴스레터(마크다운)
    verify_log: list[str]   # 검수·발행 기록
