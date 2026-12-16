"""
Save the figures of the executed git_data_exploration.ipynb as PNG files in figures/.

The notebook draws its figures inline; this copies them out without re-running it. Each
file is named after the monograph figure it is, from the notebook section that draws it.

Usage (from server/src/analysis/):
    python3 export_figures.py
"""
import base64
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {
    3: "figure-3-1.png",
    4: "figure-3-4.png",
    7: "figure-3-3.png",
    9: "figure-3-5.png",
}

nb = json.loads((HERE / "git_data_exploration.ipynb").read_text())
out_dir = HERE / "figures"
out_dir.mkdir(exist_ok=True)
section = 0
for cell in nb["cells"]:
    source = "".join(cell["source"])
    if cell["cell_type"] == "markdown" and source.startswith("## ") and source[3].isdigit():
        section = int(source[3:].split(".", 1)[0])
    for output in cell.get("outputs", []):
        png = output.get("data", {}).get("image/png")
        if png:
            path = out_dir / NAMES[section]
            path.write_bytes(base64.b64decode(png))
            print(path.relative_to(HERE))
