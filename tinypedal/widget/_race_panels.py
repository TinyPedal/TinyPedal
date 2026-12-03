"""Prettify instruments. All coordinates are logical pixels at scale 1."""

from collections import deque
from math import isfinite
from time import monotonic

from PySide2.QtCore import QPointF, QRectF, Qt
from PySide2.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from .. import api, minfo, units
from .. import calculation as calc
from ..constant import DATA, HEATMAP
from ..process.race_laps import race_lap_total, recent_pace
from ..userfile.heatmap import load_heatmap_color
from ._base import Overlay
from .weather_forecast import create_weather_icon_set
from .flag import RaceFlags


ORANGE = "#ff932e"
WHITE = "#f5f6f6"
MUTED = "#b8c1c5"
GREEN = "#54e79a"
RED = "#ff625e"
BLUE = "#75c7ff"
DASH = "—"


def valid_time(seconds):
    return 0 < seconds < DATA.MAX_SECONDS


def lap(seconds):
    return calc.sec2laptime_full(seconds) if valid_time(seconds) else DASH


def delta(value):
    return f"{value:+.3f}" if value is not None else DASH


def delta_color(value):
    if value is None or abs(value) < .0005:
        return MUTED
    return GREEN if value < 0 else RED


def fraction(value):
    return min(1, max(0, value))


class Panel(Overlay):
    minimum_interval = 100

    def __init__(self, config, name):
        super().__init__(config, name)
        self._update_interval = max(self.minimum_interval, self._update_interval)
        self.scale = min(3, max(.4, self.wcfg["race_panel_scale"]))
        self.setFixedSize(round(self.W*self.scale), round(self.H*self.scale))
        self.frame = None
        self.fonts = {}
        self.glass = QLinearGradient(0, 0, self.W, self.H)
        self.glass.setColorAt(0, QColor("#ec191d20"))
        self.glass.setColorAt(.52, QColor("#d20f1316"))
        self.glass.setColorAt(1, QColor("#ae121518"))
        cfg_units = config.units
        self.temp = units.set_unit_temperature(cfg_units["temperature_unit"])
        self.temp_unit = units.set_symbol_temperature(cfg_units["temperature_unit"])

    def timerEvent(self, event):
        frame = self.read_frame()
        if frame != self.frame:
            self.frame = frame
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.scale, self.scale)
        if self.frame is None:
            self.plate(p, 0, 0, self.W, 32)
            self.title(p, self.title_text, 0)
        else:
            self.draw(p, *self.frame)

    def text(self, p, x, y, w, h, text, size=13, color=WHITE, align=Qt.AlignLeft):
        if size not in self.fonts:
            font = QFont("Segoe UI")
            font.setPixelSize(size)
            font.setWeight(QFont.Bold if size >= 16 else QFont.DemiBold)
            self.fonts[size] = font
        p.setFont(self.fonts[size])
        p.setPen(QColor(color))
        p.drawText(QRectF(x,y,w,h), align | Qt.AlignVCenter, str(text))

    def plate(self, p, x, y, w, h):
        p.save()
        p.setOpacity(self.background_alpha)
        p.setBrush(self.glass)
        p.setPen(QPen(QColor("#35ffffff"), .8))
        p.drawRoundedRect(QRectF(x+.5,y+.5,w-1,h-1), 6, 6)
        p.restore()

    def title(self, p, label, y):
        p.fillRect(QRectF(10,y+9,3,11), QColor(ORANGE))
        self.text(p,19,y, self.W-28,29,label,11)

    def bar(self,p,x,y,w,h,ratio,color):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#66475154"))
        p.drawRoundedRect(QRectF(x,y,w,h),h/2,h/2)
        if ratio > 0:
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x,y,w*fraction(ratio),h),h/2,h/2)

    def deg(self, c):
        return f"{self.temp(c):.0f}{self.temp_unit}" if c > DATA.ABS_ZERO_CELSIUS else DASH


