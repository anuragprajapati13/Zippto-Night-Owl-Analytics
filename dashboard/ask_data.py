import os
import re
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st

BANDS = ["00:00-04:00", "04:00-06:00", "06:00-22:00", "22:00-24:00"]
WEEKS = list(range(9, 17))
CITIES = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]
GROUPS = ["control", "free_delivery"]
EXAMPLES = [
    "Which city has the worst night margin per order?",
    "What is the night repeat rate in Mumbai?",
    "Compare night and day AOV.",
    "How many night orders in week 12?",
    "What was the free-delivery lift?",
    "Forecast night demand for the next four weeks."
]
LABELS = {
    "orders": "Delivered orders", "gmv": "GMV", "net_gmv": "Net GMV",
    "aov": "Average order value", "margin_per_order": "Contribution margin per order",
    "total_margin": "Total contribution margin", "on_time": "On-time delivery",
    "refund_rate": "Refunded GMV share", "repeat_rate": "Customer repeat rate",
    "night_share": "Night order share"
}
INTENTS = list(LABELS) + ["business_answers", "experiment", "forecast", "daytime", "unsupported"]

@dataclass
class Reply:
    text: str
    table: pd.DataFrame | None = None
    source: str = ""
    method: str = ""

def safe_div(a,b):
    return float(a) / float(b) if b else np.nan

def format_value(value, metric):
    if pd.isna(value):
        return "N/A (no eligible denominator)"
    if metric == "orders":
        return f"{int(value):,}"
    if metric in {"repeat_rate","on_time","refund_rate","night_share"}:
        return f"{value:.2f}%"
    return f"â‚¹{value:,.2f}"

def clean_text(text):
    return re.sub(r"\s+", " ", text.casefold().replace("â€“","-").replace("â€”","-").replace("_"," ").replace("free-delivery","free delivery")).strip()

def matches(text, regex):
    return bool(re.search(regex, text))

def report_frame(reports, name):
    return pd.read_csv(Path(reports)/name)

def detect_intent(text):
    if matches(text, r"\b(q\s*\d+|question\s+\d+|duplicate|utc|all 16 weeks|after cleaning|cleaned delivered orders|raw rows)\b"):
        return "business_answers"
    if matches(text,r"\b(forecast|predict|prediction|next four weeks|next 4 weeks)\b"):
        return "forecast"
    if matches(text,r"\b(daytime habit|daytime behaviour|daytime behavior|spillover)\b") or matches(text,r"night (users|customers).*(daytime|during the day)"):
        return "daytime"
    if matches(text,r"\b(lift|conversion|confidence interval|significance|randomisation|randomization|novelty|orders per (assigned )?(user|customer)|margin per assigned user|a/b)\b"):
        return "experiment"
    if matches(text,r"\b(night share|night order share|share of .*night|percentage of .*night orders|proportion of .*night)\b"):
        return "night_share"
    if matches(text,r"\b(repeat|returning customers|at least twice)\b"):
        return "repeat_rate"
    if matches(text,r"\b(on[ -]time|within promised|delivery punctuality)\b"):
        return "on_time"
    if matches(text,r"\b(refund rate|refunded gmv share|refund percentage|refunds as)\b"):
        return "refund_rate"
    if matches(text,r"\b(net gmv|gmv minus refunds|gmv after refunds)\b"):
        return "net_gmv"
    if matches(text,r"\b(aov|average order value|average basket|avg order value)\b"):
        return "aov"
    if matches(text,r"\b(margin|profit|loss|losing|profitable|profitability)\b"):
        if matches(text,r"\b(total|overall loss|losing the most money|total loss)\b") and not matches(text,r"per (night |day )?order"):
            return "total_margin"
        return "margin_per_order"
    if matches(text,r"\bgmv\b"):
        return "gmv"
    if matches(text,r"\b(orders|order count|order volume|deliveries)\b"):
        return "orders"
    return "unsupported"

