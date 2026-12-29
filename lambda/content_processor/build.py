"""Build a Python 3.12 Linux x86_64 Lambda zip. Wheel download requires internet."""
import argparse
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rds-ca",required=True,type=Path,help="AWS RDS CA bundle obtained and verified by infrastructure owner")
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    if not a.rds_ca.is_file() or b"-----BEGIN CERTIFICATE-----" not in a.rds_ca.read_bytes():
        p.error("RDS CA PEM bundle is required")
    with tempfile.TemporaryDirectory() as t:
        stage=Path(t)
        subprocess.run([sys.executable,"-m","pip","install","--no-compile","--only-binary=:all:",
            "--platform","manylinux2014_x86_64","--platform","manylinux_2_17_x86_64",
            "--platform","manylinux_2_28_x86_64","--platform","manylinux_2_34_x86_64",
            "--implementation","cp","--python-version","3.12",
            "--abi","cp312","--target",str(stage),"-r",str(ROOT/"requirements.txt")],check=True)
        for name in ("handler.py","processor.py","repository.py"):
            shutil.copy2(ROOT/name,stage/name)
        shutil.copy2(a.rds_ca,stage/"rds-ca.pem")
        a.out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(a.out,"w",zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                if f.is_file():z.write(f,f.relative_to(stage))
    print(a.out)

if __name__=="__main__":
    main()
