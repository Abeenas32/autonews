import httpx
import pytest
import respx

from app.services.telegram import Telegram, TelegramError, link, pack

URL = "https://api.telegram.org/botSECRET/sendMessage"


async def send() -> None:
    async with httpx.AsyncClient() as client:
        await Telegram("SECRET", "42", client, backoff_seconds=0).send("hi")


def test_pack_keeps_blocks_whole() -> None:
    assert pack(["aa", "bb", "cc"], limit=6) == ["aa\n\nbb", "cc"]
    with pytest.raises(ValueError, match="does not fit"):
        pack(["a" * 7], limit=6)


def test_link_escapes() -> None:
    assert link('https://x.com/?a=1&b="', "<b>") == (
        '<a href="https://x.com/?a=1&amp;b=&quot;">&lt;b&gt;</a>'
    )


@respx.mock
async def test_waits_when_rate_limited() -> None:
    limited = httpx.Response(429, json={"parameters": {"retry_after": 0}})
    route = respx.post(URL).mock(side_effect=[limited, httpx.Response(200)])
    await send()
    assert route.call_count == 2


@respx.mock
@pytest.mark.parametrize(
    ("reply", "calls"),
    [
        (httpx.Response(400, json={"description": "chat not found"}), 1),
        (httpx.Response(502, text="bad gateway"), 3),
        (httpx.ConnectError(f"failed: {URL}"), 3),
    ],
)
async def test_errors_never_show_the_token(reply: httpx.Response | Exception, calls: int) -> None:
    route = respx.post(URL).mock(side_effect=[reply] * 3)
    with pytest.raises(TelegramError) as caught:
        await send()
    assert "SECRET" not in str(caught.value)
    assert route.call_count == calls
