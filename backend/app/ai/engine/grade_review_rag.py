"""RAG for essay appeals: only sections mapped to the appealed question in its course.
No student answer, grade history or PII is sent to the embedding service.
"""
import json
import math
from uuid import uuid4
from psycopg.rows import dict_row
from .retrieval import MODEL,embed,record_retrieval
from .workflow import guard
from .trace_hooks import operation

@operation("rag.review_search")
def retrieve_review(db, *, question_id, course_id, request_id, stem, rubric, embed_query=embed):
    query=guard(stem+'\n'+'\n'.join(str(r.get('description','')) for r in rubric),
                exam_active=lambda:False,max_chars=None)
    vector=embed_query(query)
    if len(vector)!=1024 or not all(math.isfinite(x) for x in vector) or not any(vector):
        raise ValueError('Invalid review query embedding')
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("""WITH scored AS (
          SELECT c.id AS chunk_id,c.document_id,c.version,c.source,c.body AS child_body,
                 s.id AS section_id,s.code AS section_code,s.title,c.body AS body_markdown,
                 1-(c.embedding <=> %s::vector) AS similarity
          FROM questions q JOIN question_contents qc ON qc.question_id=q.id
          JOIN sections s ON s.id=qc.section_id
          JOIN units u ON u.id=s.unit_id AND u.course_id=q.course_id
          JOIN document_chunks c ON c.unit_id=u.id AND c.section_code=s.code
          JOIN documents d ON d.id=c.document_id AND d.unit_id=c.unit_id AND d.version=c.version
          JOIN models m ON m.id=c.model_id
          WHERE q.id=%s AND q.course_id=%s AND q.kind='essay'
            AND d.status='ready' AND m.active AND m.model_id=%s AND c.dimensions=1024
        ), ranked AS (
           SELECT *,row_number() OVER(PARTITION BY section_id ORDER BY similarity DESC,chunk_id) rn FROM scored
        )
        SELECT * FROM ranked WHERE rn=1 ORDER BY similarity DESC,section_id LIMIT 5""",
          (json.dumps(list(vector)),question_id,course_id,MODEL))
        rows=cur.fetchall()
    if not rows:
        raise ValueError('No mapped ready learning evidence')
    sources=[]
    for r in rows:
        # Use the versioned chunk body, so quotations refer to the actual matched source.
        values={k:str(r[k]) for k in ('chunk_id','document_id','section_code','title','source','body_markdown')}
        values['version']=r['version']
        sources.append(json.loads(guard(json.dumps(values,ensure_ascii=False),exam_active=lambda:False,max_chars=None)))
    record_retrieval(db,dict(request_id=request_id,search_id=uuid4(),candidates=rows),
                     used_chunk_ids=[r['chunk_id'] for r in rows])
    return sources
