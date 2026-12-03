"""Label reliability tables for the report: agreement, June→Sept stability, demand proxies.

Uses locked EN/RF params, host GroupKFold(5) OOF prices (same as score_listings.py).
Writes:
  docs/eda/label_agreement.csv
  docs/eda/label_stability.csv
  docs/eda/label_demand.csv
  data/results/scores/<city>_<snapshot>.csv  (reuse for build_scored later)

Run:  python -u scripts/eval_label_validation.py
      python -u scripts/eval_label_validation.py jersey-city
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import strfair
from strfair.models import ENET_FEATURES, RF_FEATURES, feature_matrix, make_elastic_net, make_random_forest

BAND = 0.20
N_SPLITS = 5
DEMAND_COLS = ["reviews_per_month", "number_of_reviews_l30d", "availability_30", "availability_90"]

SEPTEMBER = {
    "jersey-city": "2026-09-21",
    "clark-county-nv": "2026-09-20",
    "los-angeles": "2026-09-14",
    "new-york-city": "2026-09-14",
    "san-diego": "2026-09-20",
    "toronto": "2026-09-16",
}
JUNE = dict(strfair.PINNED_SNAPSHOTS)


def label_from_ratio(ratio: pd.Series, band: float = BAND) -> pd.Series:
    return pd.Series(
        np.where(ratio < 1 - band, "under", np.where(ratio > 1 + band, "over", "fair")),
        index=ratio.index,
    )


def oof_prices(X, y, groups, make_model) -> np.ndarray:
    folds = list(GroupKFold(n_splits=N_SPLITS).split(X, y, groups))
    log_prices = np.full(len(X), np.nan)
    for train, test in folds:
        model = make_model(X.iloc[train])
        model.fit(X.iloc[train], y.iloc[train])
        log_prices[test] = model.predict(X.iloc[test])
    assert np.isfinite(log_prices).all()
    return np.exp(log_prices)


def score_city(city: str, snapshot: str) -> pd.DataFrame:
    """OOF EN/RF fair prices + demand columns; also writes scores CSV."""
    warnings.filterwarnings("ignore", message=".*not a team snapshot.*")
    data = strfair.prepare(city, snapshot)
    F = data.features
    y = F["log_price"]
    groups = data.sample["host_id"].values
    X_en = feature_matrix(F, ENET_FEATURES)
    X_rf = feature_matrix(F, RF_FEATURES)

    print(f"  EN ...", flush=True)
    en = oof_prices(X_en, y, groups, make_elastic_net)
    print(f"  RF ...", flush=True)
    rf = oof_prices(X_rf, y, groups, make_random_forest)

    out = pd.DataFrame({
        "listing_id": F["id"].astype(str),
        "city": city,
        "snapshot": snapshot,
        "actual_price": F["price"].to_numpy(),
        "en_reference_price": en,
        "rf_reference_price": rf,
    })
    out["ratio_interp"] = out["actual_price"] / out["en_reference_price"]
    out["ratio_ens"] = out["actual_price"] / out["rf_reference_price"]
    out["label_interp"] = label_from_ratio(out["ratio_interp"])
    out["label_ens"] = label_from_ratio(out["ratio_ens"])

    for col in DEMAND_COLS:
        out[col] = F[col].to_numpy() if col in F.columns else np.nan

    folder = ROOT / "data" / "results" / "scores"
    folder.mkdir(parents=True, exist_ok=True)
    score_cols = ["listing_id", "city", "snapshot", "actual_price", "en_reference_price", "rf_reference_price"]
    out[score_cols].to_csv(folder / f"{city}_{snapshot}.csv", index=False)
    return out


def agreement_row(df: pd.DataFrame) -> dict:
    agree = df["label_interp"] == df["label_ens"]
    return {
        "city": df["city"].iloc[0],
        "snapshot": df["snapshot"].iloc[0],
        "n": len(df),
        "agreement_share": float(agree.mean()),
        "share_under_interp": float((df["label_interp"] == "under").mean()),
        "share_fair_interp": float((df["label_interp"] == "fair").mean()),
        "share_over_interp": float((df["label_interp"] == "over").mean()),
        "share_under_ens": float((df["label_ens"] == "under").mean()),
        "share_fair_ens": float((df["label_ens"] == "fair").mean()),
        "share_over_ens": float((df["label_ens"] == "over").mean()),
    }


def stability_row(june: pd.DataFrame, sept: pd.DataFrame) -> dict:
    both = june[["listing_id", "label_interp"]].merge(
        sept[["listing_id", "label_interp"]],
        on="listing_id",
        suffixes=("_june", "_sept"),
    )
    if len(both) == 0:
        return {
            "city": sept["city"].iloc[0],
            "n_both": 0,
            "kept_label_share": np.nan,
            "flipped_extreme_share": np.nan,
        }
    kept = both["label_interp_june"] == both["label_interp_sept"]
    flip = (
        ((both["label_interp_june"] == "under") & (both["label_interp_sept"] == "over"))
        | ((both["label_interp_june"] == "over") & (both["label_interp_sept"] == "under"))
    )
    return {
        "city": sept["city"].iloc[0],
        "n_both": len(both),
        "kept_label_share": float(kept.mean()),
        "flipped_extreme_share": float(flip.mean()),
    }


def demand_rows(df: pd.DataFrame) -> list[dict]:
    """Sept demand proxies by EN label (primary map track)."""
    rows = []
    for lab, g in df.groupby("label_interp"):
        row = {"city": df["city"].iloc[0], "label": lab, "n": len(g)}
        for col in DEMAND_COLS:
            row[f"median_{col}"] = float(g[col].median()) if g[col].notna().any() else np.nan
        rows.append(row)
    return rows


def main(cities: list[str]) -> None:
    print(f"band=±{BAND:.0%}", flush=True)
    print(f"cities: {cities}", flush=True)

    agree_rows, stab_rows, dem_rows = [], [], []
    for city in cities:
        print(f"\n=== {city} ===", flush=True)
        print(f"June {JUNE[city]}", flush=True)
        june = score_city(city, JUNE[city])
        print(f"Sept {SEPTEMBER[city]}", flush=True)
        sept = score_city(city, SEPTEMBER[city])

        ar = agreement_row(sept)
        sr = stability_row(june, sept)
        agree_rows.append(ar)
        stab_rows.append(sr)
        dem_rows.extend(demand_rows(sept))
        print(
            f"  agreement={ar['agreement_share']:.1%}  "
            f"kept={sr['kept_label_share']:.1%}  "
            f"flips={sr['flipped_extreme_share']:.1%}  "
            f"n_both={sr['n_both']:,}",
            flush=True,
        )

    out_dir = ROOT / "docs" / "eda"
    out_dir.mkdir(parents=True, exist_ok=True)
    agree = pd.DataFrame(agree_rows)
    stab = pd.DataFrame(stab_rows)
    dem = pd.DataFrame(dem_rows)

    # Order demand labels under / fair / over
    dem["label"] = pd.Categorical(dem["label"], ["under", "fair", "over"], ordered=True)
    dem = dem.sort_values(["city", "label"])

    agree.to_csv(out_dir / "label_agreement.csv", index=False)
    stab.to_csv(out_dir / "label_stability.csv", index=False)
    dem.to_csv(out_dir / "label_demand.csv", index=False)

    print("\n=== Agreement (Sept, ±20%) ===", flush=True)
    print(agree[["city", "n", "agreement_share"]].to_string(index=False), flush=True)
    print(f"mean agreement={agree['agreement_share'].mean():.1%}", flush=True)

    print("\n=== Stability (June→Sept, EN labels) ===", flush=True)
    print(stab.to_string(index=False), flush=True)
    print(
        f"mean kept={stab['kept_label_share'].mean():.1%}  "
        f"mean flips={stab['flipped_extreme_share'].mean():.1%}",
        flush=True,
    )

    print("\n=== Demand by EN label (Sept medians) ===", flush=True)
    print(dem.to_string(index=False), flush=True)
    print(f"\nwrote {out_dir / 'label_agreement.csv'}", flush=True)
    print(f"wrote {out_dir / 'label_stability.csv'}", flush=True)
    print(f"wrote {out_dir / 'label_demand.csv'}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cities", nargs="*", default=list(SEPTEMBER))
    args = p.parse_args()
    unknown = [c for c in args.cities if c not in SEPTEMBER]
    if unknown:
        sys.exit(f"unknown cities: {unknown}")
    main(args.cities)
