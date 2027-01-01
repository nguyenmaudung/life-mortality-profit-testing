"""The published README links to the real apps, not to a placeholder."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_no_placeholder_links() -> None:
    for name in ("README.md", "docs/templates/README.md.tmpl"):
        assert "LIVE_DEMO_URL" not in (ROOT / name).read_text(encoding="utf-8"), name
