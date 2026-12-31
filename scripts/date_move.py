import os
import shutil
from datetime import datetime

def move_photos_by_oldest_year(source_folder):
    # Ensure the source folder exists
    if not os.path.exists(source_folder):
        print(f"Source folder {source_folder} does not exist.")
        return

    # Get all files in the source folder
    files = [f for f in os.listdir(source_folder) if os.path.isfile(os.path.join(source_folder, f))]

    for file in files:
        file_path = os.path.join(source_folder, file)

        # Get the creation time and modification time of the file
        created_time = os.path.getctime(file_path)
        modified_time = os.path.getmtime(file_path)

        # Convert timestamps to datetime objects
        created_date = datetime.fromtimestamp(created_time)
        modified_date = datetime.fromtimestamp(modified_time)

        # Determine the oldest date between creation and modification
        oldest_date = min(created_date, modified_date)

        # Get the year from the oldest date
        folder_year = oldest_date.strftime("%Y")
        year_folder = os.path.join(source_folder, folder_year)

        # Create the year folder if it doesn't exist
        if not os.path.exists(year_folder):
            os.makedirs(year_folder)

        # Move the file to the corresponding year folder
        shutil.move(file_path, os.path.join(year_folder, file))
        print(f"Moved {file} to {year_folder}")