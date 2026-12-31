import os
import shutil
from PIL import Image, UnidentifiedImageError
import imagehash

def find_and_move_duplicates(src_folder, best_folder, duplicates_folder):
    # Create directories if they don't exist
    if not os.path.exists(best_folder):
        os.makedirs(best_folder)
    if not os.path.exists(duplicates_folder):
        os.makedirs(duplicates_folder)

    image_hashes = {}
    
    # First pass: identify and count hashes
    for filename in os.listdir(src_folder):
        file_path = os.path.join(src_folder, filename)
        if os.path.isfile(file_path):
            try:
                with Image.open(file_path) as img:
                    img_hash = imagehash.average_hash(img)
                    file_size = os.path.getsize(file_path)

                    if img_hash in image_hashes:
                        # Append file details (file path and size) if the hash already exists
                        image_hashes[img_hash].append((file_path, file_size))
                    else:
                        # Create a new entry for this hash
                        image_hashes[img_hash] = [(file_path, file_size)]
                        
            except UnidentifiedImageError:
                print(f"Unidentified or corrupted image file skipped: {filename}")
            except Exception as e:
                print(f"Error processing {filename}: {e}")

    # Second pass: move only images that have duplicates
    for img_hash, file_list in image_hashes.items():
        if len(file_list) > 1:
            # Sort files by size to find the largest (best) version
            file_list.sort(key=lambda x: x[1], reverse=True)
            best_file, _ = file_list[0]
            
            # Move the best file to the best_folder
            shutil.move(best_file, os.path.join(best_folder, os.path.basename(best_file)))
            
            # Move the remaining duplicates to the duplicates_folder
            for duplicate_file, _ in file_list[1:]:
                shutil.move(duplicate_file, os.path.join(duplicates_folder, os.path.basename(duplicate_file)))