"""One unit per document per existing common schema. SQL is parameterized."""
import json
from contextlib import contextmanager
from processor import Section, MODEL, DIMENSIONS, Rejected, vector

class Retryable(RuntimeError):
    pass

class Repository:
    def __init__(self, db):
        self.db = db

    @contextmanager
    def unit_lock(self, uid):
        key = str(uid)
        # Session-scoped lock prevents duplicate Bedrock work for the same unit.
        got = self.db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS ok",(key,)).fetchone()["ok"]
        if not got:
            raise Retryable("unit_busy")
        try:
            yield
        finally:
            self.db.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))",(key,))

    def snapshot(self, manifest, *, lock=False):
        suffix = " FOR SHARE" if lock else ""
        unit = self.db.execute("SELECT title FROM units WHERE id=%s" + (" FOR UPDATE" if lock else ""),(manifest.unit_id,)).fetchone()
        if not unit:
            raise Rejected("unknown_unit")
        rows = self.db.execute("SELECT code,title,body_markdown FROM sections WHERE unit_id=%s ORDER BY sort_order,code" + suffix,(manifest.unit_id,)).fetchall()
        actual = tuple(Section(**r) for r in rows)
        if actual != manifest.sections:
            raise Rejected("stale_or_unregistered_sections")
        return unit["title"]

    def model(self):
        rows = self.db.execute("SELECT id FROM models WHERE model_id=%s AND active AND dimensions=%s",(MODEL,DIMENSIONS)).fetchall()
        if len(rows) != 1:
            raise Retryable("embedding_model_registration")
        return rows[0]["id"]

    def current(self, uid):
        return self.db.execute("SELECT id,version,status,object_key FROM documents WHERE unit_id=%s",(uid,)).fetchone()

    def existing_chunks(self, doc):
        if not doc:
            return []
        return self.db.execute("""SELECT chunk_index,section_code,body,model_id,dimensions,embedding::text AS embedding
            FROM document_chunks WHERE document_id=%s AND version=%s ORDER BY chunk_index""",
            (doc["id"], doc["version"])).fetchall()

    @staticmethod
    def same(rows, desired, model):
        def valid(r):
            try:
                vector(json.loads(r["embedding"]))
                return True
            except (ValueError,TypeError,OverflowError):
                return False
        return len(rows) == len(desired) and all(
            r["chunk_index"]==i and r["section_code"]==code and r["body"]==body
            and r["model_id"]==model and r["dimensions"]==DIMENSIONS and valid(r)
            for i,(r,(code,body)) in enumerate(zip(rows,desired)))

    def begin(self, manifest, key, title, unchanged):
        # Do not serve stale vectors when registered source content has changed.
        # Existing chunks are retained physically until successful atomic replacement.
        with self.db.transaction():
            doc=self.current(manifest.unit_id)
            if doc is None:
                self.db.execute("""INSERT INTO documents(unit_id,code,version,title,object_key,status)
                    VALUES (%s,%s,1,%s,%s,'processing')""",
                    (manifest.unit_id,"rag-"+str(manifest.unit_id),title,key))
            elif doc["status"]!="ready" or not unchanged:
                self.db.execute("UPDATE documents SET status='processing',object_key=%s,title=%s,error_message=NULL WHERE id=%s",
                    (key,title,doc["id"]))

    def fail(self, manifest, key):
        # A failed rebuild retains the old vector rows but does not serve stale content.
        with self.db.transaction():
            self.db.execute("""UPDATE documents SET status='failed',error_message='ingestion_failed'
                WHERE unit_id=%s AND object_key=%s AND status='processing'""",(manifest.unit_id,key))

    def commit(self, manifest, key, desired, model, vectors):
        with self.db.transaction():
            # Recheck canonical content in the transaction. Never index a stale upload.
            title = self.snapshot(manifest,lock=True)
            if self.model()!=model:
                raise Retryable("embedding_model_changed")
            doc=self.db.execute("SELECT id,version,status,object_key FROM documents WHERE unit_id=%s FOR UPDATE",(manifest.unit_id,)).fetchone()
            if not doc:
                raise Retryable("document_missing")
            old=self.existing_chunks(doc)
            same=self.same(old,desired,model)
            if same:
                # Reuse prior paid embeddings; attach current verified source key.
                self.db.execute("UPDATE documents SET object_key=%s,title=%s,status='ready',error_message=NULL WHERE id=%s",(key,title,doc["id"]))
                self.db.execute("UPDATE document_chunks SET source=%s || '#' || section_code WHERE document_id=%s AND source IS DISTINCT FROM %s || '#' || section_code",
                                (key,doc["id"],key))
                return {"status":"ready","version":doc["version"],"chunks":len(desired),"reused":True}
            # Existing schema intentionally supports one active version per unit.
            # ON DELETE SET NULL leaves retrieval_logs rows and source_snapshot intact.
            version=doc["version"]+int(bool(old))
            self.db.execute("DELETE FROM document_chunks WHERE document_id=%s",(doc["id"],))
            self.db.execute("UPDATE documents SET version=%s,title=%s,object_key=%s,status='ready',error_message=NULL WHERE id=%s",
                            (version,title,key,doc["id"]))
            for i,((code,body),v) in enumerate(zip(desired,vectors,strict=True)):
                self.db.execute("""INSERT INTO document_chunks(document_id,unit_id,version,chunk_index,section_code,body,source,model_id,embedding)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)""",
                    (doc["id"],manifest.unit_id,version,i,code,body,key+"#"+code,model,json.dumps(v,allow_nan=False)))
            return {"status":"ready","version":version,"chunks":len(desired),"reused":False}
