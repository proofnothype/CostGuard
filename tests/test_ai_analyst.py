
import json
import pytest

from src.ai_analyst import (
    validate_ai_response
)

from src.evaluate_ai import load_catalog


CATALOG = {

    "global":

        "Global validated savings: GBP 777,600.",

    "claim:C0007":

        "Claim C0007 has zero calculated net saving."

}


def test_valid_response():

    raw = json.dumps({

        "status": "ANSWERED",

        "evidence_ids": ["global"]

    })

    result = validate_ai_response(
        raw, CATALOG
    )

    assert result["status"] == "ANSWERED"

    assert result["answer"] == [
        CATALOG["global"]
    ]


def test_insufficient_evidence():

    raw = json.dumps({

        "status": "INSUFFICIENT_EVIDENCE",

        "evidence_ids": []

    })

    result = validate_ai_response(
        raw, CATALOG
    )

    assert (
        result["status"]
        == "INSUFFICIENT_EVIDENCE"
    )

    assert result["evidence_ids"] == []


@pytest.mark.parametrize("raw", [

    # Non-existent evidence.

    '{"status":"ANSWERED",'
    '"evidence_ids":["claim:C9999"]}',

    # Invented monetary amount.

    '{"status":"ANSWERED",'
    '"evidence_ids":["global"],'
    '"savings":1200000}',

    # Repeated evidence.

    '{"status":"ANSWERED",'
    '"evidence_ids":["global","global"]}',

    # Answer without supporting evidence.

    '{"status":"ANSWERED",'
    '"evidence_ids":[]}',

    # Contradictory response.

    '{"status":"INSUFFICIENT_EVIDENCE",'
    '"evidence_ids":["global"]}',

    # Malformed JSON.

    'This is not a valid JSON response.'

])
def test_reject_invalid_response(raw):

    with pytest.raises(ValueError):

        validate_ai_response(
            raw, CATALOG
        )


def test_actual_financial_evidence():

    catalog = load_catalog()

    assert "£777,600.00" in catalog["global"]

    assert "1,194" in catalog["global"]

    assert "C0003" in catalog["overlap"]

    assert "C0004" in catalog["overlap"]

    assert "GBP 10,320.00" in (
        catalog["claim:C0007"]
    )

    assert "GBP 8,256.00" in (
        catalog["claim:C0007"]
    )

    assert "Calculated net saving: GBP 0.00" in (
        catalog["claim:C0007"]
    )
