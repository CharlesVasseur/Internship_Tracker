"""Offline tests for pure opportunity word filtering."""

import ast
from pathlib import Path

from tracker.opportunity_filter import (
    matches_words,
    parse_words,
    review_ids_to_dismiss,
    split_by_words,
)


def test_parse_words_splits_commas_and_trims():
    assert parse_words(" actuarial , intern ") == ("actuarial", "intern")


def test_parse_words_drops_empty_items():
    assert parse_words(",,a, ,b,") == ("a", "b")


def test_parse_words_removes_duplicates_and_keeps_order():
    assert parse_words("a, b, A, c, b") == ("a", "b", "c")


def test_parse_words_empty_values():
    assert parse_words(None) == parse_words("") == ()


def test_parse_words_casefolds():
    assert parse_words("ACTUAIRE") == ("actuaire",)


def test_parse_words_ignores_accents():
    assert parse_words("Ingénieur") == ("ingenieur",)


def test_parse_words_keeps_phrases_and_collapses_inner_spaces():
    assert parse_words("data  science") == ("data science",)


def test_matches_words_with_no_words():
    assert matches_words("Example role", None, ()) is True


def test_matches_word_in_title():
    assert matches_words("Example Actuarial Intern", None, ("actuarial",))


def test_matches_word_in_description_only():
    assert matches_words(
        "Example role",
        "Experience with actuarial models",
        ("actuarial",),
    )


def test_does_not_match_title_or_description():
    assert not matches_words("Example role", "General description", ("actuarial",))


def test_matches_substrings():
    assert matches_words(
        "Example Actuarial Intern",
        None,
        ("actuar",),
    )


def test_matches_accented_title_with_unaccented_word():
    assert matches_words("Stage Ingénieur", None, ("ingenieur",))


def test_none_description_is_allowed():
    assert matches_words("Example Actuarial Intern", None, ("actuarial",))


def test_none_title_and_description_do_not_match_nonempty_word():
    assert not matches_words(None, None, ("actuarial",))


def test_split_by_words_partitions_and_keeps_order():
    first = {"title": "Actuarial role", "description_text": None}
    second = {"title": "General role", "description_text": None}
    third = {"title": "Actuarial intern", "description_text": None}

    assert split_by_words([first, second, third], ("actuarial",)) == (
        [first, third],
        [second],
    )


def test_review_ids_to_dismiss_returns_only_nonmatching_needs_review_rows():
    rows = [
        {
            "id": 1,
            "title": "Actuarial role",
            "description_text": None,
            "state": "Needs review",
        },
        {
            "id": 2,
            "title": "General role",
            "description_text": None,
            "state": "Needs review",
        },
    ]

    assert review_ids_to_dismiss(rows, ("actuarial",)) == [2]


def test_review_ids_to_dismiss_excludes_other_states():
    rows = [
        {
            "id": 1,
            "title": "General role",
            "description_text": None,
            "state": "Open",
        },
        {
            "id": 2,
            "title": "General role",
            "description_text": None,
            "state": "Closed",
        },
        {
            "id": 3,
            "title": "General role",
            "description_text": None,
            "state": "No match",
        },
    ]

    assert review_ids_to_dismiss(rows, ("actuarial",)) == []


def test_review_ids_to_dismiss_with_no_words():
    rows = [
        {
            "id": 1,
            "title": "General role",
            "description_text": None,
            "state": "Needs review",
        },
    ]

    assert review_ids_to_dismiss(rows, ()) == []


def test_opportunity_filter_has_no_database_or_streamlit_imports():
    source_path = (
        Path(__file__).parents[1]
        / "src"
        / "tracker"
        / "opportunity_filter.py"
    )
    module = ast.parse(source_path.read_text(encoding="utf-8"))
    imported_modules = {
        node.name.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.Import)
        for node in node.names
    }
    imported_modules.update(
        node.module.split(".")[0]
        for node in ast.walk(module)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    )

    assert not {"sqlite3", "streamlit"} & imported_modules
