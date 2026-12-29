"""S3 event -> verified registered unit -> Cohere Embed v4 -> atomic pgvector."""
import json
import os
import logging
from urllib.parse import unquote_plus
from processor import (MODEL, REGION, MAX_BYTES, Rejected, parse_key, parse_manifest,
                       chunks, embedding_request, vector)
from repository import Repository, Retryable

log=logging.getLogger(__name__)
log.setLevel(logging.INFO)

def guard_time(context):
    if context is not None and context.get_remaining_time_in_millis() < 8000:
        raise Retryable("invocation_time_remaining")

def handle_unit(repo, manifest, key, embed, context=None):
    desired=chunks(manifest)
    with repo.unit_lock(manifest.unit_id):
        title=repo.snapshot(manifest)
        model=repo.model()
        doc=repo.current(manifest.unit_id)
        old=repo.existing_chunks(doc)
        unchanged=repo.same(old,desired,model)
        repo.begin(manifest,key,title,unchanged)
        try:
            # Exact matching existing ready chunks require no Bedrock calls.
            if unchanged:
                vectors=[]
            else:
                # Reuse unchanged child texts (including after heading shifts).
                cached={}
                for r in old:
                    if r["model_id"]==model and r["dimensions"]==1024:
                        try: cached[r["section_code"],r["body"]]=vector(json.loads(r["embedding"]))
                        except (ValueError,TypeError,OverflowError): pass
                vectors=[]
                for code,body in desired:
                    guard_time(context)
                    if (code,body) not in cached:
                        cached[code,body]=vector(embed(body))
                    vectors.append(cached[code,body])
            guard_time(context)
            return repo.commit(manifest,key,desired,model,vectors)
        except Exception:
            repo.fail(manifest,key)
            raise

def dependencies():
    import boto3
    import psycopg
    from psycopg.rows import dict_row
    from botocore.config import Config
    region=os.environ.get("AWS_TUTOR_REGION",REGION)
    if region!=REGION or os.environ.get("EMBEDDING_MODEL_ID")!=MODEL:
        raise RuntimeError("embedding_configuration_mismatch")
    conf=Config(connect_timeout=3,read_timeout=12,retries={"total_max_attempts":2})
    s3=boto3.client("s3",region_name=region,config=conf)
    secrets=boto3.client("secretsmanager",region_name=region,config=conf)
    bedrock=boto3.client("bedrock-runtime",region_name=region,config=conf)
    secret=json.loads(secrets.get_secret_value(SecretId=os.environ["DB_APP_SECRET_ARN"])["SecretString"])
    def connect():
        return psycopg.connect(host=os.environ["DB_HOST"], port=int(secret.get("port",5432)),
            dbname=secret.get("dbname") or os.environ["DB_NAME"],user=secret["username"],password=secret["password"],
            sslmode="verify-full",sslrootcert=os.environ["DB_SSLROOTCERT"],connect_timeout=5,
            autocommit=True,row_factory=dict_row)
    def embed(body):
        res=bedrock.invoke_model(modelId=MODEL,body=json.dumps(embedding_request(body)),
                                 contentType="application/json",accept="application/json")
        return json.loads(res["body"].read())["embeddings"]["float"][0]
    return s3,connect,embed

def process_records(event, context, s3, connect, embed, bucket):
    results=[]
    for record in event.get("Records",[]):
        guard_time(context)
        if record.get("eventSource")!="aws:s3" or not record.get("eventName","").startswith("ObjectCreated:"):
            raise Rejected("unsupported_event")
        s=record["s3"]
        if s["bucket"]["name"]!=bucket:
            raise Rejected("unexpected_bucket")
        key=unquote_plus(s["object"]["key"])
        uid,digest=parse_key(key)
        result_key=f"processed/{uid}/{digest}.json"
        def report(data):
            # No source body, credentials or exception text in result/logs.
            data={"unit_id":str(uid),"source_key":key,**data}
            s3.put_object(Bucket=bucket,Key=result_key,Body=json.dumps(data).encode(),ContentType="application/json")
            log.info("content_processing unit=%s status=%s",uid,data["status"])
            results.append(data)
        try:
            args={"Bucket":bucket,"Key":key}
            if s["object"].get("versionId") not in (None,"null"):
                args["VersionId"]=s["object"]["versionId"]
            obj=s3.get_object(**args)
            stream=obj["Body"]
            try:raw=stream.read(MAX_BYTES+1)
            finally:stream.close()
            manifest=parse_manifest(raw,key)
            with connect() as db:
                result=handle_unit(Repository(db),manifest,key,embed,context)
            report(result)
        except Rejected as e:
            report({"status":"rejected","reason":str(e)})
        except Exception:
            report({"status":"failed","reason":"retryable_processing_failure"})
            # Raise sanitized exception: Lambda asynchronous retry/DLQ remains active.
            raise Retryable("content_processing_failed") from None
    return {"results":results}

def lambda_handler(event,context):
    if isinstance(event,dict) and event.get("Service")=="Amazon S3" and event.get("Event")=="s3:TestEvent":
        return {"results":[]}
    if not isinstance(event,dict) or not event.get("Records"):
        raise ValueError("missing_s3_records")
    try:
        s3,connect,embed=dependencies()
    except Exception:
        raise Retryable("content_processor_configuration_failed") from None
    return process_records(event,context,s3,connect,embed,os.environ["S3_CONTENT_BUCKET"])
