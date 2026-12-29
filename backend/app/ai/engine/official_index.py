import json,re
from psycopg.rows import dict_row

def excerpt(parent,child,query,limit=3000):
    if len(parent)<=limit:return parent
    # Preserve the parent text around the matched child, including adjacent paragraphs.
    pivot=parent.find(child)
    if pivot<0:return child[:limit]
    anchor=0
    if len(child)>limit:
        words=re.findall(r'[A-Za-z]{4,}',query)
        if re.search('시간|몇 초|몇 분|최대',query):words+=['timeout','maximum']
        anchor=next((m.start() for w in words if (m:=re.search(re.escape(w),child,re.I))),0)
    start=max(0,min(len(parent)-limit,pivot+anchor-350))
    return parent[start:start+limit]

def lookup(db,vector,allowed,query):
    with db.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT to_regclass('tutor_aws.pages') AS pages,to_regclass('tutor_aws.chunks') AS chunks")
        tables=cur.fetchone()
        if not tables["pages"] or not tables["chunks"]:return []
        cur.execute("""WITH hit AS (
          SELECT p.id,c.seq,c.body,1-(c.embedding <=> %s::vector) sim
          FROM tutor_aws.chunks c JOIN tutor_aws.pages p ON p.id=c.page
          WHERE p.parent=ANY(%s::text[])),
          ranked AS (SELECT *,row_number() OVER(PARTITION BY id ORDER BY sim DESC,seq) rn FROM hit)
          SELECT r.*,p.url,p.title,p.raw_text FROM ranked r JOIN tutor_aws.pages p ON p.id=r.id
          WHERE rn=1 AND sim>=0.30 ORDER BY sim DESC,r.id LIMIT 3""",(json.dumps(vector),sorted(allowed)))
        return [dict(section_code=f"LOCAL-{r['id']}",document_id=None,title=r['title'],url=r['url'],
                     child_index=r['seq'],similarity=r['sim'],body_markdown=excerpt(r['raw_text'],r['body'],query))
                     for r in cur.fetchall() if r['url'].startswith('https://docs.aws.amazon.com/')]