class Timing(Panel):
    W,H = 266,220
    title_text = "LAP TIMING"

    def read_frame(self):
        d = minfo.delta
        splits = tuple(minfo.sectors.allTimeBest.sectorPrev)
        current = api.read.timing.current_laptime()
        live = d.deltaBest if valid_time(current) and valid_time(d.lapTimeBest) and isfinite(d.deltaBest) else None
        return d.lapTimeLast, d.lapTimeBest, current, splits, live, self.lap_count()

    def lap_count(self):
        completed = max(0, api.read.lap.completed())
        finished = api.read.vehicle.finish_state() == 1
        current_lap = completed if finished else completed + 1
        if not api.read.session.in_race():
            return f"LAP {current_lap}"
        finish_type = api.read.session.finish_type()
        limit = api.read.lap.maximum()
        valid_limit = 0 < limit <= 999999
        if finish_type == 1 and valid_limit:
            return f"LAP {current_lap} / {limit}"
        native_reader = getattr(api.read.timing, "native_race_laps", None)
        native_total = native_reader() if native_reader is not None else None
        if not finished and native_total is not None:
            return f"LAP {current_lap} / ~{native_total:.1f}"
        vehicles = minfo.vehicles
        leader_index = vehicles.leaderIndex
        total = None
        if 0 <= leader_index < api.read.vehicle.total_vehicles():
            leader = vehicles.leaderData
            history = leader.lapTimeHistory
            leader_pace = recent_pace(history.data, leader.bestLapTime,
                                      history.average, DATA.MAX_SECONDS)
            # Race histories start empty. LMU can already provide a reference
            # (best/last lap, then its estimated lap time) before lap one ends.
            if leader_pace is None:
                reference = api.read.timing.reference_laptime(leader_index)
                if isfinite(reference) and valid_time(reference):
                    leader_pace = reference
            player = vehicles.playerData
            player_pace = recent_pace(player.lapTimeHistory.data, player.bestLapTime,
                                      minfo.delta.lapTimePace, DATA.MAX_SECONDS)
            if player_pace is None:
                reference = api.read.timing.reference_laptime()
                if isfinite(reference) and valid_time(reference):
                    player_pace = reference
            is_leader = leader_index == vehicles.playerIndex
            if is_leader:
                player_pace = leader_pace
            laps_to_limit = None
            if finish_type == 2 and valid_limit:
                laps_to_limit = limit - api.read.lap.completed(leader_index)
            total = race_lap_total(
                completed, api.read.lap.progress(), api.read.session.remaining(),
                player_pace, api.read.lap.progress(leader_index), leader_pace,
                is_leader=is_leader, leader_finished=leader.isFinished,
                player_finished=finished, leader_laps_to_limit=laps_to_limit)
        if total is not None:
            marker = "" if finished else "~"
            return f"LAP {current_lap} / {marker}{total}"
        remaining = max(0, api.read.session.remaining())
        return f"LAP {current_lap}   {calc.sec2sessiontime(remaining)} LEFT"

    def draw(self,p,last,best,current,splits,live,lap_count):
        self.plate(p,0,0,self.W,self.H)
        for i,(label,value) in enumerate((("Last",last),("Best",best),("Current",current))):
            y = i*35
            if i == 2:
                p.fillRect(QRectF(1,y+3,3,29),QColor(ORANGE))
            self.text(p,11,y,85,35,label,20)
            self.text(p,96,y,158,35,lap(value),22,WHITE,Qt.AlignRight)
            p.fillRect(QRectF(1,y+34,self.W-2,1),QColor("#62c4c8d0"))
        for i,value in enumerate(splits):
            x = i*self.W/3
            if i:
                p.fillRect(QRectF(x,108,1,35),QColor("#42c4c8d0"))
            self.text(p,x,107,self.W/3,16,f"S{i+1}",12,MUTED,Qt.AlignCenter)
            self.text(p,x,122,self.W/3,23,lap(value),16,WHITE,Qt.AlignCenter)
        ink = QColor(delta_color(live))
        band = QPainterPath()
        band.addRoundedRect(QRectF(1,148,self.W-2,43),4,4)
        p.save()
        p.setClipPath(band)
        gradient = QLinearGradient(0,148,self.W,191)
        gradient.setColorAt(0,ink.darker(375))
        gradient.setColorAt(1,ink.darker(220))
        p.fillPath(band,gradient)
        p.setPen(QPen(QColor("#0effffff"),4))
        for x in range(-45,self.W,15):
            p.drawLine(QPointF(x,191),QPointF(x+40,148))
        self.text(p,12,148,67,43,"vs BEST",12,WHITE)
        self.text(p,65,148,self.W-130,43,delta(live),27,WHITE,Qt.AlignCenter)
        p.restore()
        self.text(p,11,193,self.W-22,25,lap_count,13,MUTED,Qt.AlignRight)


