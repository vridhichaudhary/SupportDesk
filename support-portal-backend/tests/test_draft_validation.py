import pytest

from src.services.draft_validation import validate_draft_reply


@pytest.mark.parametrize(
    "reference",
    ["[0]", "[-1]", "[+1]", "[ 1 ]", "[01]", "[1,2]", "[1-2]", "[99]", "[" + "9" * 5000 + "]"],
)
def test_invalid_reference_is_rejected_even_alongside_a_valid_one(reference):
    refs, reason = validate_draft_reply("A valid reference [1]. Another claim " + reference, 2)
    assert refs == [] and reason == "invalid_citations"


def test_repeated_and_out_of_order_references_preserve_original_source_numbers():
    assert validate_draft_reply("Read [3], then [1] and [3].", 3) == ([1, 3], None)


@pytest.mark.parametrize("reply", [None, "", "  ", 42, "x" * 12001])
def test_missing_or_oversized_reply_cannot_be_a_verified_draft(reply):
    assert validate_draft_reply(reply, 1) == ([], "invalid_response")


def test_model_escalation_does_not_gain_evidence_from_a_citation():
    assert validate_draft_reply("I recommend escalating this issue [1].", 1) == (
        [],
        "model_escalation",
    )
