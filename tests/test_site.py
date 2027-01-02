"""The GitHub Pages bundle must contain everything app.py needs."""

import json
import tomllib
from pathlib import Path

from scripts.build_site import ROOT, build


def test_site_bundle_contains_every_file_it_references(tmp_path: Path) -> None:
    out = build(tmp_path / "site")
    page = (out / "index.html").read_text(encoding="utf-8")
    config = json.loads(page.split("mount(", 1)[1].split(', document.getElementById("root")')[0])

    for name in config["files"]:
        assert (out / name).is_file(), name
    for required in (
        "app.py",
        "lifecont/basis.py",
        "lifecont/profit.py",
        "lifecont/ui.py",
        "reports/study.json",
        "reports/data_audit.json",
        "assets/header.jpg",
    ):
        assert required in config["files"]
    assert not any("data/raw" in name for name in config["files"])

    runtime = (ROOT / "requirements.in").read_text(encoding="utf-8").split()
    assert sorted(config["requirements"]) == sorted(p for p in runtime if p != "streamlit")

    theme = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    assert config["streamlitConfig"] == {f"theme.{key}": value for key, value in theme.items()}
