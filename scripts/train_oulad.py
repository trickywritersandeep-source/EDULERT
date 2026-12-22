"""Standalone controlled OULAD ML training CLI for EDULERT.

Usage:
    python scripts/train_oulad.py                  # uses EDULERT_OULAD_DIR or data/oulad
    python scripts/train_oulad.py /data/oulad 120  # custom folder and early cutoff day

Expects the 7 official downloaded CSV files from:
  - https://www.kaggle.com/datasets/anlgrbz/student-demographics-online-education-dataoulad
  - https://analyse.kmi.open.ac.uk/open_dataset
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.database import get_db, init_db
from backend.oulad import OULAD_DIR, train_oulad_models, validate_oulad_directory


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) >= 2 else OULAD_DIR
    cutoff_day = int(sys.argv[2]) if len(sys.argv) >= 3 else 120

    check = validate_oulad_directory(folder)
    print("OULAD Directory Check:", json.dumps(check, indent=2))
    if not check["ready"]:
        print("\nERROR: Place all 7 official OULAD CSV files into the folder above before training.", file=sys.stderr)
        sys.exit(1)

    init_db()
    with get_db() as conn:
        result = train_oulad_models(conn, folder=folder, trained_by="cli", cutoff_day=cutoff_day)

    print("\nTraining Complete — Real Measured Test-Set Results:")
    print(f"  Version: {result['version']}")
    print(f"  Rows:    {result['row_summary']['feature_rows']} (at-risk rate: {result['row_summary']['at_risk_rate_pct']}%)")
    print(f"  Best:    {result['best_model_key']}\n")
    for m in result["models"]:
        tm = m["test"]
        print(
            f"  {m['label']:28s} | P={tm['precision']} | R={tm['recall']} | "
            f"F1={tm['f1']} | ROC-AUC={tm['roc_auc']} | CM={tm['confusion_matrix']}"
        )
    print("\nNOTE:", result["domain_note"])


if __name__ == "__main__":
    main()
