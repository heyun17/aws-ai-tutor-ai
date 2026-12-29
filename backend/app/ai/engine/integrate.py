from .tutor import build_with_aws
from .retrieval import retrieve,record_retrieval
from .local_docs import clean,targets
from psycopg.rows import dict_row
from .gateway import ask
from .official_index import lookup
from .retrieval import embed
from .trace_hooks import operation

def tutor_for_request(db,client,user_id,unit_id,request_id,review_id=None,focus=None,*,ask_override=None,checkpointer=None):
    """Backend only. Authorize course/unit and submitted review before passing IDs."""
    request={}
    with db.cursor() as cur:
        cur.execute('SELECT title FROM units WHERE id=%s',(unit_id,))
        unit=cur.fetchone()
    if not unit:raise PermissionError('Invalid unit')
    def search(query):
        with db.cursor(row_factory=dict_row) as cur:
            cur.execute("""SELECT s.code FROM sections s JOIN units u ON s.unit_id=u.id
             JOIN units active ON active.course_id=u.course_id WHERE active.id=%s AND
             (u.id=active.id OR EXISTS(SELECT 1 FROM learning_progress p WHERE p.user_id=%s
              AND p.unit_id=u.id AND p.completed_at IS NOT NULL AND p.section_id IS NULL))""",(unit_id,user_id))
            allowed={r['code'] for r in cur}
            linked=[]
            if review_id:
                cur.execute("""SELECT s.code FROM question_contents qc JOIN sections s ON s.id=qc.section_id
                   JOIN units u ON u.id=s.unit_id JOIN questions q ON q.id=qc.question_id AND q.course_id=u.course_id
                   JOIN units active ON active.course_id=u.course_id WHERE active.id=%s AND q.id=%s""",(unit_id,review_id))
                linked=[r['code'] for r in cur]
        hints=targets(query)
        preferred=([focus] if focus in allowed else [])+hints+sorted(set(linked)-set(hints))
        v=embed(query)
        r=retrieve(db,query,user_id=user_id,unit_id=unit_id,request_id=request_id,
                   vector=v,min_similarity=.35,preferred=list(dict.fromkeys(preferred)))
        rows=[clean({k:str(x[k]) for k in ('document_id','title','body_markdown','section_code')}) for x in r['selected']]
        record_retrieval(db,r,used_chunk_ids=[x['chunk_id'] for x in r['selected']])
        request.update(vector=v,allowed=allowed,query=query)
        return rows
    @operation("rag.official_search")
    def cached_docs():
        return lookup(db,request['vector'],request['allowed'],request['query'])
    return build_with_aws(search,ask_override or (lambda model,system,text:ask(client,model,system,text)),cached_docs,general_context=unit[0],checkpointer=checkpointer)
