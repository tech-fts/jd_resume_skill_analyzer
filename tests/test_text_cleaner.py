import pytest

from app.utils.text_cleaner import clean_text


def test_preserves_section_lines_unicode_and_skill_punctuation():
    assert clean_text("  Résumé\r\n\t C++\t C#  \r\n\r\n\r\nＥＨＲ\x00  ") == "Résumé\nC++ C#\n\nEHR"


def test_idempotent_cleanup():
    text = " Required Skills:\r\n• Solid   Works\r\n"
    assert clean_text(clean_text(text)) == clean_text(text)


def test_non_string_rejected():
    with pytest.raises(TypeError):
        clean_text(None)
