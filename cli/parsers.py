"""JUnit XML parser for pytest --junitxml output."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def parse_junit(xml_path: str | Path) -> list[dict]:
    """Parse a JUnit XML file into per-case records.

    Each record: {case_id, passed, latency_ms, cost_usd, output}.
    """
    root = ET.parse(str(xml_path)).getroot()
    cases: list[dict] = []
    for tc in root.iter("testcase"):
        failures = tc.findall("failure") + tc.findall("error")
        passed = len(failures) == 0
        case_id = f"{tc.get('classname', '')}::{tc.get('name', '')}"
        latency_ms = float(tc.get("time", "0") or 0) * 1000.0
        output = ""
        if failures:
            output = (failures[0].text or "")[:2000]
        cases.append(
            {
                "case_id": case_id,
                "passed": passed,
                "latency_ms": latency_ms,
                "cost_usd": 0.0,  # filled in by the runner from suite config
                "output": output or None,
            }
        )
    return cases
