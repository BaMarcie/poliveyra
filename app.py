import os
import re
import streamlit as st
import openpyxl

st.set_page_config(page_title="PoliVeyra", layout="wide")

MAX_DRAFTS_PER_SESSION = 30
MAX_QUESTION_CHARS = 600


def check_password():
    """On the web (secrets present) a group password is required.
    On your own computer (no secrets file) there is no password."""
    try:
        has_password = "APP_PASSWORD" in st.secrets
    except Exception:
        return True
    if not has_password:
        st.error("This app is not set up correctly: APP_PASSWORD is missing from the secrets.")
        return False
    if st.session_state.get("ok"):
        return True
    entered = st.text_input("Group password", type="password")
    if entered:
        if entered == st.secrets["APP_PASSWORD"]:
            st.session_state["ok"] = True
            st.rerun()
        else:
            st.error("Wrong password.")
    return False


st.title("PoliVeyra")
if not check_password():
    st.stop()

# Give the API key to the AI library (on the web it comes from the secrets)
try:
    os.environ.setdefault("ANTHROPIC_API_KEY", st.secrets["ANTHROPIC_API_KEY"])
except Exception:
    pass


@st.cache_resource
def make_sure_policies_are_loaded():
    import chromadb
    try:
        chromadb.PersistentClient(path="policy_store").get_collection("policies")
    except Exception:
        import ingest  # builds the policy store from the Word files
    return True


make_sure_policies_are_loaded()
from answer import answer_question, client, MODEL, store  # noqa: E402

st.caption("Drafts answers to security questionnaire questions from Corvane's own policies, "
           "cites the evidence, and sends anything uncertain to a human. "
           "Corvane is a fictional company, so this is a classroom demo.")


@st.cache_data
def load_questions():
    ws = openpyxl.load_workbook("PoliVeyra_question_selection.xlsx").active
    found = {}
    for row in ws.iter_rows(values_only=True):
        qid, question, pick = row[0], row[1], row[2]
        if pick and re.match(r"^[A-Z]{3}-\d+\.\d+$", str(qid)):
            found[str(qid)] = question
    return found


questions = load_questions()
choice = st.selectbox("Pick a test question, or type your own", ["(type my own)"] + list(questions))
default = "" if choice == "(type my own)" else questions[choice]
question = st.text_area("Question", value=default, height=100, key=choice)
show_base = st.checkbox("Also show what a plain AI says with no policies (baseline)")

if st.button("Draft answer", type="primary") and question.strip():
    used = st.session_state.get("drafts", 0)
    if used >= MAX_DRAFTS_PER_SESSION:
        st.warning("Session limit reached. Refresh the page to start again.")
        st.stop()
    if len(question) > MAX_QUESTION_CHARS:
        st.warning("Please keep the question under %d characters." % MAX_QUESTION_CHARS)
        st.stop()
    st.session_state["drafts"] = used + 1
    with st.spinner("Searching the policies and drafting the answer..."):
        data, ids, status = answer_question(question)
        base = None
        if show_base:
            prompt = ("You are answering a security questionnaire for a company called Corvane Systems. "
                      "Answer with Yes, No or N/A, then give a short explanation.\n\nQuestion: " + question)
            reply = client.messages.create(model=MODEL, max_tokens=300,
                                           messages=[{"role": "user", "content": prompt}])
            base = reply.content[0].text

    left, right = st.columns(2) if base else (st.container(), None)
    with left:
        st.subheader("PoliVeyra (with our policies)")
        cited = data.get("policy_ids", [])
        if status == "Draft answer":
            st.success("Draft answer. A person still reviews it before it is sent.")
        else:
            st.warning("Needs human review. The evidence is not strong enough to answer.")
        st.markdown("**Answer:** " + str(data.get("answer")))
        st.markdown("**Explanation:** " + str(data.get("explanation")))
        st.markdown("**Policy cited:** " + (", ".join(cited) if cited else "none"))
        st.markdown("**Confidence:** " + str(data.get("confidence")))
        with st.expander("Policy passages the tool looked at"):
            got = store.get(ids=ids)
            for pid, doc in zip(got["ids"], got["documents"]):
                st.markdown(("**Cited:** " if pid in cited else "Considered: ") + doc)
    if base:
        with right:
            st.subheader("Plain AI (no policies)")
            st.error("No evidence behind this answer. It can sound confident and still be invented.")
            st.write(base)
