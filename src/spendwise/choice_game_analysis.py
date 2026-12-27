"""Educational, scenario-based scoring for SpendWise AI's choice game.

The five indicators are hand-designed classroom rules, NOT psychological
measurements, credit scores, medical assessments, or financial predictions.
A score describes only observed in-game choices. Unplayed domains remain None.
The rubric is explicit and independent of monetary spending alone.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from statistics import mean

from .choice_game import game_events

DIMENSIONS = {
    "planning": ("계획적 소비", "필요 여부, 비교, 예산 범위 등을 고려한 게임 내 선택"),
    "balance": ("생활 균형", "활동·관계를 유지하면서 비용과 만족을 함께 고려한 선택"),
    "goals": ("미래 목표", "현재 선택에서 저축·준비·장기 목표를 고려한 선택"),
    "essentials": ("필수지출 대응", "식사·이동·건강·학습 등 기본 필요를 유지한 선택"),
    "unexpected": ("돌발상황 대응", "예기치 않은 문제에 안전하고 현실적인 대안을 탐색한 선택"),
}

# Choice-specific education rubric: 0=least aligned, 4=most aligned.
# Values never infer motives or circumstances beyond each event's stated premise.
# Original events have no ID, so their unique titles are stable rubric keys.
RUBRIC = {
    "친구와 저녁 약속": {"planning": (2, 4, 4, 3), "balance": (3, 4, 4, 2)},
    "갑작스러운 노트북 수리": {"essentials": (4, 4, 4, 0), "unexpected": (3, 4, 4, 0)},
    "주말 영화 관람": {"planning": (2, 4, 3, 4), "balance": (3, 4, 3, 3)},
    "필수 교통카드 충전": {"essentials": (4, 4, 4, 0), "planning": (2, 3, 4, 0)},
    "온라인 쇼핑 할인": {"planning": (0, 4, 4, 4)},
    "daily_cafe": {"planning": (2, 4, 4, 3)},
    "daily_delivery": {"planning": (2, 3, 4, 4)},
    "daily_grocery": {"planning": (2, 4, 4, 4), "essentials": (4, 4, 4, 4)},
    "daily_taxi": {"planning": (2, 3, 4, 3)},
    "social_gift": {"planning": (2, 4, 4, 4), "balance": (3, 4, 4, 4)},
    "social_club": {"balance": (3, 4, 4, 2)},
    "social_trip": {"balance": (3, 3, 4, 3), "goals": (1, 3, 4, 4)},
    "essential_clinic": {"essentials": (4, 4, 4, 4)},
    "essential_book": {"essentials": (4, 4, 4, 3), "planning": (2, 4, 4, 3)},
    "essential_meal": {"essentials": (4, 4, 4, 4)},
    "essential_phone": {"essentials": (4, 4, 4, 4), "planning": (2, 4, 4, 4)},
    "unexpected_screen": {"essentials": (4, 4, 4, 3), "unexpected": (3, 4, 4, 3)},
    "unexpected_rain": {"unexpected": (3, 4, 4, 4)},
    "unexpected_card": {"essentials": (4, 4, 4, 4), "unexpected": (3, 4, 4, 3)},
    "goal_travel": {"goals": (1, 3, 4, 4)},
    "goal_emergency": {"goals": (1, 3, 4, 4)},
    "goal_exam": {"goals": (4, 4, 4, 3), "planning": (3, 4, 4, 3)},
    "hobby_fitness": {"balance": (3, 4, 4, 4)},
    "hobby_concert": {"balance": (3, 4, 4, 3), "planning": (2, 4, 4, 4)},
}

# Choice-label fingerprints prevent silent scoring mistakes if order or text changes.
CHOICE_FINGERPRINTS = {'친구와 저녁 약속': '5143048df4fd9075', '갑작스러운 노트북 수리': 'd0f50ab1e90edf57', '주말 영화 관람': 'b9fdd73ae53c0fbc', '필수 교통카드 충전': '3f8c8dc03cafcb07', '온라인 쇼핑 할인': 'b5d29294f8944208', 'daily_cafe': '73fd2bfa9737884d', 'daily_delivery': '130e72f225e63ed1', 'daily_grocery': '8c7f7af53fd78f9a', 'daily_taxi': '5d7b13836b215b0d', 'social_gift': '1af43d05295f122e', 'social_club': '55de4f663fd5279a', 'social_trip': '1e42818838d6e983', 'essential_clinic': '69a6e7915a036303', 'essential_book': '69f586f592a64d60', 'essential_meal': '87d291fc85613d25', 'essential_phone': 'e96e323689af4284', 'unexpected_screen': '50c37ceaad852043', 'unexpected_rain': 'db9f0d5d129b1e93', 'unexpected_card': '68d908cc9c209142', 'goal_travel': '5832f40e62227436', 'goal_emergency': 'fe6aa2a8b627eea0', 'goal_exam': '3233115db859fead', 'hobby_fitness': '17f1a6c1b29a4f25', 'hobby_concert': '3939b5933c8ce853'}


def check_rubric(events: list[dict]) -> None:
    """Fail fast if event choice text/order changes since rubric authoring."""
    if len(events) != len({e["title"] for e in events}):
        raise ValueError("중복된 게임 이벤트 제목이 있습니다.")
    for event in events:
        key = event.get("id", event["title"])
        if key not in RUBRIC:
            raise ValueError(f"평가 기준이 없는 이벤트: {key}")
        if len(event["choices"]) != 4:
            raise ValueError(f"선택지 개수가 4개가 아닙니다: {key}")
        fingerprint = hashlib.sha256("\x1f".join(event["choices"]).encode("utf-8")).hexdigest()[:16]
        if fingerprint != CHOICE_FINGERPRINTS.get(key):
            raise ValueError(f"선택지 내용이나 순서가 변경되어 평가 기준을 재검토해야 합니다: {key}")
        for dimension, values in RUBRIC[key].items():
            if dimension not in DIMENSIONS or len(values) != 4:
                raise ValueError(f"잘못된 평가 기준: {key}, {dimension}")
            if any(not isinstance(v, int) or not 0 <= v <= 4 for v in values):
                raise ValueError(f"범위를 벗어난 평가 기준: {key}, {dimension}")


def analyze_game_choices(state: dict) -> dict:
    """Score *only* played events, never absent/unplayed domains.

    For each indicator, the arithmetic mean of its observed per-choice rubric
    values is multiplied by 25 (0..100). Indicators are not comparable to
    validated real-world financial/psychological measures.
    """
    events = game_events(state)
    if state.get("_game_mode") == "personalized":
        history = state.get("기록", [])
        scores = []
        essential_scores = []
        option_scores = (50, 75, 100, 100)
        for index, record in enumerate(history):
            event = events[index]
            if record.get("이벤트") != event["title"] or record.get("선택") not in event["choices"]:
                raise ValueError(f"잘못된 개인화 선택 기록: {index + 1}")
            score = option_scores[list(event["choices"]).index(record["선택"])]
            scores.append(score)
            if event.get("essential"):
                essential_scores.append(score)
        indicators = {
            label: {"점수": None, "평가이벤트수": 0, "설명": explanation}
            for label, explanation in DIMENSIONS.values()
        }
        if scores:
            indicators["계획적 소비"].update({"점수": round(mean(scores), 1), "평가이벤트수": len(scores)})
        if essential_scores:
            indicators["필수지출 대응"].update({"점수": round(mean(essential_scores), 1), "평가이벤트수": len(essential_scores)})
        return {
            "모드": "personalized",
            "진행": len(history),
            "전체이벤트": len(events),
            "선택지출합계": -sum(min(0, float(r.get("잔액변화", 0))) for r in history),
            "만족도현재값": state.get("생활만족도"),
            "지표": indicators,
            "주의": "개인화 이벤트의 선택 순서를 이용한 교육용 점수입니다. 실제 금융 역량이나 성격을 측정하지 않습니다.",
        }
    check_rubric(events)
    history = state.get("기록", [])
    if len(history) > len(events):
        raise ValueError("게임 선택 기록이 이벤트 개수보다 많습니다.")

    values_by_dimension: dict[str, list[int]] = defaultdict(list)
    for idx, record in enumerate(history):
        event = events[idx]
        if record.get("이벤트") != event["title"]:
            raise ValueError(f"이벤트와 선택 기록이 일치하지 않습니다: {idx + 1}")
        choices = list(event["choices"])
        try:
            choice_index = choices.index(record["선택"])
        except (ValueError, KeyError) as exc:
            raise ValueError(f"잘못된 선택 기록: {idx + 1}") from exc
        key = event.get("id", event["title"])
        for dimension, option_scores in RUBRIC[key].items():
            values_by_dimension[dimension].append(option_scores[choice_index])

    indicators = {}
    for dimension, (label, explanation) in DIMENSIONS.items():
        scores = values_by_dimension[dimension]
        indicators[label] = {
            "점수": round(mean(scores) * 25, 1) if scores else None,
            "평가이벤트수": len(scores),
            "설명": explanation,
        }

    return {
        "모드": state.get("_game_mode", "quick"),
        "진행": len(history),
        "전체이벤트": len(events),
        "선택지출합계": -sum(min(0, float(r.get("잔액변화", 0))) for r in history),
        "만족도현재값": state.get("생활만족도"),
        "지표": indicators,
        "주의": (
            "교육용 게임의 사전 정의된 선택 점수입니다. 실제 금융 역량, "
            "성격이나 심리 상태를 진단·예측하지 않습니다."
        ),
    }
