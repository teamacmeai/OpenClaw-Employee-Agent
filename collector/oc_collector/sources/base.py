from typing import Callable, Protocol
from oc_collector.models import RawEvent

# Callback type for emitting raw events into the spool
EmitFn = Callable[[RawEvent], None]


class Source(Protocol):
    """Protocol for collector event sources."""

    @property
    def name(self) -> str:
        """Name of the source."""
        ...

    def start(self, emit: EmitFn) -> None:
        """Start capturing events and calling emit(raw_event). Blocks until stop() if thread worker."""
        ...

    def stop(self) -> None:
        """Stop capturing events and release resources."""
        ...
