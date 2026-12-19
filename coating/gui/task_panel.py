"""Панель «Оливка»: роли тел, параметры, предпросмотр и диагностика."""

from __future__ import annotations

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtGui, QtWidgets as W

from .. import geometry
from ..feature import assign, create, object_shape
from ..profile import CoatingError

ROLE_NONE = "none"
ROLE_CORE = "core"
ROLE_LEAD = "lead"
ROLES = ((ROLE_CORE, "Корпус"), (ROLE_LEAD, "Вывод"), (ROLE_NONE, "Не участвует"))
MODES = (
    (geometry.MODE_FINISHED, "Готовый габарит"),
    (geometry.MODE_BARE, "Сердцевина"),
)
METAL_COLOR = (0.72, 0.73, 0.75)
CORE_COLOR = (0.55, 0.57, 0.60)
ARROW_COLOR = (1.0, 0.55, 0.0)
ERROR_COLOR = (1.0, 0.15, 0.1)


def scene_root():
    """Корневой узел сцены для временной графики предпросмотра."""
    view = Gui.activeDocument().activeView()
    getter = getattr(view, "getSceneGraph", None)
    if getter is not None:
        try:
            graph = getter()
            if graph is not None:
                return graph
        except Exception:  # noqa: BLE001
            pass
    camera = view.getCameraNode()
    parent = camera.getParent()
    while parent is not None and parent.getNumChildren() == 0:
        parent = parent.getParent()
    return parent


def surface(shape, color, transparency=0.0):
    group = coin.SoSeparator()
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*color)
    material.transparency.setValue(transparency)
    style = coin.SoPickStyle()
    style.style.setValue(coin.SoPickStyle.UNPICKABLE)
    coords = coin.SoCoordinate3()
    vertices, triangles = shape.tessellate(0.05)
    coords.point.setValues(0, len(vertices), [tuple(vertex) for vertex in vertices])
    faces = coin.SoIndexedFaceSet()
    indices = [index for triangle in triangles for index in (*triangle, -1)]
    faces.coordIndex.setValues(0, len(indices), indices)
    hints = coin.SoShapeHints()
    hints.vertexOrdering.setValue(coin.SoShapeHints.COUNTERCLOCKWISE)
    hints.shapeType.setValue(coin.SoShapeHints.SOLID)
    for node in (style, material, hints, coords, faces):
        group.addChild(node)
    return group


def arrow(exit_point, free_end):
    direction = free_end - exit_point
    length = direction.Length
    if length <= 1e-6:
        return None
    direction = direction * (1.0 / length)
    start = exit_point + direction * (0.2 * length)
    tip = exit_point + direction * (0.8 * length)
    up = App.Vector(0, 0, 1) if abs(direction.z) < 0.9 else App.Vector(1, 0, 0)
    side = direction.cross(up)
    side.normalize()
    width = 0.12 * length
    points = [
        start,
        tip,
        tip - direction * (0.25 * length) + side * (width * 0.5),
        tip,
        tip - direction * (0.25 * length) - side * (width * 0.5),
    ]
    group = coin.SoSeparator()
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(points), [tuple(point) for point in points])
    base = coin.SoBaseColor()
    base.rgb.setValue(*ARROW_COLOR)
    draw = coin.SoDrawStyle()
    draw.lineWidth.setValue(3)
    for node in (coin.SoPickStyle(), coin.SoMaterial(), base, draw, coords, coin.SoLineSet()):
        group.addChild(node)
    return group


def spot(point, radius):
    group = coin.SoSeparator()
    translate = coin.SoTranslation()
    translate.translation.setValue(point.x, point.y, point.z)
    material = coin.SoMaterial()
    material.diffuseColor.setValue(*ERROR_COLOR)
    material.transparency.setValue(0.55)
    sphere = coin.SoSphere()
    sphere.radius.setValue(radius)
    for node in (coin.SoPickStyle(), translate, material, sphere):
        group.addChild(node)
    return group


def length(text: str) -> float:
    value = App.Units.Quantity(text.strip().replace(",", "."))
    if value.Unit == App.Units.Quantity("1").Unit:
        return value.Value
    if value.Unit != App.Units.Quantity("1 mm").Unit:
        raise ValueError("Введите длину, например 1.5 mm.")
    return value.Value


def bbox_text(shape) -> str:
    box = shape.optimalBoundingBox(False)
    return f"{box.XLength:.2f}×{box.YLength:.2f}×{box.ZLength:.2f} мм"


