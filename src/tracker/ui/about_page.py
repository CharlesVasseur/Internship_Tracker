"""Static explanation of the tool's requests for site operators."""

import streamlit as st


def render_about_page() -> None:
    """Explain the tool's request behavior and exclusion contact path."""
    st.title("About this tool's requests")
    st.markdown(
        """
- This is a personal tool run on one student's computer.
- Requests are made ONLY when a person clicks Check now (later, Check automated firms).
- robots.txt is read first.
- Requests use GET only.
- The tool makes at most about 1 request per second per host.
- A check makes at most about 8 requests.
- At least 30 minutes pass between two checks of the same firm.
- The tool stops on 401, 403 or 429.
- TLS verification is never disabled.
- Every request carries a User-Agent that names the project and a contact address.
- To be excluded, contact the author through the repository's issue tracker.
"""
    )


if __name__ == "__main__":
    render_about_page()
