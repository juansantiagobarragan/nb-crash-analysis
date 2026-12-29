"""Builds crashes_clean.csv: only the columns the app needs, no case/badge numbers or IDs."""
import sys
import pandas as pd

src = sys.argv[1]
df = pd.read_csv(src, low_memory=False)

cols = ["latitude", "longitude", "dateofcrash", "timeofcrash", "Day of Week", "Crash Type",
        "Highest Injury Severity Rating", "streetname", "intersectstreetname",
        "Surface Condition", "Light Condition", "Weather Condition"]
clean = df[cols].copy()

clean["hour"] = (clean["timeofcrash"] // 100) % 24  # a few reports log midnight as 2400
clean = clean.drop(columns=["timeofcrash"])
# One report has no day of week: fill it from the crash date
day_from_date = pd.to_datetime(clean["dateofcrash"], errors="coerce").dt.day_name()
clean["Day of Week"] = clean["Day of Week"].fillna(day_from_date)

for c in ["streetname", "intersectstreetname"]:
    clean[c] = (clean[c].str.replace("`", "'", regex=False)
                        .str.replace(" Secondary", "", regex=False))

clean["intersection"] = clean.apply(
    lambda r: " & ".join(sorted([r["streetname"], r["intersectstreetname"]]))
    if pd.notna(r["intersectstreetname"]) and pd.notna(r["streetname"]) else None,
    axis=1)

clean.to_csv("crashes_clean.csv", index=False)
print(len(clean), "rows")
print(clean["intersection"].value_counts().head(3))
