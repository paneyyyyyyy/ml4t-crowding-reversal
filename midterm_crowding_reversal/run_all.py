"""Run every research step in order (never the holdout). From this folder: python run_all.py"""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = ["data/build_panel.py", "02_data.py", "03_labels_features.py", "04_models.py",
         "05_backtest.py", "06_risk.py", "07_results.py"]
env = os.environ | {"PYTHONIOENCODING": "utf-8", "LOKY_MAX_CPU_COUNT": "4"}
for s in STEPS:
    print(f"\n=== {s}", flush=True)
    subprocess.run([sys.executable, s], cwd=HERE, env=env, check=True)
print("\nDone. Holdout stays sealed; build the report with: python build_report.py")
