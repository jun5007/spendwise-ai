from __future__ import annotations

from .analysis import diagnose, summaries
from .local_llm import request_qwen_feedback


def build_ai_aggregate(frame, simulation: dict | None = None, survival: dict | None = None, goal: str = "생활비 유지", protected: list[str] | None = None) -> dict:
    """Build the only data structure allowed to reach the optional local model."""
    summary = summaries(frame)
    return {"총소비": summary["total"], "거래수": summary["count"], "카테고리합계": summary["category"].to_dict("records") if hasattr(summary["category"], "to_dict") else [], "시뮬레이션": simulation or {}, "생활비예측": survival or {}, "사용자목표": goal, "보호카테고리": protected or []}


def rule_based_feedback(frame, simulation: dict | None = None, goal: str = "생활비 유지", protected: list[str] | None = None, survival: dict | None = None) -> str:
    summary = summaries(frame)
    findings = diagnose(frame)
    habit = findings[0] if findings else {"제목": "분석할 소비가 충분하지 않습니다", "근거": "소비 포함 거래가 없거나 적습니다."}
    effect = f"월 {simulation.get('월절감액', 0):,.0f}원 절감 예상" if simulation else "시뮬레이터에서 절감률을 설정하면 효과를 계산할 수 있습니다."
    action = {
        "저축 우선": "필수지출을 제외한 상위 선택지출의 감축안을 먼저 비교해 보세요.",
        "여행 경비 마련": "예상 절감액을 여행 목표자금으로 별도 배분하는 시나리오를 확인해 보세요.",
        "생활비 유지": "다음 수입일까지의 하루 권장 한도를 먼저 지키고 선택지출을 조정해 보세요.",
    }.get(goal, "보호할 지출을 유지하면서 선택지출을 10~20% 조정해 보세요.")
    protected_note = f" 사용자가 유지하기로 한 항목({', '.join(protected)})은 감축 대상으로 제안하지 않습니다." if protected else ""
    situation = goal
    if survival:
        situation = (f"{goal}. 다음 수입일까지 {survival.get('남은일수', 0)}일, "
                     f"권장 하루 한도 {survival.get('권장하루한도', 0):,.0f}원, "
                     f"예상 여유금액 {survival.get('예상여유금액', 0):,.0f}원, "
                     f"위험 수준 {survival.get('위험수준', '미정')}")
    return (f"1. 발견한 소비 습관: {habit['제목']}\n\n2. 실제 분석 근거: {habit['근거']}\n\n"
            f"3. 사용자 목표와 상황: {situation}\n\n4. 실천 가능한 개선 방안: {action}{protected_note}\n\n"
            f"5. 예상 효과: {effect}\n\n6. 계산의 가정과 한계: 업로드 기간의 평균이 앞으로도 유지된다고 가정한 예측이며 확정 금액이 아닙니다. 분류 결과를 먼저 확인하세요.")


def ollama_feedback(frame, simulation: dict | None = None, survival: dict | None = None, goal: str = "생활비 유지", protected: list[str] | None = None, model: str = "qwen3:4b", timeout: int = 30) -> str:
    aggregate = build_ai_aggregate(frame, simulation, survival, goal, protected)
    structured = request_qwen_feedback(aggregate, model=model, timeout=timeout)
    return "\n\n".join(f"{index}. {field}: {structured[field]}" for index, field in enumerate(structured, start=1))

