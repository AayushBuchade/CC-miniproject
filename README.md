# Kademlia Distributed File System (AWS)

<h4 align="center">A distributed file storage system built on top of a Kademlia Distributed Hash Table (DHT).  <br/>
The system runs multiple cloud nodes on AWS EC2 with Auto Scaling, providing decentralized file storage with data migration, chunking, and replication.
</h4>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#system-architecture">System Architecture</a> •
  <a href="#file-operations">File Operations</a> •
  <a href="#data-migration">Data Migration</a> •
  <a href="#replication-and-fault-tolerance">Replication and Fault Tolerance</a> •
  <a href="#tech-stack">Tech Stack</a> •
  <a href="#related-project">Related Project</a>
</p>

---

<!-- Features -->
## Features

- Distributed file storage on **Kademlia DHT**
- Automatic node discovery and join
- **Data migration** when nodes join or leave
- **File chunking** for large files
- **Replication (3 replicas per chunk)**
- **Fault tolerance** against node failures
- Automatic scaling using **AWS Auto Scaling Group**

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

<!-- System Architecture -->
## System Architecture

Each cloud node runs the following components:

- **Kademlia Node**
  - Handles DHT routing and node lookup
  - Supports `create()` and `join()`
  - Provides RPC APIs using `msgpackrpc`

- **Upload Server**
  - HTTP file server running on port `5058`
  - Supports file upload and download
  - Stores files in `/home/ec2-user/files/`

- **Autojoin Daemon**
  - Automatically discovers nodes in the Auto Scaling Group
  - Creates or joins the Kademlia network
  - Periodically performs data migration and replication

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

<!-- File Operations -->
## File Operations

### Upload

`upload.py` performs the following steps:

1. Split files into **256 KB chunks**
2. Compute **SHA-1 hash** for each chunk
3. Use `find_node(key)` to locate the responsible node
4. Upload chunks to **3 replica nodes**

---

### Download

`download.py`:

1. Locates the responsible node for each chunk
2. Downloads chunks from available replicas
3. Reconstructs the original file

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

<!-- Data Migration -->
## Data Migration

When a new node joins the network:

- The system recomputes the responsible node for each file chunk
- Chunks are automatically migrated to the correct node
- Old copies are removed if the node is no longer responsible

This ensures data always follows the **Kademlia hash-based routing rules**.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

<!-- Replication and Fault Tolerance -->
## Replication and Fault Tolerance

Each file chunk maintains **three replicas**.

If a node fails:

- Remaining replicas can still serve download requests
- The system automatically restores missing replicas

This allows the system to tolerate node failures without data loss.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

<!-- Tech Stack -->
## Tech Stack

- ![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
- ![Kademlia](https://img.shields.io/badge/Kademlia-DHT-blue?style=for-the-badge)
- ![AWS EC2](https://img.shields.io/badge/AWS_EC2-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)
- ![Auto Scaling](https://img.shields.io/badge/AWS_AutoScaling-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)
- ![RPC](https://img.shields.io/badge/msgpackrpc-RPC-green?style=for-the-badge)
- ![HTTP File Server](https://img.shields.io/badge/uploadserver-HTTP-blue?style=for-the-badge)
- ![Distributed Systems](https://img.shields.io/badge/Distributed_Systems-Kademlia-black?style=for-the-badge)
- ![P2P Network](https://img.shields.io/badge/P2P-Network-purple?style=for-the-badge)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

<!-- Related Project -->
## Related Project

This project extends a base implementation of the Kademlia protocol.

- **[kademlia-dht-python](https://github.com/chienfish/kademlia-dht-python)**  
  Implementation of the Kademlia Distributed Hash Table, including node routing, XOR distance lookup, and RPC communication.

<p align="right">(<a href="#readme-top">back to top</a>)</p>
