import json, math, uuid
import boto3
from botocore.config import Config
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .trace_hooks import operation
MODEL='global.cohere.embed-v4:0'
REGION='ap-northeast-2'

@operation("rag.embed",model=MODEL)
def embed(text):
    if not text.strip(): raise ValueError('Empty query')
    client=boto3.client('bedrock-runtime',region_name=REGION,config=Config(retries={'total_max_attempts':3,'mode':'standard'},read_timeout=60))
    body={'texts':[text],'input_type':'search_query','embedding_types':['float'],'output_dimension':1024,'truncate':'NONE'}
    data=json.loads(client.invoke_model(modelId=MODEL,body=json.dumps(body),contentType='application/json',accept='application/json')['body'].read())
    v=data['embeddings']['float'][0]
    if len(v)!=1024 or not all(math.isfinite(x) for x in v) or not any(v): raise ValueError('Invalid embedding')
    return v

@operation("rag.search")
def retrieve(db, query, *, user_id, unit_id, request_id, min_similarity, top_k=3, vector=None, preferred=()):
    # Caller must authenticate user and authorize course/unit access before invoking.
    if not 1<=top_k<=5 or not -1<=min_similarity<=1: raise ValueError('Invalid retrieval settings')
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute('SELECT course_id FROM units WHERE id=%s',(unit_id,)); unit=cur.fetchone()
        if not unit: raise ValueError('Unknown unit')
        v=json.dumps(embed(query) if vector is None else vector)
        cur.execute('''WITH scored AS (
          SELECT c.id AS chunk_id,c.document_id,c.version,c.source,c.body AS child_body,
          s.id AS section_id,s.code AS section_code,s.title,s.body_markdown,
          1-(c.embedding <=> %s::vector) AS similarity
          FROM document_chunks c JOIN documents d ON d.id=c.document_id AND d.version=c.version
          JOIN models m ON m.id=c.model_id JOIN sections s ON s.unit_id=c.unit_id AND s.code=c.section_code
          JOIN units u ON u.id=c.unit_id
          WHERE d.status='ready' AND m.active AND m.model_id=%s AND c.dimensions=1024 AND u.course_id=%s
          AND (u.id=%s OR EXISTS (SELECT 1 FROM learning_progress p WHERE p.user_id=%s AND p.unit_id=u.id AND p.completed_at IS NOT NULL AND p.section_id IS NULL))
        ), ranked AS (SELECT *,row_number() OVER(PARTITION BY section_id ORDER BY similarity DESC,chunk_id) AS rn FROM scored)
        SELECT * FROM ranked WHERE rn=1 ORDER BY array_position(%s::text[],section_code) NULLS LAST,similarity DESC,section_id LIMIT 5''',(v,MODEL,unit['course_id'],unit_id,user_id,list(preferred)))
        candidates=cur.fetchall()
        selected=[r for r in candidates if r['section_code'] in preferred or r['similarity']>=min_similarity][:top_k]
        return {'request_id':request_id,'search_id':uuid.uuid4(),'candidates':candidates,'selected':selected,'has_evidence':bool(selected)}

def record_retrieval(db,result,*,message_id=None,used_chunk_ids=()):
    # Call in caller transaction after actual context selection; do not mark unused evidence as used.
    used=set(used_chunk_ids)
    for rank,r in enumerate(result['candidates'],1):
        snapshot={k:str(r[k]) for k in ('document_id','section_id','section_code','source','title')}; snapshot['version']=r['version']
        db.execute('''INSERT INTO retrieval_logs(request_id,search_id,message_id,chunk_id,source_snapshot,similarity,rank_no,used) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',(result['request_id'],result['search_id'],message_id,r['chunk_id'],Jsonb(snapshot),r['similarity'],rank,r['chunk_id'] in used))
