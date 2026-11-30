"""Render the selected firm's header and four detail tabs."""

from __future__ import annotations

from datetime import date, datetime
import os
import sqlite3

import streamlit as st

from tracker.adapters.paged_cards import ADAPTER_NAME
from tracker.models import APPLICATION_STAGES, OPPORTUNITY_STATES
from tracker.monitor import (
    MIN_MINUTES_BETWEEN_CHECKS,
    load_monitoring_config,
    run_check,
)
from tracker.opportunity_filter import (
    parse_words,
    review_ids_to_dismiss,
    split_by_words,
)
from tracker.queries import (
    get_firm,
    list_activities,
    list_applications,
    list_checks,
    list_opportunities,
    list_other_offices,
)
from tracker.service import (
    add_manual_opportunity,
    add_note,
    delete_manual_opportunity,
    disable_firm_monitoring,
    record_manual_check,
    save_application,
    set_firm_monitoring,
    set_opportunities_state,
    update_firm_link,
    update_manual_opportunity,
)


def render_firm_view(conn: sqlite3.Connection, firm_id: int) -> None:
    """Render a firm's header and tabbed detail view."""
    detail = get_firm(conn, firm_id)
    if detail is None:
        st.error("The selected firm no longer exists.")
        return

    applications = list_applications(conn, firm_id)
    stage = applications[0]["stage"] if applications else "No application"
    if len(applications) > 1:
        stage = f"{stage} ({len(applications)} applications)"

    st.header(detail["name"])
    st.caption(
        f"{detail['country'] or '-'} · {detail['city'] or '-'}"
    )
    st.write(
        f"Priority: {detail['priority'] or '-'} · "
        f"Current stage: {stage}"
    )
    if st.button("Back", key="back_to_firms_list"):
        st.session_state["firms_view"] = "list"
        st.session_state.pop("selected_firm_id", None)
        st.rerun()

    overview_tab, application_tab, opportunities_tab, monitoring_tab = st.tabs(
        ["Overview", "Application", "Opportunities", "Monitoring"],
        default="Overview",
        key=f"firm_tabs_{firm_id}",
        on_change="rerun",
    )
    with overview_tab:
        render_overview_tab(conn, firm_id, detail)
    with application_tab:
        render_application_tab(conn, firm_id)
    with opportunities_tab:
        render_opportunities_tab(conn, firm_id)
    with monitoring_tab:
        render_monitoring_tab(conn, firm_id, detail)


def render_overview_tab(
    conn: sqlite3.Connection,
    firm_id: int,
    detail: dict,
) -> None:
    """Show the firm's profile, saved careers link, and other offices."""
    facts = [
        ("Category", detail["category"]),
        ("Role types", detail["role_types"]),
        ("Internship type", detail["internship_type"]),
        ("Opening window", detail["opening_window"]),
        ("Eligibility", detail["eligibility"]),
        ("Notes", detail["notes"]),
    ]
    fact_columns = st.columns(3)
    for index, (label, value) in enumerate(facts):
        fact_columns[index % 3].markdown(
            f"**{label}:** {value if value not in (None, '') else '-'}"
        )

    if detail["careers_url"]:
        st.markdown(f"[Open saved link]({detail['careers_url']})")
    if detail["source_type"] == "search_link":
        st.caption("This is a search link, not a careers page.")

    with st.expander("Save a real careers link"):
        current_url = (
            detail["careers_url"]
            if detail["source_type"] != "search_link"
            else ""
        )
        with st.form(
            key=f"link_{firm_id}",
            clear_on_submit=False,
            border=True,
        ):
            careers_url = st.text_input(
                "Careers page or posting URL",
                value=current_url or "",
            )
            link_type = st.selectbox(
                "Link type",
                ("careers_page", "direct_posting"),
            )
            apply_to_offices = st.checkbox(
                "Also apply to other offices of this employer "
                "that still have a search link",
                value=False,
            )
            link_submitted = st.form_submit_button("Save link")

        if link_submitted:
            try:
                update_firm_link(
                    conn,
                    firm_id,
                    careers_url,
                    link_type,
                    apply_to_other_offices=apply_to_offices,
                )
            except (ValueError, LookupError, sqlite3.Error) as error:
                st.error(str(error))
            else:
                st.rerun()

    st.subheader("Other offices of this employer")
    other_offices = list_other_offices(conn, firm_id)
    if other_offices:
        for office in other_offices:
            st.write(
                f"{office['country'] or '-'} - "
                f"{office['city'] or '-'}"
            )
    else:
        st.caption("No other office.")


