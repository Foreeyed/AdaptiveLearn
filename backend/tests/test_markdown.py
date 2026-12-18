import pytest

from app.core.markdown import external, markdown


@pytest.mark.parametrize(
    "value",
    [
        "[x](data:text/html,test)",
        "![alt](https://example.org)",
        "<b>x</b>",
        "[x][1]\n\n[1]: javascript:bad",
    ],
)
def test_unsafe_markup(value):
    with pytest.raises(ValueError):
        markdown(value)


@pytest.mark.parametrize(
    "value", ["//example.org", "https://user:pass@example.org", "https://a.org/ x"]
)
def test_unsafe_url(value):
    with pytest.raises(ValueError):
        external(value)


def test_code_and_links():
    text = "\x60<script>\x60 и [ссылка](https://example.org)"
    assert markdown(text) == text
