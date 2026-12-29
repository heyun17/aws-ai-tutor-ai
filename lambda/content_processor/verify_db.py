"""Real pgvector regression with fake Bedrock; only permitted against disposable local DB."""
import os
from pathlib import Path
from uuid import uuid4
import json
from processor import MODEL,Section,chunks,encode_manifest,parse_manifest,Rejected
from repository import Repository,Retryable
from handler import handle_unit

def main():
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    from psycopg.rows import dict_row
    from psycopg import sql
    dsn=os.environ["TEST_DATABASE_URL"]
    settings=conninfo_to_dict(dsn)
    if settings.get("host") not in ("127.0.0.1","localhost","::1") or not settings.get("dbname","").endswith("_test"):
        raise SystemExit("Use a disposable loopback PostgreSQL database ending in _test")
    schema="ingest_test_"+uuid4().hex
    root=Path(__file__).resolve().parents[2]
    schema_file=root/"backend/alembic/versions/0003_schema.sql"
    # Extract actual checked-in table DDL to test the production keys and constraints.
    source=schema_file.read_text(encoding="utf-8")
    names=("courses","units","sections","models","documents","document_chunks","retrieval_logs")
    with psycopg.connect(dsn,autocommit=True,row_factory=dict_row) as db:
        assert db.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone(), "Enable pgvector in test DB first"
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            db.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
            start=source.index("CREATE FUNCTION touch_updated_at()")
            end=source.index("END $$;",start)+len("END $$;")
            db.execute(source[start:end])
            for name in names:
                if name=="retrieval_logs":
                    db.execute("CREATE TABLE chat_messages(id uuid PRIMARY KEY)")
                start=source.index("CREATE TABLE "+name+" (")
                db.execute(source[start:source.index(";",start)+1])
                trigger="CREATE TRIGGER touch BEFORE UPDATE ON "+name+" "
                start=source.index(trigger)
                db.execute(source[start:source.index(";",start)+1])
            course=db.execute("INSERT INTO courses(code,title) VALUES ('TEST','test') RETURNING id").fetchone()["id"]
            uid=db.execute("INSERT INTO units(course_id,code,title,sort_order) VALUES (%s,'U01','Storage',1) RETURNING id",(course,)).fetchone()["id"]
            db.execute("INSERT INTO models(provider,model_id,alias,dimensions) VALUES ('bedrock',%s,'test-embed',1024)",(MODEL,))
            body1="## 저장\n"+"객체 저장소 설명. "*20
            body2="## 보안\n"+"권한 제어 설명. "*20
            first=Section("U01-S01","S3",body1+"\n"+body2)
            db.execute("INSERT INTO sections(unit_id,code,title,body_markdown,sort_order) VALUES (%s,%s,%s,%s,1)",(uid,first.code,first.title,first.body_markdown))
            def manifest(s):
                k,r=encode_manifest(uid,(s,))
                return k,parse_manifest(r,k)
            k,m=manifest(first)
            repo=Repository(db)
            calls=[]
            def embed(body):
                calls.append(body)
                v=[0.0]*1024
                v[0 if "## 저장" in body else 1]=1.0
                return v
            r=handle_unit(repo,m,k,embed)
            assert r["version"]==1 and r["chunks"]==2 and len(calls)==2
            print("PASS actual pgvector initial insert")
            v=json.dumps([1.0]+[0.0]*1023)
            hit=db.execute("""SELECT chunk_index,dimensions,1-(embedding <=> %s::vector) AS sim
                FROM document_chunks ORDER BY embedding <=> %s::vector LIMIT 1""",(v,v)).fetchone()
            assert hit["chunk_index"]==0 and hit["dimensions"]==1024 and hit["sim"]>0.9999
            print("PASS real pgvector cosine search and 1024 dimensions")
            old_ids=[x["id"] for x in db.execute("SELECT id FROM document_chunks ORDER BY chunk_index")]
            r=handle_unit(repo,m,k,embed)
            assert r["reused"] and len(calls)==2
            assert old_ids==[x["id"] for x in db.execute("SELECT id FROM document_chunks ORDER BY chunk_index")]
            print("PASS duplicate preserves chunk IDs, zero extra calls")
            db.execute("INSERT INTO retrieval_logs(request_id,search_id,chunk_id,source_snapshot,rank_no,used) VALUES (%s,%s,%s,'{\"source\":\"old\"}',1,true)",(uuid4(),uuid4(),old_ids[1]))
            changed=Section(first.code,first.title,body1+"\n## 보안\n"+"새 권한 설명. "*22)
            db.execute("UPDATE sections SET body_markdown=%s WHERE unit_id=%s",(changed.body_markdown,uid))
            ck,cm=manifest(changed)
            def fail(_):raise RuntimeError("fake upstream")
            try:handle_unit(repo,cm,ck,fail)
            except RuntimeError:pass
            else:raise AssertionError("unexpected success")
            assert repo.current(uid)["status"]=="failed"
            assert old_ids==[x["id"] for x in db.execute("SELECT id FROM document_chunks ORDER BY chunk_index")]
            print("PASS failure retains old rows, blocks stale search")
            r=handle_unit(repo,cm,ck,embed)
            assert r["version"]==2 and len(calls)==3 and r["chunks"]==2
            log=db.execute("SELECT chunk_id,source_snapshot FROM retrieval_logs").fetchone()
            assert log["chunk_id"] is None and log["source_snapshot"]=={"source":"old"}
            assert db.execute("SELECT count(*) AS n FROM document_chunks").fetchone()["n"]==2
            print("PASS changed child only; atomic version replace and history snapshot preserved")
            try:handle_unit(repo,m,k,embed)
            except Rejected:pass
            else:raise AssertionError("stale source accepted")
            assert len(calls)==3
            print("PASS stale event does not call Bedrock")
            with repo.unit_lock(uid),psycopg.connect(dsn,autocommit=True,row_factory=dict_row) as db2:
                try:
                    with Repository(db2).unit_lock(uid):raise AssertionError("duplicate advisory lock")
                except Retryable:pass
            print("PASS competing worker cannot acquire unit lock")
            stable=repo.current(uid)
            ids=[x["id"] for x in db.execute("SELECT id FROM document_chunks ORDER BY chunk_index")]
            newer=Section(first.code,first.title,body1+"\n## 보안\n"+"최종 권한 설명. "*22)
            db.execute("UPDATE sections SET body_markdown=%s WHERE unit_id=%s",(newer.body_markdown,uid))
            nk,nm=manifest(newer)
            class BrokenCommit(Repository):
                def commit(self,manifest,key,desired,model,vectors):
                    # zip(strict=True) fails after one insert in the transaction.
                    return super().commit(manifest,key,desired,model,vectors[:1])
            try:handle_unit(BrokenCommit(db),nm,nk,embed)
            except ValueError:pass
            else:raise AssertionError("partial write unexpectedly succeeded")
            assert repo.current(uid)["version"]==stable["version"]
            assert repo.current(uid)["status"]=="failed"
            assert ids==[x["id"] for x in db.execute("SELECT id FROM document_chunks ORDER BY chunk_index")]
            print("PASS mid-commit failure rolls back document version and all chunks")
            print("REAL PGVECTOR: 8/8 PASS; Bedrock calls simulated, no external charges")
        finally:
            db.execute("SET search_path TO public")
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

if __name__=="__main__":main()
