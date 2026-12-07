"""
Save the figures of the executed git_data_exploration.ipynb as PNG files in figures/.

The notebook draws its figures inline; this copies them out without re-running it.
File names follow the notebook section of each figure.

Usage (from server/src/analysis/):
    python3 export_figures.py
"""
import base64
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {
    2: "s02_pony_factor_distribution.png",
    3: "s03_git_among_81_projects.png",
    4: "s04_repository_composition.png",
    7: "s07_lorenz_curve.png",
    9: "s09_dominant_committer_by_year.png",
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
