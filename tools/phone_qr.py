"""Refresh the static QR after changing the Android download URL. Requires segno."""
from pathlib import Path
import re
import segno

root = Path(__file__).resolve().parents[1]
url = re.search(r'\[Android\]\((https://github.com/LibreCityIV/LibreCityIV/releases/download/[^)]+\.apk)\)',
                (root / "README.md").read_text(encoding="utf-8")).group(1)
segno.make_qr(url, error="m").save(str(root / "site/phone.png"), scale=6, border=4)
