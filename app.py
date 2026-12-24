"""
AL2025 Results Dashboard (Streamlit)

Run:
    pip install streamlit pandas numpy openpyxl plotly
    streamlit run dashboard.py
"""
import io
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

# ------------------------------------------------------------------
# CONFIG
# ------------------------------------------------------------------
st.set_page_config(
    page_title="AL Results Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEFAULT_FILE = "Results_Register-AL2025.xlsx"
EXCLUDE_FILES = {"AL2025_Comprehensive_Summary.xlsx"}
VALID_GRADES = ["A", "B", "C", "S", "F"]
GRADE_COLORS = {"A": "#2E7D32", "B": "#66BB6A",
                "C": "#FFCA28", "S": "#FB8C00", "F": "#E53935"}

# Attempt selector options: 1, 2, or "All" (Attempt 1 + Attempt 2 combined)
ATTEMPT_OPTIONS = [1, 2, "All"]

SUBJECT_CODE_MAP = {
    "1T": "Physics", "2T": "Chemistry", "7T": "Mathematics", "8T": "Agricultural Science",
    "9T": "Biology", "10T": "Combined Mathematics", "20T": "ICT", "21T": "Economics",
    "22T": "Geography", "23T": "Political Science", "25AT": "History (SL & India)",
    "25BT": "History (SL & Europe)", "25CT": "History (SL & Modern World)",
    "29T": "Communication & Media", "32T": "Business Studies", "33T": "Accounting",
    "42T": "Hinduism", "44T": "Islam", "46T": "Hindu Civilization", "47T": "Islam Civilization",
    "49T": "Christian Civilization", "51T": "Art", "53T": "Dancing (Bharatha)",
    "55T": "Carnatic Music", "58": "Drama (Tamil)", "65T": "Engineering Tech",
    "66T": "Bio Systems Tech", "67T": "Science For Tech", "72": "Tamil",
}

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.5rem;}
    div[data-testid="stMetric"] {
        background: rgba(128,128,128,0.08);
        border: 1px solid rgba(128,128,128,0.25);
        padding: 14px 16px; border-radius: 12px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------------------------------------------
# DATA PROCESSING
# ------------------------------------------------------------------


def parse_data(df: pd.DataFrame) -> pd.DataFrame:
    pass_col = "NO. OF SUBJECTS PASSED A B C S"
    if pass_col in df.columns:
        s = (df[pass_col].fillna("0000").astype(str)
             .str.replace(" ", "", regex=False).str.zfill(4))
        for idx, name in enumerate(["PASS_A", "PASS_B", "PASS_C", "PASS_S"]):
            df[name] = pd.to_numeric(
                s.str[idx], errors="coerce").fillna(0).astype(int)

    subject_cols = [
        "SUBJECT 01, MEDIUM, GRADE AND COMPETENCY LEVEL",
        "SUBJECT 02, MEDIUM, GRADE AND COMPETENCY LEVEL",
        "SUBJECT 03, MEDIUM, GRADE AND COMPETENCY LEVEL",
    ]
    attempted = pd.Series(0, index=df.index)
    f_counts = pd.Series(0, index=df.index)

    for i, col in enumerate(subject_cols, 1):
        if col in df.columns:
            split = df[col].fillna("").astype(
                str).str.strip().str.split(expand=True)
            codes = split[0] if split.shape[1] > 0 else pd.Series(
                np.nan, index=df.index)
            grades = split[1] if split.shape[1] > 1 else pd.Series(
                np.nan, index=df.index)
            df[f"SUB{i}_CODE"] = codes
            df[f"SUB{i}_GRADE"] = grades
            is_attempted = grades.notna() & (grades != "+") & (grades != "")
            attempted += is_attempted.astype(int)
            f_counts += (grades == "F").astype(int)

    df["TOTAL_SET"] = attempted
    df["PASS_F"] = f_counts
    return df


def _filter_attempt(df: pd.DataFrame, attempt) -> pd.DataFrame:
    """Filter a raw result frame by the attempt selector value.

    attempt may be 1, 2, or "All". For "All", rows from both
    Attempt 1 and Attempt 2 are kept.
    """
    if attempt == "All":
        return df[df["ATTEMPT"].isin([1, 2])].copy()
    return df[df["ATTEMPT"] == attempt].copy()


@st.cache_data(show_spinner="Reading Excel file…")
def load_data(path_str: str, mtime: float, exclude_census: bool,
              attempt) -> pd.DataFrame:
    df = pd.read_excel(path_str)
    df = _filter_attempt(df, attempt)
    if exclude_census:
        df = df[df["CENSUS_NO"] != 16179].copy()
    return parse_data(df)


@st.cache_data(show_spinner="Reading uploaded file…")
def load_uploaded(data: bytes, exclude_census: bool,
                  attempt) -> pd.DataFrame:
    df = pd.read_excel(io.BytesIO(data))
    df = _filter_attempt(df, attempt)
    if exclude_census:
        df = df[df["CENSUS_NO"] != 16179].copy()
    return parse_data(df)

# ------------------------------------------------------------------
# ANALYTICS
# ------------------------------------------------------------------


def calc_metrics(name, group: pd.DataFrame) -> dict:
    app = len(group)
    not_set = int((group["TOTAL_SET"] < 3).sum())
    sat = int((group["TOTAL_SET"] == 3).sum())
    qual = group["QUALIFY"].fillna("N")
    q = int((qual == "Y").sum())
    nq = int(((qual == "N") & (group["TOTAL_SET"] == 3)).sum())
    a3 = int(((group["PASS_A"] == 3) & (group["TOTAL_SET"] == 3)).sum())
    f3 = int(((group["PASS_F"] == 3) & (group["TOTAL_SET"] == 3)).sum())
    pct = float(np.ceil((q / sat) * 100 * 100) / 100) if sat > 0 else 0.0
    return {"ZONE": name, "APP": app, "NOT SET": not_set, "SAT": sat,
            "Q": q, "NQ": nq, "3A": a3, "3F": f3, "%": pct}


@st.cache_data(show_spinner=False)
def stream_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = [calc_metrics(s, g) for s, g in df.groupby("SUBJECT STREAM")]
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["Rank"] = out["%"].rank(ascending=False, method="min").astype(int)
    out["Rank"] = out.apply(lambda r: str(r["Rank"])
                            if r["%"] > 0 else "-", axis=1)
    totals = {c: int(out[c].sum())
              for c in ["APP", "NOT SET", "SAT", "Q", "NQ", "3A", "3F"]}
    totals["ZONE"] = "ZONE SUMMARY"
    totals["%"] = float(np.ceil((totals["Q"] / totals["SAT"])
                        * 100 * 100) / 100) if totals["SAT"] > 0 else 0.0
    totals["Rank"] = "-"
    return pd.concat([out, pd.DataFrame([totals])], ignore_index=True)


@st.cache_data(show_spinner=False)
def school_summary(df: pd.DataFrame) -> pd.DataFrame:
    keys = ["SCHOOL CODE", "SCHOOL NAME", "CENSUS_NO", "SUBJECT STREAM"]
    rows = []
    for (code, name, census, stream), g in df.groupby(keys, dropna=False):
        m = calc_metrics(stream, g)
        m.update({"SCHOOL CODE": code, "SCHOOL NAME": name, "CENSUS NO": census})
        rows.append(m)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["Rank"] = out.groupby("ZONE")["%"].rank(
        ascending=False, method="min").astype(int)
    out["Rank"] = out.apply(lambda r: str(r["Rank"])
                            if r["%"] > 0 else "-", axis=1)
    cols = ["SCHOOL CODE", "SCHOOL NAME", "CENSUS NO", "ZONE", "APP", "NOT SET",
            "SAT", "Q", "NQ", "3A", "3F", "%", "Rank"]
    return out[cols].rename(columns={"ZONE": "STREAM"})


@st.cache_data(show_spinner=False)
def subject_long(df: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for i in range(1, 4):
        if f"SUB{i}_CODE" in df.columns:
            t = df[["SCHOOL CODE", "SCHOOL NAME"]].copy()
            t["SUBJECT_CODE"] = df[f"SUB{i}_CODE"].astype(str).str.strip()
            t["GRADE"] = df[f"SUB{i}_GRADE"]
            frames.append(t)
    if not frames:
        return pd.DataFrame(columns=["SCHOOL CODE", "SCHOOL NAME", "SUBJECT_CODE", "GRADE"])
    long = pd.concat(frames, ignore_index=True)
    long = long[long["GRADE"].isin(
        VALID_GRADES) & long["SUBJECT_CODE"].isin(SUBJECT_CODE_MAP)]
    return long


@st.cache_data(show_spinner=False)
def subject_overall(long: pd.DataFrame) -> pd.DataFrame:
    if long.empty:
        return pd.DataFrame()
    p = pd.crosstab(long["SUBJECT_CODE"], long["GRADE"])
    for g in VALID_GRADES:
        if g not in p.columns:
            p[g] = 0
    p["Total Students"] = p[VALID_GRADES].sum(axis=1)
    p["Pass Count"] = p[["A", "B", "C", "S"]].sum(axis=1)
    p["Pass Rate %"] = (p["Pass Count"] / p["Total Students"] * 100).round(2)
    p = p.reset_index()
    p["Subject Name"] = p["SUBJECT_CODE"].map(SUBJECT_CODE_MAP)
    cols = ["SUBJECT_CODE", "Subject Name", "Total Students"] + \
        VALID_GRADES + ["Pass Rate %"]
    return p[cols].sort_values("Pass Rate %", ascending=False)


@st.cache_data(show_spinner=False)
def subject_school(long: pd.DataFrame) -> pd.DataFrame:
    if long.empty:
        return pd.DataFrame()
    p = pd.crosstab([long["SCHOOL CODE"], long["SCHOOL NAME"], long["SUBJECT_CODE"]],
                    long["GRADE"]).reset_index()
    for g in VALID_GRADES:
        if g not in p.columns:
            p[g] = 0
    p["Total"] = p[VALID_GRADES].sum(axis=1)
    p["Pass Rate %"] = ((p[["A", "B", "C", "S"]].sum(
        axis=1) / p["Total"]) * 100).round(2)
    p["Subject Name"] = p["SUBJECT_CODE"].map(SUBJECT_CODE_MAP)
    return p[p["Total"] > 0].sort_values(["SCHOOL CODE", "SUBJECT_CODE"])


def to_excel_bytes(sheets: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for name, frame in sheets.items():
            frame.to_excel(w, sheet_name=name, index=False)
    return buf.getvalue()

# ------------------------------------------------------------------
# SIDEBAR: FILE DROPDOWN + FILTERS
# ------------------------------------------------------------------


st.sidebar.title("📊 AL Results")
folder = Path(st.sidebar.text_input("Data folder", value=str(Path.cwd()),
                                    help="Folder that is scanned for .xlsx files"))

xlsx_files = []
if folder.is_dir():
    xlsx_files = sorted(
        p.name for p in folder.glob("*.xlsx")
        if not p.name.startswith("~$") and p.name not in EXCLUDE_FILES
    )

selected_file = None
if xlsx_files:
    default_idx = xlsx_files.index(
        DEFAULT_FILE) if DEFAULT_FILE in xlsx_files else 0
    selected_file = st.sidebar.selectbox(
        "Results file", xlsx_files, index=default_idx)
else:
    st.sidebar.warning("No .xlsx files found in this folder.")

with st.sidebar.expander("…or upload a file"):
    uploaded = st.file_uploader(
        "Excel file", type=["xlsx"], label_visibility="collapsed")

exclude_census = st.sidebar.checkbox("Exclude census no. 16179", value=True)

attempt = st.sidebar.radio(
    "Attempt",
    options=ATTEMPT_OPTIONS,
    index=0,
    format_func=lambda a: "All (Attempt 1 + 2)" if a == "All" else f"Attempt {a}",
    help="Choose Attempt 1, Attempt 2, or All to combine both sittings.",
)

# Human-readable label used in the header and export filenames
attempt_label = "All (Attempt 1 + 2)" if attempt == "All" else f"Attempt {attempt}"
attempt_slug = "All" if attempt == "All" else f"Attempt{attempt}"

try:
    if uploaded is not None:
        raw = load_uploaded(uploaded.getvalue(), exclude_census, attempt)
        source_name = uploaded.name
    elif selected_file:
        fp = folder / selected_file
        raw = load_data(str(fp), fp.stat().st_mtime, exclude_census, attempt)
        source_name = selected_file
    else:
        st.title("AL Results Dashboard")
        st.info(
            "Choose a folder containing a results workbook, or upload one in the sidebar.")
        st.stop()
except Exception as e:  # noqa: BLE001
    st.error(f"Could not read the file: {e}")
    st.stop()

if raw.empty:
    st.title("Advanced Level Results Dashboard")
    if attempt == "All":
        st.warning(
            f"No **Attempt 1 or Attempt 2** records found in **{source_name}**.")
    else:
        st.warning(f"No **Attempt {attempt}** records found in **{source_name}**.")
    st.stop()

st.sidebar.divider()
st.sidebar.subheader("Filters")
streams = sorted(raw["SUBJECT STREAM"].dropna().unique())
sel_streams = st.sidebar.multiselect("Stream", streams, default=streams)

school_pool = raw[raw["SUBJECT STREAM"].isin(sel_streams)]
school_names = sorted(school_pool["SCHOOL NAME"].dropna().unique())
sel_schools = st.sidebar.multiselect("School (empty = all)", school_names)

df = school_pool
if sel_schools:
    df = df[df["SCHOOL NAME"].isin(sel_schools)]

if st.sidebar.button("🔄 Reload data"):
    st.cache_data.clear()
    st.rerun()

if df.empty:
    st.warning("No records match the current filters.")
    st.stop()

# ------------------------------------------------------------------
# COMPUTE
# ------------------------------------------------------------------
zone_df = stream_summary(df)
school_df = school_summary(df)
long = subject_long(df)
subj_overall = subject_overall(long)
subj_school = subject_school(long)
overall = zone_df[zone_df["ZONE"] == "ZONE SUMMARY"].iloc[0]
streams_only = zone_df[zone_df["ZONE"] != "ZONE SUMMARY"]

# ------------------------------------------------------------------
# HEADER + KPIs
# ------------------------------------------------------------------
st.title("Advanced Level Results Dashboard")
st.caption(
    f"Source: **{source_name}** · **{attempt_label}** · "
    f"{len(df):,} candidates · {df['SCHOOL CODE'].nunique():,} schools"
)

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Applicants", f"{int(overall['APP']):,}")
k2.metric("Sat all 3", f"{int(overall['SAT']):,}")
k3.metric("Qualified", f"{int(overall['Q']):,}")
k4.metric("Qualification %", f"{overall['%']:.2f}%")
k5.metric("3 A passes", f"{int(overall['3A']):,}")
k6.metric("3 F results", f"{int(overall['3F']):,}")

tab_over, tab_school, tab_subj, tab_data = st.tabs(
    ["📈 Overview", "🏫 Schools", "📚 Subjects", "🗂️ Data & Export"])

# ------------------------------------------------------------------
# OVERVIEW
# ------------------------------------------------------------------
with tab_over:
    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(streams_only, x="ZONE", y="%", text="%", color="%",
                     color_continuous_scale="Tealgrn",
                     title="University qualification rate by stream",
                     labels={"ZONE": "Stream", "%": "Qualified %"})
        fig.update_traces(texttemplate="%{text:.2f}%", textposition="outside")
        fig.update_layout(coloraxis_showscale=False, yaxis_range=[0, 105])
        st.plotly_chart(fig, width="stretch")
    with c2:
        funnel = pd.DataFrame({
            "Stage": ["Applicants", "Sat all 3 subjects", "Qualified"],
            "Count": [overall["APP"], overall["SAT"], overall["Q"]],
        })
        fig = px.funnel(funnel, x="Count", y="Stage", title="Candidate funnel")
        st.plotly_chart(fig, width="stretch")

    c3, c4 = st.columns(2)
    with c3:
        grade_tot = long["GRADE"].value_counts().reindex(
            VALID_GRADES).fillna(0).reset_index()
        grade_tot.columns = ["Grade", "Count"]
        fig = px.pie(grade_tot, names="Grade", values="Count", hole=0.5,
                     color="Grade", color_discrete_map=GRADE_COLORS,
                     title="Overall grade distribution (all subject entries)")
        st.plotly_chart(fig, width="stretch")
    with c4:
        melt = streams_only.melt(id_vars="ZONE", value_vars=["Q", "NQ", "NOT SET"],
                                 var_name="Outcome", value_name="Students")
        fig = px.bar(melt, x="ZONE", y="Students", color="Outcome", barmode="stack",
                     title="Outcome breakdown by stream",
                     labels={"ZONE": "Stream"})
        st.plotly_chart(fig, width="stretch")

    st.subheader("Zone summary")
    st.dataframe(
        zone_df, hide_index=True, width="stretch",
        column_config={"%": st.column_config.ProgressColumn(
            "%", format="%.2f%%", min_value=0, max_value=100)},
    )

# ------------------------------------------------------------------
# SCHOOLS
# ------------------------------------------------------------------
with tab_school:
    f1, f2, f3 = st.columns([2, 2, 1])
    search = f1.text_input("🔍 Search school name or code")
    min_sat = f2.slider("Minimum students sat", 0, int(
        max(school_df["SAT"].max(), 1)), 5)
    top_n = f3.number_input("Chart size", 5, 30, 10)

    sdf = school_df[school_df["SAT"] >= min_sat]
    if search:
        mask = (sdf["SCHOOL NAME"].astype(str).str.contains(search, case=False, na=False)
                | sdf["SCHOOL CODE"].astype(str).str.contains(search, case=False, na=False))
        sdf = sdf[mask]

    st.caption(f"{len(sdf):,} school-stream rows")

    if not sdf.empty:
        c1, c2 = st.columns(2)
        top = sdf.sort_values(["%", "SAT"], ascending=False).head(int(top_n))
        bottom = sdf.sort_values(["%", "SAT"], ascending=[
                                 True, False]).head(int(top_n))
        with c1:
            fig = px.bar(top.iloc[::-1], x="%", y="SCHOOL NAME", color="STREAM", orientation="h",
                         title=f"Top {int(top_n)} schools", hover_data=["SAT", "Q"])
            st.plotly_chart(fig, width="stretch")
        with c2:
            fig = px.bar(bottom.iloc[::-1], x="%", y="SCHOOL NAME", color="STREAM", orientation="h",
                         title=f"Bottom {int(top_n)} schools", hover_data=["SAT", "Q"])
            st.plotly_chart(fig, width="stretch")

        fig = px.scatter(sdf, x="SAT", y="%", color="STREAM", size="Q", hover_name="SCHOOL NAME",
                         title="Cohort size vs qualification rate")
        st.plotly_chart(fig, width="stretch")

    st.dataframe(
        sdf.sort_values(["STREAM", "%"], ascending=[True, False]),
        hide_index=True, width="stretch",
        column_config={"%": st.column_config.ProgressColumn(
            "%", format="%.2f%%", min_value=0, max_value=100)},
    )

# ------------------------------------------------------------------
# SUBJECTS
# ------------------------------------------------------------------
with tab_subj:
    if subj_overall.empty:
        st.info("No subject data available for the current filters.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            fig = px.bar(subj_overall.sort_values("Pass Rate %"), x="Pass Rate %", y="Subject Name",
                         orientation="h", color="Pass Rate %", color_continuous_scale="RdYlGn",
                         range_color=[0, 100], title="Pass rate by subject",
                         hover_data=["Total Students"])
            fig.update_layout(coloraxis_showscale=False, height=650)
            st.plotly_chart(fig, width="stretch")
        with c2:
            m = subj_overall.melt(id_vars=["Subject Name"], value_vars=VALID_GRADES,
                                  var_name="Grade", value_name="Students")
            fig = px.bar(m, x="Students", y="Subject Name", color="Grade", orientation="h",
                         barmode="relative", color_discrete_map=GRADE_COLORS,
                         category_orders={"Grade": VALID_GRADES,
                                          "Subject Name": subj_overall.sort_values("Pass Rate %")["Subject Name"].tolist()},
                         title="Grade mix by subject")
            fig.update_layout(height=650)
            st.plotly_chart(fig, width="stretch")

        st.subheader("Overall subject summary")
        st.dataframe(
            subj_overall, hide_index=True, width="stretch",
            column_config={"Pass Rate %": st.column_config.ProgressColumn(
                "Pass Rate %", format="%.2f%%", min_value=0, max_value=100)},
        )

        st.subheader("School drill-down")
        pick = st.selectbox("Subject", subj_overall["Subject Name"].tolist())
        drill = subj_school[subj_school["Subject Name"] == pick].sort_values(
            "Pass Rate %", ascending=False)
        st.dataframe(
            drill[["SCHOOL CODE", "SCHOOL NAME", "Total"] +
                  VALID_GRADES + ["Pass Rate %"]],
            hide_index=True, width="stretch",
            column_config={"Pass Rate %": st.column_config.ProgressColumn(
                "Pass Rate %", format="%.2f%%", min_value=0, max_value=100)},
        )

# ------------------------------------------------------------------
# DATA & EXPORT
# ------------------------------------------------------------------
with tab_data:
    st.subheader("Export")
    report = to_excel_bytes({
        "Cleaned_Data": df,
        "Zone_Summary": zone_df,
        "School_Stream_Summary": school_df,
        "Subject_Overall": subj_overall,
        "School_Subject_Summary": subj_school,
    })
    e1, e2 = st.columns(2)
    e1.download_button(
        "⬇️ Full Excel report (all sheets)", report,
        file_name=f"AL2025_Comprehensive_Summary_{attempt_slug}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    e2.download_button(
        "⬇️ Cleaned data (CSV)", df.to_csv(index=False).encode("utf-8"),
        file_name=f"AL2025_cleaned_{attempt_slug}.csv",
        mime="text/csv",
        width="stretch",
    )
    st.subheader("Cleaned data")
    # Mixed-type columns (e.g. numbers mixed with "+") break Arrow, so show them as text
    display_df = df.copy()
    for c in display_df.select_dtypes(include="object").columns:
        display_df[c] = display_df[c].astype("string")
    st.dataframe(display_df, hide_index=True, width="stretch", height=500)
