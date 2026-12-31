import os
import shutil
from PIL import Image
import pytesseract
import re

# Set the path for tesseract executable (modify as per your installation path)
pytesseract.pytesseract.tesseract_cmd = r'C:\\Program Files\\Tesseract-OCR\\tesseract.exe'

def search_title_in_image(image_path, titles):
    try:
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img,lang="eng")
        # Check if any of the titles are found in the text
        for title in titles:
            # Use regex to match whole words only
            if re.search(r'\b' + re.escape(title) + r'\b', text):
                return True
        return False
    except Exception as e:
        print(f"Error processing {image_path}: {e}")
        return False

def ocr_move_images(source_folder, destination_folder, search_titles):
    os.makedirs(destination_folder, exist_ok=True)

    # Iterate through files in the source folder
    for filename in os.listdir(source_folder):
        file_path = os.path.join(source_folder, filename)

        # Check if it's a file and has an image extension
        if os.path.isfile(file_path) and filename.lower().endswith(('.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.gif')):
            if search_title_in_image(file_path, search_titles):
                # Move the file to the destination folder if the title is found
                shutil.move(file_path, os.path.join(destination_folder, filename))
                print(f"Moved {filename} to {destination_folder}")