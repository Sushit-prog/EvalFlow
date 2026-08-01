"""Tests for the JUnit XML parser."""

from __future__ import annotations

from cli.parsers import parse_junit

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="evals" tests="3">
    <testcase classname="evals.test_foo" name="test_a" time="0.12"/>
    <testcase classname="evals.test_foo" name="test_b" time="0.25">
      <failure message="assertion error">boom</failure>
    </testcase>
    <testcase classname="evals.test_foo" name="test_c" time="0.05">
      <error message="exception">err</error>
    </testcase>
  </testsuite>
</testsuites>
"""


def test_parse_junit_basic(tmp_path):
    p = tmp_path / "junit.xml"
    p.write_text(JUNIT, encoding="utf-8")
    cases = parse_junit(p)
    assert len(cases) == 3
    assert cases[0]["case_id"] == "evals.test_foo::test_a"
    assert cases[0]["passed"] is True
    assert cases[0]["latency_ms"] == 120.0
    assert cases[1]["passed"] is False
    assert cases[1]["output"] == "boom"
    assert cases[2]["passed"] is False
