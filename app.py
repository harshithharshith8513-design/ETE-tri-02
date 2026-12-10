from contextlib import closing
from pathlib import Path
import sqlite3
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "student_performance.db"
CSV_PATH = BASE_DIR / "StudentPerformanceFactors.csv"
COLS = [
    "Hours_Studied", "Attendance", "Parental_Involvement", "Access_to_Resources",
    "Extracurricular_Activities", "Sleep_Hours", "Previous_Scores", "Motivation_Level",
    "Internet_Access", "Tutoring_Sessions", "Family_Income", "Teacher_Quality",
    "School_Type", "Peer_Influence", "Physical_Activity", "Learning_Disabilities",
    "Parental_Education_Level", "Distance_from_Home", "Gender", "Exam_Score",
]
NUM_COLS = {"Hours_Studied", "Attendance", "Sleep_Hours", "Previous_Scores", "Tutoring_Sessions", "Physical_Activity", "Exam_Score"}


def init_db() -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        col_defs = ", ".join(f"{c} {'INTEGER' if c in NUM_COLS else 'TEXT'}" for c in COLS)
        conn.execute(f"CREATE TABLE IF NOT EXISTS students (id INTEGER PRIMARY KEY AUTOINCREMENT, {col_defs})")
        if conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0 and CSV_PATH.exists():
            import_df(pd.read_csv(CSV_PATH), replace=False, conn=conn)
        conn.commit()


def import_df(df_in: pd.DataFrame, replace: bool = False, conn: sqlite3.Connection | None = None) -> int:
    missing = [c for c in COLS if c not in df_in.columns]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    clean = df_in[COLS].copy()
    for c in COLS:
        clean[c] = pd.to_numeric(clean[c], errors="raise").astype(int) if c in NUM_COLS else clean[c].where(pd.notna(clean[c]), None)
    rows = [tuple(r) for r in clean.itertuples(index=False, name=None)]
    sql = f"INSERT INTO students ({', '.join(COLS)}) VALUES ({', '.join(['?'] * len(COLS))})"
    if conn is not None:
        if replace:
            conn.execute("DELETE FROM students")
        conn.executemany(sql, rows)
        return len(rows)
    with closing(sqlite3.connect(DB_PATH)) as c:
        if replace:
            c.execute("DELETE FROM students")
        c.executemany(sql, rows)
        c.commit()
    load_data.clear()
    return len(rows)


@st.cache_data(ttl="10m")
def load_data() -> pd.DataFrame:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        data = pd.read_sql_query("SELECT * FROM students ORDER BY id", conn)
    if data.empty:
        return data
    data["study_efficiency"] = np.where(data["Hours_Studied"] > 0, (data["Exam_Score"] / data["Hours_Studied"]).round(2), np.nan)
    data["performance_category"] = pd.cut(data["Exam_Score"], bins=[-np.inf, 64, 79, np.inf], labels=["Needs Improvement", "Good", "Exceeds"]).astype(str)
    return data


def save_row(vals: dict, student_id: int | None = None) -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        if student_id is None:
            sql = f"INSERT INTO students ({', '.join(COLS)}) VALUES ({', '.join(['?'] * len(COLS))})"
            conn.execute(sql, [vals[c] for c in COLS])
        else:
            sets = ", ".join(f"{c} = ?" for c in COLS)
            conn.execute(f"UPDATE students SET {sets} WHERE id = ?", [vals[c] for c in COLS] + [student_id])
        conn.commit()
    load_data.clear()


def delete_row(student_id: int) -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
    load_data.clear()


st.set_page_config(page_title="Student Performance App", layout="wide")
init_db()
df = load_data()
st.title("Student Performance Dashboard")

