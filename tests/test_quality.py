from app.services.quality import reject_reason

PARAGRAPH = (
    "Wind turbines convert the kinetic energy of the wind into electricity "
    "using a rotor, a gearbox and a generator."
)


def test_title_only_chunk_is_rejected():
    assert reject_reason("IMPORTANT FACTORS AFFECTING \nWIND ENERGY OUTPUT") == "too short"


def test_normal_paragraph_is_kept():
    assert reject_reason(PARAGRAPH) is None


def test_digit_and_symbol_soup_is_rejected():
    soup = "12.5 33.1 | 7.7 --- 9.0 ## 4.4 == 1.2 +++ 8.8 // 5.5 &&& 6.6 *** 3.3"
    assert reject_reason(soup, min_chars=10) == "mostly symbols or digits"


def test_whitespace_only_text_is_empty():
    assert reject_reason("   \n\t  ", min_chars=0) == "empty"


def test_thresholds_are_configurable():
    assert reject_reason("short title", min_chars=5) is None
    assert reject_reason("abc 123 456 789 0000", min_chars=5, min_alpha_ratio=0.5) == (
        "mostly symbols or digits"
    )
    assert reject_reason("abc 123 456 789 0000", min_chars=5, min_alpha_ratio=0.1) is None


def test_short_document_fails_with_clear_error(client, make_user):
    h = make_user()
    r = client.post(
        "/documents",
        headers=h,
        files={"file": ("title.txt", b"Wind Energy", "text/plain")},
    )
    doc = client.get(f"/documents/{r.json()['id']}", headers=h).json()
    assert doc["status"] == "failed"
    assert "No extractable text" in doc["error"]