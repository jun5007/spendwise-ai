from __future__ import annotations


EVENTS = [
    {
        "title": "친구와 저녁 약속",
        "choices": {
            "함께 식사한다": (-25000, 8),
            "저렴한 장소를 제안한다": (-12000, 6),
            "커피만 마시며 만난다": (-6000, 4),
            "다음으로 약속을 미룬다": (0, -2)
        },
        "details": [
            "친구와 충분한 시간을 보내지만 지출이 큽니다.",
            "만남을 유지하면서 지출을 조절합니다.",
            "짧게 만나면서 비용을 줄입니다.",
            "이번 지출은 없지만 만남을 미룹니다."
        ]
    },
    {
        "title": "갑작스러운 노트북 수리",
        "essential": True,
        "choices": {
            "바로 수리한다": (-100000, -1),
            "수리 견적을 비교한다": (-85000, -2),
            "선택적 지출을 조정해 수리한다": (-70000, -3),
            "수리를 미룬다": (0, -12)
        },
        "details": [
            "급한 고장을 바로 해결합니다.",
            "가상의 할인 견적을 찾아 수리합니다.",
            "다른 소비를 조정하여 수리를 진행합니다.",
            "당장 비용은 없지만 생활에 불편이 이어집니다."
        ]
    },
    {
        "title": "주말 영화 관람",
        "choices": {
            "정가로 관람한다": (-14000, 6),
            "할인 시간에 관람한다": (-9000, 5),
            "집에서 대체 콘텐츠를 본다": (-4000, 3),
            "이번 주는 쉬어 간다": (0, 1)
        },
        "details": [
            "원래 계획대로 영화를 즐깁니다.",
            "시간을 조정해 비용을 줄입니다.",
            "집에서 즐기는 대안을 선택합니다.",
            "휴식을 선택하고 지출하지 않습니다."
        ]
    },
    {
        "title": "필수 교통카드 충전",
        "essential": True,
        "choices": {
            "충분한 금액을 충전한다": (-50000, 0),
            "당장 필요한 금액만 충전한다": (-30000, -1),
            "가상 할인 교통권을 활용한다": (-25000, -2),
            "충전을 미룬다": (0, -12)
        },
        "details": [
            "이동에 필요한 교통비를 확보합니다.",
            "필수 이동을 유지하면서 충전액을 줄입니다.",
            "할인이 있다고 가정하고 이동을 유지합니다.",
            "비용은 아끼지만 이동에 차질이 생깁니다."
        ]
    },
    {
        "title": "온라인 쇼핑 할인",
        "choices": {
            "할인 상품을 모두 구매한다": (-60000, 4),
            "꼭 필요한 상품만 구매한다": (-20000, 2),
            "장바구니에 넣고 다시 생각한다": (0, 1),
            "구매하지 않는다": (0, 0)
        },
        "details": [
            "할인에 끌려 구매 금액이 커집니다.",
            "구매 목적에 맞는 상품만 고릅니다.",
            "당장 결제하지 않고 재검토합니다.",
            "이번 쇼핑 지출은 하지 않습니다."
        ]
    }
]

def start_game(budget: float, days: int, essential_expenses: float, savings_goal: float, satisfaction_goal: int = 60) -> dict:
    return {"시작생활비": float(budget), "잔액": float(budget) - max(float(essential_expenses), 0), "남은일수": max(int(days), 1), "저축목표": max(float(savings_goal), 0), "생활만족도": 50, "만족도목표": int(satisfaction_goal), "이벤트번호": 0, "기록": [], "완료": False}



def game_events(state: dict | None = None) -> list[dict]:
    mode = (state or {}).get("_game_mode", "quick")

    if mode == "quick":
        return EVENTS

    if mode == "full":
        from .choice_game_extra_events import build_full_catalog
        return build_full_catalog(EVENTS)

    if mode == "personalized":
        events = (state or {}).get("개인화이벤트", [])
        if not events:
            raise ValueError("개인화 이벤트가 없습니다.")
        return events

    raise ValueError("Unknown game mode")


def start_game_with_mode(
    budget: float,
    days: int,
    essential_expenses: float,
    savings_goal: float,
    satisfaction_goal: int = 60,
    mode: str = "quick",
) -> dict:
    if mode not in ("quick", "full"):
        raise ValueError("Unknown game mode")

    state = start_game(
        budget, days, essential_expenses,
        savings_goal, satisfaction_goal
    )
    state["_game_mode"] = mode
    return state


def apply_choice(state: dict, choice: str) -> dict:
    result = {**state, "기록": list(state["기록"])}
    index = int(result["이벤트번호"])
    events = game_events(result)
    if index >= len(events):
        result["완료"] = True
        return result
    event = events[index]
    if choice not in event["choices"]:
        raise ValueError("선택한 답이 현재 이벤트에 없습니다.")
    balance_change, satisfaction_change = event["choices"][choice]
    result["잔액"] += balance_change
    result["생활만족도"] = min(max(result["생활만족도"] + satisfaction_change, 0), 100)
    record = {"이벤트": event["title"], "선택": choice, "잔액변화": balance_change, "만족도변화": satisfaction_change}
    if event.get("category"):
        record["카테고리"] = event["category"]
    if event.get("observed_basis") is not None:
        record["관측기준금액"] = event["observed_basis"]
    expenses = {label: -min(float(values[0]), 0) for label, values in event["choices"].items()}
    selected_expense = expenses[choice]
    maximum_expense = max(expenses.values())
    minimum_expense = min(expenses.values())
    maximum_satisfaction = max(int(values[1]) for values in event["choices"].values())
    if satisfaction_change == maximum_satisfaction and selected_expense > minimum_expense:
        choice_type = "만족 우선 선택"
    elif selected_expense == minimum_expense and satisfaction_change < 0:
        choice_type = "지출 최소화 선택"
    elif selected_expense < maximum_expense and satisfaction_change >= 0:
        choice_type = "비용과 만족의 균형"
    else:
        choice_type = "상황 대응 선택"
    record["선택유형"] = choice_type
    result["기록"].append(record)
    result["최근결과"] = {
        "이벤트": event["title"],
        "선택": choice,
        "지출금액": selected_expense,
        "잔액변화": float(balance_change),
        "만족도변화": int(satisfaction_change),
        "선택유형": choice_type,
        "가장비싼선택대비": maximum_expense - selected_expense,
        "결과잔액": float(result["잔액"]),
        "관측기준금액": float(event.get("observed_basis", 0)),
        "대안": [
            {"선택": label, "지출금액": expense, "만족도변화": int(event["choices"][label][1])}
            for label, expense in expenses.items()
            if label != choice
        ],
        "주의": "게임 규칙에 따른 가상 결과이며 실제 절약액이나 심리 상태를 뜻하지 않습니다.",
    }
    result["이벤트번호"] = index + 1
    result["완료"] = result["이벤트번호"] >= len(events)
    return result


def game_result(state: dict) -> dict:
    return {"예산안정": state["잔액"] >= 0, "저축목표달성": state["잔액"] >= state["저축목표"], "만족도목표달성": state["생활만족도"] >= state["만족도목표"], "게임규칙": "만족도는 실제 심리 예측이 아닌 교육용 점수"}
