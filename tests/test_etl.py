import os
import time

from profit_bi.services import etl
from profit_bi.services.etl import parse_number


def test_cleanup_expired_uploads_removes_only_old_files(tmp_path, monkeypatch):
    monkeypatch.setattr(etl, "TMP_DIR", tmp_path)
    old_file = tmp_path / "old.json"
    new_file = tmp_path / "new.json"
    old_file.write_text("{}", encoding="utf-8")
    new_file.write_text("{}", encoding="utf-8")

    old_timestamp = time.time() - 2 * 3600
    os.utime(old_file, (old_timestamp, old_timestamp))

    removed = etl.cleanup_expired_uploads(max_age_hours=1)

    assert removed == 1
    assert not old_file.exists()
    assert new_file.exists()


def test_parse_number_respects_locale():
    assert parse_number("1.234,56", locale="pt-BR") == 1234.56
    assert parse_number("1,234.56", locale="en-US") == 1234.56
    assert parse_number("12.345", locale="pt-BR") == 12345.0
    assert parse_number("12.345", locale="en-US") == 12.345
