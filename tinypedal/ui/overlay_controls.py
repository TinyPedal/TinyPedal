"""Quick appearance controls for the current widget preset."""

from PySide2.QtCore import QRectF, Qt, QTimer
from PySide2.QtGui import QColor, QPainter
from PySide2.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from .. import app_signal, cfg, octrl
from ..formatter import format_module_name


NAMES = {
    "trailing": "Input Telemetry", "timing": "Lap Timing", "flag": "Flags",
    "damage": "Damage & Tyres", "fuel": "Fuel & Energy", "weather": "Weather Conditions",
}


class Preview(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setMinimumSize(320, 175)
        self.image = None
        self.zoom = 1

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#303538"))
        for y in range(0, self.height(), 16):
            for x in range((y//16 % 2)*16, self.width(), 32):
                p.fillRect(x,y,16,16,QColor("#383e41"))
        if self.image is None or self.image.isNull():
            p.setPen(QColor("#ededee"))
            p.drawText(self.rect(), Qt.AlignCenter, "Enable this widget to preview it")
            return
        w, h = self.image.width(), self.image.height()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        zoom = self.zoom
        p.drawPixmap(QRectF((self.width()-w*zoom)/2,(self.height()-h*zoom)/2,
                            w*zoom,h*zoom),self.image,QRectF(self.image.rect()))


class OverlayControls(QDialog):
    def __init__(self, parent, control, selected=""):
        super().__init__(parent)
        self.control = control
        self.setWindowTitle("Overlay controls")
        self.setWindowModality(Qt.WindowModal)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(660, 420)
        self.setStyleSheet("""
            QDialog {background:#171a1c; color:#f4f4f4}
            QLabel,QCheckBox {color:#eeeeee}
            QListWidget,QLineEdit {background:#212629;color:#eeeeee;border:1px solid #465054;padding:5px}
            QListWidget::item {padding:5px}
            QListWidget::item:selected {background:#704422;color:white}
            QSlider::groove:horizontal {height:5px;background:#495054}
            QSlider::sub-page:horizontal {background:#ed902f}
            QSlider::handle:horizontal {width:15px;margin:-5px 0;background:#ffac56;border-radius:7px}
        """)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a widget")
        self.items = QListWidget()
        left = QVBoxLayout()
        left.addWidget(self.search)
        left.addWidget(self.items)
        self.heading = QLabel()
        self.heading.setStyleSheet("font-size:20px;font-weight:bold")
        self.enabled = QCheckBox("Enabled")
        self.enabled.clicked.connect(self.toggle)
        header = QHBoxLayout()
        header.addWidget(self.heading,1)
        header.addWidget(self.enabled)
        right = QVBoxLayout()
        right.addLayout(header)
        self.preview = Preview(self)
        right.addWidget(self.preview,1)
        self.width_bar,self.width_value = self.add_slider(right,"Width",25,400)
        self.height_bar,self.height_value = self.add_slider(right,"Height",25,400)
        self.alpha_bar,self.alpha_value = self.add_slider(right,"Background opacity",0,100)
        self.alpha_bar.setToolTip("Fade the background behind the readings")
        for bar in (self.width_bar,self.height_bar):
            bar.setTracking(True)
            bar.valueChanged.connect(self.resize_widget)
        self.alpha_bar.sliderMoved.connect(self.preview_opacity)
        self.alpha_bar.valueChanged.connect(self.set_opacity)
        self.unlocked = QCheckBox("Unlock on-screen resizing")
        self.unlocked.setChecked(not cfg.overlay["fixed_position"])
        self.unlocked.clicked.connect(self.toggle_lock)
        right.addWidget(self.unlocked)
        done = QPushButton("Done")
        done.clicked.connect(self.accept)
        footer = QHBoxLayout()
        preset = cfg.filename.setting
        caption = preset.rsplit(".",1)[0]
        if preset in cfg.user.filelock:
            caption += "  ·  Locked preset (session only)"
        footer.addWidget(QLabel(caption),1)
        footer.addWidget(done)
        right.addLayout(footer)
        layout = QHBoxLayout(self)
        layout.addLayout(left,2)
        layout.addLayout(right,5)
        names = sorted(control.names,key=lambda n: (not cfg.user.setting[n]["enable"],self.title(n)))
        for name in names:
            item = QListWidgetItem(self.title(name))
            item.setData(Qt.UserRole,name)
            self.items.addItem(item)
        self.search.textChanged.connect(self.filter)
        self.items.currentItemChanged.connect(self.select)
        self.items.setCurrentRow(names.index(selected) if selected in names else 0)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_preview)
        self.timer.start(300)

    def title(self,name):
        if cfg.user.setting[name].get("enable_race_panel"):
            return NAMES.get(name,format_module_name(name))
        return format_module_name(name)

    def add_slider(self,layout,label,low,high):
        row = QHBoxLayout()
        row.addWidget(QLabel(label),1)
        value = QLabel()
        row.addWidget(value)
        layout.addLayout(row)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(low,high)
        slider.setTracking(False)
        layout.addWidget(slider)
        return slider,value

    def filter(self,query):
        for i in range(self.items.count()):
            item = self.items.item(i)
            item.setHidden(query.casefold() not in item.text().casefold())
        matches = [self.items.item(i) for i in range(self.items.count()) if not self.items.item(i).isHidden()]
        if matches and self.items.currentItem() not in matches:
            self.items.setCurrentItem(matches[0])

    def select(self,item,previous=None):
        if item is None:
            return
        self.name = item.data(Qt.UserRole)
        self.opts = cfg.user.setting[self.name]
        self.heading.setText(item.text())
        self.enabled.setChecked(self.opts["enable"])
        for slider,readout,v in ((self.width_bar,self.width_value,round(100*self.opts["stretch_width"])),
                                 (self.height_bar,self.height_value,round(100*self.opts["stretch_height"])),
                                 (self.alpha_bar,self.alpha_value,round(100*self.opts["opacity"]))):
            slider.blockSignals(True)
            slider.setValue(v)
            slider.blockSignals(False)
            readout.setText(f"{v}%")
        self.preview.zoom = None
        self.update_preview()

    def update_preview(self):
        if self.opts is not cfg.user.setting[self.name]:
            self.close()
            return
        self.unlocked.setChecked(not cfg.overlay["fixed_position"])
        for bar,label,key in ((self.width_bar,self.width_value,"stretch_width"),
                              (self.height_bar,self.height_value,"stretch_height")):
            percent = round(100*self.opts[key])
            if percent != bar.value() and not bar.isSliderDown():
                bar.blockSignals(True)
                bar.setValue(percent)
                bar.blockSignals(False)
                label.setText(f"{percent}%")
        widget = self.control.active_modules.get(self.name)
        image = widget.grab() if widget is not None else None
        self.preview.image = image
        if image is not None and self.preview.zoom is None:
            self.preview.zoom = min(1,(self.preview.width()-12)/max(1,image.width()),
                                    (self.preview.height()-12)/max(1,image.height()))
        self.preview.update()

    def toggle_lock(self,unlocked):
        if unlocked == cfg.overlay["fixed_position"]:
            octrl.toggle.lock()

    def toggle(self):
        self.control.toggle(self.name)
        app_signal.refresh.emit(True)
        self.update_preview()

    def resize_widget(self):
        w,h = self.width_bar.value(),self.height_bar.value()
        self.width_value.setText(f"{w}%")
        self.height_value.setText(f"{h}%")
        self.opts.update(stretch_width=w/100,stretch_height=h/100)
        host = self.control.active_modules.get(self.name)
        if host is not None:
            host.fit_content()
        cfg.save()
        self.update_preview()

    def preview_opacity(self,value):
        self.alpha_value.setText(f"{value}%")
        host = self.control.active_modules.get(self.name)
        if host is not None and (self.opts.get("enable_race_panel") or self.opts.get("enable_timing_tower")):
            host.content.background_alpha = value/100
            host.content.update()
            for child in host.content.findChildren(QWidget):
                child.update()
            self.update_preview()

    def set_opacity(self,value):
        self.opts["opacity"] = value/100
        self.preview_opacity(value)
        if self.name in self.control.active_modules and not (self.opts.get("enable_race_panel") or self.opts.get("enable_timing_tower")):
            self.control.reload(self.name)
            self.update_preview()
        cfg.save()
