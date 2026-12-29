"""Offline regression tests: no AWS credentials, no PostgreSQL required."""
import io
import json
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from uuid import UUID
from processor import *
from repository import Repository, Retryable
from handler import handle_unit, process_records, lambda_handler

UID=UUID("11223344-5566-7788-99aa-bbccddeeff00")
V=[1.0]+[0.0]*1023
S=(Section("U01-S01","S3","## 저장\n"+("객체 저장소 설명. "*20)+"\n## 보안\n"+("권한 제어 설명. "*20)),)
KEY1,RAW=encode_manifest(UID,S)
M=parse_manifest(RAW,KEY1)

def row(i,c,b):
    return dict(chunk_index=i,section_code=c,body=b,model_id="embedding",dimensions=1024,embedding=json.dumps(V))

class FakeRepo:
    same=staticmethod(Repository.same)
    def __init__(self,rows=(),status=None):
        self.rows=list(rows)
        self.doc=None if status is None else dict(status=status)
        self.failed=False;self.commits=0;self.stale=False;self.busy=False;self.begun=False
    @contextmanager
    def unit_lock(self,uid):
        if self.busy:raise Retryable("unit_busy")
        yield
    def snapshot(self,m):
        if self.stale:raise Rejected("stale_or_unregistered_sections")
        return "unit"
    def model(self):return "embedding"
    def current(self,uid):return self.doc
    def existing_chunks(self,d):return self.rows
    def begin(self,m,k,t,unchanged):
        self.begun=True
        if not unchanged:self.doc={"status":"processing"}
    def fail(self,m,k):
        self.failed=True
        if self.doc and self.doc["status"]=="processing":self.doc["status"]="failed"
    def commit(self,m,k,desired,model,vectors):
        self.snapshot(m)
        self.commits+=1
        same=self.same(self.rows,desired,model)
        if not same:
            assert len(vectors)==len(desired)
            self.rows=[row(i,c,b) for i,(c,b) in enumerate(desired)]
        self.doc={"status":"ready"}
        return dict(status="ready",reused=same,chunks=len(desired))

class FakeS3:
    def __init__(self,raw=RAW):self.raw=raw;self.gets=[];self.puts=[]
    def get_object(self,**kw):self.gets.append(kw);return {"Body":io.BytesIO(self.raw)}
    def put_object(self,**kw):self.puts.append(kw)

def event(key=KEY1,bucket="content"):
    return {"Records":[{"eventSource":"aws:s3","eventName":"ObjectCreated:Put",
        "s3":{"bucket":{"name":bucket},"object":{"key":key,"versionId":"test-version"}}}]}

@contextmanager
def fake_connect():yield object()

