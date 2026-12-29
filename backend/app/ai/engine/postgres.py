"""PostgreSQL adapter. Use server-generated identities and a non-streaming model."""
from dataclasses import dataclass
from typing import Callable
from uuid import UUID
from time import monotonic
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from .policy import Decision, inspect_text, MAX_MODEL_CALLS


@dataclass(frozen=True)
class Context:
    user_id: UUID
    request_id: UUID
    thread_id: UUID
    trace_id: str
    call_id: str
    model_id: UUID
    prompt_version: str | None = None


@dataclass(frozen=True)
class Reply:
    answer: str
    input_tokens: int
    output_tokens: int
    complete: bool = True


def _exam(db, params):
    return db.scalar(text("""SELECT id FROM exam_sessions
        WHERE user_id=:user_id AND status='open' AND ended_at IS NULL
        AND (expires_at IS NULL OR expires_at + interval '30 seconds' > clock_timestamp())
        ORDER BY started_at DESC LIMIT 1"""), params)


def _event(db, p, stage, decision, *, blocked=None):
    # No prompts, generated answers or provider exceptions in the event table.
    db.execute(text("""INSERT INTO harness_events
        (request_id,user_id,thread_id,trace_id,exam_session_id,stage,blocked,
         rule_id,rule_version,admin_alert)
        SELECT :request_id,:user_id,:thread_id,:trace_id,:exam,:stage,:blocked,
               r.id,r.version,:alert FROM (SELECT 1) AS src
        LEFT JOIN harness_rules r ON r.code=:code AND r.enabled"""),
        dict(p, stage=stage + '.' + decision.rule, blocked=decision.blocked if blocked is None else blocked,
             code=decision.rule, alert=decision.rule in ('injection','secret','provider_error','price_unavailable','usage_overrun')))
    return decision


def run_tutor(sessions: sessionmaker, ctx: Context, question: str, *, step: int,
              count_prompt: Callable[[str], int], generate: Callable[[str, int], Reply],
              model_output_capacity: int) -> Decision:
    """One call per unique call_id. Reserve before I/O, then reconcile actual usage."""
    if not ctx.call_id or not ctx.trace_id or not ctx.user_id:
        raise ValueError('missing identity')
    p = vars(ctx).copy()
    with sessions.begin() as db:
        # Serialize admission only, never hold a connection across inference.
        if not db.scalar(text('SELECT id FROM users WHERE id=:user_id FOR UPDATE'), p):
            raise ValueError('unknown learner')
        p['exam'] = _exam(db, p)
        check = inspect_text(question, output=False, exam_active=p['exam'] is not None,max_chars=None)
        if check.blocked:
            return _event(db, p, 'input', check)
        if type(step) is not int or not 1 <= step <= MAX_MODEL_CALLS:
            return _event(db, p, 'limit', Decision('steps'))
        n = count_prompt(check.text)
        if (type(n) is not int or type(model_output_capacity) is not int or
                min(n,model_output_capacity)<1 or max(n,model_output_capacity)>2147483647):
            return _event(db, p, 'limit', Decision('tokens'))
        reservation = db.execute(text("""CALL reserve_llm_usage(
            :user_id,:request_id,:thread_id,:trace_id,:call_id,:model_id,
            :step,:n,:out,:prompt_version,NULL::jsonb)"""),
            dict(p,step=step,n=n,out=model_output_capacity)).scalar_one()
        if reservation['rule']!='allow':
            if reservation['rule']=='exam':p['exam']=_exam(db,p)
            return _event(db,p,'limit',Decision(reservation['rule']))
        reserved = UUID(str(reservation['reservation_id']))
        max_output = reservation['max_output_tokens']
        _event(db, p, 'input', check)
    start=monotonic()
    try:
        reply = generate(check.text, max_output)
        if not isinstance(reply, Reply) or any(type(t) is not int or not 0 <= t <= 2147483647
                                              for t in (reply.input_tokens, reply.output_tokens)):
            raise ValueError('invalid usage')
    except Exception:
        with sessions.begin() as db:
            return _event(db, p, 'output', Decision('provider_error'))
    with sessions.begin() as db:
        # Use the same user-row lock as the admission procedure. Charge actual usage
        # even when completion/output validation fails; never bill a retry twice.
        db.execute(text('SELECT id FROM users WHERE id=:user_id FOR UPDATE'),p)
        updated=db.execute(text("""UPDATE llm_usage SET input_tokens=:n, output_tokens=:out,
            cost_usd=(:n*input_per_million+:out*output_per_million)/1000000,
            latency_ms=:latency,estimated=false WHERE id=:id AND user_id=:user_id
            AND call_id=:call_id AND estimated RETURNING id"""),
            dict(p,id=reserved,n=reply.input_tokens,out=reply.output_tokens,latency=min(2147483647,int((monotonic()-start)*1000)))).scalar_one_or_none()
        if updated is None:
            return _event(db,p,'output',Decision('duplicate'))
        p['exam'] = _exam(db, p)
        result = inspect_text(reply.answer, output=True, exam_active=p['exam'] is not None)
        if not reply.complete and result.rule!='exam':
            result=Decision('provider_error')
        if reply.input_tokens > n or reply.output_tokens > max_output:
            # Record billing variance without withholding an already paid-for valid answer.
            _event(db,p,'usage',Decision('usage_overrun'),blocked=False)
        return _event(db, p, 'output', result)
