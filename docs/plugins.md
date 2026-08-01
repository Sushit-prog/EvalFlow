# Plugins (stub now, integrate later)

Two extension points ship as **no-op stubs** in `service/plugins/`. Swapping in
the real implementations must not touch calling code — the interfaces are the
contract.

## SchemaGuard — structural checks

```python
# service/plugins/schemaguard_stub.py
class SchemaGuardCheck:
    def validate(self, case_output: dict) -> list[str]:
        """Return a list of structural violations. Empty list = pass."""
        return []
```

`validate(case_output)` inspects a case's structured output and returns the
violations found. SchemaGuard's real implementation is not built yet; this stub
always returns `[]` (pass). Wire it into the run pipeline by calling
`validate` on each case's `output` and appending any violations to the case
record (e.g. add them to `case_results[].output` or a new `violations` field).

## TraceWire — span emission

```python
# service/plugins/tracewire_stub.py
class SpanEmitter:
    def emit(self, span: dict) -> None:
        """Record a span. No-op / log-only until TraceWire ships."""
        pass
```

`emit(span)` receives a span dict (e.g. `{trace_id, parent_id, name, start_ms,
duration_ms, attributes}`). The stub logs at DEBUG; the real TraceWire emitter
will forward spans to its collector.

## Using them

The service holds instances via a tiny registry so the real plugins can be
injected later:

```python
from service.plugins.schemaguard_stub import SchemaGuardCheck
from service.plugins.tracewire_stub import SpanEmitter

schema = SchemaGuardCheck()
emitter = SpanEmitter()
```

Emit a run/start span in `POST /runs`, an end span in `POST /evaluate`, and
call `schema.validate(...)` per case before classification.