class Inputs(Panel):
    W,H = 428,140
    title_text = "INPUT TELEMETRY"
    minimum_interval = 16

    def __init__(self,config,name):
        super().__init__(config,name)
        self.history = deque(maxlen=150)
        self.wheel_face = self.make_wheel_face()
        self.led_cfg = config.user.setting["rpm_led"]
        self.shift_started = None
        self.speed = units.set_unit_speed(config.units["speed_unit"])
        self.speed_unit = units.set_symbol_speed(config.units["speed_unit"])

    def post_update(self):
        self.history.clear()
        self.shift_started = None

    @staticmethod
    def make_wheel_face():
        # Draw once at high resolution so rim edges stay smooth at any steering angle.
        pix = QPixmap(216, 216)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(108, 108)
        p.scale(3, 3)
        rim = QPainterPath(QPointF(-18, -18))
        rim.cubicTo(-28, -22, -32, -12, -31, 0)
        rim.cubicTo(-30, 16, -25, 22, -16, 21)
        rim.lineTo(16, 21)
        rim.cubicTo(25, 22, 30, 16, 31, 0)
        rim.cubicTo(32, -12, 28, -22, 18, -18)
        rim.quadTo(0, -14, -18, -18)
        rim.closeSubpath()
        for side in (-1, 1):
            hole = QPainterPath(QPointF(side*21, -11))
            hole.cubicTo(side*27, -13, side*26, 8, side*21, 13)
            hole.quadTo(side*15, 15, side*16, 8)
            hole.lineTo(side*18, -8)
            hole.closeSubpath()
            rim = rim.subtracted(hole)
        metal = QLinearGradient(0, -20, 0, 21)
        metal.setColorAt(0, QColor("#697278"))
        metal.setColorAt(.35, QColor("#353d43"))
        metal.setColorAt(1, QColor("#12181c"))
        p.setBrush(metal)
        p.setPen(QPen(QColor("#c1c9cb"), 1.25))
        p.drawPath(rim)
        for side in (-1, 1):
            grip = QPainterPath(QPointF(side*26, -13))
            grip.quadTo(side*33, 0, side*24, 15)
            p.setPen(QPen(QColor("#26292b"), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawPath(grip)
            for y, ink in ((-6, RED), (1, BLUE), (8, ORANGE)):
                p.setPen(QPen(QColor("#111518"), .9))
                p.setBrush(QColor(ink))
                p.drawEllipse(QPointF(side*12, y), 2.1, 2.1)
        p.setBrush(QColor("#142323"))
        p.setPen(QPen(QColor("#819193"), .8))
        p.drawRoundedRect(QRectF(-7, -8, 14, 8), 1, 1)
        p.fillRect(QRectF(-4, -5, 8, 1.3), QColor("#92cfbd"))
        p.setBrush(QColor("#899398"))
        p.drawEllipse(QPointF(0, 9), 3.3, 3.3)
        p.fillRect(QRectF(-.7, 6, 1.4, 3), QColor("#1d282e"))
        p.fillRect(QRectF(-2, -16.5, 4, 3), QColor(ORANGE))
        p.end()
        return pix

    def shift_lights(self, rpm, limit):
        low = self.led_cfg["rpm_multiplier_low"]
        full = self.led_cfg["rpm_multiplier_critical"]
        if not isfinite(limit) or not isfinite(rpm) or limit <= 0 or rpm <= 0 or full <= low:
            return 0
        if rpm >= limit * full:
            return 1
        return fraction((rpm / limit - low) / (full - low))

    def shift_flash(self, lights, gear, top_gear, now):
        if (lights < 1 or gear <= 0 or (top_gear > 0 and gear >= top_gear)
                or not self.led_cfg["show_rpm_flickering_above_critical"]):
            self.shift_started = None
            return None
        if self.shift_started is None:
            self.shift_started = now
        # Include the phase in the sampled frame so a steady limiter still repaints.
        return int((now - self.shift_started) * 6) % 2 == 0

    def read_frame(self):
        r = api.read
        sample = tuple(round(fraction(v),3) for v in (r.inputs.throttle_raw(),r.inputs.brake_raw(),r.inputs.clutch_raw()))
        self.history.append(sample)
        lights = self.shift_lights(r.engine.rpm(), r.engine.rpm_max())
        gear = r.engine.gear()
        flash = self.shift_flash(lights, gear, r.engine.gear_max(), monotonic())
        return tuple(self.history), gear, round(self.speed(r.vehicle.speed())), round(r.inputs.steering()*r.inputs.steering_range()/2), lights, round(minfo.delta.deltaBest,3) if valid_time(minfo.delta.lapTimeBest) else None, flash

    def draw(self,p,history,gear,speed,angle,rpm,offset,flash):
        self.plate(p,0,0,self.W,self.H)
        self.title(p,self.title_text,0)
        self.text(p,326,0,90,28,delta(offset),17,delta_color(offset),Qt.AlignRight)
        for i in range(20):
            x=12+i*20.25
            # Keep the lower two-thirds green, then yellow approaching redline.
            color = RED if flash is True or i >= 17 else "#ffff00" if i >= 14 else GREEN
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color if flash is not False and i < 20*rpm else "#51424749"))
            p.drawRoundedRect(QRectF(x,33,17,5),2,2)
        for y in (59,83,107):
            p.fillRect(QRectF(12,y,192,.7),QColor("#45ffffff"))
        colors=(GREEN,RED,BLUE)
        for channel,color in enumerate(colors):
            path=QPainterPath()
            for i,sample in enumerate(history):
                x=204-(len(history)-1-i)*192/149
                y=106-50*sample[channel]
                if i: path.lineTo(x,y)
                else: path.moveTo(x,y)
            p.setPen(QPen(QColor(color),1.8))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        for i,label in enumerate(("THR","BRK","CLT")):
            self.text(p,12+66*i,113,64,18,f"{label} {history[-1][i]:.0%}",10,colors[i])
        for x,channel in ((219,1),(232,0)):
            level=history[-1][channel]
            p.fillRect(QRectF(x,52,8,56),QColor("#6546484b"))
            p.fillRect(QRectF(x,108-56*level,8,56*level),QColor(colors[channel]))
        self.text(p,249,47,44,60,"R" if gear<0 else "N" if gear==0 else gear,38,WHITE,Qt.AlignCenter)
        self.text(p,294,54,62,30,speed,24,WHITE,Qt.AlignCenter)
        self.text(p,294,83,62,18,self.speed_unit,11,MUTED,Qt.AlignCenter)
        p.save()
        p.translate(389,79)
        p.rotate(angle)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(-36,-36,72,72,self.wheel_face)
        p.restore()
        self.text(p,359,110,59,20,f"{angle:+d}°",11,MUTED,Qt.AlignCenter)


