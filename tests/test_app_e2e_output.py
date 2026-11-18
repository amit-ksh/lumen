from scripts.app_e2e import redact_browser_line


def test_playwright_output_redacts_private_headers_but_leaves_diagnostics():
    for header in ("cookie", "X-CSRF-Token", "Authorization", "Set-Cookie"):
        line = f"        - {header}: fictional private value\n"
        assert redact_browser_line(line) == f"        - {header}: [redacted]\n"
    for line in ("    Error: connection refused\n", "  12 passed (1.4m)\n"):
        assert redact_browser_line(line) == line
