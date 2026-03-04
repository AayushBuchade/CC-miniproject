#!/bin/bash
set -eu

########################################
# 1. Install Dependencies
########################################
sudo dnf install -y python3 python3-pip
pip3 install --no-cache-dir boto3 msgpack-rpc-python uploadserver ec2-metadata

########################################
# 2. Prepare upload directory (ALWAYS CLEAN ON BOOT)
########################################
mkdir -p /home/ec2-user/files
rm -f /home/ec2-user/files/*

########################################
# 3. Start uploadserver WITH allow-replace
########################################
python3 -m uploadserver 5058 \
    --directory /home/ec2-user/files \
    --allow-replace &

########################################
# 4. autojoin.py (INCLUDE SKIP-MIGRATE-FIRST-BOOT)
########################################
cat << 'EOF' > /home/ec2-user/autojoin.py
#!/usr/bin/env python3
import os
import time
import subprocess
import boto3
import msgpackrpc
import hashlib
import warnings
import logging

###############################
# SUPPRESS ALL NOISE LOGGERS
###############################
warnings.filterwarnings("ignore")
logging.getLogger("tornado.general").setLevel(logging.CRITICAL)
logging.getLogger("tornado.application").setLevel(logging.CRITICAL)
logging.getLogger("msgpackrpc").setLevel(logging.CRITICAL)
logging.getLogger("boto3").setLevel(logging.CRITICAL)
logging.getLogger("botocore").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)

REGION = "ap-northeast-1"
KAD_PORT = 5057
UPLOAD_PORT = 5058
FILES_DIR = "/home/ec2-user/files"

DISCOVER_INTERVAL = 3
JOIN_INTERVAL = 2
MIGRATE_INTERVAL = 10
MAX_DISCOVER = 10
MAX_JOIN = 10
REPLICA_N = 3


###############################################################
# EC2 Metadata
###############################################################
def meta(path: str) -> str:
    token = subprocess.check_output([
        "curl","-s","-X","PUT",
        "http://169.254.169.254/latest/api/token",
        "-H","X-aws-ec2-metadata-token-ttl-seconds:21600"
    ]).decode().strip()

    return subprocess.check_output([
        "curl","-s",
        "-H",f"X-aws-ec2-metadata-token:{token}",
        f"http://169.254.169.254/latest/meta-data/{path}"
    ]).decode().strip()


###############################################################
# SHA1
###############################################################
def sha1(s: str) -> str:
    import hashlib
    return hashlib.sha1(s.encode()).hexdigest()


###############################################################
# Discover nodes in ASG
###############################################################
def discover(my_ip: str, instance_id: str):
    asg = boto3.client("autoscaling", region_name=REGION)
    ec2 = boto3.client("ec2", region_name=REGION)

    groups = asg.describe_auto_scaling_groups()["AutoScalingGroups"]

    asg_name = None
    for g in groups:
        for inst in g["Instances"]:
            if inst["InstanceId"] == instance_id:
                asg_name = g["AutoScalingGroupName"]
                break
        if asg_name:
            break

    if not asg_name:
        return []

    for _ in range(MAX_DISCOVER):
        grp = asg.describe_auto_scaling_groups(
            AutoScalingGroupNames=[asg_name]
        )["AutoScalingGroups"][0]

        ids = [
            i["InstanceId"]
            for i in grp["Instances"]
            if i["LifecycleState"] == "InService"
        ]

        if not ids:
            time.sleep(DISCOVER_INTERVAL)
            continue

        desc = ec2.describe_instances(InstanceIds=ids)

        others = []
        for r in desc["Reservations"]:
            for inst in r["Instances"]:
                ip = inst.get("PrivateIpAddress")
                if ip and ip != my_ip:
                    others.append(ip)

        if others:
            print("Discovered other nodes:", others, flush=True)
            return others

        time.sleep(DISCOVER_INTERVAL)

    return []


###############################################################
# Wait for kad
###############################################################
def wait_kad(my_ip: str):
    for _ in range(30):
        try:
            cli = msgpackrpc.Client(msgpackrpc.Address(my_ip, KAD_PORT))
            cli.call("ping")
            cli.close()
            print("kad ready.", flush=True)
            return
        except:
            time.sleep(1)


###############################################################
# Migration + replication
###############################################################
def migrate(my_ip: str):
    if not os.path.isdir(FILES_DIR):
        return

    files = [
        f for f in os.listdir(FILES_DIR)
        if os.path.isfile(os.path.join(FILES_DIR, f))
    ]

    for filename in files:
        path = os.path.join(FILES_DIR, filename)
        key = sha1(filename)

        # ask kad
        try:
            cli = msgpackrpc.Client(msgpackrpc.Address(my_ip, KAD_PORT))
            nearest = cli.call("find_node", key)
            cli.close()
        except:
            continue

        if not nearest:
            continue

        # normalize
        ips = []
        for n in nearest:
            ips.append(n.decode() if isinstance(n, bytes) else str(n))

        replica_set = ips[:REPLICA_N]

        # replicate to other nodes in replica_set
        for ip in replica_set:
            if ip == my_ip:
                continue
            try:
                subprocess.check_output([
                    "curl","-s","-X","POST", f"http://{ip}:{UPLOAD_PORT}/upload",
                    "-F", f"files=@{path}"
                ])
            except:
                pass

        # if I'm NOT in replica_set, delete
        if my_ip not in replica_set:
            print(f"[migrate+replica] drop {filename} from {my_ip}", flush=True)
            try:
                os.remove(path)
            except:
                pass


###############################################################
# MAIN
###############################################################
def main():
    my_ip = meta("local-ipv4")
    public_ip = meta("public-ipv4")
    instance_id = meta("instance-id")

    print("This node:", my_ip, public_ip, flush=True)

    # Start kad
    subprocess.Popen(["/home/ec2-user/kad", my_ip, str(KAD_PORT)])
    wait_kad(my_ip)

    # Discover others
    others = discover(my_ip, instance_id)

    # FIRST NODE → create()
    if not others:
        print("No nodes → create()", flush=True)
        cli = msgpackrpc.Client(msgpackrpc.Address(my_ip, KAD_PORT))
        cli.call("create")
        cli.close()
        print("create done.", flush=True)

    # JOIN existing system
    else:
        bootstrap = others[0]
        print("bootstrap =", bootstrap, flush=True)

        contact = None
        for _ in range(MAX_JOIN):
            try:
                cli = msgpackrpc.Client(msgpackrpc.Address(bootstrap, KAD_PORT))
                contact = cli.call("ping")
                cli.close()
                break
            except:
                time.sleep(JOIN_INTERVAL)

        if contact is not None:
            for _ in range(MAX_JOIN):
                try:
                    cli2 = msgpackrpc.Client(msgpackrpc.Address(my_ip, KAD_PORT))
                    cli2.call("join", contact)
                    cli2.close()
                    print("Join OK", flush=True)
                    break
                except:
                    time.sleep(JOIN_INTERVAL)

    ###############################################################
    # SKIP MIGRATE DURING FIRST BOOT IF FILES EMPTY
    ###############################################################
    if os.listdir(FILES_DIR):
        migrate(my_ip)

    ###############################################################
    # MIGRATION DAEMON
    ###############################################################
    while True:
        time.sleep(MIGRATE_INTERVAL)
        migrate(my_ip)


if __name__ == "__main__":
    main()
EOF

chmod +x /home/ec2-user/autojoin.py
python3 /home/ec2-user/autojoin.py &