SKIES = ("Clear","Light clouds","Partly cloudy","Mostly cloudy","Overcast","Drizzle",
         "Light rain","Light rain","Rain","Heavy rain","Storm")


class Conditions(Panel):
    W,H=396,90
    title_text="WEATHER CONDITIONS"

    def __init__(self,config,name):
        super().__init__(config,name)
        self.icons=create_weather_icon_set(27)
        self.wind=units.set_unit_speed(config.units["wind_speed_unit"])
        self.wind_unit=units.set_symbol_speed(config.units["wind_speed_unit"])

    def read_frame(self):
        s=api.read.session
        return (s.cloud_coverage(),s.raininess(),s.wetness(),s.grip_level(),
                s.ambient_temperature(),s.track_temperature(),s.wind_direction(),s.wind_speed())

    def draw(self,p,sky,rain,wet,grip,air,track,direction,speed):
        self.plate(p,0,0,self.W,self.H)
        p.drawPixmap(10,5,self.icons[sky if 0<=sky<=10 else -1])
        self.text(p,45,0,132,37,SKIES[sky] if 0<=sky<=10 else "Conditions",15)
        self.text(p,168,0,217,37,f"GRIP {grip:.0%}    RAIN {rain:.0%}" if grip>=0 else f"RAIN {rain:.0%}",11,MUTED,Qt.AlignRight)
        p.fillRect(QRectF(12,38,371,.7),QColor("#47ffffff"))
        values=(("AIR",self.deg(air)),("TRACK",self.deg(track)),("WETNESS",f"{fraction(wet):.0%}"),
                ("WIND",f"{self.wind(speed):.0f} {self.wind_unit}" if isfinite(direction) and direction!=DATA.FLOAT_INF else DASH))
        for i,(label,v) in enumerate(values):
            self.text(p,13+i*97,43,96,16,label,10,ORANGE if i==0 else MUTED)
            self.text(p,13+i*97,60,96,23,v,17)


