from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional
from uuid import UUID

_current_school_id: ContextVar[Optional[UUID]] = ContextVar("current_school_id", default=None)


def get_current_school_id() -> Optional[UUID]:
    return _current_school_id.get()


def set_current_school_id(school_id: Optional[UUID]) -> None:
    _current_school_id.set(school_id)


def clear_current_school_id() -> None:
    _current_school_id.set(None)


@contextmanager
def tenant_context(school_id: UUID) -> Iterator[None]:
    """Temporarily bind an explicit school_id to the current execution context."""
    token = _current_school_id.set(school_id)
    try:
        yield
    finally:
        _current_school_id.reset(token)