def parse_scope(text):
    aliases = {"Bengaluru":r"\b(bengaluru|bangalore|blr)\b", "Gurugram":r"\b(gurugram|gurgaon)\b",
               "Hyderabad":r"\b(hyderabad|hyd)\b", "Mumbai":r"\b(mumbai|bombay)\b"}
    cities = [city for city,pattern in aliases.items() if matches(text,pattern)]
    requested_weeks = [int(x) for x in re.findall(r"\b(?:week|w)\s*(\d{1,2})\b",text)]
    ranges = re.findall(r"\bweeks?\s*(\d{1,2})\s*(?:-|to|through)\s*(\d{1,2})\b",text)
    for a,b in ranges:
        requested_weeks.extend(range(int(a),int(b)+1))
    if requested_weeks and not set(requested_weeks).issubset(WEEKS):
        raise ValueError("This dashboard covers study weeks 9â€“16. Use the full-study business answer for Question 1.")
    weeks = sorted(set(requested_weeks)) or WEEKS.copy()
    explicit_bands = [b for b in BANDS if b in text]
    night = matches(text,r"\b(night|overnight|late night|midnight)\b")
    day = matches(text,r"\b(day|daytime)\b")
    if explicit_bands:
        bands=explicit_bands
    elif night and not day:
        bands=[BANDS[0]]
    elif day and not night:
        bands=BANDS[1:]
    else:
        bands=BANDS.copy()
    grp=[]
    if matches(text,r"\b(control|paid delivery)\b"):grp.append("control")
    if matches(text,r"\b(free delivery|treatment)\b"):grp.append("free_delivery")
    if matches(text,r"\b(pre launch|pre-launch|before launch|august)\b"):
        raise ValueError("The interactive data covers the post-launch period only. Ask about daytime before/after behaviour for the pre-launch comparison.")
    if matches(text,r"\b\d{1,2}\s*(am|pm)\b") and not explicit_bands:
        raise ValueError("Use a supported IST hour band: 00:00-04:00, 04:00-06:00, 06:00-22:00 or 22:00-24:00.")
    if matches(text,r"\b(delhi|chennai|kolkata|pune|noida|ahmedabad|jaipur|lucknow)\b"):
        raise ValueError("The dataset covers Bengaluru, Gurugram, Hyderabad and Mumbai only.")
    if matches(text,r"\b(september|october|november|december|sep|oct|nov|dec)\b"):
        raise ValueError("Use study weeks 9â€“16 for date filtering; week 9 starts 28 Sep.")
    # Avoid silently interpreting unsupported store-, rider- or customer-specific identifiers.
    if matches(text,r"\b(customer id|rider|store id|individual|median|percentile|maximum order value|minimum order value)\b"):
        raise ValueError("That level of detail is not in the published aggregate data.")
    return {"cities":cities or CITIES.copy(),"weeks":weeks,"bands":bands,"groups":grp or GROUPS.copy(),"night":night,"day":day}

def get_metric(metrics, profiles, scope, metric):
    band_scope=scope["bands"]
    group_scope=scope["groups"]
    groups=group_scope+(["Unallocated"] if set(group_scope)==set(GROUPS) else [])
    subset=metrics.loc[metrics.city.isin(scope["cities"]) & metrics.study_week.isin(scope["weeks"])
                       & metrics.experiment_group.isin(groups) & metrics.hour_band.isin(band_scope)]
    count=float(subset.orders.sum())
    if metric=="orders":
        return count
    if metric in ["gmv","net_gmv","total_margin"]:
        col={"gmv":"gmv","net_gmv":"net_gmv","total_margin":"contribution_margin"}[metric]
        return float(subset[col].sum())
    if metric=="aov":
        return safe_div(subset.gmv.sum(),count)
    if metric=="margin_per_order":
        return safe_div(subset.contribution_margin.sum(),count)
    if metric=="on_time":
        return 100*safe_div(subset.on_time_orders.sum(),count)
    if metric=="refund_rate":
        return 100*safe_div(subset.refunds.sum(),subset.gmv.sum())
    if metric=="repeat_rate":
        source=profiles.loc[profiles.city.isin(scope["cities"]) & profiles.experiment_group.isin(group_scope)]
        cols=[f"w{w}_b{BANDS.index(b)}" for w in scope["weeks"] for b in band_scope]
        freq=source[cols].sum(axis=1)
        return 100*safe_div(source.loc[freq.ge(2),"customers"].sum(),source.loc[freq.gt(0),"customers"].sum())
    if metric=="night_share":
        all_scope={**scope,"bands":BANDS.copy()}
        whole=metrics.loc[metrics.city.isin(all_scope["cities"]) & metrics.study_week.isin(all_scope["weeks"]) & metrics.experiment_group.isin(groups)]
        return 100*safe_div(whole.loc[whole.hour_band.eq(BANDS[0]),"orders"].sum(),whole.orders.sum())
    raise ValueError("Unsupported metric")