class Forecast(Panel):
    W,H=396,135
    title_text="WEATHER FORECAST"
    minimum_interval = 1000

    def __init__(self,config,name):
        super().__init__(config,name)
        self.icons=create_weather_icon_set(26)

    def read_frame(self):
        s=api.read.session
        slots=[("NOW",s.cloud_coverage(),s.ambient_temperature(),s.raininess())]
        for i,(minutes,sky,temp,rain) in enumerate(s.weather_forecast()[:4]):
            label=f"+{minutes:.0f}m" if s.finish_type()!=1 and 0<=minutes<DATA.MAX_FORECAST_MINUTES else f"NEXT {i+1}"
            slots.append((label,sky,temp,rain))
        return (tuple(slots),)

    def draw(self,p,slots):
        self.plate(p,0,0,self.W,self.H)
        self.title(p,self.title_text,0)
        self.text(p,174,0,211,28,"Rain chance · Air temp",10,MUTED,Qt.AlignRight)
        for i in range(5):
            x=4+i*78
            label,sky,temp,rain=slots[i] if i<len(slots) else ("—",-1,None,None)
            if i: p.fillRect(QRectF(x,34,.7,88),QColor("#40ffffff"))
            self.text(p,x,29,77,20,label,11,ORANGE if i==0 else MUTED,Qt.AlignCenter)
            if 0<=sky<=10: p.drawPixmap(x+25,51,self.icons[sky])
            self.text(p,x,80,77,21,f"{rain:.0%}" if rain is not None and rain>=0 else DASH,15,WHITE,Qt.AlignCenter)
            self.text(p,x,103,77,22,self.deg(temp) if temp is not None else DASH,14,MUTED,Qt.AlignCenter)


class TyrePanel(Panel):
    def __init__(self,config,name):
        super().__init__(config,name)
        self.pressure=units.set_unit_pressure(config.units["tyre_pressure_unit"])
        self.press_unit=units.set_symbol_pressure(config.units["tyre_pressure_unit"])
        self.heatmaps={}

    def read_tyres(self):
        r=api.read
        temps=tuple(r.tyre.surface_temperature_ico()[::3])
        colors=[]
        for compound,c in zip(r.tyre.compound_class(),temps):
            key=self.cfg.user.compounds.get(compound,{}).get("heatmap",HEATMAP.TYRE_DEFAULT)
            if key not in self.heatmaps:
                self.heatmaps[key]=load_heatmap_color(key,HEATMAP.TYRE_DEFAULT,True,WHITE,"#43494b")
            colors.append(calc.select_grade(self.heatmaps[key],c)[1])
        return temps,tuple(colors),tuple(r.tyre.pressure()),tuple(r.tyre.wear()),tuple(r.brake.temperature())

    def draw_axles(self,p,tyres,detached=(),puncture=(),susp=()):
        temps,colors,press,tread,brakes = tyres
        for axle,label in enumerate(("FRONT","REAR")):
            y = axle*135
            self.plate(p,0,y,200,132)
            self.text(p,0,y+1,200,20,label+"  /  INNER",11,WHITE,Qt.AlignCenter)
            p.fillRect(QRectF(9,y+22,182,1),QColor("#40ffffff"))
            for side,x in enumerate((13,135)):
                i = axle*2+side
                pressure = f"{self.pressure(press[i]):.1f} {self.press_unit}" if press[i]>0 else DASH
                self.text(p,x-8,y+23,68,18,pressure,12,WHITE,Qt.AlignCenter)
                heat = QColor(colors[i]) if temps[i]>DATA.ABS_ZERO_CELSIUS else QColor("#555d60")
                fill = QLinearGradient(x,y,x+52,y)
                fill.setColorAt(0,heat.darker(245))
                fill.setColorAt(.26,heat.darker(125))
                fill.setColorAt(.72,heat.darker(120))
                fill.setColorAt(1,heat.darker(245))
                fault = detached and (detached[i] or puncture[i])
                edge = RED if fault else ORANGE if susp and susp[i]>.01 else "#899399"
                p.setPen(QPen(QColor(edge),2 if fault else 1))
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(x,y+42,52,58),11,11)
                self.text(p,x-2,y+42,56,58,self.deg(temps[i]),18,WHITE,Qt.AlignCenter)
                if fault:
                    self.text(p,x,y+80,52,16,"OFF" if detached[i] else "FLAT",11,WHITE,Qt.AlignCenter)
                wear = f"{tread[i]:.0%}" if 0<=tread[i]<=1 else DASH
                self.text(p,x-7,y+100,66,28,wear,21,WHITE,Qt.AlignCenter)
            a,b = brakes[axle*2:axle*2+2]
            p.setPen(QPen(QColor(MUTED),1.7))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(100,y+58),10,10)
            p.drawEllipse(QPointF(100,y+58),4,4)
            p.drawArc(QRectF(88,y+46,24,24),0,85*16)
            self.text(p,66,y+71,68,14,"BRAKE AVG",9,MUTED,Qt.AlignCenter)
            self.text(p,66,y+85,68,21,self.deg((a+b)/2) if min(a,b)>DATA.ABS_ZERO_CELSIUS else DASH,14,WHITE,Qt.AlignCenter)
            self.text(p,70,y+104,60,20,"TREAD",10,MUTED,Qt.AlignCenter)


