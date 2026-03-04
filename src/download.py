#!/usr/bin/python3

import sys
import requests
import msgpackrpc
import hashlib
import subprocess
import boto3

# ============================
# AWS Credential (same as upload)
# ============================
session = boto3.Session(
    aws_access_key_id="",
    aws_secret_access_key="",
    region_name="ap-northeast-1"
)
asg = session.client("autoscaling")
ec2 = session.client("ec2")

REGION = "ap-northeast-1"
REPLICATION_FACTOR = 3


# ============================
# Helpers
# ============================
def sha1(s):
    return hashlib.sha1(s.encode()).hexdigest()


def rpc_client(ip):
    return msgpackrpc.Client(msgpackrpc.Address(ip, 5057))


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


def get_asg_ips():
    """Return all private IPs in the same ASG as this instance."""
    instance_id = meta("instance-id")

    groups = asg.describe_auto_scaling_groups()["AutoScalingGroups"]
    asg_name = None

    for g in groups:
        for inst in g["Instances"]:
            if inst["InstanceId"] == instance_id:
                asg_name = g["AutoScalingGroupName"]
                break
        if asg_name:
            break

    grp = asg.describe_auto_scaling_groups(
        AutoScalingGroupNames=[asg_name]
    )["AutoScalingGroups"][0]

    ids = [
        i["InstanceId"] for i in grp["Instances"]
        if i["LifecycleState"] == "InService"
    ]

    desc = ec2.describe_instances(InstanceIds=ids)

    ips = []
    for r in desc["Reservations"]:
        for inst in r["Instances"]:
            ips.append(inst["PrivateIpAddress"])

    return sorted(list(set(ips)))


# ============================
# MAIN
# ============================
filename = sys.argv[1]
bootstrap_ip = sys.argv[2]

client = rpc_client(bootstrap_ip)
all_ips = get_asg_ips()

print("All ASG nodes:", all_ips)

downloaded_chunks = []
idx = 1

while True:
    chunk_name = f"{filename}___chunk_{idx:04d}"
    h = sha1(chunk_name)

    # find owner + full Kademlia-sorted candidate list
    try:
        nearest = client.call("find_node", h)
    except Exception as e:
        print("find_node failed:", e)
        break

    # Normalize
    nearest_ips = []
    for n in nearest:
        ip = n.decode() if isinstance(n, bytes) else n
        nearest_ips.append(ip)

    # Take the first 3 nodes as replicas (THIS MATCHES autojoin.py EXACTLY)
    replicas = nearest_ips[:REPLICATION_FACTOR]

    print(f"\nChunk {idx}: {chunk_name}")
    print(f" replicas =", replicas)

    chunk_data = None

    # try each replica
    for ip in replicas:
        try:
            url = f"http://{ip}:5058/{chunk_name}"
            r = requests.get(url, timeout=4)

            if r.status_code == 200:
                print(f"   -> fetched from {ip}")
                chunk_data = r.content
                break
            else:
                print(f"   -> {ip} returned {r.status_code}")

        except Exception as e:
            print(f"   -> FAILED contacting {ip}: {e}")

    if chunk_data is None:
        # If no replica has this chunk, then file ends
        break

    downloaded_chunks.append(chunk_data)
    idx += 1


# ============================
# Merge output
# ============================
if not downloaded_chunks:
    print("\nNo chunks downloaded.")
    sys.exit(1)

outname = f"downloaded_{filename}"
with open(outname, "wb") as f:
    for chk in downloaded_chunks:
        f.write(chk)

print(f"\nRestored file to {outname}")
print("Total chunks merged:", len(downloaded_chunks))
