import os
import shutil
import numpy as np
from PIL import Image
from tensorflow.keras.applications.mobilenet_v2 import MobileNetV2, preprocess_input
from tensorflow.keras.preprocessing import image
from tensorflow.keras.applications.mobilenet_v2 import decode_predictions

def load_model():
    model = MobileNetV2(weights='imagenet')
    return model

def resize_image(img_path, target_size=(224, 224)):
    try:
        with Image.open(img_path) as img:
            img = img.resize(target_size)
            img.save(img_path)  # Save resized image to the same path
    except Exception as e:
        print(f"Error resizing image {img_path}: {e}")
        return False
    return True

def image_contains_person(img_path, model, labels):
    try:
        # Ensure the image is resized
        if not resize_image(img_path):
            return False
        
        img = image.load_img(img_path, target_size=(224, 224))
        img_array = image.img_to_array(img)
        img_array = np.expand_dims(img_array, axis=0)
        img_array = preprocess_input(img_array)

        preds = model.predict(img_array)
        decoded_preds = decode_predictions(preds, top=3)[0]

        for _, label, _ in decoded_preds:
            if label in labels:
                return True
        return False
    except Exception as e:
        print(f"Error processing {img_path}: {e}")
        return False

def collect_gender_images(src_folder, men_folder, women_folder, model):
    if not os.path.exists(men_folder):
        os.makedirs(men_folder)
    if not os.path.exists(women_folder):
        os.makedirs(women_folder)

    for filename in os.listdir(src_folder):
        file_path = os.path.join(src_folder, filename)
        if os.path.isfile(file_path):
            try:
                if image_contains_person(file_path, model, ['man']):
                    shutil.move(file_path, os.path.join(men_folder, filename))
                elif image_contains_person(file_path, model, ['woman']):
                    shutil.move(file_path, os.path.join(women_folder, filename))
            except Exception as e:
                print(f"Error processing {filename}: {e}")