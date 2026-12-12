from app.features import build_features, count_available


def test_bmi_computed_from_weight_height():
    f = build_features({"29463-7": 82, "8302-2": 170})
    assert f["bmi"] == 28.37            # 82 / 1.7²


def test_bmi_code_takes_precedence():
    assert build_features({"39156-5": 30.0, "29463-7": 82, "8302-2": 170})["bmi"] == 30.0


def test_missing_and_implausible_become_none():
    f = build_features({"1558-6": 5000, "4548-4": "abc", "8480-6": 148})
    assert f["fpg"] is None and f["hba1c"] is None and f["sbp"] == 148
    assert count_available(f) == 1


def test_height_without_weight_gives_no_bmi():
    assert build_features({"8302-2": 170})["bmi"] is None