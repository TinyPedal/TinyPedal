"""Custom-painted Relative timing tower."""

from typing import NamedTuple

from PySide2.QtCore import QPointF, QRectF, Qt
from PySide2.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide2.QtWidgets import QWidget

from .. import api, minfo, units
from .. import calculation as calc
from ..constant import DATA


CLASS_BADGES = {
    "HY": ("HY", "#cf2639"),
    "HYPER": ("HY", "#cf2639"),
    "HYPERCAR": ("HY", "#cf2639"),
    "P2": ("P2", "#1266b0"),
    "LMP2": ("P2", "#1266b0"),
    "LMP2_ELMS": ("P2+", "#12548c"),
    "GT3": ("GT3", "#17783f"),
    "LMGT3": ("GT3", "#17783f"),
}


class DriverRow(NamedTuple):
    position: str
    movement: int
    driver: str
    category: str
    lap: str
    last: str
    best: str
    energy: str
    gap: str
    player: bool
    close: bool
    fastest: bool


def lap_time(seconds):
    if 0 < seconds < DATA.MAX_SECONDS:
        return calc.sec2laptime_full(seconds)[:8]
    return "—"


def gradient(x, end, stops):
    brush = QLinearGradient(x, 0, end, 0)
    for offset, color in stops:
        brush.setColorAt(offset, QColor(color))
    return brush