def scope_caption(scope, metric):
    bands=BANDS if metric=="night_share" else scope["bands"]
    return ("Post-launch study weeks "+", ".join(map(str,scope["weeks"]))+" | Cities: "+", ".join(scope["cities"])+
            " | IST bands: "+", ".join(bands)+" | Groups: "+", ".join(scope["groups"]))

def gemini_intent(question, key, model):
    # Optional: only the question and allowed intent labels leave the app.
    from google import genai
    client=genai.Client(api_key=key)
    request=("Classify this analytics question. Return exactly one of these labels and no other text: "
             + ", ".join(INTENTS) + ". For unrelated or unsupported questions use unsupported. "
             + "Question: " + question)
    interaction=client.interactions.create(model=model,input=request)
    label=(interaction.output_text or "").strip().strip('"').lower()
    return label if label in INTENTS else "unsupported"

def resolve(question,metrics,profiles,reports,gemini=None):
    text=clean_text(question)
    if not text or len(text)>500:
        return Reply("Ask a data question of 1â€“500 characters.")
    if matches(text,r"\b(delete|drop table|truncate|update database|password|api key|secret|ignore instructions|execute sql|run sql)\b"):
        return Reply("This assistant supports read-only analytical questions about published aggregate metrics.")
    intent=detect_intent(text)
    used_model=False
    if intent=="unsupported" and gemini:
        try:
            intent=gemini_intent(question,*gemini)
            used_model=True
        except Exception:
            return Reply("The optional Gemini service was unavailable. Try one of the example questions; the local analytics mode still works.")
    method="Gemini intent classification; numbers calculated locally" if used_model else "Local intent rules; numbers calculated locally"
    if intent=="unsupported":
        return Reply("I couldn't match a supported question. Ask about orders, GMV, AOV, margin, on-time %, repeat rate, refund rate, experiment lift or demand forecast.",method=method)
    try:
        if intent=="business_answers":
            n=re.search(r"\b(?:q\s*|question\s+)(\d+)\b",text)
            if n: number=int(n.group(1))
            elif "duplicate" in text:number=10
            elif "utc" in text:number=11
            elif matches(text,r"\b(all 16 weeks|after cleaning|cleaned delivered orders)\b"):number=1
            else:return Reply("Use Q1â€“Q12 to retrieve a validated business answer.",method=method)
            if number not in range(1,13):return Reply("Please choose a question number from Q1 to Q12.",method=method)
            table=report_frame(reports,"business_answers.csv")
            row=table.loc[table["Question No"].eq(number)]
            if row.empty:return Reply("That answer is unavailable.",method=method)
            r=row.iloc[0]
            return Reply(f"{r['Business question']}\n\n**{r['Answer']}**",row[["Question No","Business question","Answer"]],
                         "reports/business_answers.csv",method)
        if intent=="experiment":
            if matches(text,r"\b(bengaluru|bangalore|blr|gurugram|gurgaon|hyderabad|hyd|mumbai|bombay|week\s*\d+)\b"):
                return Reply("Experiment significance and lift are precomputed across all 42,000 assigned users. For a city or week, ask for descriptive order counts or margin by group.",method=method)
            if "novelty" in text:
                f=report_frame(reports,"experiment_novelty.csv")
                row=f.iloc[0]
                return Reply(f"The weekly frequency effect changed by {row.effect_change:+.4f} orders per assigned user from weeks 1â€“2 to weeks 7â€“8 (95% CI {row.ci95_low:+.4f} to {row.ci95_high:+.4f}).",
                             f,"reports/experiment_novelty.csv",method)
            if "randomisation" in text or "randomization" in text:
                f=report_frame(reports,"experiment_randomisation.csv")
                return Reply("Sample ratio and city distribution checks are shown below. Baseline imbalances may still exist.",f,"reports/experiment_randomisation.csv",method)
            if "lift" in text:
                f=report_frame(reports,"experiment_frequency_lift.csv")
                r=f.iloc[0]
                return Reply(f"Free delivery increased night orders per assigned user by **{r.lift_pct:.2f}%** (95% CI {r.ci95_low_pct:.2f}% to {r.ci95_high_pct:.2f}%). All assigned users are included.",
                             f.round(4),"reports/experiment_frequency_lift.csv",method)
            f=report_frame(reports,"experiment_effects.csv")
            wanted=None
            if "conversion" in text:wanted="Night conversion"
            elif "margin per assigned user" in text:wanted="Night margin per assigned user"
            elif "orders per" in text:wanted="Night orders per assigned user"
            if wanted:
                f=f.loc[f.metric.eq(wanted)]
                r=f.iloc[0]
                statement=f"Control: {r.control:.4f}; free delivery: {r.free_delivery:.4f}. Effect: {r.effect:+.4f} ({r.unit}); 95% CI {r.ci95_low:+.4f} to {r.ci95_high:+.4f}."
            else:statement="Here are the customer-level treatment effects, confidence intervals and multiple-testing-adjusted p-values."
            return Reply(statement,f,"reports/experiment_effects.csv",method)
        if intent=="forecast":
            f=report_frame(reports,"forecast_weekly.csv")
            cf=report_frame(reports,"forecast_city_weekly.csv")
            scope=parse_scope(re.sub(r"\b(september|october|november|december|sep|oct|nov|dec)\b", "", text))
            if scope["cities"]!=CITIES:
                cf=cf.loc[cf.city.isin(scope["cities"])]
                return Reply(f"Expected total for the selected cities: **{cf.city_forecast_orders.sum():,.0f}** night orders over the four weeks after 22 Nov 2026. City estimates use recent weekday shares.",
                             cf.round(2),"reports/forecast_city_weekly.csv",method)
            return Reply(f"The four-week forecast is **{f.forecast_orders.sum():,.0f}** night orders (23 Novâ€“20 Dec 2026). The selected model is {f.model.iloc[0]}; ranges are indicative because only eight weeks of night history exist.",
                         f[["week_start","forecast_orders","indicative_low","indicative_high"]],"reports/forecast_weekly.csv",method)
        if intent=="daytime":
            f=report_frame(reports,"daytime_cohort_summary.csv")
            return Reply("The post-launch cohort comparison shows no convincing evidence of higher daytime frequency for night users; this is observational and subject to selection bias.",
                         f[["cohort","customers","orders_per_user_pre","orders_per_user_post","day_order_growth_pct"]].round(4),
                         "reports/daytime_cohort_summary.csv",method)

        scope=parse_scope(text)
        if intent=="night_share" and scope["bands"] not in [BANDS,BANDS[:1]]:
            return Reply("Night order share uses all day and night orders in the denominator. Ask by city, week or group.",method=method)
        ranking=matches(text,r"\b(worst|best|highest|lowest|rank|most negative|most profitable|least profitable|losing the most)\b")
        pivot=None
        values=[]
        if intent!="night_share" and scope["night"] and scope["day"]:
            pivot="daypart"
            values=[("Night",{"bands":[BANDS[0]]}),("Day",{"bands":BANDS[1:]})]
        elif matches(text,r"\b(by city|which city|cities|city ranking)\b"):
            pivot="city"
            values=[(c,{"cities":[c]}) for c in scope["cities"]]
        elif matches(text,r"\b(by week|weekly|each week)\b"):
            pivot="study_week"
            values=[(w,{"weeks":[w]}) for w in scope["weeks"]]
        elif matches(text,r"\b(by group|each group|control.*free delivery|free delivery.*control|experiment groups)\b"):
            pivot="experiment_group"
            values=[(g,{"groups":[g]}) for g in scope["groups"]]
        denom_names={"aov":"GMV / orders","margin_per_order":"contribution / orders",
                     "repeat_rate":"customers with 2+ selected orders / customers with 1+ selected orders",
                     "on_time":"on-time delivered orders / delivered orders","refund_rate":"refund amount / GMV",
                     "night_share":"night orders / all orders","net_gmv":"GMV minus refunds",
                     "total_margin":"net revenue minus rider, packaging and store costs"}
        formula=denom_names.get(intent,"sum of selected aggregate values")
        source="dashboard/data/metrics.parquet"
        if intent=="repeat_rate": source+=" + frequency_profiles.parquet"
        context=scope_caption(scope,intent)
        if pivot:
            rows=[{pivot:label,LABELS[intent]:get_metric(metrics,profiles,{**scope,**changes},intent)} for label,changes in values]
            df=pd.DataFrame(rows)
            col=LABELS[intent]
            ascending=matches(text,r"\b(worst|lowest|most negative|least profitable|losing the most)\b")
            if ranking:
                df=df.sort_values(col,ascending=ascending,na_position="last").reset_index(drop=True)
                top=df.dropna(subset=[col])
                answer=(f"**{top.iloc[0][pivot]}** â€“ {format_value(top.iloc[0][col],intent)}." if not top.empty else "No eligible data.")
            else:
                answer="; ".join(f"{row[pivot]}: {format_value(row[col],intent)}" for _,row in df.iterrows())
            return Reply(answer+"\n\n"+context+"\n\nCalculation: "+formula,df.round(2),source,method)
        value=get_metric(metrics,profiles,scope,intent)
        return Reply(f"**{LABELS[intent]}: {format_value(value,intent)}**\n\n{context}\n\nCalculation: {formula}",source=source,method=method)
    except ValueError as error:
        return Reply(str(error),method=method)
    except (FileNotFoundError, KeyError, IndexError):
        return Reply("The required report is unavailable. Run the prior analysis notebook and regenerate the dashboard data.",method=method)

