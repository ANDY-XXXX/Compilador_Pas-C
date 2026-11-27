"""Ventana independiente (top-level) y maximizable para mostrar resultados."""

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QLabel,
    QPushButton, QHBoxLayout, QFileDialog,
)

from PERSISTENCE.text_files import write_text
from .common import ResultsView
from .line_numbered_editor import LineNumberedEditor
from .style import STYLE


class ResultsWindow(QMainWindow):
    def __init__(self, title, results, subtitle=None, current=None):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )
        self.setWindowTitle(title)
        self.resize(1080, 720)
        self.setStyleSheet(STYLE)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self.subtitle_label = QLabel(subtitle or "")
        self.subtitle_label.setObjectName("subheading")
        self.subtitle_label.setWordWrap(True)
        if not subtitle:
            self.subtitle_label.hide()
        layout.addWidget(self.subtitle_label)

        self.results_view = ResultsView()
        self.results_view.set_results(results, current)
        layout.addWidget(self.results_view, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        close_button = QPushButton("Cerrar ventana")
        close_button.setObjectName("secondary")
        close_button.clicked.connect(self.close)
        actions.addWidget(close_button)
        layout.addLayout(actions)

        self.setCentralWidget(central)

    def update_results(self, results, subtitle=None, current=None):
        self.results_view.set_results(results, current)
        if subtitle:
            self.subtitle_label.setText(subtitle)
            self.subtitle_label.show()

class ObjectProgramView(QWidget):
    """Programa objeto (C) generado; es una opción del selector de resultados."""

    def __init__(self, code, path=None, note=None):
        super().__init__(None)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)

        self.path_label = QLabel()
        self.path_label.setObjectName("subheading")
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)

        self.editor = LineNumberedEditor()
        self.editor.setReadOnly(True)
        layout.addWidget(self.editor, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        save_button = QPushButton("Guardar como…")
        save_button.clicked.connect(self.save_as)
        actions.addWidget(save_button)
        layout.addLayout(actions)
        self.update_code(code, path, note)

    def update_code(self, code, path=None, note=None):
        self.code = code
        self.path = path
        self.editor.setPlainText(code)
        text = f"Guardado en: {path}" if path else "No se guardó en archivo."
        self.path_label.setText(text + (f"  ·  {note}" if note else ""))

    def save_as(self):
        start = str(self.path) if self.path else "programa.c"
        path, _ = QFileDialog.getSaveFileName(self, "Guardar programa objeto", start, "C (*.c);;Todos (*)")
        if path:
            write_text(path, self.code)
            self.update_code(self.code, Path(path))
