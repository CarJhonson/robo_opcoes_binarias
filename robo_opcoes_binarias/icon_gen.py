from __future__ import annotations

from pathlib import Path


def default_icon_path() -> Path:
    base = Path(__file__).resolve().parents[1]
    return base / "assets" / "robo_opcoes_binarias.ico"


def ensure_app_icon(path: str | Path | None = None) -> str:
    try:
        from PySide6 import QtCore, QtGui
    except Exception:
        return ""

    p = Path(path) if path else default_icon_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        return str(p)
    if p.exists():
        return str(p)

    size = 256
    img = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32)
    img.fill(QtCore.Qt.GlobalColor.transparent)

    painter = QtGui.QPainter(img)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

    bg = QtGui.QColor(18, 18, 22)
    fg = QtGui.QColor(240, 240, 245)
    green = QtGui.QColor(46, 204, 113)
    red = QtGui.QColor(231, 76, 60)
    purple = QtGui.QColor(155, 89, 182)
    orange = QtGui.QColor(243, 156, 18)

    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(bg)
    painter.drawRoundedRect(QtCore.QRectF(8, 8, size - 16, size - 16), 44, 44)

    head = QtCore.QRectF(46, 54, 164, 132)
    painter.setBrush(QtGui.QColor(28, 30, 36))
    painter.drawRoundedRect(head, 34, 34)

    painter.setBrush(QtGui.QColor(40, 44, 52))
    painter.drawRoundedRect(QtCore.QRectF(58, 66, 140, 108), 28, 28)

    eye_r = 13.0
    painter.setBrush(fg)
    painter.drawEllipse(QtCore.QPointF(100, 115), eye_r, eye_r)
    painter.drawEllipse(QtCore.QPointF(156, 115), eye_r, eye_r)
    painter.setBrush(QtGui.QColor(15, 15, 18))
    painter.drawEllipse(QtCore.QPointF(100, 115), 6, 6)
    painter.drawEllipse(QtCore.QPointF(156, 115), 6, 6)

    painter.setBrush(QtGui.QColor(70, 74, 82))
    painter.drawRoundedRect(QtCore.QRectF(108, 140, 40, 10), 6, 6)

    painter.setBrush(QtGui.QColor(70, 74, 82))
    painter.drawRoundedRect(QtCore.QRectF(70, 38, 24, 10), 6, 6)
    painter.drawRoundedRect(QtCore.QRectF(162, 38, 24, 10), 6, 6)
    painter.setBrush(orange)
    painter.drawEllipse(QtCore.QPointF(82, 38), 6, 6)
    painter.drawEllipse(QtCore.QPointF(174, 38), 6, 6)

    chart = QtCore.QRectF(56, 184, 144, 52)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    pen_grid = QtGui.QPen(QtGui.QColor(55, 58, 66))
    pen_grid.setWidthF(2.0)
    painter.setPen(pen_grid)
    painter.drawRoundedRect(chart, 16, 16)

    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(green)
    painter.drawRoundedRect(QtCore.QRectF(78, 206, 14, 18), 4, 4)
    painter.setBrush(red)
    painter.drawRoundedRect(QtCore.QRectF(104, 196, 14, 28), 4, 4)
    painter.setBrush(green)
    painter.drawRoundedRect(QtCore.QRectF(130, 190, 14, 34), 4, 4)

    pen_line = QtGui.QPen(purple)
    pen_line.setWidthF(5.0)
    painter.setPen(pen_line)
    painter.drawLine(QtCore.QPointF(60, 204), QtCore.QPointF(200, 204))

    pen_arrow = QtGui.QPen(orange)
    pen_arrow.setWidthF(5.0)
    pen_arrow.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    pen_arrow.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen_arrow)
    path2 = QtGui.QPainterPath()
    path2.moveTo(64, 232)
    path2.lineTo(106, 216)
    path2.lineTo(138, 222)
    path2.lineTo(190, 196)
    painter.drawPath(path2)
    painter.setBrush(orange)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.drawPolygon(
        [
            QtCore.QPointF(190, 196),
            QtCore.QPointF(182, 194),
            QtCore.QPointF(187, 188),
        ]
    )

    painter.end()

    try:
        img.save(str(p), "ICO")
    except Exception:
        try:
            img.save(str(p.with_suffix(".png")), "PNG")
        except Exception:
            pass
    return str(p)

