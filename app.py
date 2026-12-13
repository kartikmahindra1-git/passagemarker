"""
app.py - Streamlit web app for the Question Generator + Answer Grader prototype.
Run locally:   pip install -r requirements.txt && streamlit run app.py
"""
import streamlit as st
import grader

st.set_page_config(page_title="Passage Q&A Grader", page_icon="📝", layout="wide")
st.title("📝 Passage Question Generator & Answer Grader")
st.caption("Prototype: rule-based baseline. Scores are indicative and must be moderated by a teacher.")

default_passage = open("sample_passage.txt", encoding="utf-8").read()

with st.sidebar:
    st.header("1. Passage")
    passage = st.text_area("Paste a comprehension passage", value=default_passage, height=320)
    n_q = st.slider("Number of questions", 1, 3, 3)
    if st.button("Generate questions", type="primary"):
        try:
            st.session_state["qs"] = grader.generate_questions(passage, n_q)
        except ValueError as e:
            st.error(str(e))

qs = st.session_state.get("qs")
if not qs:
    st.info("Paste a passage (or keep the sample) and click **Generate questions** in the sidebar.")
    st.stop()

st.header("2. Student exam")
labels = [f"{q['level']}: {q['question']}" for q in qs]
choice = st.radio("Choose a question", range(len(qs)), format_func=lambda i: labels[i])
q = qs[choice]

with st.expander("Teacher view: marking rubric (editable key points)"):
    edited = []
    for i, pt in enumerate(q["rubric"]["key_points"]):
        edited.append(st.text_area(f"Key point {i+1}", pt, key=f"kp{choice}{i}", height=70))
    q["rubric"]["key_points"] = edited

answer = st.text_area("Student answer (1-2 paragraphs)", height=200, key=f"ans{choice}")
if st.button("Grade answer"):
    if len(answer.split()) < 3:
        st.warning("Please type an answer first.")
    else:
        r = grader.grade(answer, passage, q["rubric"])
        c1, c2 = st.columns([1, 2])
        c1.metric("Score", f"{r['total']} / 100", r["band"])
        c2.bar_chart(r["criteria"])
        if r["needs_teacher_review"]:
            st.warning("Flagged for teacher review (borderline score or heavy copying).")
        st.subheader("What you did well")
        for s in r["strengths"]:
            st.write("✅ " + s)
        st.subheader("How to improve")
        for s in r["improve"] or ["Nothing major to fix. Add more depth if you want to reach the top band."]:
            st.write("➡️ " + s)
