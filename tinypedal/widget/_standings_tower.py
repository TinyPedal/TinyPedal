"""Class and overall standings for the Prettify preset."""

from typing import NamedTuple

from PySide2.QtCore import QPointF, QRectF, Qt
from PySide2.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath
from PySide2.QtWidgets import QWidget

from .. import api, minfo, units
from .. import calculation as calc
from ..constant import DATA
from ..userfile.custom_image import load_brand_logo_image
from ._timing_tower import CLASS_BADGES, gradient, lap_time


class Entry(NamedTuple):
    position: int
    movement: int
    driver: str
    category: str
    gap: str
    interval: str
    best: str
    last: str
    energy: str
    tyre: str
    tyre_color: str
    player: bool
    fastest: bool
    pit: bool
    brand: str = ""


def difference(best, reference):
    if 0 < reference <= best < DATA.MAX_SECONDS:
        return best - reference
    return None


def format_gap(value, precision):
    if value is None or not 0 <= value < DATA.MAX_SECONDS:
        return "—"
    if isinstance(value, int):
        return f"+{value}L"
    return f"+{value:.{precision}f}"


class StandingsTower(QWidget):
    width_units = 627
    top = 66
    pitch = 29

    def __init__(self, overlay):
        super().__init__(overlay)
        self.options = overlay.wcfg
        self.compounds = overlay.cfg.user.compounds
        self.logo_path = overlay.cfg.path.brand_logo
        self.logos = {}
        self.scale = max(.5, self.options["font_size"] / 17)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.fonts = {}
        for size, weight in ((10, QFont.Bold), (12, QFont.DemiBold), (14, QFont.DemiBold),
                             (15, QFont.Bold), (18, QFont.Bold)):
            font = QFont(self.options["font_name"])
            font.setPixelSize(size)
            font.setWeight(weight)
            self.fonts[size] = font
        self.metrics = QFontMetrics(self.fonts[15])
        self.tyre_glyphs = {}
        unit = overlay.cfg.units["temperature_unit"]
        self.temp = units.set_unit_temperature(unit)
        self.symbol = units.set_symbol_temperature(unit)
        fade = ((.74, "#cd101317"), (.88, "#7c101317"), (1, "#00101317"))
        self.dark = gradient(0, self.width_units, ((0, "#dc171a1d"), (.45, "#bd0c1013")) + fade)
        self.player_fill = gradient(0, self.width_units, ((0, "#f0a84710"), (.12, "#df75300f"),
                                                          (.34, "#c637251c"), (.55, "#be101316")) + fade)
        self.header = gradient(0, self.width_units, ((0, "#ea23292c"),) + fade)
        self.rules = [gradient(0, self.width_units, ((0, ink), (.74, ink), (1, "#00ffffff")))
                      for ink in ("#36ffffff", "#62ffffff")]
        self.rows = ()
        self.banner = ("—", "—", "—", "—", "—", "—")
        self.resize_rows()

    def resize_rows(self):
        self.setFixedSize(round(self.width_units * self.scale),
                          round((self.top + self.pitch * max(1, len(self.rows))) * self.scale))

    def refresh(self):
        cars = minfo.vehicles.dataSet
        opt = self.options
        exclusive = opt["enable_single_class_exclusive_mode"]
        grouped = exclusive or opt["enable_multi_class_split_mode"]
        race = api.read.session.in_race()
        rows = []
        for index in minfo.relative.standings:
            if not 0 <= index < len(cars):
                continue
            car = cars[index]
            pos = car.positionInClass if grouped else car.positionOverall
            if not pos:
                continue
            class_gap = grouped and opt["show_time_gap_from_same_class"]
            class_int = grouped and opt["show_time_interval_from_same_class"]
            gap_pos = car.positionInClass if class_gap else car.positionOverall
            int_pos = car.positionInClass if class_int else car.positionOverall
            if race:
                gap = car.gapBehindLeaderInClass if class_gap else car.gapBehindLeader
                interval = car.gapBehindNextInClass if class_int else car.gapBehindNext
            else:
                lead = car.classBestLapTime if class_gap else minfo.vehicles.leaderData.bestLapTime
                gap = difference(car.bestLapTime, lead)
                ahead = car.classAheadIndex if class_int else car.overallAheadIndex
                interval = difference(car.bestLapTime, cars[ahead].bestLapTime) if 0 <= ahead < len(cars) else None
            if opt["show_position_change_in_class"]:
                start, current = car.qualifyInClass, car.positionInClass
            else:
                start, current = car.qualifyOverall, car.positionOverall
            name = car.driverName.strip()
            if opt["driver_name_shorten"] and " " in name:
                first, last = name.rsplit(" ", 1)
                name = first[0] + ". " + last
            if opt["driver_name_uppercase"]:
                name = name.upper()
            tyres = set(filter(None, car.tireCompoundName))
            compound = self.compounds.get(next(iter(tyres), ""), {})
            mixed = len(tyres) > 1
            brand = car.brandName if opt["show_brand_logo"] else ""
            if brand and brand not in self.logos:
                self.logos[brand] = load_brand_logo_image(self.logo_path, brand, 32, 22)
            rows.append(Entry(pos, start-current if start and current else 0, name or "—", car.vehicleClass,
                              "LDR" if gap_pos == 1 else format_gap(gap, opt["decimal_places_time_gap"]),
                              "—" if int_pos == 1 else format_gap(interval, opt["decimal_places_time_interval"]),
                              lap_time(car.bestLapTime), lap_time(car.lastLapTime),
                              f"{car.energyRemaining:.0%}" if car.energyRemaining >= 0 else "—",
                              "X" if mixed else compound.get("symbol", "—"),
                              "#cad0d1" if mixed else compound.get("color", "#a2abaf"),
                              car.isPlayer and opt["show_player_highlighted"],
                              0 < car.bestLapTime == car.classBestLapTime < DATA.MAX_SECONDS, bool(car.inPit), brand))
        session = api.read.session
        names = ("Test day", "Practice", "Qualifying", "Warmup", "Race", "Hotlap")
        kind = session.session_type()
        remaining = session.remaining()
        scope = minfo.vehicles.playerData.vehicleClass if exclusive else ("Multiclass" if grouped else "Overall")
        banner = (scope or "—", names[kind] if 0 <= kind < len(names) else "Session",
                  f"{self.temp(session.ambient_temperature()):.0f}{self.symbol}",
                  f"{self.temp(session.track_temperature()):.0f}{self.symbol}",
                  str(api.read.lap.completed()+1),
                  calc.sec2countdown(remaining) if 0 <= remaining < DATA.MAX_SECONDS else "—")
        self.set_frame(tuple(rows), banner)

    def set_frame(self, rows, banner):
        if (rows, banner) == (self.rows, self.banner):
            return
        size_changed = len(rows) != len(self.rows)
        self.rows, self.banner = rows, banner
        if size_changed:
            self.resize_rows()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.scale, self.scale)
        width = self.width_units

        def text(x, y, w, h, value, size=14, color="#f3f5f5", align=Qt.AlignLeft):
            p.setFont(self.fonts[size])
            p.setPen(QColor(color))
            p.drawText(QRectF(x, y, w, h), align | Qt.AlignVCenter, value)

        def plate(rect, brush, radius=5):
            p.setPen(Qt.NoPen)
            p.save()
            if rect.width() == width:
                p.setOpacity(self.parentWidget().background_alpha)
            p.setBrush(brush)
            p.drawRoundedRect(rect, radius, radius)
            p.restore()

        scope, session, air, track, lap, clock = self.banner
        plate(QRectF(0, 0, width, 34), self.header, 7)
        text(10, 0, 104, 34, "STANDINGS", 15)
        label, fill = CLASS_BADGES.get(scope.upper(), (scope, "#393f43"))
        plate(QRectF(120, 8, 64, 18), QColor(fill))
        text(120, 8, 64, 18, label, 10, align=Qt.AlignCenter)
        text(195, 0, 77, 34, session, 12)
        for x, key, value in ((282,"AIR",air), (359,"TRACK",track), (453,"LAP",lap)):
            text(x, 0, 42, 34, key, 10, "#b5c0c3")
            text(x + len(key)*7 + 7, 0, 42, 34, value, 12)
        text(517, 0, 98, 34, clock, 15, align=Qt.AlignRight)

        numeric = ((244, 64, "GAP"), (311, 64, "INT"), (382, 68, "BEST"), (454, 68, "LAST"))
        plate(QRectF(0, 38, width, 24), self.header)
        for x, label in ((8,"POS"), (72,"DRIVER"), (535,"NRG"), (590,"TYRE")):
            text(x, 38, 49, 24, label, 10, "#bec7ca")
        for x, w, label in numeric:
            text(x, 38, w, 24, label, 10, "#bec7ca", Qt.AlignRight)

        body = QRectF(0, self.top, width, self.pitch * max(1,len(self.rows)))
        clip = QPainterPath()
        clip.addRoundedRect(body, 6, 6)
        p.setClipPath(clip)
        if not self.rows:
            p.save()
            p.setOpacity(self.parentWidget().background_alpha)
            p.fillRect(body, self.dark)
            p.restore()
            text(12, self.top, 240, self.pitch, "Waiting for standings", 12)
        for i, row in enumerate(self.rows):
            y = self.top + i*self.pitch
            p.save()
            p.setOpacity(self.parentWidget().background_alpha)
            p.fillRect(QRectF(0,y,width,self.pitch), self.player_fill if row.player else self.dark)
            p.restore()
            if row.player:
                p.fillRect(QRectF(0,y,4,self.pitch), QColor("#ff861e"))
            if i:
                separated = row.category != self.rows[i-1].category or row.position != self.rows[i-1].position + 1
                p.fillRect(QRectF(0,y,width,1.5 if separated else .7), self.rules[separated])
            text(4,y,29,self.pitch,str(row.position),18,align=Qt.AlignCenter)
            if row.movement:
                up = row.movement > 0
                text(36,y,34,self.pitch,("▲" if up else "▼")+str(abs(row.movement)),10,"#69efa2" if up else "#ff7a70")
            category = row.category.strip().upper()
            label, fill = CLASS_BADGES.get(category, (category[:6] or "—", "#343b40"))
            logo = self.logos.get(row.brand)
            has_logo = logo is not None and not logo.isNull()
            show_class = not has_logo or not self.options["enable_single_class_exclusive_mode"]
            if show_class:
                plate(QRectF(72,y+6,33,17), QColor(fill), 4)
                text(72,y+6,33,17,label,10,align=Qt.AlignCenter)
            name_x = 112
            if has_logo:
                logo_x = 110 if show_class else 72
                p.drawPixmap(QPointF(logo_x + (33-logo.width())/2, y + (self.pitch-logo.height())/2), logo)
                name_x = logo_x + 40
            name_width = (216 if row.pit else 244) - name_x
            name = self.metrics.elidedText(row.driver, Qt.ElideRight, name_width)
            text(name_x,y,name_width,self.pitch,name,15)
            if row.pit:
                text(216,y,27,self.pitch,"PIT",10,"#9fd7ed")
            for (x,w,key), value in zip(numeric,(row.gap,row.interval,row.best,row.last)):
                text(x,y,w,self.pitch,value,14,"#dfb6ff" if row.fastest and key=="BEST" else "#f1f3f3",Qt.AlignRight)
            plate(QRectF(532,y+6,43,17),QColor("#59394041"),4)
            text(532,y+6,43,17,row.energy,10,align=Qt.AlignCenter)
            rect = QRectF(594,y+5,19,19)
            p.setBrush(QColor("#cf16191b"))
            p.setPen(QColor(row.tyre_color))
            p.drawEllipse(rect)
            # Centre the actual ink, independently of the font's baseline and side bearings.
            if row.tyre not in self.tyre_glyphs:
                glyph = QPainterPath()
                glyph.addText(QPointF(), self.fonts[10], row.tyre)
                center = glyph.boundingRect().center()
                self.tyre_glyphs[row.tyre] = glyph.translated(-center.x(), -center.y())
            p.save()
            p.translate(rect.center())
            p.fillPath(self.tyre_glyphs[row.tyre], QColor(row.tyre_color))
            p.restore()
