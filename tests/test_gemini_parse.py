"""Robust Gemini JSON parsing: repair stages, salvage, one repair retry.

Run: python -m pytest -q
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import core  # noqa: E402

CASE = ('{"test_name": "Login ok", "method": "POST", "endpoint": "/login", '
        '"test_data": {"email": "a@b.c"}, '
        '"expected_result": {"status_code": 200}}')
parse = core._parse_gemini_cases


def test_fenced_json():
    cases = parse(f"```json\n{{\"test_cases\": [{CASE}]}}\n```")
    assert len(cases) == 1 and cases[0]["endpoint"] == "/login"


def test_prose_wrapped_json():
    cases = parse(f"Here are your cases:\n{{\"test_cases\": [{CASE}]}}\n"
                  "Hope that helps!")
    assert len(cases) == 1


def test_trailing_commas():
    cases = parse('{"test_cases": [' + CASE + ',],}')
    assert len(cases) == 1


def test_raw_control_char_in_string():
    text = ('{"test_cases": [{"test_name": "line1\nline2", "method": "GET", '
            '"endpoint": "/x", "expected_result": {"status_code": 200}}]}')
    cases = parse(text)
    assert cases[0]["test_name"] == "line1\nline2"


def test_single_quoted_strings():
    text = ("{'test_cases': [{'test_name': 'it\\'s ok', 'method': 'GET', "
            "'endpoint': '/x', 'expected_result': {'status_code': 200}}]}")
    cases = parse(text)
    assert cases[0]["test_name"] == "it's ok"
    assert cases[0]["method"] == "GET"


def test_apostrophe_inside_double_quotes_untouched():
    text = ('{"test_cases": [{"test_name": "don\'t fail", "method": "GET", '
            '"endpoint": "/x", "expected_result": {"status_code": 200}}]}')
    assert parse(text)[0]["test_name"] == "don't fail"


def test_python_literals():
    text = ('{"test_cases": [{"test_name": "t", "method": "GET", '
            '"endpoint": "/x", "test_data": {"a": True, "b": None, '
            '"c": False}, "expected_result": {"status_code": 200}}]}')
    assert parse(text)[0]["test_data"] == {"a": True, "b": None, "c": False}


def test_missing_comma_between_objects():
    cases = parse('{"test_cases": [' + CASE + ' ' + CASE + ']}')
    assert len(cases) == 2


def test_missing_comma_between_keys():
    text = ('{"test_cases": [{"test_name": "t" "method": "GET", '
            '"endpoint": "/x", "expected_result": {"status_code": 200}}]}')
    assert parse(text)[0]["method"] == "GET"


def test_accepted_shapes():
    assert len(parse('[' + CASE + ']')) == 1               # bare list
    assert len(parse('{"cases": [' + CASE + ']}')) == 1    # cases key
    assert len(parse(CASE)) == 1                            # single dict


def test_truncated_array_salvages_complete_cases():
    text = ('{"test_cases": [' + CASE + ', ' + CASE + ', '
            '{"test_name": "cut off", "method": "POST", "endpoint": "/reg", '
            '"test_data": {"emai')
    cases = parse(text)
    assert len(cases) == 2
    assert all(c["endpoint"] == "/login" for c in cases)


def test_unparseable_raises():
    with pytest.raises(ValueError):
        parse("not json at all {{{")
    with pytest.raises(ValueError):
        parse("")


def test_repair_retry_success(monkeypatch):
    replies = iter(["totally broken {{{",
                    '{"test_cases": [' + CASE + ']}'])
    prompts = []

    def fake_call(prompt, json_mode=False):
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr(core, "_gemini_call", fake_call)
    cases = core.gemini_generate("POST /login returns 200")
    assert len(cases) == 1 and cases[0]["test_name"] == "Login ok"
    assert len(prompts) == 2  # original + exactly one repair retry
    assert "totally broken" in prompts[1]
    assert "valid JSON" in prompts[1]


def test_repair_retry_failure_falls_back(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-for-test")
    calls = []

    def fake_call(prompt, json_mode=False):
        calls.append(prompt)
        return "still not json {{{"

    monkeypatch.setattr(core, "_gemini_call", fake_call)
    result = core.generate_tests("GET /health returns 200")
    assert result["source"] == "built-in"
    assert result["test_cases"]  # built-in generator still produced cases
    assert "Gemini unavailable" in result["notice"]
    assert len(calls) == 2  # no repair loop
