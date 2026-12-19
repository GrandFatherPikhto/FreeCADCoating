"""Команда «Оливка» и кнопка на верстаке Part."""

from __future__ import annotations

from pathlib import Path

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

NAME = "FreeCADCoating_Create"
TOOLBAR = "CoatingToolbar"
TITLE = "Оливка"
BUTTON = "Облить"
ICON = str(Path(__file__).resolve().parents[2] / "Resources/icons/Coating.svg")
_registered = False


def show(obj=None):
    from .task_panel import Panel

    doc = App.ActiveDocument
    if doc is None:
        App.Console.PrintError("Откройте документ.\n")
        return
    if Gui.Control.activeDialog() or Gui.activeDocument().getInEdit():
        App.Console.PrintError("Сначала завершите редактирование.\n")
        return
    selection = list(Gui.Selection.getSelection())
    panel = Panel(doc, selection, obj)
    Gui.Control.showDialog(panel)
    panel.update()


class Command:
    def GetResources(self):
        return {
            "Pixmap": ICON,
            "MenuText": BUTTON,
            "ToolTip": "Обливка корпуса и металлических выводов смолой",
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        show()


class ViewProvider:
    def getIcon(self):
        return ICON

    def doubleClicked(self, view):
        obj = view.Object
        try:
            show(obj)
        except Exception as exc:  # noqa: BLE001
            App.Console.PrintError(str(exc) + "\n")
        return True


def toolbar(workbench=None):
    win = Gui.getMainWindow()
    bar = win.findChild(QtWidgets.QToolBar, TOOLBAR)
    if workbench is None:
        workbench = type(Gui.activeWorkbench()).__name__
    active = workbench == "PartWorkbench"
    if active and bar is None:
        bar = QtWidgets.QToolBar(TITLE, win)
        bar.setObjectName(TOOLBAR)
        action = bar.addAction(QtGui.QIcon(ICON), BUTTON)
        action.triggered.connect(lambda checked=False: Gui.runCommand(NAME))
        win.addToolBar(bar)
    if bar is not None:
        bar.setVisible(bool(active))


def register():
    global _registered
    if _registered:
        return
    Gui.addCommand(NAME, Command())
    Gui.getMainWindow().workbenchActivated.connect(toolbar)
    QtCore.QTimer.singleShot(0, toolbar)
    _registered = True
