import os
import shutil
from PIL import Image
import numpy as np

ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp'}

def get_color_percentage(image_path, target_color, color_delta):
    """Calculate percentage of pixels in the target color range."""
    try:
        with Image.open(image_path) as img:
            img = img.convert('RGB')
            pixels = np.array(img)
            
            # Calculate color bounds
            lower_bound = np.array([max(c - color_delta, 0) for c in target_color])
            upper_bound = np.array([min(c + color_delta, 255) for c in target_color])

            # Create mask for pixels in color range
            mask = np.all((pixels >= lower_bound) & (pixels <= upper_bound), axis=-1)
            
            matching_pixels = np.sum(mask)
            total_pixels = pixels.shape[0] * pixels.shape[1]
            
            return (matching_pixels / total_pixels) * 100
    except Exception as e:
        print(f"Error processing {image_path}: {e}")
        return 0

def move_by_color(source_folder, target_folder, target_color, color_delta, percentage_threshold):
    os.makedirs(target_folder, exist_ok=True)
    
    for filename in os.listdir(source_folder):
        file_path = os.path.join(source_folder, filename)
        
        if not os.path.isfile(file_path):
            continue
            
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            continue

        color_percentage = get_color_percentage(file_path, target_color, color_delta)
        if color_percentage >= percentage_threshold:
            target_path = os.path.join(target_folder, filename)
            shutil.move(file_path, target_path)
            print(f"Moved '{filename}' ({color_percentage:.1f}% matching color)")