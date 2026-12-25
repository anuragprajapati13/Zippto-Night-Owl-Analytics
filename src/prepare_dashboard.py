from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "dashboard" / "data"
OUT.mkdir(parents=True, exist_ok=True)
BANDS = ["00:00-04:00", "04:00-06:00", "06:00-22:00", "22:00-24:00"]
WEEKS = list(range(9, 17))

def profile_column(week, band):
    return f"w{week}_b{BANDS.index(band)}"

orders = pd.read_parquet(PROCESSED / "cleaned_orders.parquet")
orders = orders.loc[orders.since_launch].copy()
stores = pd.read_csv(RAW / "stores.csv")
rates = pd.read_csv(RAW / "cost_rider_by_hour.csv")
costs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8-sig"))
orders["hour_band"] = pd.cut(orders.hour, bins=[0, 4, 6, 22, 24], labels=BANDS, right=False).astype(str)
orders["net_revenue"] = costs["gross_margin_on_goods"] * (orders.gmv - orders.discount) + orders.delivery_fee
orders["rider_cost"] = orders.hour.map(rates.set_index("hour").rider_cost_per_order)
orders["packaging_cost"] = costs["packaging_cost_per_order"]
orders["night_store_cost"] = 0.0
night_mask = orders.daypart.eq("Night")
night = orders.loc[night_mask]
counts = night.groupby(["store_id", "order_date"]).order_id.transform("size")
fixed = costs["night_store_cost_per_store_per_night_inr"]
orders.loc[night_mask, "night_store_cost"] = fixed / counts
orders["contribution_margin"] = orders.net_revenue - orders.rider_cost - orders.packaging_cost - orders.night_store_cost

# Aggregate financial metrics with no customer or order identifiers.
dims = ["city", "study_week", "hour_band", "hour", "experiment_group"]
metrics = orders.groupby(dims, observed=True).agg(
    orders=("order_id", "size"), gmv=("gmv", "sum"), discounts=("discount", "sum"),
    refunds=("refund_amount", "sum"), net_gmv=("net_gmv", "sum"),
    net_revenue=("net_revenue", "sum"), rider_cost=("rider_cost", "sum"),
    packaging_cost=("packaging_cost", "sum"), night_store_cost=("night_store_cost", "sum"),
    contribution_margin=("contribution_margin", "sum"), on_time_orders=("on_time", "sum")
).reset_index()

# Retain every scheduled store-night, including any with zero orders.
launch = pd.Timestamp("2026-09-28")
end = pd.Timestamp("2026-11-23")
calendar = pd.DataFrame({"order_date": pd.date_range(launch, end - pd.Timedelta(days=1))})
scheduled = calendar.merge(stores.loc[stores.night_enabled, ["store_id", "city"]], how="cross")
observed = night[["store_id", "order_date"]].drop_duplicates()
idle = scheduled.merge(observed.assign(active=True), on=["store_id", "order_date"], how="left", validate="one_to_one")
idle = idle.loc[idle.active.isna()].copy()
if not idle.empty:
    idle["study_week"] = ((idle.order_date - pd.Timestamp("2026-08-03")).dt.days // 7 + 1)
    idle = idle.groupby(["city", "study_week"]).size().rename("idle_count").reset_index()
    idle["hour_band"] = BANDS[0]
    idle["hour"] = -1  # unallocated within the night band
    idle["experiment_group"] = "Unallocated"
    for column in metrics.columns:
        if column not in dims:
            idle[column] = 0.0
    idle["night_store_cost"] = idle.idle_count * fixed
    idle["contribution_margin"] = -idle.night_store_cost
    metrics = pd.concat([metrics, idle[metrics.columns]], ignore_index=True)

# Anonymous frequency profiles preserve exact repeat counts under any supported filter.
# Group identical weekly/hour-band count vectors into a histogram.
customer_dims = ["customer_id", "city", "experiment_group"]
counts = orders.groupby(customer_dims + ["study_week", "hour_band"], observed=True).size().unstack(["study_week", "hour_band"], fill_value=0)
counts = counts.reindex(columns=pd.MultiIndex.from_product([WEEKS, BANDS]), fill_value=0)
counts.columns = [profile_column(w, b) for w, b in counts.columns]
profile_cols = list(counts.columns)
profiles = (counts.reset_index().drop(columns="customer_id")
            .groupby(["city", "experiment_group"] + profile_cols, observed=True)
            .size().rename("customers").reset_index())

assert metrics.orders.sum() == len(orders) == 173726
assert metrics.loc[metrics.hour_band.eq(BANDS[0]), "orders"].sum() == 29343
assert np.isclose(metrics.night_store_cost.sum(), len(scheduled) * fixed, rtol=0, atol=0.01)
night_freq = profiles[[profile_column(w, BANDS[0]) for w in WEEKS]].sum(axis=1)
assert profiles.loc[night_freq.gt(0), "customers"].sum() == 8968
assert profiles.loc[night_freq.ge(2), "customers"].sum() == 7687
assert (profiles[profile_cols].sum(axis=1) * profiles.customers).sum() == len(orders)
summary = pd.read_csv(ROOT / "reports" / "unit_economics_daypart.csv").set_index("daypart")
for daypart, frame in [("Night", metrics.loc[metrics.hour_band.eq(BANDS[0])]),
                       ("Day", metrics.loc[~metrics.hour_band.eq(BANDS[0])])]:
    assert np.isclose(frame.contribution_margin.sum(), summary.loc[daypart, "contribution_margin"], rtol=0, atol=0.01)

metrics.to_parquet(OUT / "metrics.parquet", index=False)
profiles.to_parquet(OUT / "frequency_profiles.parquet", index=False)
print("Saved dashboard/data/metrics.parquet", len(metrics), "aggregate rows")
print("Saved dashboard/data/frequency_profiles.parquet", len(profiles), "anonymous profiles")
print("No order IDs, customer IDs, rider IDs or raw timestamps exported.")
print("Dashboard data preparation completed successfully.")
