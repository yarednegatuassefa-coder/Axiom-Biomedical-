from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_portal_content_security_policy_allows_only_declared_font_hosts() -> None:
    config = json.loads((ROOT / "portal" / "vercel.json").read_text(encoding="utf-8"))
    headers = config["headers"][0]["headers"]
    csp = next(item["value"] for item in headers if item["key"] == "Content-Security-Policy")
    directives = {
        name: values
        for name, *values in (part.strip().split() for part in csp.split(";") if part.strip())
    }

    assert directives["default-src"] == ["'self'"]
    assert directives["script-src"] == ["'self'"]
    assert directives["style-src"] == ["'self'", "https://fonts.googleapis.com"]
    assert directives["font-src"] == ["'self'", "https://fonts.gstatic.com"]
    assert directives["object-src"] == ["'none'"]
    assert directives["frame-ancestors"] == ["'none'"]
    assert "'unsafe-inline'" not in csp
    assert "'unsafe-eval'" not in csp


def test_portal_has_no_external_script_dependencies() -> None:
    html = (ROOT / "portal" / "index.html").read_text(encoding="utf-8")
    assert '<script defer src="/app.js"></script>' in html
    assert "src=\"https://" not in html
