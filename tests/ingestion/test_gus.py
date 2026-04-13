import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "my-agent"))
from ingestion.downloader import download_boe


# Un día
paths = download_boe("2026-04-07")
print(f"Descargados: {len(paths)} PDFs")
for p in paths[:10]:
    print(f"  {p.name}  ({p.stat().st_size / 1024:.1f} KB)")
if len(paths) > 10:
    print(f"  ... y {len(paths) - 10} más")
