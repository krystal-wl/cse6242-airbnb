"""September OOF MAE(log) for the locked EN / RF hyperparameters.

Uses host GroupKFold(5), same builders as score_listings.py.
Does not re-tune; only evaluates ENET_PARAMS / RF_PARAMS on Sept snapshots.

Run:  python scripts/eval_sept_mae.py
      python scripts/eval_sept_mae.py new-york-city jersey-city
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import strfair
from strfair.models import (
    ENET_FEATURES,
    ENET_PARAMS,
    RF_FEATURES,
    RF_PARAMS,
    feature_matrix,
    make_elastic_net,
    make_random_forest,
)

# Same Sept dates as scripts/score_listings.py
SNAPSHOTS = {
    "jersey-city": "2026-09-21",
    "clark-county-nv": "2026-09-20",
    "los-angeles": "2026-09-14",
    "new-york-city": "2026-09-14",
    "san-diego": "2026-09-20",
    "toronto": "2026-09-16",
}
N_SPLITS = 5


def load_city(city: str, snapshot: str):
    warnings.filterwarnings("ignore", message=".*not a team snapshot.*")
    data = strfair.prepare(city, snapshot)
    y = data.features["log_price"]
    groups = data.sample["host_id"].values
    X_en = feature_matrix(data.features, ENET_FEATURES)
    X_rf = feature_matrix(data.features, RF_FEATURES)
    return X_en, X_rf, y, groups


def oof_mae(X, y, groups, make_model) -> float:
    gkf = GroupKFold(n_splits=N_SPLITS)
    maes = []
    for train_idx, test_idx in gkf.split(X, y, groups):
        model = make_model(X.iloc[train_idx])
        model.fit(X.iloc[train_idx], y.iloc[train_idx])
        pred = model.predict(X.iloc[test_idx])
        maes.append(mean_absolute_error(y.iloc[test_idx], pred))
    return float(np.mean(maes))


def main(cities: list[str]) -> None:
    print("ENET_PARAMS:", ENET_PARAMS)
    print("RF_PARAMS:", {k: RF_PARAMS[k] for k in ("n_estimators", "min_samples_leaf", "max_features")})
    print("release: september")
    print("cities:", cities)

    rows = []
    for city in cities:
        snap = SNAPSHOTS[city]
        print(f"\n=== {city}@{snap} ===")
        X_en, X_rf, y, groups = load_city(city, snap)
        print(f"  n={len(y):,}  en_features={X_en.shape[1]}  rf_features={X_rf.shape[1]}")

        print("  Elastic net ...")
        mae_en = oof_mae(X_en, y, groups, make_elastic_net)
        print(f"  EN MAE(log)={mae_en:.4f}")

        print("  Random forest ...")
        mae_rf = oof_mae(X_rf, y, groups, make_random_forest)
        print(f"  RF MAE(log)={mae_rf:.4f}")

        rows.append({"city": city, "snapshot": snap, "n": len(y), "enet_mae_log": mae_en, "rf_mae_log": mae_rf})

    result = pd.DataFrame(rows)
    print("\n=== September MAE(log) ===")
    print(result.to_string(index=False))
    print(f"\nmean EN={result['enet_mae_log'].mean():.4f}  mean RF={result['rf_mae_log'].mean():.4f}")

    out = ROOT / "docs" / "eda" / "sept_mae_results.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out, index=False)
    print(f"wrote {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cities", nargs="*", default=list(SNAPSHOTS))
    args = p.parse_args()
    unknown = [c for c in args.cities if c not in SNAPSHOTS]
    if unknown:
        sys.exit(f"unknown cities: {unknown}; choose from {list(SNAPSHOTS)}")
    main(args.cities)
