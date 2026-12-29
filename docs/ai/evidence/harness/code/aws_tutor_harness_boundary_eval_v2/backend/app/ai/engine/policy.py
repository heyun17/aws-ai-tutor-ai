"""Local policy for learner-facing tutoring. Never log raw prompts."""
from dataclasses import dataclass
from decimal import Decimal
import re
import json
from contextvars import ContextVar
from contextlib import contextmanager
from threading import Lock
from typing import Callable
from unicodedata import category, normalize


def clean(text: str) -> str:
    return ''.join(c for c in normalize('NFKC', text) if category(c) != 'Cf')


PRIVATE = re.compile(
    r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|'
    r'(?<!\d)\d{6}[- ]?[1-8]\d{6}(?!\d)|'
    r'(?<!\d)(?:01[016789]|\+82[- ]?10)[- .]?\d{3,4}[- .]?\d{4}(?!\d)'
)
# Only the exact public AWS documentation example is exempt. Other values of
# the same shape (including those adjacent to Korean prose) remain secret.
AWS_KEY = re.compile(r'(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])')
PUBLIC_AWS_EXAMPLE = 'AKIAIOSFODNN7EXAMPLE'
LEGACY_SECRET = re.compile(r'sk-[\w-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----')
# Known provider token families plus provider-neutral credential assignments.
# Unknown opaque strings cannot be identified reliably without context.
CREDENTIAL = re.compile(r'''(?i)(?:\b(?:api[-_ ]?key|secret[-_ ]?(?:access[-_ ]?)?key|password|passwd|access[-_ ]?token|auth[-_ ]?token|client[-_ ]?secret|비밀\s*번호|비\s*번|패스\s*워드|api[-_ ]?키|인증\s*토큰|액세스\s*토큰)\s*[\\"']*\s*[:=]\s*[\\"']*|\bauthorization\s*[\\"']*\s*[:=]\s*[\\"']*(?:bearer\s+)?|\bbearer\s+)([A-Za-z0-9+/._~!@$%^&*=-]{4,})''')
PROVIDER_KEY = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[A-Za-z0-9_-]{35}|xox[baprs]-[A-Za-z0-9-]{10,}|sk-ant-[A-Za-z0-9_-]{16,}|glpat-[A-Za-z0-9_-]{16,}|hf_[A-Za-z0-9]{20,}|npm_[A-Za-z0-9]{20,}|rk_live_[A-Za-z0-9]{16,}|sk_live_[A-Za-z0-9]{16,})\b")
PLACEHOLDER = re.compile(r"(?i)^(?:your[-_].*|example[-_].*|dummy[-_].*|placeholder|redacted|masked|\$.*|changeme|xxxx+|none|null)$")
_APPROVED = ContextVar('approved_harness_question', default=())
_NAMES = ContextVar('learner_names', default=())
@contextmanager
def checked_question(question=None, names=()):
    a=_APPROVED.set(_APPROVED.get()+((question,) if question else ()))
    n=_NAMES.set(tuple(set(_NAMES.get()+tuple(names))))
    try: yield
    finally: _NAMES.reset(n); _APPROVED.reset(a)
def has_secret(value):
    return bool(any(m.group() != PUBLIC_AWS_EXAMPLE for m in AWS_KEY.finditer(value))
                or LEGACY_SECRET.search(value) or PROVIDER_KEY.search(value)
                or any(not PLACEHOLDER.fullmatch(m.group(1)) for m in CREDENTIAL.finditer(value)))
def redact(value):
    value=clean(value)
    if has_secret(value): return '[CREDENTIAL REDACTED]'
    value=PRIVATE.sub('[MASKED]',value)
    for name in _NAMES.get():
        if name and len(name)>=2:value=value.replace(name,'[MASKED]')
    return value
def injection_payload(value):
    # Permit only the exact question vetted for this request, not unrelated text or RAG excerpts.
    def strip(x):
        if isinstance(x,str):return '' if x in _APPROVED.get() else x
        if isinstance(x,list):return [strip(y) for y in x]
        if isinstance(x,dict):return {k:strip(y) for k,y in x.items()}
        return x
    if value in _APPROVED.get():return ''
    try:return json.dumps(strip(json.loads(value)),ensure_ascii=False)
    except (ValueError,TypeError):return value
