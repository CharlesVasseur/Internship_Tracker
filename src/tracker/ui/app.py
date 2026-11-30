import streamlit as st

from tracker.ui.firms_page import render_firms_page
from tracker.ui.next_actions_page import render_next_actions_page
from tracker.ui.pipeline_page import render_pipeline_page


st.set_page_config(
    page_title="Internship Tracker",
    layout="wide",
)

st.markdown(
    """
    <style>
    .stMainBlockContainer { padding-left: 1rem; padding-right: 1rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

firms_page = st.Page(
    render_firms_page,
    title="Firms",
    icon=":material/business:",
)

next_actions_page = st.Page(
    render_next_actions_page,
    title="Next actions",
    icon=":material/checklist:",
)

pipeline_page = st.Page(
    render_pipeline_page,
    title="Pipeline",
    icon=":material/view_kanban:",
)

navigation = st.navigation([firms_page, next_actions_page, pipeline_page])
navigation.run()
