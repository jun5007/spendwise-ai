"""Explain in-game choices using the existing educational scoring rubric.

These explanations compare defined game rules, not real financial abilities,
psychology, or personalized financial advice. No AI or external API is used.
"""

from __future__ import annotations

from statistics import mean

from .choice_game import game_events
from .choice_game_analysis import RUBRIC, analyze_game_choices


def summarize_game_choices(state: dict) -> dict:
    """Summarize observed scores and show up to two concrete choice trade-offs."""
    report = analyze_game_choices(state)
    if state.get("_game_mode") == "personalized":
        measured = [
            (name, entry) for name, entry in report["지표"].items()
            if entry["점수"] is not None
        ]
        strongest = max(measured, key=lambda item: item[1]["점수"]) if measured else None
        return {
            "진행": report["진행"],
            "전체이벤트": report["전체이벤트"],
            "대표지표": ({"이름": strongest[0], "점수": strongest[1]["점수"], "평가이벤트수": strongest[1]["평가이벤트수"]} if strongest else None),
            "보완지표": None,
            "대안비교": [],
            "주의": "관측 집계로 조정된 선택지의 교육용 비교입니다. 실제 절약액과 개인 성향을 진단하지 않습니다.",
        }
    history = state.get("기록", [])
    events = game_events(state)

    measured = [
        (name, entry)
        for name, entry in report["지표"].items()
        if entry["점수"] is not None
    ]
    strongest = max(
        measured, key=lambda item: (item[1]["점수"], item[1]["평가이벤트수"])
    ) if measured else None
    weakest = min(
        measured, key=lambda item: (item[1]["점수"], -item[1]["평가이벤트수"])
    ) if measured else None

    comparisons = []
    for index, record in enumerate(history):
        event = events[index]
        choices = list(event["choices"])
        current_index = choices.index(record["선택"])
        rubric = RUBRIC[event.get("id", event["title"])]

        def choice_score(option_index: int) -> float:
            return mean(scores[option_index] for scores in rubric.values())

        current_score = choice_score(current_index)
        alternatives = [i for i in range(len(choices)) if i != current_index]
        alternative_index = max(
            alternatives,
            key=lambda i: (choice_score(i), event["choices"][choices[i]][0]),
        )
        alternative_score = choice_score(alternative_index)
        improvement = alternative_score - current_score
        if improvement < 1.0:
            continue

        alternative_label = choices[alternative_index]
        money_change, satisfaction_change = event["choices"][alternative_label]
        comparisons.append({
            "이벤트": event["title"],
            "나의선택": record["선택"],
            "비교대안": alternative_label,
            "현재잔액변화": record["잔액변화"],
            "현재만족도변화": record["만족도변화"],
            "대안잔액변화": money_change,
            "대안만족도변화": satisfaction_change,
            "평가기준차이": round(improvement, 2),
            "순서": index,
        })

    comparisons.sort(key=lambda item: (-item["평가기준차이"], item["순서"]))
    for item in comparisons:
        del item["순서"]

    return {
        "진행": report["진행"],
        "전체이벤트": report["전체이벤트"],
        "대표지표": (
            {
                "이름": strongest[0],
                "점수": strongest[1]["점수"],
                "평가이벤트수": strongest[1]["평가이벤트수"],
            }
            if strongest else None
        ),
        "보완지표": (
            {
                "이름": weakest[0],
                "점수": weakest[1]["점수"],
                "평가이벤트수": weakest[1]["평가이벤트수"],
            }
            if weakest else None
        ),
        "대안비교": comparisons[:2],
        "주의": (
            "사전에 정한 게임 평가 기준에 따른 비교입니다. 실제 소비 성격이나 "
            "금융 역량을 진단하지 않으며, 게임 밖에서 대안이 가능한지는 별도 확인이 필요합니다."
        ),
    }
