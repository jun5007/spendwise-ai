"""Regression guards for one-service, five-contributor consolidation."""
from __future__ import annotations

from datetime import date
from pathlib import Path
import ast
import tomllib

from spendwise.integrated_planner import build_month_plan
from spendwise.team_integration import budget_dashboard, combined_report

ROOT = Path(__file__).resolve().parents[1]


def test_single_unified_route_replaces_duplicate_hub_and_planner():
    tree = ast.parse((ROOT / 'app.py').read_text(encoding='utf-8'))
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == 'PAGES' for target in node.targets))
    pages = ast.literal_eval(assignment.value)
    assert len(pages) == len(set(pages)) == 7
    assert pages[3:5] == ['4. 머니 멀티버스', '5. 소비 선택 게임']
    assert pages == [
        '1. 데이터 불러오기 및 설정', '2. 소비 분석 및 예산 관리', '3. 물가와 소비 변화',
        '4. 머니 멀티버스', '5. 소비 선택 게임', '6. 일정 및 예산 플래너',
        '7. AI 코칭 및 종합 보고서',
    ]
    assert all('생활비 생존' not in page and '30일 생활비 챌린지' not in page for page in pages)
    assert all('다섯 팀원 통합 허브' not in page and '일정 기반 예산 플래너' not in page for page in pages)
    source = (ROOT / 'app.py').read_text(encoding='utf-8')
    assert 'render_team_hub(frame)' not in source.split('elif page == "__legacy_team_hub__":')[0]
    assert 'render_analysis_budget_page(frame)' in source
    assert 'render_price_change_page(frame)' in source
    assert 'render_planner_page(frame)' in source
    assert 'render_coaching_report_page(frame)' in source


def test_planner_uses_same_budget_inputs_as_dashboard():
    source = (ROOT / 'src/spendwise/planner_ui.py').read_text(encoding='utf-8')
    unified = (ROOT / 'src/spendwise/unified_pages.py').read_text(encoding='utf-8')
    assert 'def render_integrated_planner(frame: pd.DataFrame | None, *, shared_budget_controls: bool = False)' in source
    assert 'if shared_budget_controls:' in source
    assert 'render_integrated_planner(frame, shared_budget_controls=False)' in unified
    assert 'key="integrated_monthly_budget"' in unified
    assert 'key="integrated_required"' in unified
    assert 'key="integrated_reserve"' in unified


def test_diagnostic_budget_equals_planner_observed_spending():
    from spendwise.parsers import parse_bank_excel
    file = ROOT / 'data/samples/sample_kakao_bank.xlsx'
    frame = parse_bank_excel(file.read_bytes(), '카카오뱅크')
    date_limit = date(2026, 10, 20)
    shared = {'month': '2026-10', 'as_of': date_limit, 'monthly_budget': 750_000}
    dashboard = budget_dashboard(frame, month=shared['month'], budget=shared['monthly_budget'], as_of=date_limit)
    plan = build_month_plan(frame, [], **shared, required_spending=0, reserve=50_000)
    assert dashboard['observed_spent'] == plan['observed_spent']
    assert dashboard['remaining'] == 750_000 - dashboard['observed_spent']
    text = combined_report(dashboard, plan)
    assert '월 예산: 750,000원' in text
    assert str(dashboard['observed_spent']) not in ('<missing>', '<error>')


def test_new_version_is_distinct_and_not_claimed_as_past_pass():
    with (ROOT / 'pyproject.toml').open('rb') as handle:
        data = tomllib.load(handle)
    assert data['project']['version'] == '0.6.0a4'
    assert data['project']['requires-python'] == '>=3.11,<3.16'
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert 'Python 3.11~3.15' in readme


def test_english_batch_files_are_direct_and_secret_files_are_ignored():
    install = (ROOT / 'install.bat').read_text(encoding='utf-8')
    run = (ROOT / 'run.bat').read_text(encoding='utf-8')
    assert 'call "설치.bat"' not in install
    assert 'call "실행.bat"' not in run
    assert 'tools\\check_compat.py' in install and 'tools\\launch.py' in run
    ignored = (ROOT / '.gitignore').read_text(encoding='utf-8')
    assert '.env' in ignored and '.streamlit/secrets.toml' in ignored and '.venv/' in ignored
