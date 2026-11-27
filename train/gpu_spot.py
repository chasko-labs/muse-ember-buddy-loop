"""launch a one-off spot gpu instance for a training or render job, cheapest current spot price first, and log every
attempt to docs/gpu-launch-log.tsv: time, market, type, az, outcome, error, seconds to running, seconds to ssm online,
spot price and on-demand list price. GPU_PROFILE/GPU_REGION (default ${GPU_PROFILE} <account-id>, us-west-2), the gpu pool's private subnets
and instance role; Deep Learning Base OSS Nvidia Driver AMI with a 200 GB root (the pool's 160 GB root filled up).
the instance is tagged Project=meta-ember-make-my-cat and terminates on shutdown or spot interruption.
  launch [type ...]      -> prints the instance id
  log-ondemand <type> <az> <outcome> [secs_running] [secs_ssm] [note]   record an on-demand pool start
  wait <max-seconds> [type ...]   retry every 5 minutes until capacity or the deadline
  terminate <id>"""
import csv, os, sys, time, datetime
import boto3
from botocore.exceptions import ClientError
from pathlib import Path

S = boto3.Session(profile_name=os.environ["GPU_PROFILE"], region_name=os.environ.get("GPU_REGION", "us-west-2"))
EC2, SSM = S.client("ec2"), S.client("ssm")
LOG = Path(__file__).resolve().parent.parent / "docs/gpu-launch-log.tsv"
AMI = "<ami-id>"   # Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 22.04) 20261113
# 2c comes from this repo's infra/gpu-subnet-2c.yaml (stack meta-ember-gpu-subnet-2c); 2a and 2b are herald-devenv-dev's
SUBNETS = {"us-west-2a": "<subnet-id>", "us-west-2b": "<subnet-id>",
           "us-west-2c": "<subnet-id>"}
SG = "<sg-id>"
PROFILE = "arn:aws:iam::<account-id>:instance-profile/<gpu-instance-profile>"
TYPES = ["g6.xlarge", "g5.xlarge", "g6.2xlarge", "g5.2xlarge"]
ON_DEMAND = {"g6.xlarge": 0.8048, "g5.xlarge": 1.006, "g6.2xlarge": 0.9776, "g5.2xlarge": 1.212}  # us-west-2 list, Linux
COLS = ["ts", "market", "type", "az", "outcome", "error", "secs_to_running", "secs_to_ssm", "spot_price", "on_demand_price", "instance", "note"]


def log(**r):
    new = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, COLS, delimiter="\t", extrasaction="ignore")
        if new: w.writeheader()
        w.writerow({"ts": datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%dT%H:%M:%SZ"), **r})


def spot_prices(types):
    h = EC2.describe_spot_price_history(InstanceTypes=types, ProductDescriptions=["Linux/UNIX"],
                                        StartTime=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))["SpotPriceHistory"]
    return {(p["InstanceType"], p["AvailabilityZone"]): float(p["SpotPrice"]) for p in h if p["AvailabilityZone"] in SUBNETS}


def launch(types):
    prices = spot_prices(types)
    for (t, az), price in sorted(prices.items(), key=lambda kv: kv[1]):
        t0 = time.time()
        try:
            r = EC2.run_instances(
                ImageId=AMI, InstanceType=t, MinCount=1, MaxCount=1, SubnetId=SUBNETS[az], SecurityGroupIds=[SG],
                IamInstanceProfile={"Arn": PROFILE}, InstanceInitiatedShutdownBehavior="terminate",
                InstanceMarketOptions={"MarketType": "spot", "SpotOptions": {"SpotInstanceType": "one-time",
                                                                              "InstanceInterruptionBehavior": "terminate"}},
                BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 200, "VolumeType": "gp3", "DeleteOnTermination": True}}],
                MetadataOptions={"HttpTokens": "required"},
                TagSpecifications=[{"ResourceType": "instance", "Tags": [
                    {"Key": "Name", "Value": "buddy-train-spot"}, {"Key": "Project", "Value": "meta-ember-make-my-cat"},
                    {"Key": "IaCPath", "Value": "meta-ember-make-my-cat/train/gpu_spot.py"}]}])
        except ClientError as e:
            code = e.response["Error"]["Code"]
            log(market="spot", type=t, az=az, outcome="no launch", error=code, spot_price=price, on_demand_price=ON_DEMAND.get(t))
            print(f"{t} {az} ${price}: {code}", file=sys.stderr); continue
        iid = r["Instances"][0]["InstanceId"]
        EC2.get_waiter("instance_running").wait(InstanceIds=[iid], WaiterConfig={"Delay": 5, "MaxAttempts": 120})
        t_run = time.time() - t0
        t_ssm = None
        for _ in range(120):   # bounded: 10 min
            info = SSM.describe_instance_information(Filters=[{"Key": "InstanceIds", "Values": [iid]}])["InstanceInformationList"]
            if info and info[0]["PingStatus"] == "Online": t_ssm = time.time() - t0; break
            time.sleep(5)
        log(market="spot", type=t, az=az, outcome="running" if t_ssm else "running, ssm never online", secs_to_running=round(t_run),
            secs_to_ssm=round(t_ssm) if t_ssm else "", spot_price=price, on_demand_price=ON_DEMAND.get(t), instance=iid)
        print(f"{t} {az} ${price}/h (on-demand ${ON_DEMAND.get(t)}): running in {t_run:.0f}s, ssm in {t_ssm and round(t_ssm)}s", file=sys.stderr)
        print(iid)
        return iid
    raise SystemExit("no spot capacity for any type in any subnet")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "launch": launch(sys.argv[2:] or TYPES)
    elif cmd == "wait":   # wait <max-seconds> [type ...]: retry the whole price-ordered sweep every 5 minutes
        deadline = time.time() + int(sys.argv[2]); t0 = time.time()
        while True:
            try:
                iid = launch(sys.argv[3:] or TYPES)
                log(market="spot", outcome="waited", secs_to_running="", note=f"capacity after {round(time.time() - t0)}s of retries", instance=iid)
                break
            except SystemExit:
                if time.time() > deadline:
                    log(market="spot", outcome="gave up", note=f"no capacity after {round(time.time() - t0)}s"); raise
                time.sleep(300)
    elif cmd == "log-ondemand":
        a = sys.argv[2:] + [""] * 6
        log(market="on-demand", type=a[0], az=a[1], outcome=a[2], secs_to_running=a[3], secs_to_ssm=a[4], note=a[5],
            on_demand_price=ON_DEMAND.get(a[0]))
    elif cmd == "terminate":
        EC2.terminate_instances(InstanceIds=[sys.argv[2]]); print("terminating", sys.argv[2])
