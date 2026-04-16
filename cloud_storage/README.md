# Secure Cloud Storage System (HDFS Simulation)

This project is a beginner-friendly simulation of a **Secure Distributed File System** (inspired by HDFS). It demonstrates how files can be broken into chunks, encrypted for security, and distributed across multiple storage nodes.

## 🚀 How to Run Locally

### 1. Prerequisites
- **Python 3.10+** installed.
- Terminal or PowerShell access.

### 2. Installation
1. Navigate to the project folder:
   ```bash
   cd secure_cloud_storage
   ```
2. Install the necessary libraries:
   ```bash
   pip install -r requirements.txt
   ```

### 3. Start the Server
1. Run the application:
   ```bash
   python app.py
   ```
2. The system will be live at: `http://127.0.0.1:5000`

### 4. Testing steps
1. Use the **Upload** field to select `sample_test_file.txt`.
2. Observe how the file is split:
   - Check folders `node1`, `node2`, and `node3` to see the encrypted fragments.
3. Click **Download** on the web UI to re-assemble and decrypt the file.

---

## 🧠 Project Concept (Explanation)

### 1. HDFS Simulation
In a real Hadoop cluster:
- **NameNode:** In our app, the `metadata/file_registry.json` tracks which chunks belong to which file and their locations.
- **DataNodes:** Our folders `node1`, `node2`, and `node3` act as simulated storage servers.
- **Chunking:** Files are sliced into fixed-size blocks (2KB in this demo) to allow distributed storage.

### 2. Encryption (AES-128)
- Every chunk is encrypted using the **Fernet** algorithm before it ever touches the disk.
- A unique security key is generated per file.
- **Why?** In a real cloud, even if a storage node is compromised, the attacker only gets a small, encrypted piece of the puzzle.

### 3. Workflow Implementation
- **Upload:** `Read File` -> `Chunking` -> `Encryption` -> `Distribution (Round Robin)`.
- **Download:** `Registry Lookup` -> `Fetch Chunks` -> `Decryption` -> `Merging` -> `Deliver to User`.

---

## 📁 Folder Structure
- `app.py`: Main Flask logic.
- `templates/index.html`: Premium UI dashboard.
- `node1,2,3/`: Storage nodes for encrypted chunks.
- `metadata/`: Stores the file registry and encryption keys.
- `uploads/`: Temporary folder used during file processing.
