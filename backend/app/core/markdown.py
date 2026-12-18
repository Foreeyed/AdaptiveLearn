"""Validate the same CommonMark subset used by the browser. Never fetch URLs."""

from markdown_it import MarkdownIt
from pydantic import HttpUrl, TypeAdapter

_url = TypeAdapter(HttpUrl)
_parser = MarkdownIt("commonmark")
# Parse even unsafe links so that we can reject them rather than store them as text.
_parser.validateLink = lambda _: True


def external(value: str) -> str:
    if (
        not value.lower().startswith(("http://", "https://"))
        or value.split("://", 1)[1].startswith("/")
        or "\\" in value
        or any(c.isspace() or ord(c) < 32 for c in value)
    ):
        raise ValueError("Нужна абсолютная ссылка HTTP или HTTPS.")
    url = _url.validate_python(value)
    if url.username or url.password:
        raise ValueError("Ссылка не должна содержать учётные данные.")
    return value


def markdown(value: str) -> str:
    for block in _parser.parse(value):
        for token in [block, *(block.children or [])]:
            if token.type in {"html_inline", "html_block", "image"}:
                raise ValueError("HTML и изображения не поддерживаются.")
            if token.type == "link_open":
                external(token.attrGet("href") or "")
    return value
