"""Pure tests for stage labels and navigation-origin lookup."""

from tracker.models import APPLICATION_STAGES
from tracker.ui.page_origins import page_source_for_origin
from tracker.ui.stage_markers import STAGE_MARKERS, stage_label


def test_stage_markers_cover_every_application_stage():
    assert set(STAGE_MARKERS) == set(APPLICATION_STAGES)


def test_stage_markers_use_the_decided_colours():
    assert STAGE_MARKERS["Applied"] == "\U0001F7E2"
    assert {
        STAGE_MARKERS["Online assessment"],
        STAGE_MARKERS["Online interview"],
        STAGE_MARKERS["In-person interview"],
    } == {"\U0001F7E1"}
    assert STAGE_MARKERS["Rejected"] == "\U0001F534"
    assert STAGE_MARKERS["Contacted"] == "\U0001F535"
    assert STAGE_MARKERS["Offer"] == "\U0001F7E3"


def test_to_research_has_no_marker():
    assert STAGE_MARKERS["To research"] == ""


def test_stage_label_marks_display_text_without_changing_plain_labels():
    assert stage_label("Applied") == "\U0001F7E2 Applied"
    assert stage_label("To research") == "To research"


def test_stage_label_stringifies_unknown_values():
    assert stage_label("Unknown stage") == "Unknown stage"
    assert stage_label(None) == "None"


def test_page_source_for_origin_maps_only_known_origins():
    assert page_source_for_origin("todo") == "todo_page.py"
    assert page_source_for_origin("monitoring") == "monitoring_page.py"
    assert page_source_for_origin(None) is None
    assert page_source_for_origin("unknown") is None