class Tests(unittest.TestCase):
    def test_01_manifest_roundtrip(self):
        self.assertEqual(M.sections,S)
        self.assertEqual(parse_key(KEY1)[0],UID)
    def test_02_preserve_heading_split(self):
        self.assertEqual(len(chunks(M)),2)
        self.assertTrue(chunks(M)[0][1].startswith("S3\n## 저장"))
        self.assertEqual(split("짧음\n## A\n"+("a"*150)),["짧음\n\n## A\n"+("a"*150)])
    def test_03_digest_tamper(self):
        with self.assertRaises(Rejected):parse_manifest(RAW+b" ",KEY1)
    def test_04_wrong_prefix(self):
        with self.assertRaises(Rejected):parse_key(KEY1.replace("raw/","processed/"))
    def test_05_duplicate_section(self):
        with self.assertRaises(Rejected):encode_manifest(UID,S+S)
    def test_06_vector_normalization(self):
        self.assertEqual(vector([5.0]+[0.0]*1023),V)
    def test_07_bad_vectors(self):
        for v in ([0]*1024,[float("nan")]*1024,[1]*10,[True]*1024):
            with self.subTest(v=len(v)),self.assertRaises(ValueError):vector(v)
    def test_08_same_model_input_type(self):
        self.assertEqual(embedding_request("x"),dict(texts=["x"],input_type="search_document",
                         embedding_types=["float"],output_dimension=1024,truncate="NONE"))
    def test_09_first_ingest(self):
        r=FakeRepo();calls=[]
        self.assertEqual(handle_unit(r,M,KEY1,lambda b: (calls.append(b),V)[1])["chunks"],2)
        self.assertEqual(len(calls),2);self.assertEqual(r.doc["status"],"ready")
    def test_10_duplicate_no_model_call(self):
        r=FakeRepo([row(i,c,b) for i,(c,b) in enumerate(chunks(M))],"ready")
        self.assertTrue(handle_unit(r,M,KEY1,lambda _:self.fail("duplicate charged"))["reused"])
    def test_11_partial_reuse(self):
        r=FakeRepo([row(0,*chunks(M)[0]),row(1,"U01-S01","old body")],"ready")
        calls=[]
        handle_unit(r,M,KEY1,lambda b:(calls.append(b),V)[1])
        self.assertEqual(calls,[chunks(M)[1][1]])
    def test_12_failed_embedding_preserves_rows(self):
        old=[row(0,"U01-S01","old body")];r=FakeRepo(old,"ready")
        with self.assertRaises(ValueError):handle_unit(r,M,KEY1,lambda _:[1])
        self.assertEqual(r.rows,old);self.assertTrue(r.failed);self.assertEqual(r.commits,0)
        self.assertEqual(r.doc["status"],"failed")
    def test_13_stale_before_paid_call(self):
        r=FakeRepo();r.stale=True
        with self.assertRaises(Rejected):handle_unit(r,M,KEY1,lambda _:self.fail("stale charged"))
        self.assertFalse(r.begun)
    def test_14_stale_after_embedding(self):
        r=FakeRepo()
        def embed(_):r.stale=True;return V
        with self.assertRaises(Rejected):handle_unit(r,M,KEY1,embed)
        self.assertEqual(r.commits,0);self.assertTrue(r.failed)
    def test_15_lock_busy(self):
        r=FakeRepo();r.busy=True
        with self.assertRaises(Retryable):handle_unit(r,M,KEY1,lambda _:self.fail("busy charged"))
    def test_16_corrupt_cache_recomputed(self):
        old=[row(i,c,b) for i,(c,b) in enumerate(chunks(M))]
        old[1]["embedding"]=json.dumps([0]*1024)
        calls=[];r=FakeRepo(old,"ready")
        handle_unit(r,M,KEY1,lambda b:(calls.append(b),V)[1])
        self.assertEqual(len(calls),1)
    def test_17_s3_success_and_status(self):
        s3=FakeS3()
        with patch("handler.Repository",return_value=FakeRepo()):
            result=process_records(event(),None,s3,fake_connect,lambda _:V,"content")
        self.assertEqual(s3.gets[0]["VersionId"],"test-version")
        self.assertTrue(s3.puts[0]["Key"].startswith("processed/"))
        self.assertEqual(result["results"][0]["status"],"ready")
        self.assertNotIn(S[0].body_markdown,s3.puts[0]["Body"].decode())
    def test_18_s3_reject_tampered(self):
        s3=FakeS3(RAW+b" ")
        result=process_records(event(),None,s3,fake_connect,lambda _:self.fail("tampered charged"),"content")
        self.assertEqual(result["results"][0]["status"],"rejected")
    def test_19_s3_wrong_bucket(self):
        s3=FakeS3()
        with self.assertRaises(Rejected):process_records(event(bucket="other"),None,s3,fake_connect,lambda _:V,"content")
        self.assertFalse(s3.gets)
    def test_20_s3_failure_sanitized(self):
        s3=FakeS3()
        def failure(_):raise RuntimeError("credential-example")
        with patch("handler.Repository",return_value=FakeRepo()):
            with self.assertRaisesRegex(Retryable,"content_processing_failed"):
                process_records(event(),None,s3,fake_connect,failure,"content")
        self.assertNotIn("credential-example",s3.puts[0]["Body"].decode())
    def test_21_deadline_before_embedding(self):
        r=FakeRepo()
        class Context:
            def get_remaining_time_in_millis(self):return 1000
        with self.assertRaises(Retryable):handle_unit(r,M,KEY1,lambda _:self.fail("deadline charged"),Context())
        self.assertTrue(r.failed)

    def test_22_s3_notification_test_event(self):
        with patch("handler.dependencies",side_effect=AssertionError("unexpected AWS call")):
            self.assertEqual(lambda_handler({"Service":"Amazon S3","Event":"s3:TestEvent"},None),{"results":[]})

    def test_23_no_source_body_in_error(self):
        with patch("handler.dependencies",side_effect=RuntimeError("secret-value")):
            with self.assertRaisesRegex(Retryable,"content_processor_configuration_failed"):
                lambda_handler(event(),None)

if __name__=="__main__":unittest.main(verbosity=2)
