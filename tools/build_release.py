"""Build a deterministic, allowlist-only SpendWise AI classroom release ZIP."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import tomllib
import zipfile
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PACKAGE_ROOT = "SpendWise_AI"
FIXED_ZIP_TIME = (2024, 1, 1, 0, 0, 0)
MAX_FILE_SIZE = 10 * 1024 * 1024
ALLOWED_SUFFIXES = {".py", ".ps1", ".md", ".txt", ".toml", ".bat", ".xlsx", ".xls", ".js", ".css", ".example"}

EXACT_FILES = {
    ".gitignore",
    ".streamlit/config.toml",
    ".env.example",
    "app.py",
    "data/README.md",
    "data/samples/sample_kakao_bank.xlsx",
    "data/samples/sample_toss_bank.xlsx",
    "data/samples/sample_generic_bank.xls",
    "docs/DATA_QUALITY_AND_CLASSIFICATION.md",
    "docs/DECISION_RELIABILITY_MAP_DESIGN.md",
    "docs/DECISION_LAB_DESIGN.md",
    "docs/OPENAI_API_SETUP.md",
    "docs/TEST_RESULTS_V060A4.md",
    "docs/PYTHON_COMPATIBILITY_V060A4.md",
    "third_party/M_CHECK_LICENSE.txt",
    "docs/MULTI_BANK_SUPPORT.md",
    "docs/PRICE_INSIGHT_DESIGN.md",
    "INSTALL.md",
    "pyproject.toml",
    "README.md",
    "requirements-dev.txt",
    "requirements.txt",
    "install.bat",
    "run.bat",
    "scripts/generate_samples.py",
    "scripts/evaluate_local_llm.py",
    "THIRD_PARTY_NOTICES.md",
    "tools/build_release.py",
    "tools/check_compat.py",
    "tools/launch.py",
    "tools/select_conda_python.ps1",
    "설치.bat",
    "실행.bat",
}
GLOB_RULES = {
    "src/spendwise": "*.py",
    "src/spendwise/terra_engine": "*.py",
    "src/spendwise/terra_town_assets": "*.*",
    "tests": "*.py",
}
FORBIDDEN_PARTS = {
    ".git", ".venv", ".pytest_cache", "__pycache__", "dist", "results",
    "secrets.toml", ".env", ".runtimes",
}
REQUIRED_ARCHIVE_FILES = {
    ".gitignore", "app.py", "requirements.txt", "README.md", "INSTALL.md",
    "THIRD_PARTY_NOTICES.md", "설치.bat", "실행.bat",
    "tools/check_compat.py", "tools/select_conda_python.ps1",
    "src/spendwise/decision_lab.py", "data/samples/sample_kakao_bank.xlsx",
    "src/spendwise/price_insight.py", "src/spendwise/schedule_budget.py",
    "src/spendwise/decision_reliability.py", "src/spendwise/multi_bank.py",
    "src/spendwise/integrated_planner.py", "src/spendwise/planner_ui.py",
    "src/spendwise/team_integration.py", "src/spendwise/team_hub.py",
    "src/spendwise/terra_adapter.py", "src/spendwise/terra_engine/game.py",
    "src/spendwise/terra_town_component.py", "src/spendwise/terra_town_state.py",
    "src/spendwise/terra_town_assets/game.js", "src/spendwise/terra_town_assets/game.css",
    "src/spendwise/full_visuals.py", "src/spendwise/optional_ai.py",
    "src/spendwise/unified_pages.py",
    "docs/OPENAI_API_SETUP.md", "docs/TEST_RESULTS_V060A4.md",
    "src/spendwise/mcheck_decompose.py", "src/spendwise/schedule_portability.py",
    "third_party/M_CHECK_LICENSE.txt",
    "src/spendwise/tabular_io.py", "data/samples/sample_generic_bank.xls",
    "data/samples/sample_toss_bank.xlsx",
}

SENSITIVE_PATTERNS = {
    "private key": re.compile("BEGIN " + r"(?:RSA|OPENSSH|EC) PRIVATE KEY"),
    "OpenAI-style secret": re.compile("sk" + r"-[A-Za-z0-9_-]{20,}"),
    "AWS access key": re.compile("AKIA" + r"[A-Z0-9]{16}"),
    "Korean resident number": re.compile(r"(?<!\d)\d{6}-[1-4]\d{6}(?!\d)"),
    "absolute Windows user path": re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+", re.IGNORECASE),
}


def version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        return str(tomllib.load(handle)["project"]["version"])


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_allowlist() -> list[Path]:
    relative_paths = set(EXACT_FILES)
    for directory, pattern in GLOB_RULES.items():
        base = ROOT / directory
        if not base.is_dir():
            raise RuntimeError(f"Required source directory is missing: {directory}")
        relative_paths.update(path.relative_to(ROOT).as_posix() for path in base.glob(pattern) if path.is_file())
    paths = []
    for relative in sorted(relative_paths):
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts or any(
            part in FORBIDDEN_PARTS or part.startswith(".venv") for part in pure.parts
        ):
            raise RuntimeError(f"Unsafe allowlist entry: {relative}")
        path = ROOT / Path(*pure.parts)
        if not path.is_file():
            raise RuntimeError(f"Allowlisted file is missing: {relative}")
        if path.name != ".gitignore" and path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise RuntimeError(f"Disallowed release extension: {relative}")
        if path.stat().st_size > MAX_FILE_SIZE:
            raise RuntimeError(f"Release file exceeds {MAX_FILE_SIZE} bytes: {relative}")
        paths.append(path)
    return paths


def scan_text(label: str, text: str) -> None:
    for risk, pattern in SENSITIVE_PATTERNS.items():
        if pattern.search(text):
            raise RuntimeError(f"Sensitive-data risk ({risk}) in allowlisted file: {label}")


def scan_file(path: Path) -> None:
    relative = path.relative_to(ROOT).as_posix()
    if path.suffix.lower() == ".xlsx":
        if not zipfile.is_zipfile(path):
            raise RuntimeError(f"Invalid XLSX container: {relative}")
        with zipfile.ZipFile(path) as workbook:
            for name in workbook.namelist():
                pure = PurePosixPath(name)
                if pure.is_absolute() or ".." in pure.parts:
                    raise RuntimeError(f"Unsafe member in XLSX {relative}: {name}")
                if name.endswith(".xml"):
                    scan_text(relative, workbook.read(name).decode("utf-8", errors="ignore"))
        return
    if path.suffix.lower() == ".xls":
        import xlrd
        workbook = xlrd.open_workbook(str(path), on_demand=True)
        try:
            for sheet in workbook.sheets():
                cell_text = [
                    str(cell.value)
                    for row in sheet.get_rows()
                    for cell in row
                    if cell.value not in ("", None)
                ]
                scan_text(relative, "\n".join(cell_text))
        finally:
            workbook.release_resources()
        return
    scan_text(relative, path.read_text(encoding="utf-8", errors="strict"))


def zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (0o100644 & 0xFFFF) << 16
    return info


def manifest_for(files: list[Path]) -> bytes:
    lines = [
        f"{sha256_file(path)}  {path.relative_to(ROOT).as_posix()}"
        for path in files
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def validate_archive(path: Path, expected: set[str]) -> None:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if archive.testzip() is not None:
            raise RuntimeError("ZIP CRC integrity check failed.")
        if len(names) != len(set(names)):
            raise RuntimeError("ZIP contains duplicate names.")
        for name in names:
            pure = PurePosixPath(name)
            if pure.is_absolute() or ".." in pure.parts or pure.parts[0] != PACKAGE_ROOT:
                raise RuntimeError(f"Unsafe ZIP member path: {name}")
            if any(part in FORBIDDEN_PARTS or part.startswith(".venv") for part in pure.parts):
                raise RuntimeError(f"Forbidden ZIP member: {name}")
        if set(names) != expected:
            missing = sorted(expected - set(names))
            extra = sorted(set(names) - expected)
            raise RuntimeError(f"ZIP allowlist mismatch. Missing={missing}, extra={extra}")


def main() -> int:
    release_version = version()
    files = collect_allowlist()
    for path in files:
        scan_file(path)

    missing_required = REQUIRED_ARCHIVE_FILES - {path.relative_to(ROOT).as_posix() for path in files}
    if missing_required:
        raise RuntimeError(f"Required release files missing from allowlist: {sorted(missing_required)}")

    DIST.mkdir(exist_ok=True)
    dist_resolved = DIST.resolve()
    if ROOT.resolve() not in dist_resolved.parents:
        raise RuntimeError("Release output must remain inside the project root.")
    output = DIST / f"FIVE_TEAM_Full_Integration_v{release_version}.zip"
    manifest_name = f"{PACKAGE_ROOT}/RELEASE_MANIFEST_SHA256.txt"
    expected_names = {
        f"{PACKAGE_ROOT}/{path.relative_to(ROOT).as_posix()}" for path in files
    } | {manifest_name}

    with tempfile.NamedTemporaryFile(prefix="spendwise-release-", suffix=".zip", dir=DIST, delete=False) as temp:
        temp_path = Path(temp.name)
    try:
        with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in files:
                relative = path.relative_to(ROOT).as_posix()
                archive.writestr(zip_info(f"{PACKAGE_ROOT}/{relative}"), path.read_bytes(), compresslevel=9)
            archive.writestr(zip_info(manifest_name), manifest_for(files), compresslevel=9)
        validate_archive(temp_path, expected_names)
        os.replace(temp_path, output)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    digest = sha256_file(output)
    report = DIST / f"SpendWise_AI_v{release_version}_BUILD_REPORT.txt"
    report.write_text(
        "\n".join([
            f"version={release_version}",
            f"zip={output.name}",
            f"size_bytes={output.stat().st_size}",
            f"file_count={len(expected_names)}",
            f"sha256={digest}",
            "allowlist_validation=passed",
            "zip_crc_validation=passed",
            "path_traversal_validation=passed",
            "sensitive_pattern_scan=passed",
            "project_license=not_selected_no_LICENSE_bundled",
            "",
        ]),
        encoding="utf-8",
    )
    print(f"ZIP={output}")
    print(f"SIZE_BYTES={output.stat().st_size}")
    print(f"FILE_COUNT={len(expected_names)}")
    print(f"SHA256={digest}")
    print(f"REPORT={report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