class Panel:
    """Задача FreeCAD: выбор ролей, параметры и временный предпросмотр."""

    def __init__(self, doc, selection, obj=None):
        self.doc = doc
        self.obj = obj
        self.scene = scene_root()
        self.node = None
        self.params = None
        self.selection = list(selection)
        self.form = W.QWidget()
        self.form.setWindowTitle("Оливка")
        layout = W.QVBoxLayout(self.form)
        self.roles_widgets = []
        self.role_rows = {}
        layout.addWidget(W.QLabel("Тела документа и их роли:"))
        self.table = W.QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Тело", "Роль"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)
        selection_ids = {id(item) for item in selection}
        candidates = [
            item for item in doc.Objects
            if item is not obj and getattr(item, "Shape", None) is not None and item.Shape.Solids
            and self._is_body(item)
        ]
        defaults = self._default_roles(candidates, selection_ids)
        for item in candidates:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, W.QTableWidgetItem(item.Label))
            combo = W.QComboBox()
            for code, title in ROLES:
                combo.addItem(title, code)
            combo.setCurrentIndex(combo.findData(defaults.get(id(item), ROLE_NONE)))
            combo.currentIndexChanged.connect(self.update)
            self.table.setCellWidget(row, 1, combo)
            self.role_rows[id(item)] = (item, combo)
        layout.addWidget(W.QLabel("Режим корпуса:"))
        self.mode = W.QComboBox()
        for code, title in MODES:
            self.mode.addItem(title, code)
        if obj is not None:
            self.mode.setCurrentIndex(self.mode.findData(str(obj.BodyMode)))
        layout.addWidget(self.mode)
        self.thickness = W.QLineEdit(
            f"{obj.Thickness.Value} мм" if obj is not None else "0.3 мм"
        )
        self.wetting = W.QLineEdit(
            f"{obj.WettingLength.Value} мм" if obj is not None else "1.5 мм"
        )
        self.radius = W.QLineEdit(
            f"{obj.MeniscusRadius.Value} мм" if obj is not None else "1.2 мм"
        )
        form = W.QFormLayout()
        form.addRow("Толщина слоя", self.thickness)
        form.addRow("Длина смачивания L", self.wetting)
        form.addRow("Радиус пятна R", self.radius)
        self.color = tuple(float(c) for c in (obj.ResinColor[:3] if obj is not None else (0.45, 0.08, 0.06)))
        self.color_button = W.QPushButton("Цвет смолы")
        self.color_button.setStyleSheet(
            f"background-color: rgb({int(self.color[0] * 255)},"
            f"{int(self.color[1] * 255)},{int(self.color[2] * 255)}); color: white;"
        )
        self.color_button.clicked.connect(self.pick_color)
        form.addRow("Цвет", self.color_button)
        layout.addLayout(form)
        self.body_label = W.QLabel("Корпус: —")
        self.full_label = W.QLabel("С выводами: —")
        layout.addWidget(self.body_label)
        layout.addWidget(self.full_label)
        self.message = W.QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.mode.currentIndexChanged.connect(self.update)
        for field_widget in (self.thickness, self.wetting, self.radius):
            field_widget.editingFinished.connect(self.update)
        self.form.setMinimumWidth(420)

    @staticmethod
    def _is_body(item) -> bool:
        return item.TypeId in (
            "Part::Feature", "PartDesign::Body", "Part::FeaturePython",
            "App::Part", "Part::Box", "Part::Cylinder", "Part::Cut", "Part::Fuse", "Part::Compound",
        ) or item.isDerivedFrom("Part::Feature")

    def _default_roles(self, candidates, selection_ids):
        roles = {}
        chosen = [item for item in candidates if id(item) in selection_ids]
        if not chosen:
            chosen = list(candidates)
        if not chosen:
            return roles
        ordered = sorted(chosen, key=lambda item: item.Shape.Volume, reverse=True)
        if self.obj is not None:
            core = self.obj.Core
            leads = list(self.obj.Leads)
            for item in candidates:
                if item is core:
                    roles[id(item)] = ROLE_CORE
                elif item in leads:
                    roles[id(item)] = ROLE_LEAD
            return roles
        roles[id(ordered[0])] = ROLE_CORE
        for item in ordered[1:]:
            roles[id(item)] = ROLE_LEAD
        return roles

    def pick_color(self):
        color = QtGui.QColorDialog.getColor(
            QtGui.QColor(int(self.color[0] * 255), int(self.color[1] * 255), int(self.color[2] * 255)),
            self.form, "Цвет смолы",
        )
        if color.isValid():
            self.color = (color.redF(), color.greenF(), color.blueF())
            self.color_button.setStyleSheet(
                f"background-color: {color.name()}; color: white;"
            )
            self.update()

    def clear(self):
        if self.node is not None:
            self.scene.removeChild(self.node)
            self.node = None

    def roles(self):
        core = None
        leads = []
        for item, combo in self.role_rows.values():
            code = combo.currentData()
            if code == ROLE_CORE:
                if core is not None:
                    raise CoatingError(geometry.GEOMETRY, "Корпусом может быть только одно тело.")
                core = item
            elif code == ROLE_LEAD:
                leads.append(item)
        if core is None:
            raise CoatingError(geometry.GEOMETRY, "Назначьте корпус.")
        if not leads:
            raise CoatingError(geometry.GEOMETRY, "Назначьте хотя бы один вывод.")
        return core, leads

    def update(self, *args):  # noqa: ARG002
        self.clear()
        self.params = None
        mode = self.mode.currentData()
        self.thickness.setEnabled(mode == geometry.MODE_BARE)
        try:
            core_obj, lead_objs = self.roles()
            thickness = length(self.thickness.text())
            wetting = length(self.wetting.text())
            radius = length(self.radius.text())
            data = geometry.build(
                object_shape(core_obj),
                [(item.Label, object_shape(item)) for item in lead_objs],
                mode,
                thickness,
                wetting,
                radius,
            )
            node = coin.SoSeparator()
            core_color = CORE_COLOR if mode == geometry.MODE_BARE else self.color
            core_transparency = 0.7 if mode == geometry.MODE_BARE else 0.45
            node.addChild(surface(object_shape(core_obj), core_color, core_transparency))
            node.addChild(surface(data.resin, self.color, 0.1))
            for lead in data.leads:
                node.addChild(surface(lead.shape, METAL_COLOR, 0.0))
                graphic = arrow(lead.exit, lead.free_end)
                if graphic is not None:
                    node.addChild(graphic)
            self.scene.addChild(node)
            self.node = node
            self.params = {
                "core": core_obj,
                "leads": lead_objs,
                "mode": mode,
                "thickness": thickness,
                "wetting": wetting,
                "radius": radius,
                "color": self.color,
            }
            self.body_label.setText(
                f"Корпус: {bbox_text(object_shape(core_obj))} → {bbox_text(data.envelope)}"
            )
            combined = data.envelope
            for lead in data.leads:
                combined = combined.fuse([lead.shape], geometry.BOOLEAN_TOL)
            self.full_label.setText(f"С выводами: {bbox_text(combined)}")
            self.message.setText(
                f"Готово: смола {data.resin_volume:.4f} мм³, воротников {len(data.leads)}."
            )
        except CoatingError as exc:
            self.message.setText(str(exc))
            self._highlight_error(exc, mode)
        except Exception as exc:  # noqa: BLE001
            self.message.setText(f"Проверьте параметры и роли тел: {exc}")
        self._toggle_ok()
        return self.params is not None

    def _highlight_error(self, error, mode):
        if not getattr(error, "lead", None):
            return
        spot_radius = error.details.get("R")
        if spot_radius is None:
            return
        try:
            core_obj, lead_objs = self.roles()
            lead_obj = next(item for item in lead_objs if item.Label == error.lead)
            envelope = geometry.envelope(
                object_shape(core_obj), mode, length(self.thickness.text())
            )
            lead = geometry.analyze_lead(error.lead, object_shape(lead_obj), envelope)
            node = coin.SoSeparator()
            node.addChild(spot(lead.exit, spot_radius))
            self.scene.addChild(node)
            self.node = node
        except Exception:  # noqa: BLE001
            pass

    def _toggle_ok(self):
        parent = self.form.parentWidget()
        while parent is not None:
            box = parent.findChild(W.QDialogButtonBox)
            if box is not None and box.button(W.QDialogButtonBox.Ok) is not None:
                box.button(W.QDialogButtonBox.Ok).setEnabled(self.params is not None)
                break
            parent = parent.parentWidget()

    def accept(self):
        if not self.update():
            return False
        doc = self.doc
        doc.openTransaction("Оливка")
        try:
            values = self.params
            if self.obj is not None:
                assign(
                    self.obj,
                    core=values["core"],
                    leads=values["leads"],
                    mode=values["mode"],
                    thickness=values["thickness"],
                    wetting=values["wetting"],
                    radius=values["radius"],
                    color=values["color"],
                )
                target = self.obj
            else:
                target = create(
                    doc,
                    core=values["core"],
                    leads=values["leads"],
                    mode=values["mode"],
                    thickness=values["thickness"],
                    wetting=values["wetting"],
                    radius=values["radius"],
                    color=values["color"],
                )
            doc.recompute()
            if target.Shape.isNull() or not target.Shape.isValid():
                raise CoatingError(geometry.GEOMETRY, target.Diagnostic or "Не удалось пересчитать обливку.")
            doc.commitTransaction()
        except Exception as exc:  # noqa: BLE001
            doc.abortTransaction()
            self.message.setText(str(exc))
            self._toggle_ok()
            return False
        self.clear()
        Gui.Selection.clearSelection()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        self.clear()
        Gui.Control.closeDialog()
        try:
            Gui.Selection.clearSelection()
            for item in self.selection:
                Gui.Selection.addSelection(item)
        except Exception:  # noqa: BLE001
            pass
        return True

    def isAllowedAlterDocument(self):
        return False

    def isAllowedAlterSelection(self):
        return False