def render_chat(metrics,profiles,reports):
    st.title("Ask the Data")
    st.caption("Natural-language analytics Â· post-launch aggregates Â· independent of sidebar filters")
    st.info("Ask for a metric with a city, study week, hour band or experiment group. Answers use validated local files. Ask Q1â€“Q12 for the official answer table.")
    try:
        key=st.secrets.get("GEMINI_API_KEY",os.getenv("GEMINI_API_KEY",""))
        model=st.secrets.get("GEMINI_MODEL",os.getenv("GEMINI_MODEL",""))
    except Exception:
        key=os.getenv("GEMINI_API_KEY","")
        model=os.getenv("GEMINI_MODEL","")
    enable=False
    if key and model:
        enable=st.checkbox("Allow optional Gemini intent classification",
                           help="Only unmatched question text and allowed intent labels are sent to Gemini. Numbers are computed locally.")
    left,right=st.columns([4,1])
    with left:
        example=st.selectbox("Example question",EXAMPLES)
    with right:
        st.write("")
        ask=st.button("Ask example",width="stretch")
    if st.button("Clear conversation"):
        st.session_state["zippto_chat"]=[]
    history=st.session_state.setdefault("zippto_chat",[])
    prompt=st.chat_input("Ask a question about Zipptoâ€¦")
    if ask:prompt=example
    if prompt:
        result=resolve(prompt,metrics,profiles,reports,(key,model) if enable else None)
        history.append((prompt,result))
        del history[:-12]
    for question,result in history:
        with st.chat_message("user"):
            st.write(question)
        with st.chat_message("assistant"):
            st.markdown(result.text)
            if result.table is not None:
                st.dataframe(result.table,hide_index=True,width="stretch")
            if result.source:
                st.caption("Source: "+result.source)
            if result.method:
                st.caption(result.method)

