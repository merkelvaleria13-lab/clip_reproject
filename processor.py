# -*- coding: utf-8 -*-
"""Логика геообработки плагина.

Здесь живёт вся работа с данными: загрузка слоя, выбор объекта по атрибуту,
вырезка входных слоёв, перепроецирование и сохранение результата.
Модуль ничего не знает об интерфейсе, поэтому его легко тестировать отдельно.
"""

import os

from qgis import processing
from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsMessageLog,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
)

PLUGIN_TAG = "cl_r"


class ProcessingError(Exception):
    """Ошибка геообработки, которую нужно показать пользователю."""


def log(message, level=Qgis.Info):
    """Запись в журнал сообщений QGIS (Просмотр -> Панели -> Журнал сообщений)."""
    QgsMessageLog.logMessage(str(message), PLUGIN_TAG, level)


class Processor:
    """Выполняет сценарий обработки по словарю параметров."""

    def process(self, params, feedback=None):
        """Полный цикл: слой -> выбор объекта -> вырезка -> перепроецирование -> сохранение.

        :param params: словарь параметров (см. get_params() в диалоге)
        :param feedback: QgsProcessingFeedback для прогресса и отмены
        :return: список путей к сохранённым файлам
        :raises ProcessingError: если параметр неверный или геообработка упала
        """
        self._check_params(params)
        admin = self.load_admin_layer(params["admin_layer"])
        overlay = self.extract_overlay(admin, params["field"], params["value"])

        input_layers = params["input_layers"]
        total = max(len(input_layers), 1)
        results = []
        for i, layer in enumerate(input_layers):
            if feedback is not None:
                if feedback.isCanceled():
                    raise ProcessingError("Операция отменена пользователем")
                feedback.setProgress(int(100 * i / total))

            clipped = self.clip_layer(layer, overlay)
            reprojected = self.reproject_layer(clipped, params["target_crs"])
            path = self.save_layer(reprojected, params["output_dir"], layer.name())
            results.append(path)
            log(f"Обработан слой '{layer.name()}' -> {path}")

        if feedback is not None:
            feedback.setProgress(100)
        return results

    def _check_params(self, params):
        """Базовая проверка словаря параметров до обращения к данным."""
        required = ("admin_layer", "field", "value", "input_layers",
                    "target_crs", "output_dir")
        missing = [key for key in required if key not in params]
        if missing:
            raise ProcessingError(f"Не заданы параметры: {', '.join(missing)}")
        if not params["input_layers"]:
            raise ProcessingError("Не выбран ни один входной слой")
        if not str(params["value"]).strip():
            raise ProcessingError("Не задано значение атрибута")

    def load_admin_layer(self, source):
        """Загружает административный слой по ID из проекта или по пути к файлу."""
        layer = QgsProject.instance().mapLayer(source)
        if layer is None and os.path.exists(str(source)):
            layer = QgsVectorLayer(str(source), os.path.basename(str(source)), "ogr")
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            raise ProcessingError(f"Не удалось загрузить административный слой: {source}")
        return layer

    def extract_overlay(self, admin, field, value):
        """Выбирает объект административного слоя по атрибуту в отдельный слой."""
        if admin.fields().lookupField(field) < 0:
            raise ProcessingError(f"Поле '{field}' отсутствует в слое '{admin.name()}'")
        escaped = str(value).replace("'", "''")
        expression = f'"{field}" = '{escaped}''
        result = processing.run(
            "native:extractbyexpression",
            {"INPUT": admin, "EXPRESSION": expression, "OUTPUT": "memory:"},
        )
        overlay = result["OUTPUT"]
        if not isinstance(overlay, QgsVectorLayer) or overlay.featureCount() == 0:
            raise ProcessingError(
                f"В слое '{admin.name()}' не найден объект со значением '{value}'"
            )
        log(f"Выбран объект: {field} = '{value}' ({overlay.featureCount()} шт.)")
        return overlay

    def clip_layer(self, layer, overlay):
        """Вырезает входной слой по геометрии выбранного объекта."""
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            raise ProcessingError("Один из входных слоёв недоступен или не является векторным")
        if layer.crs() != overlay.crs():
            overlay = self.reproject_layer(overlay, layer.crs())
        result = processing.run(
            "native:clip", {"INPUT": layer, "OVERLAY": overlay, "OUTPUT": "memory:"}
        )
        clipped = result["OUTPUT"]
        if clipped.featureCount() == 0:
            log(f"Слой '{layer.name()}': после вырезки не осталось объектов", Qgis.Warning)
        return clipped

    def reproject_layer(self, layer, target_crs):
        """Перепроецирует слой в целевую СК (если она уже совпадает — пропускает)."""
        if not isinstance(target_crs, QgsCoordinateReferenceSystem) or not target_crs.isValid():
            raise ProcessingError("Указана некорректная целевая система координат")
        if layer.crs() == target_crs:
            return layer
        result = processing.run(
            "native:reprojectlayer",
            {"INPUT": layer, "TARGET_CRS": target_crs, "OUTPUT": "memory:"},
        )
        return result["OUTPUT"]

    def save_layer(self, layer, output_dir, base_name):
        """Сохраняет слой в GeoPackage с безопасным именем файла."""
        if not str(output_dir).strip():
            raise ProcessingError("Не указана папка для сохранения результата")
        os.makedirs(str(output_dir), exist_ok=True)
        forbidden = '\/:*?"<>|'
        safe = "".join(ch for ch in base_name if ch not in forbidden).strip() or "layer"
        path = os.path.join(str(output_dir), f"{safe}_clip.gpkg")
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.fileEncoding = "UTF-8"
        error_code, error_message, _ = QgsVectorFileWriter.writeAsVectorFormatV3(
            layer, path, QgsProject.instance().transformContext(), options
        )
        if error_code != QgsVectorFileWriter.NoError:
            raise ProcessingError(f"Не удалось сохранить слой: {error_message}")
        return path
