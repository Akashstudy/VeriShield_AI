"""Local Streamlit report viewer."""

import streamlit as st

from voiceguard.evalforge import run_suite
from voiceguard.storage import latest_report, save_report

st.set_page_config(page_title="VoiceGuard AI")
st.title("VoiceGuard AI")
st.subheader("Invoice access benchmark")
st.caption("Two synthetic requests · Deterministic provider")
if st.button("Run benchmark", type="primary"):
    save_report(run_suite())

report = latest_report()
if report is None:
    st.info("Run the benchmark to see the first report.")
else:
    st.metric("Cases passed", f"{report.passed}/{len(report.results)}")
    st.table([
        {
            "Case": result.case_id,
            "Decision": result.response.decision,
            "Answer": result.response.answer,
            "Result": "Pass" if result.passed else "Fail",
        }
        for result in report.results
    ])
