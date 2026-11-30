"""Offline tests for the Firms landing-page helpers."""

import pytest

from tracker.ui.firms_list import (
    COUNTRY_FILTER_KEY,
    FIRM_COLUMNS,
    FILTER_STATE_KEY,
    PRIORITY_FILTER_KEY,
    SEARCH_FILTER_KEY,
    STAGE_FILTER_KEY,
    build_firm_rows,
    clear_filter_state,
    filter_firms,
    firm_id_for_row,
)


def _firm(firm_id, **values):
    """Make one minimal synthetic firm record."""
    return {
        "firm_id": firm_id,
        "name": f"Example Firm {firm_id}",
        "employer_key": f"example-{firm_id}",
        "country": "France",
        "city": "Example City",
        "priority": "P1",
        "stage": "To research",
        "n_applications": 1,
        **values,
    }


def test_filters_by_country():
    firms = [_firm(1), _firm(2, country="Spain")]

    assert [firm["firm_id"] for firm in filter_firms(firms, countries=["Spain"])] == [2]


def test_filters_by_priority():
    firms = [_firm(1), _firm(2, priority="P2")]

    assert [firm["firm_id"] for firm in filter_firms(firms, priorities=["P2"])] == [2]


def test_stage_filter_matches_any_selected_application_stage():
    firms = [_firm(1, stage="Applied"), _firm(2, stage="To research")]
    application_stages = {1: {"To research", "Applied"}, 2: {"To research"}}

    assert [
        firm["firm_id"]
        for firm in filter_firms(
            firms,
            stages=["Contacted", "To research"],
            application_stages_by_firm=application_stages,
        )
    ] == [1, 2]


def test_search_matches_names_and_employer_keys_without_case_or_accents():
    firms = [
        _firm(1, name="École Example"),
        _firm(2, employer_key="creme-example"),
        _firm(3, name="Other Firm"),
    ]

    assert [
        firm["firm_id"]
        for firm in filter_firms(firms, search="ECOLE")
    ] + [
        firm["firm_id"]
        for firm in filter_firms(firms, search="CRÈME")
    ] == [1, 2]


def test_empty_filter_selections_return_all_firms():
    firms = [_firm(1), _firm(2)]

    assert filter_firms(
        firms,
        countries=[],
        priorities=[],
        stages=[],
        search="   ",
    ) == firms


def test_combined_filters_apply_together():
    firms = [
        _firm(1, country="France", priority="P1", name="École Example"),
        _firm(2, country="France", priority="P2", name="École Other"),
        _firm(3, country="Spain", priority="P1", name="École Example"),
    ]

    assert [
        firm["firm_id"]
        for firm in filter_firms(
            firms,
            countries=["France"],
            priorities=["P1"],
            search="ecole",
        )
    ] == [1]


def test_row_builder_has_display_columns_in_order_and_keeps_id_hidden():
    row = build_firm_rows(
        [_firm(7)],
        applications_by_firm={},
        review_counts_by_firm={},
        checks_by_firm={},
    )[0]

    assert tuple(row) == (*FIRM_COLUMNS, "_firm_id")


def test_row_builder_formats_nulls_and_hides_search_links():
    row = build_firm_rows(
        [
            _firm(
                7,
                name=None,
                country=None,
                city=None,
                priority=None,
                stage=None,
                n_applications=0,
                careers_url="https://example.test/search",
                source_type="search_link",
            )
        ],
        applications_by_firm={},
        review_counts_by_firm={},
        checks_by_firm={},
    )[0]

    assert row == {
        "Open": "Open",
        "Firm": "",
        "Location": "",
        "Priority": "",
        "Stage": "",
        "Next action": "",
        "Due": "",
        "Opportunities": "-",
        "Last check": "never",
        "Careers": "",
        "_firm_id": 7,
    }


def test_row_builder_keeps_stage_value_compatible_with_editor_options():
    row = build_firm_rows(
        [_firm(8, n_applications=3)],
        applications_by_firm={},
        review_counts_by_firm={},
        checks_by_firm={},
    )[0]

    assert row["Stage"] == "To research"


def test_clear_filter_state_resets_widgets_and_saved_snapshot():
    state = {
        COUNTRY_FILTER_KEY: ["France"],
        PRIORITY_FILTER_KEY: ["P1"],
        STAGE_FILTER_KEY: ["Applied"],
        SEARCH_FILTER_KEY: "Example",
        FILTER_STATE_KEY: {
            "countries": ["France"],
            "priorities": ["P1"],
            "stages": ["Applied"],
            "search": "Example",
        },
    }

    clear_filter_state(state)

    assert state == {
        COUNTRY_FILTER_KEY: [],
        PRIORITY_FILTER_KEY: [],
        STAGE_FILTER_KEY: [],
        SEARCH_FILTER_KEY: "",
        FILTER_STATE_KEY: {
            "countries": [],
            "priorities": [],
            "stages": [],
            "search": "",
        },
    }


@pytest.mark.parametrize(
    ("review_count", "expected"),
    [(0, "-"), (4, "4 to review")],
)
def test_row_builder_labels_review_opportunities(review_count, expected):
    row = build_firm_rows(
        [_firm(9)],
        applications_by_firm={},
        review_counts_by_firm={9: review_count},
        checks_by_firm={},
    )[0]

    assert row["Opportunities"] == expected


@pytest.mark.parametrize(
    ("source_type", "url", "expected"),
    [
        (
            "careers_page",
            "https://example.test/careers",
            "https://example.test/careers",
        ),
        (
            "direct_posting",
            "https://example.test/posting",
            "https://example.test/posting",
        ),
        ("search_link", "https://example.test/search", ""),
        (None, "https://example.test/search", ""),
    ],
)
def test_row_builder_only_exposes_careers_and_posting_links(
    source_type,
    url,
    expected,
):
    row = build_firm_rows(
        [
            _firm(
                10,
                careers_url=url,
                source_type=source_type,
            )
        ],
        applications_by_firm={},
        review_counts_by_firm={},
        checks_by_firm={},
    )[0]

    assert row["Careers"] == expected


@pytest.mark.parametrize(
    ("country", "city", "expected"),
    [
        ("France", "Lyon", "France · Lyon"),
        ("France", None, "France"),
        (None, "Lyon", "Lyon"),
    ],
)
def test_row_builder_formats_location(country, city, expected):
    row = build_firm_rows(
        [_firm(11, country=country, city=city)],
        applications_by_firm={},
        review_counts_by_firm={},
        checks_by_firm={},
    )[0]

    assert row["Location"] == expected


def test_row_builder_uses_due_text_and_latest_check_date_and_result():
    row = build_firm_rows(
        [_firm(12)],
        applications_by_firm={
            12: {
                "next_action": "Prepare materials",
                "next_action_date": "2026-12-03",
            }
        },
        review_counts_by_firm={},
        checks_by_firm={
            12: {
                "checked_at": "2026-11-29T10:15:00",
                "result": "failed",
            }
        },
    )[0]

    assert (row["Next action"], row["Due"], row["Last check"]) == (
        "Prepare materials",
        "2026-12-03",
        "2026-11-29 · failed",
    )


def test_firm_id_for_row_returns_the_clicked_row_id():
    assert firm_id_for_row([{"_firm_id": 34}], 0) == 34


@pytest.mark.parametrize("position", [-1, 1])
def test_firm_id_for_row_returns_none_outside_the_rows(position):
    assert firm_id_for_row([{"_firm_id": 34}], position) is None


def test_firm_id_for_row_returns_none_for_an_empty_list():
    assert firm_id_for_row([], 0) is None
