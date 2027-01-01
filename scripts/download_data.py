"""Download the US life tables of the Human Life-Table Database (http://www.lifetable.de).

The database is free and asks users not to redistribute their copy, so data/raw/ is
git-ignored and every user downloads it from the source.

Usage: python -m scripts.download_data
"""

import urllib.request
from pathlib import Path

URL = "https://www.lifetable.de/File/GetDocument/data%5CUSA%5CUSA.zip"
TARGET = Path(__file__).resolve().parent.parent / "data" / "raw" / "USA.zip"


def main() -> None:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=120) as response:
        payload = response.read()
    if payload[:2] != b"PK":
        raise RuntimeError("the download is not a zip file; check the source page")
    TARGET.write_bytes(payload)
    print(f"wrote {TARGET} ({len(payload):,} bytes)")


if __name__ == "__main__":
    main()