class Damage(TyrePanel):
    W,H=316,268
    title_text="DAMAGE / TYRES"

    def read_frame(self):
        r=api.read
        return (r.vehicle.aero_damage(),tuple(r.vehicle.damage_severity()),tuple(r.wheel.is_detached()),
                tuple(r.tyre.puncture()),tuple(r.wheel.suspension_damage()),self.read_tyres())

    def draw(self,p,aero,body,detached,puncture,susp,tyres):
        self.draw_axles(p,tyres,detached,puncture,susp)
        self.plate(p,204,0,112,self.H)
        self.text(p,213,1,96,25,"DAMAGE",12,ORANGE)
        self.text(p,213,32,94,16,"AERO DAMAGE",10,MUTED)
        self.text(p,213,47,94,26,f"{aero:.0%}" if 0<=aero<=1 else DASH,21)
        p.fillRect(QRectF(213,77,93,1),QColor("#50ffffff"))
        self.text(p,213,80,94,18,"INTEGRITY",10,MUTED)
        tread = tyres[3]
        tyre = min(tread)
        worst = max(susp)
        health = (("aero", 1-aero if aero >= 0 else None),
                  ("body", 1-sum(body)/16),
                  ("suspension", 1-worst if worst >= 0 else float(not any(detached))),
                  ("tyre", tyre if tyre != -1 else None))
        stats = self.cfg.user.setting["damage_stats"]
        y = 102
        for name, value in health:
            if stats["show_" + name + "_integrity"]:
                level = fraction(value) if value is not None else 0
                ink = RED if value is not None and level <= stats["low_" + name + "_integrity_threshold"] else MUTED
                self.text(p,212,y,59,20,name.title(),11)
                self.text(p,270,y,37,20,f"{level:.0%}" if value is not None else DASH,13,ink,Qt.AlignRight)
                self.bar(p,213,y+23,93,3,level,ink)
                y += 40


class Tyres(TyrePanel):
    W,H=200,268
    title_text="TYRES"

    def read_frame(self):
        return self.read_tyres()

    def draw(self,p,*tyres):
        self.draw_axles(p,tyres)