def render_application_tab(
    conn: sqlite3.Connection,
    firm_id: int,
) -> None:
    """Show each existing application, its save form, and activity log."""
    applications = list_applications(conn, firm_id)
    if not applications:
        st.info("No application yet.")

    for application in applications:
        application_id = application["id"]
        with st.container(border=True):
            st.markdown(
                f"**Application #{application_id} - "
                f"{application['stage']}**"
            )
            with st.form(
                key=f"save_app_{application_id}",
                clear_on_submit=False,
                border=True,
            ):
                stage_index = APPLICATION_STAGES.index(application["stage"])
                new_stage = st.selectbox(
                    "Stage of this application",
                    APPLICATION_STAGES,
                    index=stage_index,
                    key=f"stage_{application_id}",
                )
                change_date = st.date_input(
                    "Date of the change",
                    value=date.today(),
                    format="YYYY-MM-DD",
                    help=(
                        "Written in the log when you change the stage. "
                        "Also used as the submitted date the first time "
                        "you set Applied."
                    ),
                    key=f"change_date_{application_id}",
                )
                next_action = st.text_input(
                    "Next action (what to do)",
                    value=application["next_action"] or "",
                    key=f"next_action_{application_id}",
                )
                stored_next_action_date = application["next_action_date"]
                picker_value = None
                if stored_next_action_date is not None:
                    try:
                        picker_value = date.fromisoformat(
                            stored_next_action_date
                        )
                    except (TypeError, ValueError):
                        st.warning(
                            f"Stored next action date "
                            f"'{stored_next_action_date}' is not a valid date; "
                            "saving here replaces it."
                        )
                next_action_date = st.date_input(
                    "Next action date",
                    value=picker_value,
                    format="YYYY-MM-DD",
                    key=f"next_action_date_{application_id}",
                )
                clear_next_action_date = st.checkbox(
                    "Clear the next action date",
                    value=False,
                    help="Tick and press Save to remove the date.",
                    key=f"clear_next_action_date_{application_id}",
                )
                save_submitted = st.form_submit_button("Save application")

            if save_submitted:
                try:
                    save_application(
                        conn,
                        application_id,
                        stage=new_stage,
                        on_date=change_date,
                        next_action=next_action,
                        next_action_date=(
                            None
                            if clear_next_action_date
                            else next_action_date
                        ),
                        notes=application["notes"],
                    )
                except (ValueError, LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.rerun()

            if application["notes"] and application["notes"].strip():
                st.markdown("**Earlier notes**")
                st.text(application["notes"])
                st.caption(
                    "Read-only. Write new notes as log entries below."
                )

            activities = list_activities(conn, application_id)
            st.markdown("**Activity log**")
            st.caption(
                "Dated history. Every stage change is added automatically. "
                "Entries cannot be edited."
            )
            if activities:
                activity_rows = [
                    {
                        "Date": activity["date"],
                        "Type": activity["type"],
                        "Notes": activity["notes"],
                    }
                    for activity in activities
                ]
                st.dataframe(
                    activity_rows,
                    hide_index=True,
                    column_order=["Date", "Type", "Notes"],
                )
            else:
                st.caption("No activity yet.")

            with st.form(
                key=f"note_{application_id}",
                clear_on_submit=True,
                border=True,
            ):
                note_text = st.text_input(
                    "New log entry",
                    key=f"new_log_entry_{application_id}",
                )
                note_submitted = st.form_submit_button("Add to log")

            if note_submitted:
                try:
                    add_note(
                        conn,
                        application_id,
                        note_text,
                        on_date=date.today(),
                    )
                except (ValueError, LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.rerun()


def render_monitoring_tab(
    conn: sqlite3.Connection,
    firm_id: int,
    detail: dict,
) -> None:
    """Show monitoring settings, manual or automatic check controls, and log."""
    check_msg_key = f"check_msg_{firm_id}"
    check_message = st.session_state.pop(check_msg_key, None)
    if check_message is not None:
        kind, text = check_message
        if kind == "success":
            st.success(text)
        else:
            st.error(text)

    last_successful_check = detail["last_successful_check"]
    last_check_status = detail["last_check_status"] or "-"
    st.write(
        "Last successful check: "
        f"{last_successful_check or 'never'} "
        f"(status: {last_check_status})"
    )
    with st.form(
        key=f"manual_check_{firm_id}",
        clear_on_submit=False,
        border=True,
    ):
        manual_check_submitted = st.form_submit_button(
            "I checked this page today"
        )

    if manual_check_submitted:
        try:
            record_manual_check(
                conn,
                firm_id,
                datetime.now().replace(microsecond=0).isoformat(),
            )
        except (ValueError, LookupError, sqlite3.Error) as error:
            st.error(str(error))
        else:
            st.rerun()

    st.caption(
        "Records that YOU looked at the saved link. "
        "It does not change any opportunity."
    )

    if detail["monitoring"] != "automated":
        st.write("Monitoring status: Manual")
        with st.expander("Enable automatic checks (advanced)"):
            st.warning(
                "Only for sites whose terms of use you have READ and that "
                "do not forbid automated access. A check makes about 8 "
                "requests, one per second, only when you click Check now."
            )
            with st.form(
                key=f"enable_monitoring_{firm_id}",
                clear_on_submit=False,
                border=True,
            ):
                prefilled_list_url = (
                    detail["careers_url"]
                    if detail["source_type"] != "search_link"
                    else ""
                )
                list_url = st.text_input(
                    "List page address",
                    value=prefilled_list_url or "",
                )
                api_url_template = st.text_input(
                    "API address template (must contain {page})"
                )
                terms_url = st.text_input(
                    "Terms of use page you read (address)"
                )
                terms_choices = {
                    "Silent: no mention of automated access": "silent",
                    "Permission granted in writing": "permission_granted",
                    "Forbids automated access": "forbids",
                }
                terms_choice = st.selectbox(
                    "What did the terms say?",
                    list(terms_choices),
                )
                terms_reviewed_on = st.date_input(
                    "Date you read them",
                    value=date.today(),
                    format="YYYY-MM-DD",
                )
                terms_note = st.text_area(
                    "Your note (what you read, in your own words)"
                )
                enable_submitted = st.form_submit_button(
                    "Enable automatic checks"
                )

            if enable_submitted:
                try:
                    set_firm_monitoring(
                        conn,
                        firm_id,
                        adapter=ADAPTER_NAME,
                        list_url=list_url,
                        api_url_template=api_url_template,
                        terms_url=terms_url,
                        terms_reading=terms_choices[terms_choice],
                        terms_reviewed_on=terms_reviewed_on,
                        terms_note=terms_note or None,
                    )
                except (ValueError, LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.rerun()
    else:
        try:
            monitoring_config = load_monitoring_config(
                detail["source_config"]
            )
        except ValueError as error:
            st.warning(f"Monitoring configuration is unreadable: {error}")
            with st.form(
                key=f"disable_monitoring_{firm_id}",
                clear_on_submit=False,
                border=True,
            ):
                disable_submitted = st.form_submit_button(
                    "Disable automatic checks"
                )
            if disable_submitted:
                try:
                    disable_firm_monitoring(conn, firm_id)
                except (LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.rerun()
        else:
            terms = monitoring_config["terms"]
            terms_url = terms["url"]
            st.markdown(
                "Automatic checks: enabled. "
                f"Terms reviewed on {terms['reviewed_on']} "
                f"({terms['reading']}). "
                f"[Terms of use]({terms_url})"
            )
            st.caption(
                f"Cooldown: at least {MIN_MINUTES_BETWEEN_CHECKS} minutes "
                "between automatic checks. A check makes about 8 requests, "
                "one per second."
            )
            with st.form(
                key=f"run_check_{firm_id}",
                clear_on_submit=False,
                border=True,
            ):
                run_submitted = st.form_submit_button(
                    "Check now (automatic)"
                )

            if not os.environ.get("TRACKER_CONTACT", "").strip():
                st.caption(
                    "Set the TRACKER_CONTACT environment variable before "
                    "starting the app to run automatic checks."
                )

            if run_submitted:
                try:
                    with st.spinner("Checking..."):
                        check_result = run_check(conn, firm_id)
                except (ValueError, LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    newest_checks = list_checks(
                        conn,
                        firm_id,
                        limit=1,
                    )
                    newest = newest_checks[0] if newest_checks else None
                    status = check_result["status"]
                    if status in ("ok", "empty"):
                        text = (
                            f"Check {status}: "
                            f"{check_result['new']} new, "
                            f"{check_result['changed']} changed, "
                            f"{check_result['unchanged']} unchanged, "
                            f"{check_result['missing']} missing, "
                            f"{check_result['closed']} closed, "
                            f"{check_result['reopened']} reopened "
                            f"({check_result['requests']} requests)."
                        )
                        st.session_state[check_msg_key] = ("success", text)
                    elif status in ("failed", "blocked"):
                        error_text = (
                            newest["error"]
                            if newest is not None and newest["error"]
                            else "unknown error"
                        )
                        text = (
                            f"Check {status}: {error_text}. "
                            "Nothing was changed in your opportunities."
                        )
                        st.session_state[check_msg_key] = ("error", text)
                    st.rerun()

            with st.form(
                key=f"disable_monitoring_{firm_id}",
                clear_on_submit=False,
                border=True,
            ):
                disable_submitted = st.form_submit_button(
                    "Disable automatic checks"
                )
            if disable_submitted:
                try:
                    disable_firm_monitoring(conn, firm_id)
                except (LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.rerun()

    st.markdown("**Check log**")
    checks = list_checks(conn, firm_id)
    if checks:
        check_rows = [
            {
                "Finished": check["finished_at"],
                "Result": check["result"],
                "Results": check["n_results"],
                "HTTP": check["http_status"],
                "Error": check["error"],
                "Evidence": check["evidence_snippet"],
            }
            for check in checks
        ]
        st.dataframe(
            check_rows,
            hide_index=True,
            column_order=[
                "Finished",
                "Result",
                "Results",
                "HTTP",
                "Error",
                "Evidence",
            ],
        )
    else:
        st.caption("No check yet.")


def render_opportunities_tab(
    conn: sqlite3.Connection,
    firm_id: int,
) -> None:
    """Show tracked opportunities and the existing edit actions."""
    opportunities = list_opportunities(conn, firm_id)
    opportunity_action_key = f"opportunity_action_{firm_id}"
    opportunity_action_message = st.session_state.pop(
        opportunity_action_key,
        None,
    )
    if opportunity_action_message is not None:
        kind, text = opportunity_action_message
        if kind == "success":
            st.success(text)
        else:
            st.error(text)

    show_closed = st.checkbox(
        "Show dismissed and closed opportunities",
        value=False,
        key=f"show_closed_{firm_id}",
    )
    visible_opportunities = (
        opportunities
        if show_closed
        else [
            opportunity
            for opportunity in opportunities
            if opportunity["state"] not in ("Closed", "No match")
        ]
    )
    hidden_count = len(opportunities) - len(visible_opportunities)
    if hidden_count:
        st.caption(f"{hidden_count} hidden (closed or no match).")

    word_text = st.text_input(
        "Words to look for in the title or description "
        "(separated by commas, any of them)",
        key=f"opportunity_words_{firm_id}",
    )
    words = parse_words(word_text)
    matching_opportunities, non_matching_opportunities = split_by_words(
        visible_opportunities,
        words,
    )
    show_mode = st.radio(
        "Show",
        ("All", "Matching the words", "Not matching the words"),
        index=0,
        horizontal=True,
        key=f"opportunity_show_{firm_id}",
    )
    if show_mode == "Matching the words":
        shown_opportunities = matching_opportunities
    elif show_mode == "Not matching the words":
        shown_opportunities = non_matching_opportunities
    else:
        shown_opportunities = visible_opportunities
    st.caption(
        f"Showing {len(shown_opportunities)} of "
        f"{len(opportunities)} opportunities."
    )

    opportunity_labels = {
        opportunity["id"]: (
            f"{opportunity['title'] or ''} - "
            f"{opportunity['state']} (#{opportunity['id']})"
        )
        for opportunity in shown_opportunities
    }
    st.markdown("**Change the state of several opportunities**")
    with st.form(
        key=f"change_opportunity_states_{firm_id}",
        clear_on_submit=False,
        border=True,
    ):
        selected_opportunity_ids = st.multiselect(
            "Opportunities",
            options=list(opportunity_labels),
            format_func=opportunity_labels.__getitem__,
            key=f"selected_opportunities_{firm_id}",
        )
        new_state = st.selectbox(
            "New state",
            OPPORTUNITY_STATES,
            key=f"bulk_opportunity_state_{firm_id}",
        )
        apply_selected = st.form_submit_button(
            "Apply to selected",
            key=f"apply_opportunity_state_{firm_id}",
        )

    if apply_selected:
        if not selected_opportunity_ids:
            st.warning("Select at least one opportunity.")
        else:
            try:
                changed = set_opportunities_state(
                    conn,
                    selected_opportunity_ids,
                    new_state,
                )
            except Exception as error:
                st.error(str(error))
            else:
                st.session_state[opportunity_action_key] = (
                    "success",
                    f"{changed} opportunities changed.",
                )
                st.rerun()

    dismiss_ids = review_ids_to_dismiss(opportunities, words)
    dismiss_count = len(dismiss_ids)
    st.write(
        f"{dismiss_count} 'Needs review' opportunities do not "
        "match the words."
    )
    confirm_dismiss = st.checkbox(
        "I understand this sets them to 'No match'",
        key=f"confirm_dismiss_opportunities_{firm_id}",
    )
    dismiss_submitted = st.button(
        "Set the non-matching 'Needs review' opportunities to "
        "'No match'",
        disabled=dismiss_count == 0 or not confirm_dismiss,
        key=f"dismiss_opportunities_{firm_id}",
    )
    if dismiss_submitted:
        try:
            changed = set_opportunities_state(
                conn,
                dismiss_ids,
                "No match",
            )
        except Exception as error:
            st.error(str(error))
        else:
            st.session_state[opportunity_action_key] = (
                "success",
                f"{changed} opportunities changed.",
            )
            st.rerun()

    if shown_opportunities:
        opportunity_rows = [
            {
                "Title": opportunity["title"],
                "Link": opportunity["url"],
                "Location": opportunity["location"],
                "Deadline": opportunity["deadline"],
                "State": opportunity["state"],
                "Source": (
                    "Manual" if opportunity["is_manual"] else "Automatic"
                ),
                "Last seen": opportunity["last_seen"],
                "Missing count": opportunity["missing_count"],
            }
            for opportunity in shown_opportunities
        ]
        st.dataframe(
            opportunity_rows,
            hide_index=True,
            column_order=[
                "Title",
                "Link",
                "Location",
                "Deadline",
                "State",
                "Source",
                "Last seen",
                "Missing count",
            ],
            column_config={
                "Link": st.column_config.LinkColumn(
                    "Link",
                    display_text="Open",
                ),
            },
        )
    elif opportunities:
        st.info("No visible opportunities with this filter.")
    else:
        st.info(
            "No opportunities tracked yet. "
            "Monitoring is manual for now: use the saved link."
        )

    with st.expander("Add an opportunity"):
        with st.form(
            key=f"add_opp_{firm_id}",
            clear_on_submit=False,
            border=True,
        ):
            add_title = st.text_input("Title")
            add_url = st.text_input("Link (https://...)")
            add_location = st.text_input("Location")
            add_deadline = st.date_input(
                "Deadline",
                value=None,
                format="YYYY-MM-DD",
                help="Leave empty if unknown.",
            )
            add_state = st.selectbox(
                "State",
                OPPORTUNITY_STATES,
                index=OPPORTUNITY_STATES.index("Open"),
            )
            add_notes = st.text_area("Notes")
            add_opportunity_submitted = st.form_submit_button(
                "Add opportunity"
            )

        if add_opportunity_submitted:
            try:
                add_manual_opportunity(
                    conn,
                    firm_id,
                    add_title,
                    url=add_url,
                    location=add_location,
                    deadline=add_deadline,
                    notes=add_notes,
                    state=add_state,
                    on_date=date.today(),
                )
            except (ValueError, LookupError, sqlite3.Error) as error:
                st.error(str(error))
            else:
                st.rerun()

    for opportunity in opportunities:
        if not opportunity["is_manual"]:
            continue
        with st.expander(f"Edit: {opportunity['title']}"):
            stored_deadline = opportunity["deadline"]
            picker_value = None
            if stored_deadline is not None:
                try:
                    picker_value = date.fromisoformat(stored_deadline)
                except (TypeError, ValueError):
                    st.warning(
                        f"Stored deadline '{stored_deadline}' "
                        "is not a valid date; saving here replaces it."
                    )

            with st.form(
                key=f"edit_opp_{opportunity['id']}",
                clear_on_submit=False,
                border=True,
            ):
                edit_title = st.text_input(
                    "Title",
                    value=opportunity["title"] or "",
                )
                edit_url = st.text_input(
                    "Link (https://...)",
                    value=opportunity["url"] or "",
                )
                edit_location = st.text_input(
                    "Location",
                    value=opportunity["location"] or "",
                )
                edit_deadline = st.date_input(
                    "Deadline",
                    value=picker_value,
                    format="YYYY-MM-DD",
                    help="Leave empty if unknown.",
                )
                clear_deadline = st.checkbox(
                    "Clear the deadline",
                    value=False,
                )
                edit_state = st.selectbox(
                    "State",
                    OPPORTUNITY_STATES,
                    index=OPPORTUNITY_STATES.index(
                        opportunity["state"]
                    ),
                )
                edit_notes = st.text_area(
                    "Notes",
                    value=opportunity["description_text"] or "",
                )
                edit_submitted = st.form_submit_button(
                    "Save opportunity"
                )

            if edit_submitted:
                try:
                    update_manual_opportunity(
                        conn,
                        opportunity["id"],
                        title=edit_title,
                        url=edit_url,
                        location=edit_location,
                        deadline=None if clear_deadline else edit_deadline,
                        notes=edit_notes,
                        state=edit_state,
                    )
                except (ValueError, LookupError, sqlite3.Error) as error:
                    st.error(str(error))
                else:
                    st.rerun()

            with st.form(
                key=f"del_opp_{opportunity['id']}",
                clear_on_submit=False,
                border=True,
            ):
                confirm_delete = st.checkbox(
                    "Yes, delete this opportunity",
                    value=False,
                )
                delete_submitted = st.form_submit_button(
                    "Delete opportunity"
                )

            if delete_submitted:
                if not confirm_delete:
                    st.error("Tick the box to confirm.")
                else:
                    try:
                        delete_manual_opportunity(
                            conn,
                            opportunity["id"],
                        )
                    except (ValueError, LookupError, sqlite3.Error) as error:
                        st.error(str(error))
                    else:
                        st.rerun()
