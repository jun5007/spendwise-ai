[한국어 / Original README](README.md) | **English overview**

# SpendWise AI

**Five-person course team project (Oct–Dec 2026)** — a local Python/Streamlit application for exploring spending and comparing hypothetical choices. Synthetic sample transactions enable a demo without personal financial data.

## Features
Bank file parsing and normalization; spending categories and budgets; spending changes by price, frequency and amount; A/B/C scenarios; pixel-town choice game; calendar and budget planner; rule-based coaching and optional GPT/local LLM.

![Synthetic spending analysis](docs/images/analysis.png)

## Contribution
I implemented the common SpendWise base (file loading, classification, scenario and price analysis, privacy handling), integrated all five members' functions, resolved bugs and managed installation and testing. The other members' original contributions and how they were integrated are listed in the Korean README. Codex assisted compatibility tooling; Claude assisted public documentation.

## Run and verification
Windows Python 3.11–3.15:
```powershell
.\install.bat
.\run.bat
.\.venv\Scripts\python.exe -m pytest -q
```
See [installation guide](INSTALL.md), [test records](docs/TEST_RESULTS_V060A4.md) and [third-party notices](THIRD_PARTY_NOTICES.md). Historical Windows checks passed 189 tests with four skipped on each of five Python versions; four browser checks also passed. Linux CI runs Chromium checks separately.

## Scope and privacy
Public example bank files are synthetic; real bank-format coverage, actual OpenAI/ECOS calls and local LLM quality remain unverified. Uploaded files and passwords are processed in memory; optional GPT calls are consent-gated and send selected aggregates rather than transaction details. Scenario calculations are assumptions, not forecasts or financial advice. No project-wide open-source license is assigned.

## Further details
The original README remains the canonical full documentation; this concise English companion preserves the verified scope and limitations. [Portfolio](https://jun5007.github.io/) · [GitHub profile](https://github.com/jun5007)
