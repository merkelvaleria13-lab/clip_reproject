# -*- coding: utf-8 -*-
"""Диалог параметров: сбор данных с формы и проверки ввода."""

from qgis.core import QgsMapLayerProxyModel, QgsProject
from qgis.gui import QgsFieldComboBox, QgsMapLayerComboBox, QgsProjectionSelectionWidget
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidgetItem,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)


class ClipReprojectDialog(QDialog):
    """Собирает параметры обработки и проверяет их перед запуском."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Clip & Reproject — параметры обработки")
        self.resize(500, 360)
        self.input_layer_ids = []

        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        self.admin_combo = QgsMapLayerComboBox()
        self.admin_combo.setFilters(QgsMapLayerProxyModel.VectorLayer)
        form.addRow("Административный слой:", self.admin_combo)

        self.field_combo = QgsFieldComboBox()
        self.field_combo.setLayer(self.admin_combo.currentLayer())
        form.addRow("Поле атрибута:", self.field_combo)

        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("Например: Новосибирск")
        form.addRow("Значение атрибута:", self.value_edit)

        self.crs_widget = QgsProjectionSelectionWidget()
        form.addRow("Целевая СК:", self.crs_widget)

        self.dir_edit = QLineEdit()
        browse_btn = QPushButton("Обзор...")
        browse_btn.clicked.connect(self._choose_dir)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.dir_edit)
        dir_row.addWidget(browse_btn)
        form.addRow("Папка результата:", dir_row)

        self.layers_combo = QgsMapLayerComboBox()
        self.layers_combo.setFilters(QgsMapLayerProxyModel.VectorLayer)
        form.addRow("Слой для списка:", self.layers_combo)

        self.layers_list = QListWidget()
        layout.addWidget(self.layers_list)

        add_btn = QPushButton("Добавить входной слой")
        remove_btn = QPushButton("Удалить выбранный")
        add_btn.clicked.connect(self._add_layer)
        remove_btn.clicked.connect(self._remove_layer)
        buttons_row = QHBoxLayout()
        buttons_row.addWidget(add_btn)
        buttons_row.addWidget(remove_btn)
        layout.addLayout(buttons_row)

        self.ok_cancel = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_cancel.accepted.connect(self.accept)
        self.ok_cancel.rejected.connect(self.reject)
        layout.addWidget(self.ok_cancel)

        self.admin_combo.layerChanged.connect(self.field_combo.setLayer)

    def _choose_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Выберите папку результата")
        if path:
            self.dir_edit.setText(path)

    def _add_layer(self):
        layer = self.layers_combo.currentLayer()
        if layer is None or layer.id() in self.input_layer_ids:
            return
        self.input_layer_ids.append(layer.id())
        item = QListWidgetItem(layer.name())
        item.setData(Qt.UserRole, layer.id())
        self.layers_list.addItem(item)

    def _remove_layer(self):
        row = self.layers_list.currentRow()
        if row >= 0:
            self.input_layer_ids.pop(row)
            self.layers_list.takeItem(row)

    def validate(self):
        """Проверяет форму. Пустая строка — ошибок нет, иначе текст ошибки."""
        if self.admin_combo.currentLayer() is None:
            return "Выберите административный слой."
        if not self.field_combo.currentField():
            return "Выберите поле атрибута."
        if not self.value_edit.text().strip():
            return "Введите значение атрибута."
        if not self.input_layer_ids:
            return "Добавьте хотя бы один входной слой."
        if not self.crs_widget.crs().isValid():
            return "Укажите корректную целевую систему координат."
        if not self.dir_edit.text().strip():
            return "Укажите папку для сохранения результата."
        return ""

    def get_params(self):
        """Собирает введённые параметры в словарь для Processor.process()."""
        project = QgsProject.instance()
        return {
            "admin_layer": self.admin_combo.currentLayer().id(),
            "field": self.field_combo.currentField(),
            "value": self.value_edit.text().strip(),
            "input_layers": [project.mapLayer(lid) for lid in self.input_layer_ids],
            "target_crs": self.crs_widget.crs(),
            "output_dir": self.dir_edit.text().strip(),
        }

    def accept(self):
        """OK работает только при прохождении валидации."""
        error = self.validate()
        if error:
            QMessageBox.warning(self, "Проверка ввода", error)
            return
        super().accept()