class Fuel(Panel):
    W,H=266,363
    title_text="FUEL / ENERGY"

    def __init__(self,config,name):
        super().__init__(config,name)
        self.volume=units.set_unit_fuel(config.units["fuel_unit"])
        self.fuel_unit=units.set_symbol_fuel(config.units["fuel_unit"])
        self.history_version=None
        self.burn_history=(0,0,0,0)

    def read_frame(self):
        f,e,h=minfo.fuel,minfo.energy,minfo.hybrid
        history=minfo.history
        if history.consumptionDataVersion != self.history_version:
            self.history_version=history.consumptionDataVersion
            laps=tuple(history.consumptionDataSet)
            stats=[]
            for attr,convert in (("lastLapUsedFuel",self.volume),("lastLapUsedEnergy",float)):
                values=[convert(getattr(v,attr)) for v in laps if v.isValidLap and getattr(v,attr)>0]
                recent=values[:5]
                stats.extend((sum(recent)/5 if len(recent)==5 else 0,max(values,default=0)))
            self.burn_history=tuple(stats)
        def resource(data,convert,available):
            if not available:
                return None
            return (convert(data.amountCurrent),data.amountCurrent/max(.001,data.capacity),data.estimatedLaps,
                    convert(data.lastLapConsumption),convert(data.estimatedConsumption),
                    convert(data.neededAbsolute),data.estimatedValidConsumption>0)
        return (resource(f,self.volume,f.capacity>0),resource(e,float,e.available),h.motorState,h.batteryCharge,
                api.read.emotor.motor_temperature(),api.read.emotor.water_temperature(),
                api.read.lap.completed()+1,api.read.session.remaining(),self.burn_history)

    def draw(self,p,fuel,energy,motor,battery,mtemp,water,lap_no,time_left,burn_history):
        self.plate(p,0,0,self.W,31)
        self.title(p,self.title_text,0)
        clock=calc.sec2countdown(time_left) if 0<=time_left<DATA.MAX_SECONDS else DASH
        self.text(p,114,0,141,30,f"L{lap_no}   {clock}",12,WHITE,Qt.AlignRight)
        self.plate(p,0,35,self.W,90)
        for i,(data,label,unit,ink) in enumerate(((fuel,"FUEL",self.fuel_unit,ORANGE),(energy,"VIRTUAL ENERGY","%",GREEN))):
            y=39+i*42
            self.text(p,12,y,96,18,label,10,MUTED)
            self.text(p,108,y,143,20,f"{data[2]:.1f} laps" if data and data[6] else DASH,12,WHITE,Qt.AlignRight)
            self.text(p,12,y+17,80,21,f"{data[0]:.1f}{unit}" if data else DASH,15)
            self.bar(p,101,y+24,151,5,data[1] if data else 0,ink)
        self.plate(p,0,129,self.W,80)
        self.title(p,"HYBRID",130)
        states=("Unavailable","Idle","Deploy","Regen")
        self.text(p,130,130,124,27,states[motor] if 0<=motor<len(states) else DASH,12,GREEN if motor==3 else MUTED,Qt.AlignRight)
        for i,(label,value) in enumerate((("BATTERY",f"{battery:.1f}%"),("MOTOR",self.deg(mtemp)),("COOLANT",self.deg(water)))):
            self.text(p,10+i*85,162,80,15,label,10,MUTED)
            self.text(p,10+i*85,178,80,23,value if motor>0 else DASH,16)
        self.plate(p,0,213,self.W,150)
        self.title(p,"CONSUMPTION",214)
        for i,col in enumerate(("LAST / LAP","EST / LAP","TO FINISH")):
            self.text(p,59+i*64,243,65,17,col,9,MUTED,Qt.AlignRight)
        for i,(label,data,unit) in enumerate((("FUEL",fuel,self.fuel_unit),("VE",energy,"%"))):
            y=264+i*24
            self.text(p,12,y,51,20,label,11,ORANGE if i==0 else GREEN)
            for j,idx in enumerate((3,4,5)):
                value=f"{data[idx]:.2f}{unit}" if data and data[idx]>0 and (idx!=5 or data[6]) else DASH
                self.text(p,59+j*64,y,65,20,value,12,WHITE,Qt.AlignRight)
        p.fillRect(QRectF(12,314,241,.7),QColor("#45ffffff"))
        for i,(label,avg,peak,unit,data) in enumerate((("FUEL",*burn_history[:2],self.fuel_unit,fuel),
                                                       ("VE",*burn_history[2:],"%",energy))):
            y=318+i*19
            self.text(p,12,y,38,18,label,10,MUTED)
            for x,key,val in ((50,"5 LAP",avg),(154,"MAX",peak)):
                self.text(p,x,y,38,18,key,9,MUTED)
                self.text(p,x+37,y,65,18,f"{val:.2f}{unit}" if val and data else DASH,11)


RACE_PANELS={"flag":RaceFlags,"timing":Timing,"trailing":Inputs,"weather":Conditions,"weather_forecast":Forecast,
             "damage":Damage,"tyre_temperature":Tyres,"fuel":Fuel}
