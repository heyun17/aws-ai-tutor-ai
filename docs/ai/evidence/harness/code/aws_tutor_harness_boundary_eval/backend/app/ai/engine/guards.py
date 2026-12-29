"""Common deterministic content and exam checks for AI graph nodes."""
from .policy import inspect_text

class Blocked(RuntimeError):
    def __init__(self, rule):
        self.rule = rule
        super().__init__(rule)

def guard(value, *, exam_active, output=False, max_chars=None):
    decision = inspect_text(value, output=output, exam_active=bool(exam_active()), max_chars=max_chars)
    if decision.blocked:
        raise Blocked(decision.rule)
    return decision.text
