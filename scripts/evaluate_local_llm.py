"""Prepare or run the 20-case synthetic rule/Qwen comparison.

This script never reads user files. Model calls require --run-model and an already
installed local Ollama model; it does not install or pull anything.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from spendwise.feedback import build_ai_aggregate, rule_based_feedback
from spendwise.local_llm import evaluation_cases, request_qwen_feedback
from spendwise.parsers import parse_bank_excel
from spendwise.sample_data import create_sample_files


def run(run_model: bool, model: str) -> list[dict]:
    results = []
    with TemporaryDirectory(prefix="spendwise-synthetic-") as directory:
        sample = create_sample_files(Path(directory))[0]
        frame = parse_bank_excel(sample.read_bytes(), "카카오뱅크")
        for case in evaluation_cases():
            goal = case["목표"]
            protected = case["보호카테고리"]
            aggregate = build_ai_aggregate(frame, goal=goal, protected=protected)
            rule = rule_based_feedback(frame, goal=goal, protected=protected)
            row = {"id": case["id"], "목표": goal, "규칙기반생성": bool(rule), "모델실행": False, "자동검증": {}, "응답초": None, "오류": None}
            if run_model:
                started = perf_counter()
                try:
                    response = request_qwen_feedback(aggregate, model=model)
                    row["응답초"] = round(perf_counter() - started, 3)
                    row["모델실행"] = True
                    text = " ".join(response.values())
                    row["자동검증"] = {
                        "JSON필드": len(response) == 6,
                        "목표반영": goal in text,
                        "필수지출언급": any(category in text for category in protected),
                        "개인정보키없음": all(token not in text for token in ("계좌번호", "비밀번호", "거래내용", "개인메모")),
                    }
                except Exception as exc:
                    row["응답초"] = round(perf_counter() - started, 3)
                    row["오류"] = type(exc).__name__
            results.append(row)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-model", action="store_true", help="이미 설치된 로컬 모델을 실제 호출")
    parser.add_argument("--model", default="qwen3:4b")
    args = parser.parse_args()
    print(json.dumps(run(args.run_model, args.model), ensure_ascii=False, indent=2))
