import pandas as pd

from agent.pii import mask_dataframe, scrub_text

BLOCKED = {"email", "phone", "street_address", "latitude", "longitude"}


def test_blocked_columns_are_dropped_with_note():
    df = pd.DataFrame({"id": [1], "email": ["ann@x.com"], "total": [9.5]})
    out, notes = mask_dataframe(df, BLOCKED)
    assert list(out.columns) == ["id", "total"]
    assert any("email" in n for n in notes)


def test_email_values_in_free_text_cells_are_masked():
    df = pd.DataFrame({"note": ["contact ann@example.com asap"], "id": [1]})
    out, notes = mask_dataframe(df, BLOCKED)
    assert "ann@example.com" not in out.at[0, "note"]
    assert "a***@***" in out.at[0, "note"]


def test_scrub_text_masks_emails_and_phones():
    text = "Reach Bob at bob.smith@corp.io or +1 (415) 555-0134 today."
    clean, hits = scrub_text(text)
    assert hits == 2
    assert "bob.smith@corp.io" not in clean
    assert "b***@***" in clean
    assert "0134" in clean and "415" not in clean


def test_scrub_text_clean_input_untouched():
    text = "Revenue rose 12% to $1,234,567 across 890 orders."
    clean, hits = scrub_text(text)
    assert hits == 0
    assert clean == text
