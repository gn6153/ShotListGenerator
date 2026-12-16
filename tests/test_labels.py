from shotlist_generator.labels import classify


def test_normal_keeps_leading_zero():
    label = classify("0110")
    assert (label.kind, label.number, label.needs_review) == ("normal", "0110", False)


def test_annotated_merged_other_none():
    assert classify("0110(회상)").kind == "annotated"
    assert classify("0110(회상)").note == "회상"
    assert classify("1270/1280").kind == "merged"
    assert classify("bank").kind == "other"
    assert classify("  ").kind == "none"
    assert all(classify(t).needs_review for t in ("0110(회상)", "1270/1280", "bank", ""))


def test_not_four_digits_is_not_normal():
    assert classify("011").kind == "other"
    assert classify("01100").kind == "other"
