from pathlib import Path
from ask_data import render_chat
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dashboard" / "data"
REPORTS = ROOT / "reports"
BANDS = ["00:00-04:00", "04:00-06:00", "06:00-22:00", "22:00-24:00"]
WEEKS = list(range(9, 17))
CITIES = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
GROUPS = ["control", "free_delivery"]
NIGHT = "#4859A6"
DAY = "#23838A"
INK = "#203149"
RED = "#B64B46"
GREEN = "#21866B"
COLORS = {"Day": DAY, "Night": NIGHT, "control": DAY, "free_delivery": NIGHT,
          "Bengaluru": DAY, "Gurugram": "#B78235", "Hyderabad": RED, "Mumbai": NIGHT}

st.set_page_config(page_title="Zippto | Night Owl", page_icon="ðŸŒ™", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1440px; padding-top: 2.1rem; padding-bottom: 2rem;}
[data-testid="stMetric"] {border: 1px solid #91a4ba40; border-radius: 12px; padding: 14px 16px; min-height: 108px;}
[data-testid="stMetricLabel"] {font-size: .85rem; font-weight: 550;}
[data-testid="stMetricValue"] {font-size: clamp(1.10rem, 2.2vw, 2rem);}
[data-testid="stSidebar"] {border-right: 1px solid #91a4ba35;}
div[data-testid="stCaptionContainer"] {line-height: 1.45;}
h1 {letter-spacing: -0.035em;} h2,h3 {letter-spacing: -0.015em;}
</style>
""", unsafe_allow_html=True)

@st.cache_data
def load_data():
    return pd.read_parquet(DATA / "metrics.parquet"), pd.read_parquet(DATA / "frequency_profiles.parquet")

@st.cache_data
def report(name):
    return pd.read_csv(REPORTS / name)

def inr(x, decimals=0):
    return f"â‚¹{x:,.{decimals}f}" if np.isfinite(x) else "â€”"

def pct(x):
    return f"{x:.2f}%" if np.isfinite(x) else "â€”"

def ratio(a, b):
    return a / b if b else np.nan

def style(fig, height=345):
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=14, r=14, t=18, b=15),
                      font=dict(family="Arial, sans-serif", size=12, color=INK),
                      legend=dict(orientation="h", y=1.11, x=0, title_text=""),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      coloraxis_showscale=False)
    fig.update_xaxes(showgrid=False, automargin=True)
    fig.update_yaxes(gridcolor="#E4E9F0", automargin=True)
    return fig

def chart(fig, height=345):
    st.plotly_chart(style(fig, height), width="stretch", config={"displaylogo": False})

def ordered_bands(frame):
    frame = frame.copy()
    frame["hour_band"] = pd.Categorical(frame.hour_band, categories=BANDS, ordered=True)
    return frame

def aggregate(frame, dimensions):
    result = frame.groupby(dimensions, observed=True, as_index=False).agg(
        orders=("orders", "sum"), gmv=("gmv", "sum"), net_gmv=("net_gmv", "sum"),
        refunds=("refunds", "sum"), contribution_margin=("contribution_margin", "sum"),
        on_time_orders=("on_time_orders", "sum"), net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost", "sum"), packaging_cost=("packaging_cost", "sum"),
        night_store_cost=("night_store_cost", "sum"))
    den = result.orders.replace(0, np.nan)
    result["aov"] = result.gmv / den
    result["margin_per_order"] = result.contribution_margin / den
    result["on_time_pct"] = 100 * result.on_time_orders / den
    result["refund_pct"] = 100 * result.refunds / result.gmv.replace(0, np.nan)
    return result

def frequency_stats(profiles, cities, weeks, bands, groups):
    f = profiles.loc[profiles.city.isin(cities) & profiles.experiment_group.isin(groups)]
    if not weeks or not bands or f.empty:
        return 0, 0, np.nan
    cols = [f"w{w}_b{BANDS.index(b)}" for w in weeks for b in bands]
    count = f[cols].sum(axis=1)
    active = int(f.loc[count.gt(0), "customers"].sum())
    repeated = int(f.loc[count.ge(2), "customers"].sum())
    return active, repeated, 100 * ratio(repeated, active)

def week_label(w):
    date = pd.Timestamp("2026-08-03") + pd.Timedelta(weeks=int(w)-1)
    return f"W{w} Â· {date.strftime('%d %b')}"

def dataframe(frame):
    st.dataframe(frame, hide_index=True, width="stretch")

if not (DATA / "metrics.parquet").exists() or not (DATA / "frequency_profiles.parquet").exists():
    st.error("Dashboard data is missing. Run python src/prepare_dashboard.py from the project root and restart.")
    st.stop()

metrics, profiles = load_data()
with st.sidebar:
    st.title("Zippto")
    st.caption("NIGHT OWL Â· BUSINESS ANALYTICS")
    page = st.radio("Navigate", ["Overview", "Unit economics", "Experiment", "Forecast & customer behaviour", "Business answers", "Ask the Data"], label_visibility="collapsed")
    st.divider()
    st.markdown("**Filters Â· overview & economics**")
    cities = st.multiselect("City", CITIES, default=CITIES)
    week_range = st.slider("Study week", min_value=9, max_value=16, value=(9,16),
                           help="Week 9 starts September 28, 2026. Week 16 ends November 22.")
    bands = st.multiselect("Hour band (IST)", BANDS, default=BANDS)
    groups = st.multiselect("Experiment group", GROUPS, default=GROUPS,
                            format_func=lambda v: "Free delivery" if v=="free_delivery" else "Control")
    st.caption("Source: Zippto v1.1 Â· cleaned delivered orders Â· IST.")

weeks = list(range(week_range[0], week_range[1]+1))
group_scope = groups + (["Unallocated"] if set(groups) == set(GROUPS) else [])
filtered = metrics.loc[metrics.city.isin(cities) & metrics.study_week.isin(weeks)
                       & metrics.hour_band.isin(bands) & metrics.experiment_group.isin(group_scope)].copy()
filtered["daypart"] = np.where(filtered.hour_band.eq(BANDS[0]), "Night", "Day")

def show_header(title, subtitle):
    st.title(title)
    st.caption(subtitle)

def kpis(frame):
    total = int(frame.orders.sum())
    active, repeated, repeat = frequency_stats(profiles, cities, weeks, bands, groups)
    cols = st.columns(3)
    cols[0].metric("Delivered orders", f"{total:,}")
    cols[1].metric("GMV", inr(frame.gmv.sum()))
    cols[2].metric("Average order value", inr(ratio(frame.gmv.sum(), total), 2))
    cols = st.columns(3)
    cols[0].metric("Contribution margin / order", inr(ratio(frame.contribution_margin.sum(), total), 2))
    cols[1].metric("Repeat rate", pct(repeat), help=f"{repeated:,} of {active:,} unique customers ordered at least twice in the selected scope.")
    cols[2].metric("On-time delivery", pct(100 * ratio(frame.on_time_orders.sum(), total)))
    st.caption(f"Net GMV {inr(frame.net_gmv.sum())}  Â·  Total contribution {inr(frame.contribution_margin.sum())}  Â·  Repeat rate uses unique customers across all selected weeks and hour bands.")

if page in ["Overview", "Unit economics"] and (not cities or not bands or not groups):
    show_header("Choose a filter", "Select at least one city, hour band and experiment group.")
    st.stop()
if page in ["Overview", "Unit economics"] and filtered.orders.sum() == 0:
    show_header("No delivered orders in this selection", "Try another hour band, week, city or experiment group.")
    if filtered.night_store_cost.sum() > 0:
        st.warning(f"Scheduled store cost remains {inr(filtered.night_store_cost.sum())}.")
    st.stop()

if page == "Overview":
    show_header("Night Owl | Executive overview", "28 Sep â€“ 22 Nov 2026 Â· post-launch operating performance")
    kpis(filtered)
    left, right = st.columns(2)
    with left:
        st.subheader("Weekly demand")
        weekly = aggregate(filtered, ["study_week", "daypart"])
        fig = px.bar(weekly, x="study_week", y="orders", color="daypart", barmode="stack",
                     color_discrete_map=COLORS, labels={"study_week":"Study week", "orders":"Orders", "daypart":""})
        fig.update_xaxes(dtick=1)
        chart(fig)
    with right:
        st.subheader("Margin by city")
        city = aggregate(filtered, ["city", "daypart"])
        fig = px.bar(city, x="city", y="margin_per_order", color="daypart", barmode="group",
                     color_discrete_map=COLORS, labels={"city":"City", "margin_per_order":"INR / order", "daypart":""},
                     hover_data={"orders":True, "gmv":":,.0f"})
        fig.add_hline(y=0, line_color=INK, line_width=1)
        chart(fig)
    left, right = st.columns(2)
    with left:
        st.subheader("Demand by hour band")
        by_band = aggregate(ordered_bands(filtered), ["hour_band"])
        fig = px.bar(by_band, x="hour_band", y="orders", color_discrete_sequence=[NIGHT],
                     labels={"hour_band":"IST hour band", "orders":"Orders"}, category_orders={"hour_band":BANDS})
        chart(fig)
    with right:
        st.subheader("Service performance")
        service = aggregate(filtered, ["daypart"])
        fig = px.bar(service, x="daypart", y="on_time_pct", color="daypart",
                     color_discrete_map=COLORS, labels={"daypart":"Daypart", "on_time_pct":"On-time (%)"},
                     text_auto=".1f")
        fig.update_yaxes(range=[0,100])
        fig.update_layout(showlegend=False)
        chart(fig)
    st.subheader("Drill down")
    dimension = st.selectbox("Drill-down path", ["City â†’ hour band", "Study week â†’ city", "Hour band â†’ individual hour"])
    if dimension == "City â†’ hour band":
        chosen = st.selectbox("City to inspect", cities)
        drill = aggregate(ordered_bands(filtered.loc[filtered.city.eq(chosen)]), ["hour_band"])
        key, label = "hour_band", "IST hour band"
    elif dimension == "Study week â†’ city":
        chosen = st.selectbox("Week to inspect", weeks, format_func=week_label)
        drill = aggregate(filtered.loc[filtered.study_week.eq(chosen)], ["city"])
        key, label = "city", "City"
    else:
        chosen = st.selectbox("Hour band to inspect", bands)
        drill = aggregate(filtered.loc[filtered.hour_band.eq(chosen)], ["hour"])
        drill["hour_label"] = drill.hour.map(lambda h: f"{int(h):02d}:00" if h>=0 else "Unallocated")
        key, label = "hour_label", "IST hour"
    if drill.empty:
        st.info("No records for this drill-down selection.")
    else:
        a,b = st.columns(2)
        with a:
            chart(px.bar(drill, x=key, y="orders", color_discrete_sequence=[DAY], labels={key:label,"orders":"Orders"}), 290)
        with b:
            chart(px.bar(drill, x=key, y="margin_per_order", color_discrete_sequence=[NIGHT], labels={key:label,"margin_per_order":"INR / order"}), 290)
        dataframe(drill[[key,"orders","gmv","net_gmv","aov","margin_per_order","on_time_pct","refund_pct"]].round(2))

elif page == "Unit economics":
    show_header("Unit economics", "Revenue after discounts, hourly rider cost, packaging and scheduled night store cost.")
    kpis(filtered)
    st.subheader("Revenue-to-margin bridge")
    n = filtered.orders.sum()
    values = [filtered.net_revenue.sum()/n, -filtered.rider_cost.sum()/n,
              -filtered.packaging_cost.sum()/n, -filtered.night_store_cost.sum()/n,
              filtered.contribution_margin.sum()/n]
    waterfall = go.Figure(go.Waterfall(
        measure=["absolute","relative","relative","relative","total"],
        x=["Net revenue","Rider","Packaging","Night store","Contribution"],
        y=values[:4]+[0], text=[f"â‚¹{v:,.2f}" for v in values],
        textposition="outside", connector={"line":{"color":"#93A1B4"}},
        increasing={"marker":{"color":DAY}}, decreasing={"marker":{"color":RED}},
        totals={"marker":{"color":NIGHT}}))
    waterfall.update_yaxes(title="INR per delivered order")
    chart(waterfall, 400)
    st.caption("Net revenue = 22% Ã— (GMV âˆ’ discount) + delivery fee. Refunds are reported separately as net GMV and refunded GMV. Zero-order store-nights remain in all-group economics if present.")
    st.subheader("City and hour-band breakdown")
    table = aggregate(ordered_bands(filtered), ["city", "hour_band"])
    table["revenue_per_order"] = table.net_revenue / table.orders.replace(0,np.nan)
    dataframe(table[["city","hour_band","orders","gmv","net_revenue","rider_cost","packaging_cost","night_store_cost","contribution_margin","margin_per_order"]].round(2))
    st.download_button("Download filtered economics (CSV)", table.to_csv(index=False), "filtered_economics.csv", "text/csv")

elif page == "Experiment":
    show_header("Free-delivery experiment", "All 42,000 assigned customers Â· eight post-launch weeks Â· sidebar filters do not change this readout.")
    g = report("experiment_group_summary.csv").set_index("experiment_group")
    effects = report("experiment_effects.csv")
    lift = report("experiment_frequency_lift.csv").iloc[0]
    metrics_row = st.columns(3)
    metrics_row[0].metric("Night frequency lift", f"{lift.lift_pct:+.2f}%")
    metrics_row[1].metric("Conversion change", f"{g.loc['free_delivery','conversion_pct']-g.loc['control','conversion_pct']:+.2f} pp")
    metrics_row[2].metric("Margin change / assigned user", inr(g.loc["free_delivery","margin_per_assigned_user"]-g.loc["control","margin_per_assigned_user"],2))
    st.caption(f"Frequency lift 95% CI: {lift.ci95_low_pct:.2f}% to {lift.ci95_high_pct:.2f}%. Outcomes include zero-order customers.")
    left,right=st.columns(2)
    with left:
        st.subheader("Orders per assigned user")
        chart(px.bar(g.reset_index(), x="experiment_group", y="orders_per_assigned_user", color="experiment_group", color_discrete_map=COLORS,
                     labels={"experiment_group":"Group","orders_per_assigned_user":"Orders/user"}, text_auto=".3f"), 290)
    with right:
        st.subheader("Contribution per assigned user")
        chart(px.bar(g.reset_index(), x="experiment_group", y="margin_per_assigned_user", color="experiment_group", color_discrete_map=COLORS,
                     labels={"experiment_group":"Group","margin_per_assigned_user":"INR/user"}, text_auto=".2f"), 290)
    st.subheader("Weekly treatment effect")
    weekly = report("experiment_weekly.csv")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=weekly.launch_week, y=weekly.ci95_high, mode="lines", line=dict(width=0), showlegend=False))
    fig.add_trace(go.Scatter(x=weekly.launch_week, y=weekly.ci95_low, mode="lines", line=dict(width=0), fill="tonexty",
                             fillcolor="rgba(72,89,166,.17)", name="95% pointwise CI"))
    fig.add_trace(go.Scatter(x=weekly.launch_week, y=weekly.effect, mode="lines+markers", line=dict(color=NIGHT, width=3), name="Frequency effect"))
    fig.add_hline(y=0, line_dash="dash", line_color=INK)
    fig.update_xaxes(title="Week since launch", dtick=1)
    fig.update_yaxes(title="Additional night orders/user")
    chart(fig)
    st.subheader("Statistical readout")
    view = effects[["metric","unit","control","free_delivery","effect","ci95_low","ci95_high","p_value","holm_p_value"]].copy()
    for col in ["p_value","holm_p_value"]:
        view[col] = view[col].map(lambda p: f"{p:.3g}")
    dataframe(view.round(4))
    with st.expander("Randomisation, baseline, fee compliance and novelty"):
        dataframe(report("experiment_randomisation.csv"))
        dataframe(report("experiment_baseline_balance.csv"))
        dataframe(report("experiment_fee_fidelity.csv"))
        dataframe(report("experiment_novelty.csv"))
    st.caption("Store costs are shared. The variable-margin effect excludes those shared fixed costs. AOV is an order-weighted ratio; inference accounts for repeated customers.")

elif page == "Forecast & customer behaviour":
    show_header("Demand and customer behaviour", "Forecast and cohort analyses Â· sidebar filters do not change these reports.")
    forecast = report("forecast_weekly.csv")
    st.metric("Expected next-four-week night demand", f"{forecast.forecast_orders.sum():,.0f}")
    city_forecast = report("forecast_city_weekly.csv")
    forecast_cities = st.multiselect("Forecast city", CITIES, default=CITIES, key="forecast_city")
    selected = city_forecast.loc[city_forecast.city.isin(forecast_cities)]
    if not selected.empty:
        st.subheader("Weekly demand forecast by city")
        chart(px.bar(selected, x="week_start", y="city_forecast_orders", color="city", color_discrete_map=COLORS,
                     labels={"week_start":"Week starting","city_forecast_orders":"Expected orders","city":""}))
    st.caption("Forecast covers 23 Nov â€“ 20 Dec 2026. City forecasts allocate the total using recent weekday shares. Only eight observed weeks; indicative ranges are not calibrated prediction intervals.")
    dataframe(forecast[["week_start","forecast_orders","indicative_low","indicative_high","model"]].round(1))
    st.subheader("Daytime orders before and after launch")
    cohorts = report("daytime_cohort_summary.csv")
    comparison = cohorts.melt(id_vars="cohort", value_vars=["orders_per_user_pre","orders_per_user_post"],
                              var_name="period",value_name="orders_per_user")
    comparison["period"] = comparison.period.map({"orders_per_user_pre":"Before","orders_per_user_post":"After"})
    chart(px.bar(comparison, x="cohort", y="orders_per_user", color="period", barmode="group",
                 color_discrete_sequence=[DAY,NIGHT], labels={"cohort":"Cohort","orders_per_user":"Daytime orders/user","period":""},text_auto=".2f"))
    dataframe(report("daytime_experiment_spillover.csv").round(4))
    st.caption("Cohort membership is determined after launch, so this comparison is observational. Random assignment provides a separate spillover check.")

elif page == "Ask the Data":
    render_chat(metrics, profiles, REPORTS)

else:
    show_header("12 business questions", "Reproducible answers from SQL Â· all prescribed study periods")
    answers = report("business_answers.csv")
    st.download_button("Download answer table (CSV)", answers.to_csv(index=False), "business_answers.csv", "text/csv")
    for _, row in answers.iterrows():
        with st.expander(f"Q{row['Question No']} Â· {row['Business question']}", expanded=False):
            st.write(row["Answer"])
            st.code(row["SQL query"], language="sql")

