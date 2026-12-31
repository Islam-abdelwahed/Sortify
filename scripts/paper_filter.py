import os
import shutil
from tensorflow.keras.applications.mobilenet_v2 import MobileNetV2, preprocess_input
from tensorflow.keras.preprocessing import image
from tensorflow.keras.applications.mobilenet_v2 import decode_predictions
import numpy as np

def load_model():
    model = MobileNetV2(weights='imagenet')
    return model

def image_contains_paper(img_path, model):
    img = image.load_img(img_path, target_size=(224, 224))
    img_array = image.img_to_array(img)
    img_array = np.expand_dims(img_array, axis=0)
    img_array = preprocess_input(img_array)

    preds = model.predict(img_array)
    decoded_preds = decode_predictions(preds, top=3)[0]

    for _, label, _ in decoded_preds:
        if 'paper' in label or 'document' in label:
            return True
    return False

def collect_paper_images(src_folder, paper_folder, model):
    if not os.path.exists(paper_folder):
        os.makedirs(paper_folder)

    for filename in os.listdir(src_folder):
        file_path = os.path.join(src_folder, filename)
        if os.path.isfile(file_path):
            try:
                if image_contains_paper(file_path, model):
                    shutil.move(file_path, os.path.join(paper_folder, filename))
            except Exception as e:
                print(f"Error processing {filename}: {e}")