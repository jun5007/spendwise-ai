"""Verify the supported Python runtime, dependencies, and core calculations."""

from __future__ import annotations

import argparse
import json
import platform
import struct
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUPPORTED_MIN = (3, 11)
SUPPORTED_MAX = (3, 15)


def runtime_details() -> dict[str, object]:
    version = sys.version_info[:3]
    implementation = platform.python_implementation()
    bits = struct.calcsize("P") * 8
    return {
        "python": platform.python_version(),
        "executable": sys.executable,
        "implementation": implementation,
        "bits": bits,
        "supported": implementation == "CPython" and bits == 64 and SUPPORTED_MIN <= version[:2] <= SUPPORTED_MAX,
        "supported_range": "CPython 3.11-3.15 (64-bit)",
    }


def package_details() -> dict[str, str]:
    import msoffcrypto
    import numpy
    import openpyxl
    import pandas
    import plotly
    import pytest
    import sklearn
    import streamlit
    import xlrd

    del msoffcrypto
    return {
        "pandas": pandas.__version__,
        "numpy": numpy.__version__,
        "openpyxl": openpyxl.__version__,
        "xlrd": xlrd.__version__,
        "scikit-learn": sklearn.__version__,
        "plotly": plotly.__version__,
        "streamlit": streamlit.__version__,
        "pytest": pytest.__version__,
    }


def calculation_details() -> dict[str, object]:
    sys.path.insert(0, str(ROOT / "src"))
    from spendwise.analysis import summaries
    from spendwise.decision_lab import compare_decisions
    from spendwise.decision_reliability import analyze_decision_reliability
    from spendwise.multi_bank import combine_transaction_sources
    from spendwise.parsers import parse_bank_excel

    sources = []
    for bank, filename in (
        ("카카오뱅크", "sample_kakao_bank.xlsx"),
        ("토스뱅크", "sample_toss_bank.xlsx"),
    ):
        path = ROOT / "data" / "samples" / filename
        frame = parse_bank_excel(path.read_bytes(), bank)
        sources.append({
            "source_id": filename,
            "frame": frame,
            "sha256": filename.encode("utf-8").hex().ljust(64, "0")[:64],
        })

    combined = combine_transaction_sources(sources, same_owner_confirmed=True)
    summary = summaries(combined)
    scenarios = [
        {"name": "A"},
        {"name": "B", "reductions": {"카페": 0.3}},
        {"name": "C", "reductions": {"카페": 0.5, "쇼핑": 0.2}, "extra_spend": 25_000},
    ]
    decision = compare_decisions(combined, 500_000, 30, 100_000, 50_000, 100_000, scenarios)
    reliability = analyze_decision_reliability(
        combined,
        500_000,
        30,
        100_000,
        50_000,
        100_000,
        scenarios,
        review_rates=(0.0, 0.5, 1.0),
        cpi_deltas=(-0.02, 0.0, 0.02),
        optional_variations=(-0.1, 0.0, 0.1),
        schedule_variations=(0.0,),
    )
    return {
        "combined_rows": int(len(combined)),
        "spending_total": round(float(summary["total"]), 6),
        "decision_rows": int(len(decision["summary"])),
        "reliability_combinations": int(reliability["passport"]["가정조합수"]),
        "decision_balances": [round(float(value), 6) for value in decision["summary"]["가상예산잔액"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime-only", action="store_true")
    args = parser.parse_args()

    result: dict[str, object] = {"runtime": runtime_details()}
    if not result["runtime"]["supported"]:  # type: ignore[index]
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1
    if not args.runtime_only:
        result["packages"] = package_details()
        result["calculations"] = calculation_details()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
