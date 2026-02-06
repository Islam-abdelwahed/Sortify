import sys
import os
import traceback
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QComboBox, QFileDialog, QStackedWidget,
    QMessageBox, QSpinBox, QColorDialog, QGroupBox, QRadioButton,
    QDialog, QProgressBar, QTextEdit
)
from PyQt6.QtGui import QColor
from PyQt6.QtCore import Qt, QThread, pyqtSignal

# Safe imports (no heavy deps)
from scripts.duplicate_split import find_and_move_duplicates as run_duplicate_split
# from scripts.duplicate_temp import find_and_move_duplicates_to_temp as run_duplicate_temp
from scripts.date_move import move_photos_by_oldest_year as run_date_move
from scripts.color_move import move_by_color as run_color_move
from scripts.pdf_duplicates import find_and_move_duplicate_pdfs as run_pdf_duplicates
from scripts.folder_compare import compare_folders_and_move_duplicates as run_folder_compare
from scripts.ocr_move import ocr_move_images as run_ocr_move

class Worker(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, tool, params):
        super().__init__()
        self.tool = tool
        self.params = params

    def run(self):
        self.log_signal.emit(f"=== Processing started: {self.tool} ===\n")
        success = True
        msg = "Completed successfully."

        try:
            source = self.params.get('source', '')

            if self.tool == "Gender Filter":
                try:
                    from scripts.gender_filter import load_model, collect_gender_images
                    model = load_model()
                    collect_gender_images(source, self.params['men'], self.params['women'], model)
                except ImportError as ie:
                    raise ImportError("TensorFlow not installed. Run: pip install tensorflow") from ie

            elif self.tool == "Paper Filter":
                try:
                    from scripts.paper_filter import load_model, collect_paper_images
                    model = load_model()
                    collect_paper_images(source, self.params['paper'], model)
                except ImportError as ie:
                    raise ImportError("TensorFlow not installed. Run: pip install tensorflow") from ie

            elif self.tool == "Move by Color":
                run_color_move(
                    source,
                    self.params['target'],
                    self.params['color'],
                    self.params['delta'],
                    self.params['threshold']
                )

            elif self.tool == "OCR Move":
                run_ocr_move(source, self.params['dest'], self.params['titles'])

            elif self.tool == "Move by Date":
                run_date_move(source)

            elif self.tool == "Deduplication":
                if self.params['dedupe_type'] == 'split':
                    run_duplicate_split(source, self.params['best'], self.params['dupes'])
                else:
                    run_duplicate_temp(source, self.params['temp'])

            elif self.tool == "PDF Duplicates":
                run_pdf_duplicates(
                    source,
                    self.params['target'],
                    self.params['dup'],
                    self.params['log']
                )

            elif self.tool == "Folder Compare":
                run_folder_compare(
                    source,
                    self.params['target'],
                    self.params['dup'],
                    self.params['log'],
                    self.params['threshold']
                )

        except ImportError as ie:
            success = False
            msg = str(ie)
            self.log_signal.emit(f"\nERROR: {msg}\nPlease install missing packages and restart.")
        except Exception as e:
            success = False
            msg = str(e)
            self.log_signal.emit(f"\n{traceback.format_exc()}")
        finally:
            self.log_signal.emit("\n=== Processing finished ===\n")

        self.finished_signal.emit(success, msg)


class ProgressDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Processing...")
        self.setModal(True)
        self.resize(700, 450)

        layout = QVBoxLayout()

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # Indeterminate
        layout.addWidget(self.progress)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        layout.addWidget(self.btn_cancel)

        self.setLayout(layout)
        self.append_log("Initializing tool...\nPlease wait.\n")

    def append_log(self, text):
        self.log_text.append(text)
        self.log_text.ensureCursorVisible()

    def on_finished(self, success, msg):
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        if success:
            self.append_log("\nSUCCESS: Operation completed!")
        else:
            self.append_log(f"\nERROR: {msg}")
        self.btn_cancel.setText("Close")
        self.btn_cancel.clicked.disconnect()
        self.btn_cancel.clicked.connect(self.accept)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("File Management Dashboard")
        self.setGeometry(100, 100, 800, 600)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        central_widget.setLayout(main_layout)

        common_group = QGroupBox("Common Settings")
        common_layout = QVBoxLayout()
        self.source_folder = QLineEdit()
        btn_source = QPushButton("Select Source Folder")
        btn_source.clicked.connect(lambda: self.select_folder(self.source_folder))
        common_layout.addWidget(QLabel("Source Folder:"))
        common_layout.addWidget(self.source_folder)
        common_layout.addWidget(btn_source)
        common_group.setLayout(common_layout)
        main_layout.addWidget(common_group)

        selector_layout = QHBoxLayout()
        selector_layout.addWidget(QLabel("Select Tool:"))
        self.tool_selector = QComboBox()
        self.tool_selector.addItems([
            "Gender Filter",
            "Paper Filter",
            "Move by Color",
            "OCR Move",
            "Move by Date",
            "Deduplication",
            "PDF Duplicates",
            "Folder Compare"
        ])
        self.tool_selector.currentIndexChanged.connect(self.update_tool_fields)
        selector_layout.addWidget(self.tool_selector)
        main_layout.addLayout(selector_layout)

        self.tool_stack = QStackedWidget()
        main_layout.addWidget(self.tool_stack)

        self.add_gender_filter_widget()
        self.add_paper_filter_widget()
        self.add_color_move_widget()
        self.add_ocr_move_widget()
        self.add_date_move_widget()
        self.add_deduplication_widget()
        self.add_pdf_duplicates_widget()
        self.add_folder_compare_widget()

        self.btn_run = QPushButton("Run Selected Tool")
        self.btn_run.clicked.connect(self.run_selected_tool)
        main_layout.addWidget(self.btn_run)

    def update_tool_fields(self, index):
        self.tool_stack.setCurrentIndex(index)

    def add_gender_filter_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.gender_men = QLineEdit()
        self.gender_women = QLineEdit()
        btn_men = QPushButton("Select Men Folder")
        btn_men.clicked.connect(lambda: self.select_folder(self.gender_men))
        btn_women = QPushButton("Select Women Folder")
        btn_women.clicked.connect(lambda: self.select_folder(self.gender_women))
        layout.addWidget(QLabel("Men Folder:"))
        layout.addWidget(self.gender_men)
        layout.addWidget(btn_men)
        layout.addWidget(QLabel("Women Folder:"))
        layout.addWidget(self.gender_women)
        layout.addWidget(btn_women)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_paper_filter_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.paper_paper = QLineEdit()
        btn_paper = QPushButton("Select Paper Folder")
        btn_paper.clicked.connect(lambda: self.select_folder(self.paper_paper))
        layout.addWidget(QLabel("Paper Folder:"))
        layout.addWidget(self.paper_paper)
        layout.addWidget(btn_paper)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_color_move_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.color_target = QLineEdit()
        btn_target = QPushButton("Select Target Folder")
        btn_target.clicked.connect(lambda: self.select_folder(self.color_target))
        self.color_color = QLabel("Target Color: (0,0,0)")
        self.color_color.setStyleSheet("background-color: rgb(0,0,0); color: white;")
        btn_color = QPushButton("Choose Color")
        btn_color.clicked.connect(self.choose_color)
        self.color_delta = QSpinBox()
        self.color_delta.setRange(0, 255)
        self.color_delta.setValue(15)
        self.color_threshold = QSpinBox()
        self.color_threshold.setRange(0, 100)
        self.color_threshold.setValue(50)
        layout.addWidget(QLabel("Target Folder:"))
        layout.addWidget(self.color_target)
        layout.addWidget(btn_target)
        layout.addWidget(QLabel("Target Color:"))
        layout.addWidget(self.color_color)
        layout.addWidget(btn_color)
        layout.addWidget(QLabel("Color Delta:"))
        layout.addWidget(self.color_delta)
        layout.addWidget(QLabel("Percentage Threshold:"))
        layout.addWidget(self.color_threshold)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)
        self.target_color = (0, 0, 0)

    def choose_color(self):
        color = QColorDialog.getColor()
        if color.isValid():
            self.target_color = (color.red(), color.green(), color.blue())
            self.color_color.setText(f"Target Color: {self.target_color}")
            self.color_color.setStyleSheet(f"background-color: rgb{self.target_color}; color: white;")

    def add_ocr_move_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.ocr_dest = QLineEdit()
        btn_dest = QPushButton("Select Destination Folder")
        btn_dest.clicked.connect(lambda: self.select_folder(self.ocr_dest))
        self.ocr_titles = QLineEdit()
        layout.addWidget(QLabel("Destination Folder:"))
        layout.addWidget(self.ocr_dest)
        layout.addWidget(btn_dest)
        layout.addWidget(QLabel("Search Titles (comma-separated):"))
        layout.addWidget(self.ocr_titles)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_date_move_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        layout.addWidget(QLabel("No additional settings needed. Files will be moved to year-based subfolders in source."))
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_deduplication_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.dedupe_type = QGroupBox("Deduplication Type")
        type_layout = QVBoxLayout()
        self.radio_split = QRadioButton("Split: Keep best in best folder, duplicates in duplicates folder")
        self.radio_temp = QRadioButton("To Temp: Keep best in source, move duplicates to temp folder")
        self.radio_split.setChecked(True)
        type_layout.addWidget(self.radio_split)
        type_layout.addWidget(self.radio_temp)
        self.dedupe_type.setLayout(type_layout)

        self.dedupe_best = QLineEdit()
        self.dedupe_dupes = QLineEdit()
        self.dedupe_temp = QLineEdit()
        btn_best = QPushButton("Select Best Folder")
        btn_best.clicked.connect(lambda: self.select_folder(self.dedupe_best))
        btn_dupes = QPushButton("Select Duplicates Folder")
        btn_dupes.clicked.connect(lambda: self.select_folder(self.dedupe_dupes))
        btn_temp = QPushButton("Select Temp Folder")
        btn_temp.clicked.connect(lambda: self.select_folder(self.dedupe_temp))

        self.split_options = QWidget()
        split_layout = QVBoxLayout()
        split_layout.addWidget(QLabel("Best Folder:"))
        split_layout.addWidget(self.dedupe_best)
        split_layout.addWidget(btn_best)
        split_layout.addWidget(QLabel("Duplicates Folder:"))
        split_layout.addWidget(self.dedupe_dupes)
        split_layout.addWidget(btn_dupes)
        self.split_options.setLayout(split_layout)

        self.temp_options = QWidget()
        temp_layout = QVBoxLayout()
        temp_layout.addWidget(QLabel("Temp Folder:"))
        temp_layout.addWidget(self.dedupe_temp)
        temp_layout.addWidget(btn_temp)
        self.temp_options.setLayout(temp_layout)
        self.temp_options.setVisible(False)

        self.radio_split.toggled.connect(self.update_dedupe_options)
        self.radio_temp.toggled.connect(self.update_dedupe_options)

        layout.addWidget(self.dedupe_type)
        layout.addWidget(self.split_options)
        layout.addWidget(self.temp_options)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def update_dedupe_options(self):
        if self.radio_split.isChecked():
            self.split_options.setVisible(True)
            self.temp_options.setVisible(False)
        else:
            self.split_options.setVisible(False)
            self.temp_options.setVisible(True)

    def add_pdf_duplicates_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.pdf_target = QLineEdit()
        self.pdf_dup = QLineEdit()
        self.pdf_log = QLineEdit()
        btn_target = QPushButton("Select Target Folder")
        btn_target.clicked.connect(lambda: self.select_folder(self.pdf_target))
        btn_dup = QPushButton("Select Duplicate Folder")
        btn_dup.clicked.connect(lambda: self.select_folder(self.pdf_dup))
        btn_log = QPushButton("Select Log File")
        btn_log.clicked.connect(lambda: self.select_file(self.pdf_log))
        layout.addWidget(QLabel("Target Folder:"))
        layout.addWidget(self.pdf_target)
        layout.addWidget(btn_target)
        layout.addWidget(QLabel("Duplicate Folder:"))
        layout.addWidget(self.pdf_dup)
        layout.addWidget(btn_dup)
        layout.addWidget(QLabel("Log File:"))
        layout.addWidget(self.pdf_log)
        layout.addWidget(btn_log)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def add_folder_compare_widget(self):
        widget = QWidget()
        layout = QVBoxLayout()
        self.comp_target = QLineEdit()
        self.comp_dup = QLineEdit()
        self.comp_log = QLineEdit()
        self.comp_threshold = QSpinBox()
        self.comp_threshold.setRange(0, 100)
        self.comp_threshold.setValue(5)
        btn_target = QPushButton("Select Target Folder")
        btn_target.clicked.connect(lambda: self.select_folder(self.comp_target))
        btn_dup = QPushButton("Select Duplicate Folder")
        btn_dup.clicked.connect(lambda: self.select_folder(self.comp_dup))
        btn_log = QPushButton("Select Log File")
        btn_log.clicked.connect(lambda: self.select_file(self.comp_log))
        layout.addWidget(QLabel("Target Folder:"))
        layout.addWidget(self.comp_target)
        layout.addWidget(btn_target)
        layout.addWidget(QLabel("Duplicate Folder:"))
        layout.addWidget(self.comp_dup)
        layout.addWidget(btn_dup)
        layout.addWidget(QLabel("Log File:"))
        layout.addWidget(self.comp_log)
        layout.addWidget(btn_log)
        layout.addWidget(QLabel("Hash Distance Threshold:"))
        layout.addWidget(self.comp_threshold)
        widget.setLayout(layout)
        self.tool_stack.addWidget(widget)

    def run_selected_tool(self):
        tool = self.tool_selector.currentText()
        source = self.source_folder.text().strip()
        if not source:
            QMessageBox.warning(self, "Error", "Please select source folder.")
            return

        params = {'source': source}

        if tool == "Gender Filter":
            men = self.gender_men.text().strip()
            women = self.gender_women.text().strip()
            if not (men and women):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['men'] = men
            params['women'] = women

        elif tool == "Paper Filter":
            paper = self.paper_paper.text().strip()
            if not paper:
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['paper'] = paper

        elif tool == "Move by Color":
            target = self.color_target.text().strip()
            if not target:
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['target'] = target
            params['color'] = self.target_color
            params['delta'] = self.color_delta.value()
            params['threshold'] = self.color_threshold.value()

        elif tool == "OCR Move":
            dest = self.ocr_dest.text().strip()
            titles_str = self.ocr_titles.text().strip()
            titles = [t.strip() for t in titles_str.split(',') if t.strip()]
            if not (dest and titles):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['dest'] = dest
            params['titles'] = titles

        elif tool == "Move by Date":
            pass

        elif tool == "Deduplication":
            if self.radio_split.isChecked():
                best = self.dedupe_best.text().strip()
                dupes = self.dedupe_dupes.text().strip()
                if not (best and dupes):
                    QMessageBox.warning(self, "Error", "Please fill all fields.")
                    return
                params['dedupe_type'] = 'split'
                params['best'] = best
                params['dupes'] = dupes
            else:
                temp = self.dedupe_temp.text().strip()
                if not temp:
                    QMessageBox.warning(self, "Error", "Please fill all fields.")
                    return
                params['dedupe_type'] = 'temp'
                params['temp'] = temp

        elif tool == "PDF Duplicates":
            target = self.pdf_target.text().strip()
            dup = self.pdf_dup.text().strip()
            log = self.pdf_log.text().strip()
            if not (target and dup and log):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['target'] = target
            params['dup'] = dup
            params['log'] = log

        elif tool == "Folder Compare":
            target = self.comp_target.text().strip()
            dup = self.comp_dup.text().strip()
            log = self.comp_log.text().strip()
            threshold = self.comp_threshold.value()
            if not (target and dup and log):
                QMessageBox.warning(self, "Error", "Please fill all fields.")
                return
            params['target'] = target
            params['dup'] = dup
            params['log'] = log
            params['threshold'] = threshold

        self.btn_run.setEnabled(False)

        dialog = ProgressDialog(self)
        worker = Worker(tool, params)
        worker.log_signal.connect(dialog.append_log)
        worker.finished_signal.connect(dialog.on_finished)

        dialog.exec()

        self.btn_run.setEnabled(True)

    def select_folder(self, line_edit):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            line_edit.setText(folder)

    def select_file(self, line_edit):
        file, _ = QFileDialog.getSaveFileName(self, "Select File", "", "Text Files (*.txt)")
        if file:
            line_edit.setText(file)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())