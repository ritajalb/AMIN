"""Run the example answer locally. No network or generated-code execution."""
from pathlib import Path
import pandas as pd

def audit(df):
    dates = pd.to_datetime(df["c0"], errors="raise")
    ordered = df.assign(c0=dates).sort_values("c0", kind="stable")
    return ordered, int(ordered["c1"].isna().sum())

if __name__ == "__main__":
    for path in sorted(Path(__file__).parent.glob("AMIN_Energy_2026-*.csv")):
        df = pd.read_csv(path, usecols=[0, 1], encoding="utf-8-sig")
        df.columns = ["c0", "c1"]
        original = df.copy(deep=True)
        ordered, count = audit(df)
        pd.testing.assert_frame_equal(df, original)
        assert ordered["c0"].is_monotonic_increasing
        missing_dates = ordered.loc[ordered["c1"].isna(), "c0"].dt.strftime("%Y-%m-%d")
        print(path.name, "—", len(df), "rows")
        print("Before:", original.c0.head(4).tolist())
        print("After:", ordered.c0.dt.strftime("%Y-%m-%d").head(4).tolist())
        print("Missing:", count, "—", ", ".join(missing_dates))
        print("Original unchanged: yes")
