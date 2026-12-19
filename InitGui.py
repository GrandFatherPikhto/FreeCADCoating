import FreeCAD

if FreeCAD.GuiUp:
    from coating.gui.command import register

    register()
