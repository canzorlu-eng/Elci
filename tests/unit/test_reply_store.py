"""In-memory staff replies (D11, D21): per request, capped, and gone after the TTL."""

from datetime import UTC, datetime

from backend.schemas.speech import StaffReply
from backend.services.reply_store import ReplyStore

REQUEST = f"req_{'a' * 32}"
OTHER = f"req_{'b' * 32}"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def reply(n: int, request_id: str = REQUEST) -> StaffReply:
    return StaffReply(
        reply_id=f"rep_{n:032x}",
        request_id=request_id,
        created_at=datetime(2026, 12, 12, 12, 0, n, tzinfo=UTC),
        source="text",
        transcript=f"Yanıt {n}",
        sentences=[f"Yanıt {n}."],
        pictograms=[],
    )


def store(clock: Clock, max_per_request: int = 3) -> ReplyStore:
    return ReplyStore(ttl_s=60, max_per_request=max_per_request, clock=clock)


def test_replies_come_back_oldest_first_and_only_for_their_request() -> None:
    replies = store(Clock())

    replies.add(reply(1))
    replies.add(reply(2))
    replies.add(reply(3, OTHER))

    assert [r.reply_id for r in replies.replies(REQUEST)] == [reply(1).reply_id, reply(2).reply_id]
    assert replies.replies(f"req_{'c' * 32}") == ()


def test_only_the_newest_replies_are_kept() -> None:
    replies = store(Clock(), max_per_request=2)

    for n in range(1, 5):
        replies.add(reply(n))

    assert [r.transcript for r in replies.replies(REQUEST)] == ["Yanıt 3", "Yanıt 4"]


def test_replies_expire_after_the_ttl() -> None:
    clock = Clock()
    replies = store(clock)
    replies.add(reply(1))
    clock.now += 30
    replies.add(reply(2))

    clock.now += 31  # the first is 61 s old, the second 31 s

    assert [r.transcript for r in replies.replies(REQUEST)] == ["Yanıt 2"]
    clock.now += 30
    assert replies.replies(REQUEST) == ()
