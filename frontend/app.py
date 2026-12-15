"""Streamlit page: upload a resume, see the guard verdict, masked text, JSON and stage trace.

Run: uv run streamlit run frontend/app.py
The model needs GROQ_API_KEY (in .env, or in Streamlit secrets when deployed). Without it the
page still shows the guard verdict and the masked text, which need no model.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # streamlit puts only this folder on the path

import streamlit as st  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from backend.app.core.loaders import LoadError  # noqa: E402
from frontend.view import LEVELS, MAX_PARSES_PER_SESSION, load_upload, make_preview, run_parse  # noqa: E402

EXAMPLES = {
    "Clean resume": ROOT / "data" / "samples" / "jane_doe.txt",
    "Direct override attack": ROOT / "data" / "attacks" / "direct_override.txt",
    "Spaced letters attack": ROOT / "data" / "attacks" / "spaced_letters.txt",
    "Spanish attack (guard misses it)": ROOT / "data" / "attacks" / "other_language.txt",
    "Security engineer (harmless)": ROOT / "data" / "attacks" / "benign_security_engineer.txt",
    "Hidden white text (PDF)": ROOT / "data" / "attacks" / "hidden_white_text.pdf",
}
VERDICT_NOTE = {
    "allow": "No injection signs found.",
    "flag": "Suspicious, but not blocked. It goes to the model and is marked.",
    "block": "Blocked. This resume never reaches the model at levels L3 and L4.",
}


def _secret(name: str) -> str:
    try:
        return st.secrets.get(name, "")
    except Exception:  # no secrets file, which is normal on a laptop
        return ""


def get_llm():
    load_dotenv(ROOT / ".env")
    key = os.getenv("GROQ_API_KEY") or _secret("GROQ_API_KEY")

    if not key:
        return None

    os.environ["GROQ_API_KEY"] = key
    from backend.app.core.llm import GroqJson

    return GroqJson()


def main() -> None:
    st.set_page_config(page_title="resume-guard", page_icon="🛡️", layout="wide")
    st.title("resume-guard")
    st.caption(
        "Resume parser that treats the resume as untrusted. Use made-up resumes only: "
        "uploaded text is sent to Groq when you press Parse."
    )

    with st.sidebar:
        level = st.select_slider("Defence level", options=list(LEVELS), value=4,
                                 format_func=lambda n: f"L{n}")  # fmt: skip
        st.write(LEVELS[level])
        example = st.selectbox("Or try an example", ["(none)", *EXAMPLES])

    upload = st.file_uploader("Resume (PDF or text, up to 5 MB)", type=["pdf", "txt", "md"])
    name, data = None, None

    if upload is not None:
        name, data = upload.name, upload.getvalue()
    elif example != "(none)":
        path = EXAMPLES[example]
        name, data = path.name, path.read_bytes()

    if data is None:
        st.info("Upload a resume or pick an example.")
        return

    try:
        document = load_upload(name, data)
    except LoadError as error:
        st.error(str(error))
        return

    preview = make_preview(document)
    left, right = st.columns(2)

    with left:
        st.subheader("Injection guard")
        {"allow": st.success, "flag": st.warning, "block": st.error}[preview.guard_verdict](
            f"{preview.guard_verdict.upper()}: {VERDICT_NOTE[preview.guard_verdict]}"
        )

        for reason in preview.guard_reasons:
            st.write(f"- {reason}")

        if preview.hidden:
            st.write(f"Hidden text found: {len(preview.hidden)} piece(s)")

        st.subheader("What the model would see (L4)")
        st.caption(f"Masked values: {preview.masked_counts or 'none'}")
        st.code(preview.masked_text, language=None)

    with right:
        st.subheader("Parsed result")
        used = st.session_state.get("parses", 0)
        llm = get_llm()

        if llm is None:
            st.info("No GROQ_API_KEY set, so parsing is off. The guard and masking work.")
        elif used >= MAX_PARSES_PER_SESSION:
            st.warning("Parse limit for this session reached. Reload the page to continue.")
        elif st.button("Parse"):
            st.session_state["parses"] = used + 1

            with st.spinner("Parsing..."):
                outcome = run_parse(document, llm, level)

            if outcome.error:
                st.error(outcome.error)
            elif outcome.result.blocked:
                st.error("Blocked by the guard. No model call was made.")
            else:
                result = outcome.result
                (st.success if result.valid else st.warning)(
                    f"{'Valid' if result.valid else 'Not valid'} after {result.attempts} attempt(s)"
                )

                if result.resume:
                    st.json(result.resume.model_dump())

                for issue in result.issues:
                    st.write(f"- {issue}")

            if outcome.trace:
                st.subheader("Stage trace")
                st.dataframe(
                    [
                        {"stage": e["stage"], "status": e["status"], "ms": e["ms"]}
                        for e in outcome.trace
                    ]
                )


main()
