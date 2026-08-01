"""TraceWire plugin stub.

Extension point for span emission. Log-only until the real TraceWire
integration ships. Keep the `emit` signature stable so the real emitter can
be swapped in without touching calling code.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("evalflow.tracewire")


class SpanEmitter:
    def emit(self, span: dict) -> None:
        """Record a span. No-op / log-only until TraceWire ships."""
        logger.debug("tracewire span: %s", span)
