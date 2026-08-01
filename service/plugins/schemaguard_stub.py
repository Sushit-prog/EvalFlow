"""SchemaGuard plugin stub.

Extension point for structural validation of case outputs. No-op until the
real SchemaGuard integration ships. Swapping in the real implementation must
not touch calling code — keep the `validate` signature stable.

>>> checker = SchemaGuardCheck()
>>> checker.validate({"output": "..."})
[]
"""

from __future__ import annotations


class SchemaGuardCheck:
    def validate(self, case_output: dict) -> list[str]:
        """Return a list of structural violations. Empty list = pass."""
        return []
