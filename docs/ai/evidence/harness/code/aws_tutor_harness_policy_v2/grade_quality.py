"""Offline gold-label scoring and selective independent Sol regrading."""
from decimal import Decimal
from decisions import grade_essay,number
from harness_backend.app.harness.policy import inspect_text
def suspect(grade,answer,rubric):
    # Transparent conservative triggers; not proof of grading error.
    details=grade['criteria']
    if len(answer.strip())<5 and number(grade['score'])>0:return True
    for row in details:
        evidence=row['evidence'].strip()
        if len(evidence)<12:return True
        if number(row['score'])>0 and any(x in evidence for x in ('충족하지 않','언급하지 않','완전히 틀','근거 없음')):return True
        if number(row['score'])<number(row['points']) and any(x in evidence for x in ('모두 충족','완전히 충족','정확하게 모두')):return True
    return False

def assess(ask,*,stem,answer,rubric,model_answer='',initial=None):
    initial=initial or grade_essay(ask,stem=stem,answer=answer,rubric=rubric,model_answer=model_answer)
    if not suspect(initial,answer,rubric):return initial
    # Independent repeat with no first score communicated.
    second=grade_essay(ask,stem=stem,answer=answer,rubric=rubric,model_answer=model_answer)
    if {r['code']:number(r['score']) for r in initial['criteria']}!={r['code']:number(r['score']) for r in second['criteria']} or suspect(second,answer,rubric):
        return {'status':'defer','reason':'AI 채점 결과의 일관성을 확인하지 못했습니다. 강사 검토가 필요합니다.'}
    return second

def evaluate(ask,cases):
    """Gold labels must be prepared independently BEFORE model runs; never send them to Sol."""
    if not cases or len({c['id'] for c in cases})!=len(cases):raise ValueError('Missing/duplicate gold cases')
    rows=[]
    for c in cases:
        rubric=c['rubric']; expected={k:number(v) for k,v in c['expected'].items()}
        bounds={r['code']:number(r['points']) for r in rubric}
        if set(expected)!=set(bounds) or any(not 0<=v<=bounds[k] for k,v in expected.items()):raise ValueError('Invalid gold scores')
        args={k:c[k] for k in ('stem','answer','rubric')};args['model_answer']=c.get('model_answer','')
        try:
            a=grade_essay(ask,**args); b=grade_essay(ask,**args)
            actual={r['code']:number(r['score']) for r in a['criteria']}
            repeat={r['code']:number(r['score']) for r in b['criteria']}
            error=sum(actual.values())-sum(expected.values())
            rows.append(dict(id=c['id'],exact=actual==expected,consistent=actual==repeat,error=str(error),status='ok'))
        except (ValueError,ConnectionError,TimeoutError):
            rows.append(dict(id=c['id'],exact=False,consistent=False,status='defer'))
    n=len(rows); good=[r for r in rows if r['status']=='ok']
    return dict(total=n,exact_rate=sum(r['exact'] for r in rows)/n,consistency_rate=sum(r['consistent'] for r in rows)/n,
                over=sum(Decimal(r['error'])>0 for r in good),under=sum(Decimal(r['error'])<0 for r in good),
                mae=str(sum(abs(Decimal(r['error'])) for r in good)/len(good)) if good else None,
                deferred=n-len(good),rows=rows)
