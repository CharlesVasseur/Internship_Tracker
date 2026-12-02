"""Static explanation of the tool's requests for site operators."""

import streamlit as st


def render_about_page() -> None:
    """Explain the tool's request behavior and exclusion contact path."""
    st.title("About this tool's requests")
    st.markdown(
        """
- This is a personal tool run on one student's computer.
- Requests are made only when a person starts a check: Check now, Check automated firms, or a live triage run.
- App checks and triage use the same polite Fetcher implementation.
- robots.txt is read first.
- Requests use GET only.
- Requests are paced at no more than about 1 per second per host.
- A check of the one supported site typically takes about 8 requests. The code allows at most 30 API list pages by default, plus the listing request and robots.txt (32 request targets before retries or redirects). A retryable failed request may be retried up to twice, and redirects can add requests, so there is no fixed total-request cap. The page limit is stored in each source configuration.
- At least 30 minutes pass between automatic checks of the same firm.
- The tool stops on 401, 403 or 429.
- TLS verification is never disabled.
- Every request carries a User-Agent that names the project and a contact address.
- To be excluded, contact the author through the repository's issue tracker.
"""
    )


if __name__ == "__main__":
    render_about_page()
