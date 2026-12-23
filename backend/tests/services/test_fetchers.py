from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app.core.config import Settings
from app.services.fetchers.base import FetchError, RawArticle
from app.services.fetchers.extract import complete_article, page_date
from app.services.fetchers.http import PoliteClient
from app.services.fetchers.rss import RSSFetcher, parse_feed
from app.services.fetchers.urls import is_public_http_url, strip_tracking, url_hash
from app.services.ingest import select_recent

NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)
FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>
<item><title>Cup &amp;amp; final</title><link>https://example.com/a?utm_source=rss&amp;id=1</link>
<description>&lt;p&gt;First.&lt;/p&gt;&lt;script&gt;bad()&lt;/script&gt;&lt;p&gt;Second.&lt;/p&gt;</description>
<pubDate>Fri, 18 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>From the future</title><link>https://example.com/b</link>
<pubDate>Fri, 18 Dec 2099 10:00:00 GMT</pubDate></item>
<item><title>Internal</title><link>http://localhost/admin</link></item>
<item><title></title><link>https://example.com/untitled</link></item>
</channel></rss>"""


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[PoliteClient]:
    async with PoliteClient(settings) as polite:
        yield polite


@pytest.mark.parametrize(
    "variant",
    [
        "http://www.Example.com/story/",
        "https://example.com/story?utm_source=x&fbclid=y",
        "https://example.com/story?at_medium=RSS#comments",
        "https://example.com:443//story",
    ],
)
def test_variants_of_a_url_share_one_hash(variant: str) -> None:
    assert url_hash(variant) == url_hash("https://example.com/story")


def test_meaningful_query_parameters_matter() -> None:
    assert url_hash("https://e.com/?id=1&p=2") == url_hash("https://e.com/?p=2&id=1")
    assert url_hash("https://e.com/?id=1") != url_hash("https://e.com/?id=2")
    assert strip_tracking("https://e.com/a/?id=1&utm_medium=x") == "https://e.com/a/?id=1"


@pytest.mark.parametrize(
    ("url", "public"),
    [
        ("https://example.com/a", True),
        ("ftp://example.com/a", False),
        ("javascript:alert(1)", False),
        ("http://localhost:8000", False),
        ("http://127.0.0.1/", False),
        ("http://169.254.169.254/latest", False),
        ("http://[::1]/", False),
        ("http://[broken", False),
        ("", False),
    ],
)
def test_is_public_http_url(url: str, public: bool) -> None:
    assert is_public_http_url(url) is public


def test_parse_feed() -> None:
    first, future = parse_feed(FEED, NOW)
    assert first.url == "https://example.com/a?id=1"
    assert first.title == "Cup & final"
    assert first.text == "First.\nSecond."
    assert first.published_at == datetime(2026, 12, 18, 10, tzinfo=UTC)
    assert future.published_at == NOW


def test_parse_feed_rejects_html_but_accepts_an_empty_feed() -> None:
    with pytest.raises(FetchError):
        parse_feed(b"<!doctype html><html><body>Not found</body></html>", NOW)
    assert parse_feed(b'<rss version="2.0"><channel><title>T</title></channel></rss>', NOW) == []


@respx.mock
async def test_rss_fetcher_ignores_the_content_type(client: PoliteClient) -> None:
    route = respx.get("https://example.com/feed").respond(
        content=FEED, headers={"content-type": "text/html"}
    )
    assert len(await RSSFetcher(client).fetch("https://example.com/feed")) == 2
    assert route.calls.last.request.headers["user-agent"].startswith("NewsAgent/")


@respx.mock
async def test_client_errors_become_fetch_errors(settings: Settings) -> None:
    respx.get("https://example.com/500").respond(500)
    respx.get("https://example.com/slow").mock(side_effect=httpx.ReadTimeout("slow"))
    respx.get("https://example.com/big").respond(content=b"x" * 200)
    small = settings.model_copy(update={"fetch_max_bytes": 100})
    async with PoliteClient(small) as client:
        for path in ("500", "slow", "big"):
            with pytest.raises(FetchError):
                await client.get(f"https://example.com/{path}")


PAGE = "<html><body><article>" + "<p>A full paragraph about the match.</p>" * 40 + "</article>"
LONG = "word " * 300


def raw(text: str, reliable: bool = True) -> RawArticle:
    return RawArticle(
        url="https://example.com/a",
        title="T",
        text=text,
        published_at=NOW,
        date_is_reliable=reliable,
    )


@respx.mock
async def test_short_text_is_replaced_by_the_page_text(client: PoliteClient) -> None:
    respx.get("https://example.com/robots.txt").respond(404)
    respx.get("https://example.com/a").respond(html=PAGE)
    assert "full paragraph" in (await complete_article(client, raw("Snippet"))).text


@respx.mock
async def test_a_complete_item_needs_no_request(client: PoliteClient) -> None:
    assert await complete_article(client, raw(LONG)) == raw(LONG)
    assert not respx.calls


@respx.mock
async def test_unreliable_date_comes_from_the_page(client: PoliteClient) -> None:
    respx.get("https://example.com/robots.txt").respond(404)
    respx.get("https://example.com/a").respond(
        html=PAGE + '<script>{"datePublished":"2026-12-16T17:31:02Z"}</script>'
    )
    done = await complete_article(client, raw(LONG, reliable=False))
    assert done.published_at == datetime(2026, 12, 16, 17, 31, 2, tzinfo=UTC)
    assert done.text == LONG


@respx.mock
async def test_feed_item_is_kept_when_the_page_is_unavailable(client: PoliteClient) -> None:
    respx.get("https://example.com/robots.txt").respond(404)
    respx.get("https://example.com/a").respond(403)
    done = await complete_article(client, raw("Snip\x00pet", reliable=False))
    assert (done.text, done.published_at) == ("Snippet", NOW)


@respx.mock
async def test_robots_txt_is_respected(client: PoliteClient) -> None:
    respx.get("https://example.com/robots.txt").respond(text="User-agent: *\nDisallow: /a")
    page = respx.get("https://example.com/a").respond(html=PAGE)
    assert (await complete_article(client, raw("Snippet"))).text == "Snippet"
    assert not page.called


@pytest.mark.parametrize(
    ("path", "html", "expected"),
    [
        ("/a", '"datePublished": "2026-12-16T10:00:00+05:45"', datetime(2026, 12, 16, 4, 15)),
        ("/2026/12/16/a", '"datePublished": "2026-12-16T10:00:00"', datetime(2026, 12, 16, 10)),
        ("/2026/12/16/a", '"datePublished": "2015-02-05T08:00:00"', datetime(2026, 12, 16, 12)),
        (
            "/a",
            '<meta property="article:published_time" content="2026-12-16T10:00:00Z">',
            datetime(2026, 12, 16, 10),
        ),
        ("/national/2026/12/16/a", "", datetime(2026, 12, 16, 12)),
        ("/2026/13/45/a", "", None),
        ("/a", "<p>Founded on 5 February 2015</p>", None),
    ],
)
def test_page_date(path: str, html: str, expected: datetime | None) -> None:
    found = page_date(f"https://example.com{path}", html)
    assert found == (expected and expected.replace(tzinfo=UTC))


def test_missing_and_shared_feed_dates_are_unreliable() -> None:
    def feed(*dates: str) -> bytes:
        items = "".join(
            f"<item><title>T{n}</title><link>https://e.com/{n}</link>{date}</item>"
            for n, date in enumerate(dates)
        )
        return f'<rss version="2.0"><channel><title>T</title>{items}</channel></rss>'.encode()

    same = "<pubDate>Fri, 18 Dec 2026 10:00:00 GMT</pubDate>"
    other = "<pubDate>Fri, 18 Dec 2026 11:00:00 GMT</pubDate>"
    assert [a.date_is_reliable for a in parse_feed(feed(same, other, ""), NOW)] == [
        True,
        True,
        False,
    ]
    assert not any(a.date_is_reliable for a in parse_feed(feed(*[same] * 5), NOW))


def test_select_recent_drops_old_and_duplicate_items(settings: Settings) -> None:
    now = datetime.now(UTC)

    def item(url: str, age_days: int) -> RawArticle:
        return RawArticle(url=url, title="T", text="", published_at=now - timedelta(days=age_days))

    items = [
        item("https://e.com/old", 30),
        item("https://e.com/2", 2),
        item("https://e.com/1", 1),
        item("https://e.com/1?utm_source=x", 1),
    ]
    selected = [i.url for i in select_recent(items, settings).values()]
    assert selected == ["https://e.com/1", "https://e.com/2"]