with st.sidebar:
    st.header("Filters")
    g_opts = sorted(df["Gender"].dropna().unique()) if not df.empty else ["Male", "Female"]
    p_opts = sorted(df["Parental_Involvement"].dropna().unique()) if not df.empty else ["Low", "Medium", "High"]
    r_opts = sorted(df["Access_to_Resources"].dropna().unique()) if not df.empty else ["Low", "Medium", "High"]
    sel_gender = st.multiselect("Gender", g_opts, default=g_opts, key="f_gender")
    sel_parent = st.multiselect("Parental Involvement", p_opts, default=p_opts, key="f_parent")
    sel_resource = st.multiselect("Access to Resources", r_opts, default=r_opts, key="f_resource")

    st.divider()
    st.subheader("Import Dataset")
    uploaded = st.file_uploader("Upload CSV", type=["csv"])
    replace_db = st.checkbox("Replace existing data")
    if uploaded is not None and st.button("Import CSV"):
        try:
            st.success(f"Imported {import_df(pd.read_csv(uploaded), replace=replace_db)} rows.")
            st.rerun()
        except Exception as exc:
            st.error(f"Import error: {exc}")
    if CSV_PATH.exists() and st.button("Reset Default CSV"):
        st.success(f"Reloaded {import_df(pd.read_csv(CSV_PATH), replace=True)} rows.")
        st.rerun()

filtered = df[df["Gender"].isin(sel_gender) & df["Parental_Involvement"].isin(sel_parent) & df["Access_to_Resources"].isin(sel_resource)].copy() if not df.empty else df.copy()

# ==================== PART 1: YOUR ANALYSIS CODE & CHARTS ====================
st.header("Part 1: Student Performance Analysis & Charts")
if filtered.empty:
    st.warning("No records match the selected filters.")
else:
    exam_score, hours_studied, attendance = filtered["Exam_Score"], filtered["Hours_Studied"], filtered["Attendance"]
    mean_exam_score, median_exam_score = float(np.mean(exam_score)), float(np.median(exam_score))
    min_hours_studied, max_hours_studied = int(np.min(hours_studied)), int(np.max(hours_studied))
    average_exam_score, average_attendance, average_study_hours = float(exam_score.mean()), float(attendance.mean()), float(hours_studied.mean())
    students_above_80 = filtered[filtered["Exam_Score"] > 80]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Average Exam Score", f"{average_exam_score:.2f}", f"Median: {median_exam_score:.1f}")
    m2.metric("Average Attendance", f"{average_attendance:.1f}%")
    m3.metric("Average Study Hours", f"{average_study_hours:.1f}", f"Min {min_hours_studied} / Max {max_hours_studied}")
    m4.metric("Students Above 80", f"{len(students_above_80):,}", f"Out of {len(filtered):,}")

    with st.expander("Dataset Info, Missing Values, First 10 Rows & Scores > 80"):
        st.write("First 10 students with new columns (`study_efficiency`, `performance_category`):")
        st.dataframe(filtered.head(10), hide_index=True, alt="First 10 students with derived columns")
        st.write("First students scoring above 80:")
        st.dataframe(students_above_80, hide_index=True, alt="Students scoring above 80")
        info_df = pd.DataFrame({"Column": COLS, "Dtype": [str(filtered[c].dtype) for c in COLS], "Missing_Values": [int(filtered[c].isnull().sum()) for c in COLS]})
        st.write("Dataset Information & Missing Values:")
        st.dataframe(info_df, hide_index=True, alt="Dataset info and missing value counts")

    col1, col2 = st.columns(2)
    with col1:
        fig1, ax1 = plt.subplots(figsize=(6, 4))
        g_avg = filtered.groupby("Gender")["Exam_Score"].mean()
        ax1.bar(g_avg.index.astype(str), g_avg.values, color=["#4c78a8", "#f58518"])
        ax1.set_title("Average Exam Score by Gender")
        ax1.set_xlabel("Gender")
        ax1.set_ylabel("Exam Score")
        st.pyplot(fig1, alt="Average exam score by gender")
        plt.close(fig1)

        fig3, ax3 = plt.subplots(figsize=(6, 4))
        ax3.hist(filtered["Exam_Score"], bins=30, edgecolor="white", color="#4c78a8")
        ax3.set_title("Distribution of Student Exam Scores")
        ax3.set_xlabel("Exam Score")
        ax3.set_ylabel("Frequency")
        st.pyplot(fig3, alt="Distribution of student exam scores")
        plt.close(fig3)

    with col2:
        fig2, ax2 = plt.subplots(figsize=(6, 4))
        cat_counts = filtered["performance_category"].value_counts()
        ax2.pie(cat_counts.values, labels=cat_counts.index.astype(str), autopct="%1.1f%%")
        ax2.set_title("Distribution of Students across Performance Categories")
        ax2.axis("equal")
        st.pyplot(fig2, alt="Students across performance categories")
        plt.close(fig2)

        fig4, ax4 = plt.subplots(figsize=(6, 4))
        for cat, grp in filtered.groupby("performance_category"):
            ax4.scatter(grp["Hours_Studied"], grp["Exam_Score"], label=str(cat), alpha=0.6, s=20)
        ax4.set_title("Exam Score vs Hours Studied by Performance Category")
        ax4.set_xlabel("Hours Studied")
        ax4.set_ylabel("Exam Score")
        ax4.legend()
        st.pyplot(fig4, alt="Exam score versus hours studied by performance category")
        plt.close(fig4)

