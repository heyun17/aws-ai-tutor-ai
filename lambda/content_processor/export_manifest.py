"""Export a registered unit as immutable UTF-8 JSON; no AWS upload or DB writes."""
import argparse
import os
from pathlib import Path
from uuid import UUID
from processor import Section, encode_manifest, chunks, parse_manifest

def main():
    import psycopg
    from psycopg.rows import dict_row
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit-id",required=True,type=UUID)
    parser.add_argument("--out",type=Path,default=Path("out"))
    args=parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"],row_factory=dict_row) as db:
        db.execute("SET TRANSACTION READ ONLY")
        rows=db.execute("SELECT code,title,body_markdown FROM sections WHERE unit_id=%s ORDER BY sort_order,code",(args.unit_id,)).fetchall()
    key,raw=encode_manifest(args.unit_id,tuple(Section(**r) for r in rows))
    count=len(chunks(parse_manifest(raw,key)))
    path=args.out/key
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(raw)
    print(f"{path}: {len(rows)} sections, {count} chunks")
    print(f"S3 object key: {key}")

if __name__=="__main__":
    main()