class TimingTower(QWidget):
    width_units = 520
    row_height = 32
    body_top = 36

    def __init__(self, overlay, count):
        super().__init__(overlay)
        self.options = overlay.wcfg
        self.count = count
        self.scale = max(0.5, self.options["font_size"] / 17)
        self.setFixedSize(round(self.width_units * self.scale),
                          round((self.body_top + count * self.row_height + 29) * self.scale))
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.rows = ()
        self.conditions = ("—", "—", "—")
        self.footer = ("—", "—")
        self.fonts = {}
        for size, weight in ((10, QFont.DemiBold), (12, QFont.Bold), (14, QFont.DemiBold),
                             (15, QFont.Bold), (19, QFont.Bold)):
            font = QFont(self.options["font_name"])
            font.setPixelSize(size)
            font.setWeight(weight)
            self.fonts[size] = font
        self.driver_metrics = QFontMetrics(self.fonts[15])
        unit = overlay.cfg.units["temperature_unit"]
        self.temperature = units.set_unit_temperature(unit)
        self.temp_symbol = units.set_symbol_temperature(unit)
        self.gap_precision = max(0, min(3, self.options["decimal_places_time_gap"]))
        self.dark = gradient(0, 520, ((0, "#dc11181a"), (.43, "#b90b0f12"), (1, "#d20b0c0f")))
        self.highlight = gradient(0, 520, ((0, "#f0a84710"), (.12, "#df75300f"),
                                           (.32, "#cc46291c"), (.5, "#bd151516"), (1, "#d20b0c0f")))
        self.band = gradient(0, 520, ((0, "#e6202629"), (.5, "#c0101418"), (1, "#dd15191b")))

    def refresh(self, order):
        cars = minfo.vehicles.dataSet
        rows = []
        for gap, index in order:
            if index < 0 or index >= len(cars):
                continue
            car = cars[index]
            player = bool(car.isPlayer)
            name = car.driverName.strip()
            if self.options["driver_name_shorten"] and " " in name:
                first, last = name.rsplit(" ", 1)
                name = first[0] + ". " + last
            if self.options["driver_name_uppercase"]:
                name = name.upper()
            if self.options["show_position_change_in_class"]:
                starting, current = car.qualifyInClass, car.positionInClass
            else:
                starting, current = car.qualifyOverall, car.positionOverall
            change = starting - current if starting and current else 0
            if player:
                gap_text = "—"
            elif self.options["show_time_gap_sign"]:
                gap_text = f"{-gap:+.{self.gap_precision}f}"
            else:
                gap_text = f"{abs(gap):.{self.gap_precision}f}"
            close = (not player and self.options["show_highlighted_nearest_time_gap"]
                     and -self.options["nearest_time_gap_threshold_behind"] <= gap <= self.options["nearest_time_gap_threshold_front"])
            rows.append(DriverRow(str(car.positionOverall or "—"), change, name or "—", car.vehicleClass,
                                  "L" + str(car.totalLapCompleted + 1), lap_time(car.lastLapTime),
                                  lap_time(car.bestLapTime), f"{car.energyRemaining:.0%}" if car.energyRemaining >= 0 else "—",
                                  gap_text, player and self.options["show_player_highlighted"], close, car.isClassFastestLastLap))
        conditions = (f"{self.temperature(api.read.session.ambient_temperature()):.0f}{self.temp_symbol}",
                      f"{self.temperature(api.read.session.track_temperature()):.0f}{self.temp_symbol}",
                      f"{api.read.brake.bias_front():.1%}")
        remaining = api.read.session.remaining()
        footer = (str(api.read.lap.completed() + 1),
                  calc.sec2countdown(remaining) if 0 <= remaining < DATA.MAX_SECONDS else "—")
        self.set_frame(tuple(rows), conditions, footer)

    def set_frame(self, rows, conditions, footer):
        if (rows, conditions, footer) != (self.rows, self.conditions, self.footer):
            self.rows, self.conditions, self.footer = rows, conditions, footer
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.scale, self.scale)
        width = self.width_units

        def text(x, y, w, h, value, size=14, color="#f4f6f6", align=Qt.AlignLeft):
            p.setPen(QColor(color))
            p.setFont(self.fonts[size])
            p.drawText(QRectF(x, y, w, h), align | Qt.AlignVCenter, value)

        def plate(rect, brush, radius):
            p.setPen(Qt.NoPen)
            p.save()
            if rect.width() == width:
                p.setOpacity(self.parentWidget().background_alpha)
            p.setBrush(brush)
            p.drawRoundedRect(rect, radius, radius)
            p.restore()

        def chip(x, y, w, value, ink, fill):
            rect = QRectF(x, y + 7, w, 18)
            plate(rect, QColor(fill), 4)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#32ffffff"), 0.8))
            p.drawRoundedRect(rect, 4, 4)
            text(x, y + 7, w, 18, value, 10, ink, Qt.AlignCenter)

        plate(QRectF(0, 0, width, 30), self.band, 7)
        p.fillRect(QRectF(11, 10, 3, 10), QColor("#bac4c6"))
        text(21, 0, 125, 30, "RELATIVE", 12)
        for x, label, val in zip((189, 302, 409), ("AIR", "TRACK", "BB"), self.conditions):
            p.fillRect(QRectF(x - 10, 9, 1, 12), QColor("#46ffffff"))
            text(x, 0, 40, 30, label, 10, "#bdc7c8")
            text(x + 43, 0, 53, 30, val, 12)

        top = self.body_top
        height = self.row_height
        body_height = max(1, len(self.rows)) * height
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, top, width, body_height), 7, 7)
        p.save()
        p.setClipPath(shape)
        if not self.rows:
            p.save()
            p.setOpacity(self.parentWidget().background_alpha)
            p.fillRect(QRectF(0, top, width, height), self.dark)
            p.restore()
            text(12, top, width - 24, height, "Waiting for cars", 14, "#bac7c7")
        for i, row in enumerate(self.rows):
            y = top + height * i
            p.save()
            p.setOpacity(self.parentWidget().background_alpha)
            p.fillRect(QRectF(0, y, width, height), self.highlight if row.player else self.dark)
            p.restore()
            if row.player:
                p.fillRect(QRectF(0, y, 4, height), QColor("#ff861e"))
            if i:
                p.fillRect(QRectF(0, y, width, 0.8), QColor("#39ffffff"))
            text(4, y, 37, height, row.position, 19, align=Qt.AlignCenter)
            if row.movement:
                up = row.movement > 0
                ink = QColor("#69efa2" if up else "#ff7a70")
                mid = y + height / 2
                p.setBrush(ink)
                p.setPen(Qt.NoPen)
                sign = 1 if up else -1
                p.drawPolygon(QPolygonF([QPointF(44, mid + 2 * sign), QPointF(52, mid + 2 * sign),
                                         QPointF(48, mid - 3 * sign)]))
                text(55, y, 20, height, str(abs(row.movement)), 10, ink)
            category = row.category.strip().upper()
            label, fill = CLASS_BADGES.get(category, (category[:7] or "-", "#dd30383a"))
            chip(75, y, 46, label, "#ffffff", fill)
            name = self.driver_metrics.elidedText(row.driver, Qt.ElideRight, 117)
            text(129, y, 118, height, name, 15)
            chip(252, y, 35, row.lap, "#d7dfdf", "#342a3032")
            text(291, y, 64, height, row.last, 14, "#dfb6ff" if row.fastest else "#ffffff", Qt.AlignRight)
            text(359, y, 64, height, row.best, 14, "#cfd7d7", Qt.AlignRight)
            chip(431, y, 37, row.energy, "#f2f4f4", "#47333934")
            if row.close:
                p.save()
                p.setClipRect(QRectF(width - 7, y, 7, height), Qt.IntersectClip)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#e8ffffff"))
                for offset in (0, 11, 22, 33):
                    p.drawPolygon(QPolygonF([QPointF(width-7, y+offset-8), QPointF(width, y+offset-1),
                                             QPointF(width, y+offset+4), QPointF(width-7, y+offset-3)]))
                p.restore()
            text(471, y, 37, height, row.gap, 14, "#ffffff", Qt.AlignRight)
        p.restore()

        y = top + body_height + 4
        plate(QRectF(0, y, width, 24), self.band, 5)
        text(12, y, 28, 24, "LAP", 10, "#b9c4c5")
        text(44, y, 45, 24, self.footer[0], 12)
        text(343, y, 85, 24, "TIME LEFT", 10, "#b9c4c5", Qt.AlignRight)
        text(433, y, 73, 24, self.footer[1], 12, align=Qt.AlignRight)
