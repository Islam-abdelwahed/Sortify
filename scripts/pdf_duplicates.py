import os
import hashlib
import shutil
from PyPDF2 import PdfReader

def get_first_page_hash(pdf_path):
    """Extract text from the first page of a PDF and return a hash."""
    try:
        reader = PdfReader(pdf_path)
        first_page_text = ''
        if reader.pages:
            first_page_text = reader.pages[0].extract_text() or ''
        return hashlib.md5(first_page_text.encode('utf-8')).hexdigest()
    except Exception as e:
        print(f"Error processing PDF {pdf_path}: {e}")
        return None

def find_and_move_duplicate_pdfs(source_folder, target_folder, duplicate_folder, log_file):
    """Find and move duplicate PDFs from target to duplicate folder based on source PDFs."""
    if not os.path.exists(duplicate_folder):
        os.makedirs(duplicate_folder)

    # Dictionary to store hashes of PDFs in the source folder
    source_hashes = {}

    # Calculate hashes for the first page of PDFs in the source folder
    for root, _, files in os.walk(source_folder):
        for file in files:
            if file.lower().endswith('.pdf'):
                file_path = os.path.join(root, file)
                pdf_hash = get_first_page_hash(file_path)
                if pdf_hash:
                    source_hashes[pdf_hash] = file_path

    # Find duplicates in the target folder and move them to the duplicate folder
    with open(log_file, 'w', encoding='utf-8') as log:
        for root, _, files in os.walk(target_folder):
            for file in files:
                if file.lower().endswith('.pdf'):
                    file_path = os.path.join(root, file)
                    pdf_hash = get_first_page_hash(file_path)
                    if pdf_hash and pdf_hash in source_hashes:
                        duplicate_path = os.path.join(duplicate_folder, file)
                        shutil.move(file_path, duplicate_path)
                        log.write(f"Duplicate found:\nSource: {source_hashes[pdf_hash]}\nTarget: {file_path}\nMoved to: {duplicate_path}\n\n")
                        print(f"Moved duplicate: {file_path} to {duplicate_path}")