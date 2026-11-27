"""move files between this machine and the gpu host through the project bucket with presigned urls (the host role has
no s3 permissions for these transfers: a presigned url carries the permissions of the DATA_PROFILE/DATA_REGION session that
made it, so the host needs none for them. urls expire in 1 hour. the v0.7 host jobs (host_restyle.sh, host_train.sh) do not use
urls: they sync to s3 with the instance role, which needs s3 read, write and delete on run-7/*.
  up <local-file> <key>                 upload a local file, print a presigned GET url for the host
  get-script <host-dir> <key-prefix> <name> ...   write a host script that PUTs each host file to s3 (run via hostrun)
  down <key-prefix> <local-dir>         download every object under a prefix"""
import os, sys, boto3
from pathlib import Path
B = os.environ.get("DATA_BUCKET", "${BUCKET}")
s3 = boto3.Session(profile_name=os.environ["DATA_PROFILE"], region_name=os.environ.get("DATA_REGION", "us-east-1")).client("s3")
cmd = sys.argv[1]
if cmd == "up":
    s3.upload_file(sys.argv[2], B, sys.argv[3])
    print(s3.generate_presigned_url("get_object", Params={"Bucket": B, "Key": sys.argv[3]}, ExpiresIn=3600))
elif cmd == "get-script":
    d, pre, names = sys.argv[2], sys.argv[3], sys.argv[4:]
    print("#!/bin/bash\nset -e")
    for n in names:
        u = s3.generate_presigned_url("put_object", Params={"Bucket": B, "Key": f"{pre}/{n}"}, ExpiresIn=3600)
        print(f"curl -sf -X PUT -T '{d}/{n}' '{u}' && echo 'put {n}'")
elif cmd == "down":
    pre, out = sys.argv[2], Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=B, Prefix=pre + "/"):
        for o in page.get("Contents", []):
            dst = out / o["Key"][len(pre) + 1:]; dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or dst.stat().st_size != o["Size"]: s3.download_file(B, o["Key"], str(dst))
            print("got", dst.name)
