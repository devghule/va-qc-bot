import pytest

from qc.db import clean_url

URL = "postgresql://u:p@host:5432/db"


@pytest.mark.parametrize("raw", [URL, f"DATABASE_URL={URL}", f'DATABASE_URL="{URL}"', f'  "{URL}"  ', f"'{URL}'"])
def test_clean_url_accepts_common_paste_mistakes(raw):
    assert clean_url(raw) == URL
