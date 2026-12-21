"""Value matching in rows.py, with BNS section lists."""

from pdfexorcist.rows import group_words, is_value, split_values


def test_is_value_rejects_trailing_and_malformed_commas() -> None:
    """A trailing comma is not part of a number."""
    for valid in (
        "0",
        "42",
        "1,234",
        "1,23,456",
        "-12.5",
        "−4",
        "65·3",
        "98%",
        "8,7%",
        "(12.3)",
        "1,234.56",
        "9.20±0.40",
        "75)",
        "1,234)",
        "12.5%)",
    ):
        assert is_value(valid), valid

    for invalid in (
        "75,",
        "66,",
        "67,",
        "1,234,",
        "12,,34",
        ",5",
        "75,.",
        "75,%",
        "75,)",
        "1,234,)",
        "12,,34)",
        ",",
    ):
        assert not is_value(invalid), invalid


def test_bns_section_list_stays_in_label() -> None:
    """BNS section numbers followed by commas stay in the label."""
    cells = [
        (120.0, "Outraging Modesty (u/s 354 IPC / 74, 75, 76, 77, 78 BNS)"),
        (300.0, "220"),
        (340.0, "201"),
        (380.0, "190"),
        (420.0, "164"),
    ]
    label, vals = split_values(cells)
    assert label == "Outraging Modesty (u/s 354 IPC / 74, 75, 76, 77, 78 BNS)"
    assert vals == ["220", "201", "190", "164"]

    words = [
        (50.0, 62.0, 100.0, "74,", 92.0),
        (65.0, 77.0, 100.0, "75,", 92.0),
        (80.0, 92.0, 100.0, "76,", 92.0),
        (95.0, 112.0, 100.0, "BNS)", 92.0),
        (160.0, 178.0, 100.0, "220", 92.0),
    ]
    line = group_words(words)[0]
    assert [t for _, t in line] == ["74, 75, 76, BNS)", "220"]
