from .trace_hooks import node as trace_node, span
"""Initial essay assessment graph. Persistence of evaluations uses server transaction."""
from typing import TypedDict
from langgraph.graph import StateGraph,START,END
from .decisions import grade_essay
from .guards import guard,Blocked

class State(TypedDict,total=False):
    submission:dict
    result:dict

def build(*,ask,exam_active,quality_check=False):
    def evaluate(s):
        sub=s["submission"]
        try:
            # Treat student answers as data; mask before grading. A blocked answer needs review.
            clean=guard(sub['answer'],exam_active=exam_active)
            result=grade_essay(ask,stem=sub['stem'],answer=clean,rubric=sub['rubric'],
                              model_answer=sub.get('model_answer',''))
            if quality_check:
                from .grade_quality import assess
                result=assess(ask,stem=sub['stem'],answer=clean,rubric=sub['rubric'],
                              model_answer=sub.get('model_answer',''),initial=result)
                if result.get('status')=='defer':return dict(result=result,submission={})
            import json
            guard(json.dumps(result,ensure_ascii=False),exam_active=exam_active,output=True)
            return dict(result=dict(status='ok',**result),submission={})
        except Blocked as e:
            return dict(result=dict(status='blocked',rule=e.rule),submission={})
        except (ValueError,TimeoutError,ConnectionError):
            return dict(result=dict(status='defer',reason='자동 채점을 완료하지 못했습니다.'),submission={})
    g=StateGraph(State);g.add_node('grade',trace_node('grade',evaluate));g.add_edge(START,'grade');g.add_edge('grade',END)
    return g.compile()
