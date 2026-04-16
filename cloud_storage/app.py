import os
import math
import json
from flask import Flask, render_template, request, send_file, flash, redirect, url_for
from cryptography.fernet import Fernet
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "secure_storage_secret_key"

# Configuration
CHUNK_SIZE = 2048  # 2KB chunks for simulation
NODES = ['node1', 'node2', 'node3']
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
METADATA_FILE = os.path.join(BASE_DIR, 'metadata', 'file_registry.json')

# Ensure directories exist
for node in NODES + ['uploads', 'metadata']:
    os.makedirs(os.path.join(BASE_DIR, node), exist_ok=True)

# Helper: Load or Initialize Metadata
def load_metadata():
    if os.path.exists(METADATA_FILE):
        with open(METADATA_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_metadata(data):
    with open(METADATA_FILE, 'w') as f:
        json.dump(data, f, indent=4)

# Helper: Encryption Key Management
# In a real HDFS, keys might be managed by a NameNode or KMS
def get_or_create_key(filename):
    key_path = os.path.join(BASE_DIR, 'metadata', f'{filename}.key')
    if os.path.exists(key_path):
        with open(key_path, 'rb') as f:
            return f.read()
    else:
        key = Fernet.generate_key()
        with open(key_path, 'wb') as f:
            f.write(key)
        return key

@app.route('/')
def index():
    registry = load_metadata()
    files_list = []
    for filename, info in registry.items():
        files_list.append({
            'filename': filename,
            'chunks': info['total_chunks']
        })
    return render_template('index.html', files=files_list)

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        flash('No file part', 'error')
        return redirect(url_for('index'))
    
    file = request.files['file']
    if file.filename == '':
        flash('No selected file', 'error')
        return redirect(url_for('index'))

    filename = secure_filename(file.filename)
    file_path = os.path.join(BASE_DIR, 'uploads', filename)
    file.save(file_path)

    # 1. Generate/Get Encryption Key
    key = get_or_create_key(filename)
    fernet = Fernet(key)

    # 2. Start Chunking and Distribution
    try:
        with open(file_path, 'rb') as f:
            file_data = f.read()
            total_size = len(file_data)
            num_chunks = math.ceil(total_size / CHUNK_SIZE)
            
            chunk_locations = []

            for i in range(num_chunks):
                # Get the slice of data for this chunk
                start = i * CHUNK_SIZE
                end = min(start + CHUNK_SIZE, total_size)
                chunk_data = file_data[start:end]

                # Encrypt the chunk
                encrypted_chunk = fernet.encrypt(chunk_data)

                # Determine which node to store in (Round Robin)
                node_index = i % len(NODES)
                target_node = NODES[node_index]
                
                chunk_name = f"{filename}_part{i+1}"
                chunk_path = os.path.join(BASE_DIR, target_node, chunk_name)

                # Save encrypted chunk to node
                with open(chunk_path, 'wb') as cf:
                    cf.write(encrypted_chunk)
                
                chunk_locations.append({
                    'chunk_name': chunk_name,
                    'node': target_node
                })

        # 3. Update Metadata Registry
        registry = load_metadata()
        registry[filename] = {
            'total_chunks': num_chunks,
            'chunks': chunk_locations
        }
        save_metadata(registry)

        # 4. Clean up original upload
        os.remove(file_path)

        flash(f'File "{filename}" uploaded and distributed across {len(NODES)} nodes successfully!', 'success')
    except Exception as e:
        flash(f'Error processing file: {str(e)}', 'error')

    return redirect(url_for('index'))

@app.route('/download/<filename>')
def download_file(filename):
    registry = load_metadata()
    if filename not in registry:
        flash('File not found in registry', 'error')
        return redirect(url_for('index'))

    file_info = registry[filename]
    key = get_or_create_key(filename)
    fernet = Fernet(key)

    # 1. Retrieve and Decrypt Chunks
    try:
        merged_data = bytearray()
        
        # Sort chunks to ensure correct order
        # Assuming chunks were stored in order part1, part2...
        for chunk_info in file_info['chunks']:
            chunk_path = os.path.join(BASE_DIR, chunk_info['node'], chunk_info['chunk_name'])
            
            with open(chunk_path, 'rb') as cf:
                encrypted_data = cf.read()
                # Decrypt chunk
                decrypted_data = fernet.decrypt(encrypted_data)
                merged_data.extend(decrypted_data)

        # 2. Save merged file temporarily to serve for download
        temp_download_path = os.path.join(BASE_DIR, 'uploads', f"download_{filename}")
        with open(temp_download_path, 'wb') as df:
            df.write(merged_data)

        return send_file(temp_download_path, as_attachment=True, download_name=filename)
    
    except Exception as e:
        flash(f'Error downloading file: {str(e)}', 'error')
        return redirect(url_for('index'))

if __name__ == '__main__':
    # Add simple console instructions
    print("--------------------------------------------------")
    print(" Secure Cloud Storage System (HDFS Simulation) ")
    print("--------------------------------------------------")
    print(" Server starting at: http://127.0.0.1:5000")
    print(" Step 1: Upload a file.")
    print(" Step 2: Check node1, node2, node3 folders for encrypted chunks.")
    print(" Step 3: Download to see the re-assembled file.")
    print("--------------------------------------------------")
    app.run(debug=True, port=5000)
