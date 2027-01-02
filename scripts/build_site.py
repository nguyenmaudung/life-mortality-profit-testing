"""Build a static site that runs app.py in the visitor's browser with stlite (GitHub Pages).

Standard library only, so the Pages workflow needs no installation step.
"""

import json
import shutil
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STLITE_VERSION = "1.16.0"
REQUIREMENTS = ["numpy", "pandas", "plotly"]
APP_FILES = (
    "app.py",
    "lifecont/**/*.py",
    "reports/*.json",
    "assets/header.jpg",
)
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Life mortality and profit testing</title>
<meta name="description" content="Lee-Carter mortality, reserves, profit test and longevity risk.">
<meta property="og:title" content="Life mortality and profit testing">
<meta property="og:description"
      content="Lee-Carter mortality, reserves, profit test and longevity risk.">
<meta property="og:type" content="website">
<meta property="og:image"
      content="https://raw.githubusercontent.com/nguyenmaudung/life-mortality-profit-testing/main/reports/figures/profit_signature.png">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@stlite/browser@{version}/build/stlite.css">
</head>
<body>
<div id="root">
<p style="font-family: sans-serif; margin: 2rem">
Loading Python in your browser. The first visit can take a minute or two.
</p>
</div>
<script type="module">
import {{ mount }} from "https://cdn.jsdelivr.net/npm/@stlite/browser@{version}/build/stlite.js";
mount({config}, document.getElementById("root"));
</script>
</body>
</html>
"""


def build(out_dir: Path = ROOT / "site") -> Path:
    """Copy the app and its artifacts into out_dir and write index.html."""
    names = sorted(
        path.relative_to(ROOT).as_posix()
        for pattern in APP_FILES
        for path in ROOT.glob(pattern)
        if path.is_file()
    )
    for name in names:
        target = out_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    theme = tomllib.loads((ROOT / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    config = {
        "entrypoint": "app.py",
        "streamlitConfig": {f"theme.{key}": value for key, value in theme.items()},
        "requirements": REQUIREMENTS,
        "files": {name: {"url": f"./{name}"} for name in names},
    }
    page = PAGE.format(version=STLITE_VERSION, config=json.dumps(config, indent=1))
    (out_dir / "index.html").write_text(page, encoding="utf-8", newline="\n")
    return out_dir


if __name__ == "__main__":
    print(f"site written to {build()}")
