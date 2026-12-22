"""Run OS_MEM_12 test suite and emit reproducible text & JSON reports into output/."""

from __future__ import annotations

import io
import json
import sys
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


def main() -> int:
    out_dir = REPO_ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    loader = unittest.TestLoader()
    suite = loader.discover(str(REPO_ROOT / "tests"), pattern="test_*.py")

    buf = io.StringIO()
    start = time.perf_counter()
    runner = unittest.TextTestRunner(stream=buf, verbosity=2)
    result = runner.run(suite)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    report_text = buf.getvalue()
    print(report_text)

    (out_dir / "test_report.txt").write_text(report_text, encoding="utf-8")
    summary = {
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "passed": result.wasSuccessful(),
        "elapsed_ms": round(elapsed_ms, 2),
    }
    (out_dir / "test_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Saved report: {out_dir / 'test_report.txt'} ({summary['tests_run']} tests, {summary['elapsed_ms']} ms)")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
