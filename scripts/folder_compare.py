import os
from PIL import Image
import imagehash
import shutil
import warnings

# Optionally suppress the decompression bomb warning
warnings.simplefilter('ignore', Image.DecompressionBombWarning)
Image.MAX_IMAGE_PIXELS = None  # Disable the limit

def get_image_hash(image_path):
    """Compute the perceptual hash of an image."""
    try:
        with Image.open(image_path) as img:
            return imagehash.phash(img)  # Using phash for a potentially more reliable result
    except Exception as e:
        print(f"Error processing image {image_path}: {e}")
        return None

def compare_folders_and_move_duplicates(source_folder, target_folder, duplicate_folder, log_file, hash_distance_threshold=5):
    """Find and move duplicate images from target to duplicate folder based on source images."""
    if not os.path.exists(duplicate_folder):
        os.makedirs(duplicate_folder)

    # Dictionary to store hashes of images in the source folder
    source_hashes = {}

    # Calculate hashes for images in the source folder
    for root, _, files in os.walk(source_folder):
        for file in files:
            file_path = os.path.join(root, file)
            if file.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif')):
                image_hash = get_image_hash(file_path)
                if image_hash:
                    source_hashes[file_path] = image_hash

    # Find duplicates in the target folder and move them to the duplicate folder
    with open(log_file, 'w', encoding='utf-8') as log:  # Specify UTF-8 encoding
        for root, _, files in os.walk(target_folder):
            for file in files:
                file_path = os.path.join(root, file)
                if file.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif')):
                    target_image_hash = get_image_hash(file_path)
                    if target_image_hash:
                        for source_path, source_image_hash in source_hashes.items():
                            if target_image_hash - source_image_hash < hash_distance_threshold:
                                duplicate_path = os.path.join(duplicate_folder, file)
                                shutil.move(file_path, duplicate_path)
                                log.write(f"Duplicate found:\nSource: {source_path}\nTarget: {file_path}\nMoved to: {duplicate_path}\n\n")
                                print(f"Moved duplicate: {file_path} to {duplicate_path}")
                                break  # Exit loop once a match is found and handled