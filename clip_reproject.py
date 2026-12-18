# -*- coding: utf-8 -*-
"""Плагин Clip & Reproject: подключение к QGIS, меню и запуск обработки.

run() делает минимум: показывает диалог, собирает параметры,
вызывает Processor.process() и обрабатывает ошибки.
"""

import traceback

from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtWidgets import QAction, QMessageBox

from .clip_reproject_dialog import ClipReprojectDialog
from .processor import PLUGIN_TAG, ProcessingError, Processor, log


class ClipReproject:
    """Точка входа плагина."""

    def __init__(self, iface):
        self.iface = iface
        self.action = None

    def initGui(self):
        self.action = QAction("Clip & Reproject", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addPluginToVectorMenu("&Clip & Reproject", self.action)

    def unload(self):
        self.iface.removePluginMenu("&Clip & Reproject", self.action)
        self.iface.removeToolBarIcon(self.action)

    def run(self):
        """UI-логика: диалог -> параметры -> Processor.process()."""
        dialog = ClipReprojectDialog(self.iface.mainWindow())
        if not dialog.exec_():
            return

        params = dialog.get_params()
        try:
            results = Processor().process(params)
        except ProcessingError as err:
            self._report(str(err), QMessageBox.Warning)
            return
        except Exception:
            log("Непредвиденная ошибка:\n" + traceback.format_exc(), Qgis.Critical)
            self._report("Непредвиденная ошибка, подробности — в журнале сообщений QGIS.",
                         QMessageBox.Critical)
            return

        QMessageBox.information(
            self.iface.mainWindow(),
            "Clip & Reproject",
            f"Готово! Сохранено файлов: {len(results)}\n" + "\n".join(results),
        )

    def _report(self, message, icon):
        """Показывает сообщение пользователю и дублирует его в журнал."""
        log(message, Qgis.Warning if icon == QMessageBox.Warning else Qgis.Critical)
        box = QMessageBox(self.iface.mainWindow())
        box.setIcon(icon)
        box.setWindowTitle("Clip & Reproject")
        box.setText(message)
        box.exec_()
