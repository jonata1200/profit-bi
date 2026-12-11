from profit_bi.routers.dashboard import _clean_color


def test_clean_color_accepts_valid_hex_values():
    assert _clean_color("#4F46E5", "#000000") == "#4f46e5"
    assert _clean_color("#fff", "#000000") == "#fff"
    assert _clean_color("#12345678", "#000000") == "#12345678"


def test_clean_color_rejects_invalid_values():
    assert _clean_color("#zzzzzz", "#000000") == "#000000"
    assert _clean_color("red", "#000000") == "#000000"
    assert _clean_color("", "#000000") == "#000000"
