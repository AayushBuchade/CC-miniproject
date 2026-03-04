#!/usr/bin/python3

import sys
import requests
import msgpackrpc
import hashlib
import boto3
import subprocess

# ============================
# AWS Credential
# ============================
session = boto3.Session(
    aws_access_key_id="",
    aws_secret_access_key="",
    region_name="ap-northeast-1"
)
asg = session.client("autoscaling")
ec2 = session.client("ec2")

REGION = "ap-northeast-1"
CHUNK_SIZE = 1024 * 256        # 256 KB
REPLICATION_FACTOR = 3         # 3 副本


# ============================
# Helpers
# ============================
def sha1(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


def rpc_client(ip: str):
    return msgpackrpc.Client(msgpackrpc.Address(ip, 5057))


def meta(path: str) -> str:
    """Get EC2 metadata via IMDSv2."""
    token = subprocess.check_output([
        "curl", "-s", "-X", "PUT",
        "http://169.254.169.254/latest/api/token",
        "-H", "X-aws-ec2-metadata-token-ttl-seconds:21600"
    ]).decode().strip()

    return subprocess.check_output([
        "curl", "-s",
        "-H", f"X-aws-ec2-metadata-token:{token}",
        f"http://169.254.169.254/latest/meta-data/{path}"
    ]).decode().strip()


def get_asg_ips():
    """Return all private IPs in the same ASG as this instance."""
    instance_id = meta("instance-id")

    groups = asg.describe_auto_scaling_groups()["AutoScalingGroups"]
    asg_name = None

    # find ASG name that contains me
    for g in groups:
        for inst in g["Instances"]:
            if inst["InstanceId"] == instance_id:
                asg_name = g["AutoScalingGroupName"]
                break
        if asg_name:
            break

    if not asg_name:
        return []

    grp = asg.describe_auto_scaling_groups(
        AutoScalingGroupNames=[asg_name]
    )["AutoScalingGroups"][0]

    ids = [
        i["InstanceId"] for i in grp["Instances"]
        if i["LifecycleState"] == "InService"
    ]

    if not ids:
        return []

    desc = ec2.describe_instances(InstanceIds=ids)

    ips = []
    for r in desc["Reservations"]:
        for inst in r["Instances"]:
            ip = inst.get("PrivateIpAddress")
            if ip:
                ips.append(ip)

    # unique + sorted just for穩定輸出
    return sorted(list(set(ips)))


# ============================
# MAIN
# ============================
if len(sys.argv) != 3:
    print(f"Usage: {sys.argv[0]} <filename> <bootstrap_ip>")
    sys.exit(1)

filename = sys.argv[1]
bootstrap_ip = sys.argv[2]

# 建立 RPC client
client = rpc_client(bootstrap_ip)

# 取得 ASG 所有節點 IP
all_ips = get_asg_ips()
print("All ASG nodes:", all_ips)

# 讀檔
with open(filename, "rb") as f:
    data = f.read()

# 切 chunk
chunks = [data[i:i + CHUNK_SIZE] for i in range(0, len(data), CHUNK_SIZE)]
if not chunks:
    chunks = [b""]

print(f"Total chunks = {len(chunks)}")

# 上傳每個 chunk，確保 3 副本
for idx, chunk in enumerate(chunks, start=1):

    chunk_name = f"{filename}___chunk_{idx:04d}"
    h = sha1(chunk_name)

    # 用 Kademlia 找 primary owner（只用第一個元素）
    try:
        nearest = client.call("find_node", h)
    except Exception as e:
        print(f"\nChunk {idx}: {chunk_name}")
        print("  find_node failed:", e)
        continue

    if not nearest:
        print(f"\nChunk {idx}: {chunk_name}")
        print("  find_node returned empty list, skip.")
        continue

    first = nearest[0]
    if isinstance(first, bytes):
        owner_ip = first.decode()
    else:
        owner_ip = str(first)

    # 從 ASG 節點中選出副本集合：優先 owner，再補其他節點直到 3 個
    replicas = []
    if owner_ip:
        replicas.append(owner_ip)

    for ip in all_ips:
        if ip not in replicas:
            replicas.append(ip)
        if len(replicas) >= REPLICATION_FACTOR:
            break

    # 如果 ASG 節點不足 3 台，也沒關係，最多能給幾台就幾台
    print(f"\nChunk {idx}: {chunk_name}")
    print(f"  primary owner = {owner_ip}")
    print(f"  replicas      = {replicas}")

    # 實際上傳到每個 replica 的 uploadserver
    for ip in replicas:
        try:
            url = f"http://{ip}:5058/upload"
            files = {"files": (chunk_name, chunk)}
            resp = requests.post(url, files=files, timeout=4)
            print(f"    -> upload to {ip}: {resp.status_code}")
        except Exception as e:
            print(f"    -> FAILED to {ip}: {e}")

print("\nAll chunks uploaded with replication (best effort).")
