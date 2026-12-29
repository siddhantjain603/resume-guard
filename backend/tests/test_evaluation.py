

def test_date_format_alone_is_not_scored_as_wrong():
    from backend.app.evaluation.metrics import _month

    assert _month("2022-03") == "2022-03"
    assert _month("Mar 2022") == "2022-03"
    assert _month("March 2022") == "2022-03"
    assert _month("03/2022") == "2022-03"
    assert _month(None) is None
    assert _month("Present") == "present"
