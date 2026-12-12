"""v4 UX bundle tests: guided help, demo button, examples, Hindi toggle."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("GEMINI_API_KEY", None)


def _client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "history.db"))
    import app as app_module
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_homepage_has_guided_ux_markers(tmp_path, monkeypatch):
    html = _client(tmp_path, monkeypatch).get("/").get_data(as_text=True)
    # How-it-works guided section + one-click demo
    assert 'id="howCard"' in html and 'id="howBody"' in html
    assert 'id="demoBtn"' in html and "Try the demo in 10 seconds" in html
    assert 'data-i18n="step1Title"' in html
    assert 'data-i18n="step2Title"' in html
    assert 'data-i18n="step3Title"' in html
    # Example gallery chips
    for chip in ("exDemoBtn", "exPostsBtn", "exOpenapiBtn", "exPostmanBtn"):
        assert f'id="{chip}"' in html
    # Language toggle EN / Hindi
    assert 'id="langEnBtn"' in html and 'id="langHiBtn"' in html
    assert "हिंदी" in html
    # Form help + inline validation + empty states + toasts
    assert 'id="baseUrlHelp"' in html and 'id="baseUrlError"' in html
    assert 'id="specHelp"' in html and 'id="specError"' in html
    assert 'id="casesEmpty"' in html and 'id="resultsEmpty"' in html
    assert 'id="plainSummary"' in html and 'id="toasts"' in html
    assert 'aria-live="polite"' in html
    assert '<label for="baseUrl">' in html and '<label for="spec">' in html


def test_app_js_has_examples_i18n_and_demo_flow(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    js = client.get("/static/app.js").get_data(as_text=True)
    # Public Posts API example (jsonplaceholder) with a working spec
    assert "https://jsonplaceholder.typicode.com" in js
    assert "GET /posts" in js and "POST /posts" in js
    # Hindi dictionary + persistence
    assert "यह कैसे काम करता है" in js
    assert "aat-lang" in js and "aat-how-dismissed" in js
    # Demo auto generate+run, validation, toasts, Ctrl+Enter
    assert "demoGenerating" in js and "generateTests" in js and "runTests" in js
    assert "errBaseUrlEmpty" in js and "errSpecEmpty" in js
    assert "function toast(" in js
    assert "ctrlKey" in js
