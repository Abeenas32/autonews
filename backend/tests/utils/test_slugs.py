import pytest

from app.utils.slugs import slugify


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Cricket", "cricket"),
        ("  Movies & TV ", "movies-tv"),
        ("क्रिकेट", "क्रिकेट"),
        ("C++", "c"),
        ("!!!", ""),
    ],
)
def test_slugify(name: str, slug: str) -> None:
    assert slugify(name) == slug
