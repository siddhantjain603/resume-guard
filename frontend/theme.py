# ruff: noqa: E501
"""Look of the page: dark indigo and violet. Every value placed into HTML is escaped."""

from html import escape

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&family=DM+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500;600&display=swap');
:root{--bg:#0A0B16;--panel:#11132A;--panel2:#171A36;--line:#23264A;--ink:#E7EAF0;--dim:#959CC0;--faint:#5D6490;
  --ind:#8B8CFF;--vio:#C4A1FF;--ok:#5EEAD4;--warn:#FFB020;--bad:#FF6B6B;}
.stApp{background:var(--bg);}
.stApp::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;
  background:radial-gradient(900px 420px at 85% -10%,rgba(139,140,255,.08),transparent 60%),
             radial-gradient(700px 400px at -10% 10%,rgba(196,161,255,.06),transparent 60%);}
.stApp, .stMarkdown, p, li, label, input, textarea, button{font-family:'DM Sans',system-ui,sans-serif;}
.block-container{max-width:1120px;padding-top:1.6rem;padding-bottom:4rem;position:relative;z-index:1;}
header[data-testid="stHeader"]{background:transparent;}
h1,h2,h3{font-family:'Bricolage Grotesque','DM Sans',sans-serif!important;letter-spacing:-.025em;}
code,pre{font-family:'IBM Plex Mono',ui-monospace,monospace!important;}
section[data-testid="stSidebar"]{background:var(--panel);border-right:1px solid var(--line);}
.hero{padding:6px 0 22px 0;}
.eyebrow{font-family:'IBM Plex Mono',monospace;font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--ind);margin-bottom:12px;}
.hero h1{font-weight:800!important;font-size:clamp(32px,5vw,54px)!important;line-height:1.02!important;margin:0 0 14px 0!important;padding:0!important;}
.hero h1 em{font-style:normal;color:var(--ind);}
.hero p{font-size:17px;line-height:1.6;color:var(--dim);max-width:640px;margin:0;}
.verdict{border:1px solid var(--line);background:var(--panel);border-radius:16px;padding:16px 18px;margin:6px 0 14px 0;}
.verdict .v{font-family:'IBM Plex Mono',monospace;font-size:13px;letter-spacing:.12em;font-weight:600;}
.verdict .n{color:var(--dim);font-size:15px;margin-top:6px;line-height:1.5;}
.verdict.allow{border-color:rgba(94,234,212,.4);}.verdict.allow .v{color:var(--ok);}
.verdict.flag{border-color:rgba(255,176,32,.45);}.verdict.flag .v{color:var(--warn);}
.verdict.block{border-color:rgba(255,107,107,.5);}.verdict.block .v{color:var(--bad);}
.stButton>button{border-radius:999px;border:1px solid var(--ind);background:rgba(139,140,255,.12);color:var(--ink);padding:.4rem 1.4rem;}
.stButton>button:hover{background:var(--ind);color:#0A0B16;border-color:var(--ind);}
[data-testid="stFileUploader"] section{border-radius:16px;border:1px dashed var(--line);background:var(--panel);}
</style>
"""

HERO = """
<div class="hero">
  <div class="eyebrow">Untrusted input · defence in layers</div>
  <h1>Parse resumes that may <em>fight back</em>.</h1>
  <p>Upload a resume, see what the guard decides and what the model would see, then parse it at
  any defence level. Use made-up resumes only: uploaded text is sent to Groq when you press Parse.</p>
</div>
"""


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(HERO, unsafe_allow_html=True)


def verdict_card(verdict: str, note: str) -> None:
    kind = verdict if verdict in ("allow", "flag", "block") else "flag"
    st.markdown(
        f'<div class="verdict {kind}"><div class="v">{escape(verdict.upper())}</div>'
        f'<div class="n">{escape(note)}</div></div>',
        unsafe_allow_html=True,
    )