# ==================== PART 2: SUMMARY TABLE, DOWNLOAD & SQLITE CRUD ====================
st.divider()
st.header("Part 2: Summary Table, Filtered Export & SQLite CRUD")

if not filtered.empty:
    st.subheader("Summary Table")
    summary_df = (
        filtered.groupby(["Gender", "Parental_Involvement", "Access_to_Resources"], as_index=False)
        .agg(Students=("id", "count"), Mean_Score=("Exam_Score", "mean"), Median_Score=("Exam_Score", "median"), Avg_Hours=("Hours_Studied", "mean"), Avg_Attendance=("Attendance", "mean"))
        .round(2)
    )
    st.dataframe(summary_df, hide_index=True, alt="Grouped summary table")

    st.subheader(f"Filtered Records ({len(filtered):,})")
    st.download_button("Download Filtered Records (CSV)", data=filtered.to_csv(index=False).encode("utf-8"), file_name="filtered_students.csv", mime="text/csv")
    st.dataframe(filtered, hide_index=True, alt="Filtered student records")

st.subheader("SQLite CRUD Operations")
t_add, t_upd, t_del = st.tabs(["Add", "Update", "Delete"])


def render_inputs(form_key: str, btn_text: str, defaults: dict | None = None) -> tuple[bool, dict]:
    vals = {}
    with st.form(form_key):
        c1, c2 = st.columns(2)
        for i, col in enumerate(COLS):
            box = c1 if i % 2 == 0 else c2
            if col in NUM_COLS:
                vals[col] = box.number_input(col, min_value=0, max_value=120, value=int(defaults[col]) if defaults else 20, step=1)
            else:
                opts = sorted(df[col].dropna().unique().tolist()) if not df.empty else ["Low", "Medium", "High"]
                if "" not in opts and col in {"Teacher_Quality", "Parental_Education_Level", "Distance_from_Home"}:
                    opts.append("")
                cur = "" if (defaults is None or pd.isna(defaults.get(col))) else str(defaults[col])
                picked = box.selectbox(col, opts, index=opts.index(cur) if cur in opts else 0)
                vals[col] = None if picked == "" else picked
        return st.form_submit_button(btn_text), vals


with t_add:
    ok, row_vals = render_inputs("add_form", "Add Student")
    if ok:
        save_row(row_vals)
        st.success("Student added.")
        st.rerun()

with t_upd:
    if not df.empty:
        uid = st.selectbox("Select Student ID to Update", df["id"].tolist(), key="edit_id")
        ok, row_vals = render_inputs(f"upd_form_{uid}", "Update Student", df[df["id"] == uid].iloc[0].to_dict())
        if ok:
            save_row(row_vals, int(uid))
            st.success(f"Updated ID {uid}.")
            st.rerun()

with t_del:
    if not df.empty:
        did = st.selectbox("Select Student ID to Delete", df["id"].tolist(), key="del_id")
        if st.button("Delete Student", type="primary"):
            delete_row(int(did))
            st.success(f"Deleted ID {did}.")
            st.rerun()
