# spot launcher: cheapest price first, every attempt logged

from `train/gpu_spot.py`

```python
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
```