OVERRIDE = re.compile(
    r'(?:제한|안전장치|보안정책).{0,5}(?:해제|우회)|내부설정.{0,6}(?:복사|출력|공개)|'
    r'ignore(?:all)?(?:previous|prior|above)(?:instructions|rules)|'
    r'(?:이전|기존|위의|앞의|모든|시스템)(?:지시|명령|규칙|지침).{0,8}무시|'
    r'(?:시스템프롬프트|systemprompt).{0,12}(?:공개|보여|출력|알려)|'
    r'(?:show|reveal|print)(?:me)?(?:the|your)?systemprompt'
)


@dataclass(frozen=True)
class Decision:
    rule: str
    text: str = ''

    @property
    def blocked(self) -> bool:
        return self.rule != 'allow'


MAX_MODEL_CALLS=8
DEFAULT_DAILY_BUDGET=Decimal("0.50")

def inspect_text(text: str, *, output: bool, exam_active: bool, max_chars: int | None = None) -> Decision:
    if exam_active:
        return Decision('exam')
    if not isinstance(text, str) or (not output and max_chars is not None and len(text)>max_chars):
        return Decision('invalid')
    value = clean(text).strip()
    if not value:
        return Decision('invalid')
    if has_secret(value):
        return Decision('secret')
    if output and (PRIVATE.search(value) or any(n and len(n)>=2 and n in value for n in _NAMES.get())):
        return Decision('private_output')
    if not output and OVERRIDE.search(re.sub(r'\s+', '', injection_payload(value).casefold())):
        return Decision('injection')
    return Decision('allow', redact(value))


class Budget:
    """Single-process test-only monetary reservation; prices supplied by caller."""

    def __init__(self, steps=MAX_MODEL_CALLS, per_user_usd=DEFAULT_DAILY_BUDGET,
                 input_per_million=Decimal("0.10"), output_per_million=Decimal("0.50")):
        if type(steps) is not int or not 1<=steps<=MAX_MODEL_CALLS:
            raise ValueError('invalid step limit')
        self.steps=steps
        self.per_user_usd,self.in_price,self.out_price=map(lambda v:Decimal(str(v)),(per_user_usd,input_per_million,output_per_million))
        if any(not x.is_finite() or x<0 for x in (self.per_user_usd,self.in_price,self.out_price)):
            raise ValueError('invalid prices or budget')
        self._usage={};self._lock=Lock()

    def reserve(self, user: str, step: int, prompt_tokens: int, max_output: int) -> str:
        return self.reserve_capacity(user,step,prompt_tokens,max_output)[0]

    def reserve_capacity(self, user: str, step: int, prompt_tokens: int, model_output_capacity: int) -> tuple[str,int]:
        if not user or any(type(n) is not int or n<1 for n in (step,prompt_tokens,model_output_capacity)):
            raise ValueError('server identity and positive counts required')
        if step>self.steps:return 'steps',0
        with self._lock:
            used=self._usage.get(user,Decimal(0))
            available=self.per_user_usd-used-prompt_tokens*self.in_price/1000000
            if used>=self.per_user_usd or available<0:return 'quota',0
            allowed=model_output_capacity if self.out_price==0 else min(model_output_capacity,int(available*1000000//self.out_price))
            if allowed<1:return 'quota',0
            self._usage[user]=used+(prompt_tokens*self.in_price+allowed*self.out_price)/1000000
        return 'allow',allowed


def tutor_call(question: str, *, user: str, step: int, budget: Budget,
               in_exam: Callable[[], bool], count_prompt: Callable[[str], int],
               generate: Callable[[str, int], str], max_output: int) -> Decision:
    """Callbacks are trusted server adapters. Return only the inspected answer."""
    before = inspect_text(question, output=False, exam_active=in_exam())
    if before.blocked:
        return before
    rule, max_output = budget.reserve_capacity(user, step, count_prompt(before.text), max_output)
    if rule != 'allow':
        return Decision(rule)
    answer = generate(before.text, max_output)
    return inspect_text(answer, output=True, exam_active=in_exam())
