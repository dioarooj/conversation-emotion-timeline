"""Analytics dashboard on top of the DuckDB warehouse.

    pip install -r warehouse/requirements.txt
    python -m warehouse.pipeline          # builds warehouse/build/warehouse.duckdb
    streamlit run warehouse/dashboard.py

Every number comes from a function in warehouse/metrics.py, so the dashboard, the tests and
the exported marts agree. Set WAREHOUSE_DB / WAREHOUSE_REPORT to read another build.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from warehouse import metrics as m  # noqa: E402

HERE = Path(__file__).parent
DB = Path(os.environ.get("WAREHOUSE_DB", HERE / "build" / "warehouse.duckdb"))
REPORT = Path(os.environ.get("WAREHOUSE_REPORT", HERE / "results" / "run_report.json"))

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2")
LABEL_COLORS = {"neutral": "#9c9c9c", "anger": ORANGE, "disgust": GREEN, "fear": VIOLET,
                "joy": YELLOW, "sadness": BLUE, "surprise": MAGENTA}
SUBSET_NAMES = {"all": "All test dialogues", "clean": "Only dialogues not seen in training",
                "leaked": "Only dialogues also in the training split"}

st.set_page_config(page_title="Dialogue emotion analytics", layout="wide")


@st.cache_resource
def connection(path: str):
    return m.connect(path)


@st.cache_data
def held_out_check(path: str, subset: str) -> dict:
    return m.threshold_cross_validation(connection(path), subset)


def pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:.1%}"


if not DB.exists():
    st.error(f"No warehouse at {DB}. Build it first with `python -m warehouse.pipeline`.")
    st.stop()

con = connection(str(DB))

st.title("Dialogue emotion analytics")
st.caption("DailyDialog test split, scored by the app's emotion model. Data: DuckDB warehouse built by "
           "`warehouse/pipeline.py`; metric definitions: `warehouse/metrics.py`.")

subset = st.segmented_control("Dialogues", list(SUBSET_NAMES), default="all",
                              format_func=lambda s: SUBSET_NAMES[s], key="subset") or "all"

k = m.kpis(con, subset)
cols = st.columns(5)
cols[0].metric("Dialogues", f"{k['dialogues']:,}")
cols[1].metric("Turns", f"{k['turns']:,}")
cols[2].metric("Accuracy", pct(k["accuracy"]))
cols[3].metric("Macro-F1, six emotions", "n/a" if pd.isna(k["macro_f1_emotions"]) else f"{k['macro_f1_emotions']:.3f}")
cols[4].metric("Emotional turns, model vs gold", pct(k["pred_emotional_share"]),
               delta=f"{(k['pred_emotional_share'] - k['gold_emotional_share']) * 100:+.1f} points vs gold "
                     f"({pct(k['gold_emotional_share'])})" if k["turns"] else None,
               delta_color="off")

tab_model, tab_conv, tab_dyn, tab_quality = st.tabs(
    ["Model quality", "Conversations", "Emotion dynamics", "Data quality"])

# ------------------------------------------------------------------ model quality
with tab_model:
    per = m.per_emotion(con, subset)
    left, right = st.columns(2)
    with left:
        st.subheader("Per-emotion scores")
        long = per.melt(id_vars=["label", "support"], value_vars=["precision", "recall", "f1"],
                        var_name="score", value_name="value")
        chart = alt.Chart(long).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("label:N", sort=m.LABELS, title=None),
            yOffset=alt.YOffset("score:N", sort=["precision", "recall", "f1"]),
            x=alt.X("value:Q", scale=alt.Scale(domain=[0, 1]), title=None),
            color=alt.Color("score:N", sort=["precision", "recall", "f1"],
                            scale=alt.Scale(range=[BLUE, ORANGE, AQUA]), legend=alt.Legend(orient="top", title=None)),
            tooltip=["label", "score", alt.Tooltip("value:Q", format=".3f"), "support"],
        ).properties(height=380)
        st.altair_chart(chart, width="stretch")
        st.dataframe(per.style.format({"precision": "{:.3f}", "recall": "{:.3f}", "f1": "{:.3f}"}),
                     hide_index=True, width="stretch")
    with right:
        st.subheader("Confusion matrix (share of each gold row)")
        conf = m.confusion(con, subset)
        heat = alt.Chart(conf).mark_rect(stroke="white", strokeWidth=2).encode(
            x=alt.X("pred:N", sort=m.LABELS, title="Predicted"),
            y=alt.Y("gold:N", sort=m.LABELS, title="Gold"),
            color=alt.Color("row_share:Q", scale=alt.Scale(range=["#f3f8fe", "#0e3d7e"], domain=[0, 1]),
                            legend=alt.Legend(title="Share", format="%")),
            tooltip=["gold", "pred", "n", alt.Tooltip("row_share:Q", format=".1%")],
        )
        text = alt.Chart(conf).mark_text(fontSize=11).encode(
            x=alt.X("pred:N", sort=m.LABELS), y=alt.Y("gold:N", sort=m.LABELS), text="n:Q",
            color=alt.condition("datum.row_share > 0.5", alt.value("white"), alt.value("#191919")))
        st.altair_chart((heat + text).properties(height=380), width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader("Calibration")
        cal = m.calibration(con, subset)
        ece = m.expected_calibration_error(cal)
        st.caption(f"Turns binned by the model's top probability. Expected calibration error: {ece:.3f}. "
                   "Points below the diagonal mean the model is more confident than it is right.")
        diag = alt.Chart(pd.DataFrame({"x": [0, 1], "y": [0, 1]})).mark_line(
            strokeDash=[4, 4], color="#9c9c9c").encode(x="x:Q", y="y:Q")
        pts = alt.Chart(cal).mark_line(point=alt.OverlayMarkDef(size=80, filled=True), color=BLUE, strokeWidth=2).encode(
            x=alt.X("confidence:Q", scale=alt.Scale(domain=[0, 1]), title="Mean confidence"),
            y=alt.Y("accuracy:Q", scale=alt.Scale(domain=[0, 1]), title="Accuracy"),
            tooltip=["turns", alt.Tooltip("confidence:Q", format=".3f"), alt.Tooltip("accuracy:Q", format=".3f")])
        st.altair_chart((diag + pts).properties(height=320), width="stretch")
    with right:
        st.subheader("What if the model were stricter?")
        sweep = m.neutral_threshold_sweep(con, subset)
        st.caption("Keep an emotion prediction only when its probability is at least t, otherwise call the turn "
                   "neutral. The curve is computed on the same test data, so its peak is optimistic; "
                   "the held-out check below is the fair number.")
        t = st.slider("Threshold t", 0.0, 0.95, 0.0, 0.05, key="threshold")
        row = sweep.loc[(sweep.threshold - t).abs().idxmin()]
        c1, c2, c3 = st.columns(3)
        c1.metric("Macro-F1", f"{row.macro_f1_emotions:.3f}", delta=f"{row.macro_f1_emotions - sweep.macro_f1_emotions[0]:+.3f}")
        c2.metric("Accuracy", pct(row.accuracy), delta=f"{(row.accuracy - sweep.accuracy[0]) * 100:+.1f} pts")
        c3.metric("Emotional turns", pct(row.pred_emotional_share), delta=f"gold {pct(k['gold_emotional_share'])}",
                  delta_color="off")
        lines = sweep.melt(id_vars="threshold", value_vars=["macro_f1_emotions", "pred_emotional_share"],
                           var_name="measure", value_name="value")
        lines["measure"] = lines.measure.map({"macro_f1_emotions": "Macro-F1", "pred_emotional_share": "Emotional share"})
        sweep_chart = alt.Chart(lines).mark_line(strokeWidth=2).encode(
            x=alt.X("threshold:Q", title="Threshold t"), y=alt.Y("value:Q", title=None),
            color=alt.Color("measure:N", scale=alt.Scale(domain=["Macro-F1", "Emotional share"], range=[BLUE, ORANGE]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["threshold", "measure", alt.Tooltip("value:Q", format=".3f")])
        rule = alt.Chart(pd.DataFrame({"t": [t]})).mark_rule(color="#666666").encode(x="t:Q")
        gold = alt.Chart(pd.DataFrame({"g": [k["gold_emotional_share"]]})).mark_rule(
            color=ORANGE, strokeDash=[4, 4]).encode(y="g:Q")
        st.altair_chart((sweep_chart + rule + gold).properties(height=240), width="stretch")
        if k["dialogues"] >= 4:
            cv = held_out_check(str(DB), subset)
            st.caption(f"Held-out check: picking t on half of the dialogues and scoring the other half "
                       f"({cv['splits']} random halvings) changes macro-F1 by {cv['mean_gain']:+.3f} on average "
                       f"(95% of halvings between {cv['gain_95_range'][0]:+.3f} and {cv['gain_95_range'][1]:+.3f}).")

# ------------------------------------------------------------------ conversations
with tab_conv:
    dlg = m.dialogues(con, subset)
    if dlg.empty:
        st.info("No dialogues in this subset.")
    else:
        st.subheader("Pick a conversation")
        order = st.radio("Sort by", ["Dialogue number", "Lowest accuracy", "Most emotional (gold)"],
                         horizontal=True, key="sort")
        dlg = {"Dialogue number": dlg.sort_values("dialog_no"),
               "Lowest accuracy": dlg.sort_values(["accuracy", "turns"], ascending=[True, False]),
               "Most emotional (gold)": dlg.sort_values("gold_emotional_share", ascending=False)}[order]
        key = st.selectbox("Dialogue", dlg.dialog_key.tolist(), key="dialog",
                           format_func=lambda d: f"{d}  ({int(dlg.set_index('dialog_key').turns[d])} turns, "
                                                 f"accuracy {dlg.set_index('dialog_key').accuracy[d]:.0%})")
        tl = m.timeline(con, key)
        long = tl.melt(id_vars=["turn", "speaker", "gold", "pred"], value_vars=["valence_gold", "valence_soft"],
                       var_name="series", value_name="valence")
        long["series"] = long.series.map({"valence_gold": "Gold label", "valence_soft": "Model (probabilities)"})
        chart = alt.Chart(long).mark_line(point=alt.OverlayMarkDef(size=70, filled=True), strokeWidth=2).encode(
            x=alt.X("turn:O", title="Turn", axis=alt.Axis(labelAngle=0)), y=alt.Y("valence:Q", scale=alt.Scale(domain=[-1, 1]), title="Valence"),
            color=alt.Color("series:N", scale=alt.Scale(range=["#191919", BLUE]), legend=alt.Legend(orient="top", title=None)),
            tooltip=["turn", "speaker", "gold", "pred", alt.Tooltip("valence:Q", format=".2f")])
        st.altair_chart(chart.properties(height=260), width="stretch")
        show = tl[["turn", "speaker", "text", "gold", "pred"]].copy()
        show["match"] = (show.gold == show.pred).map({True: "yes", False: "no"})
        st.dataframe(show, hide_index=True, width="stretch")
        st.download_button("Download dialogue table (CSV)", dlg.to_csv(index=False), "dialogues.csv", "text/csv")

# ------------------------------------------------------------------ dynamics
with tab_dyn:
    st.subheader("Emotional inertia and contagion")
    st.caption("Lag-1 correlations between turns. Pooled r mixes conversations; within-conversation r removes each "
               "conversation's mean first. Computed in SQL (mart_dynamics) and checked against research/.")
    dyn = m.dynamics(con)
    dyn["source"] = dyn.source.map({"gold": "Gold labels", "soft": "Model probabilities", "hard": "Model labels"})
    dl = dyn.melt(id_vars=["measure", "kind", "source"], value_vars=["r", "within_r"], var_name="scope", value_name="value")
    dl["scope"] = dl.scope.map({"r": "Pooled", "within_r": "Within conversation"})
    bars = alt.Chart(dl).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("value:Q", title="Correlation"), y=alt.Y("source:N", title=None),
        color=alt.Color("source:N", scale=alt.Scale(range=["#191919", BLUE, AQUA]), legend=None),
        row=alt.Row("measure:N", title=None), column=alt.Column("kind:N", title=None),
        tooltip=["measure", "kind", "source", "scope", alt.Tooltip("value:Q", format=".3f")],
    ).transform_filter(alt.datum.scope == "Within conversation").properties(height=90, width=260)
    st.markdown("**Within-conversation correlations**: the gold labels show almost no contagion, the model invents some.")
    st.altair_chart(bars)
    st.dataframe(dyn, hide_index=True, width="stretch")
    st.subheader("Label distribution by split")
    dist = m.label_distribution(con)
    st.altair_chart(alt.Chart(dist).mark_bar(stroke="white", strokeWidth=1).encode(
        x=alt.X("share:Q", stack="normalize", axis=alt.Axis(format="%"), title=None),
        y=alt.Y("split:N", sort=["train", "validation", "test"], title=None, axis=alt.Axis(labelLimit=200)),
        color=alt.Color("emotion:N", sort=m.LABELS, scale=alt.Scale(domain=list(LABEL_COLORS), range=list(LABEL_COLORS.values())),
                        legend=alt.Legend(orient="top", title=None)),
        order=alt.Order("emotion_order:Q"),
        tooltip=["split", "emotion", "turns", alt.Tooltip("share:Q", format=".1%")],
    ).transform_calculate(emotion_order=f"indexof({m.LABELS}, datum.emotion)").properties(height=200),
        width="stretch")

# ------------------------------------------------------------------ data quality
with tab_quality:
    st.subheader("Data tests of the last build")
    tests = m.test_results(REPORT)
    if tests.empty:
        st.info(f"No run report at {REPORT}.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Passed", int((tests.status == "pass").sum()))
        c2.metric("Warnings", int((tests.status == "warn").sum()))
        c3.metric("Failed", int((tests.status == "fail").sum()))
        st.dataframe(tests, hide_index=True, width="stretch")
    st.subheader("Splits")
    st.dataframe(m.data_quality(con), hide_index=True, width="stretch")
