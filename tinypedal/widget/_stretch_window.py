"""Resizable overlay window. Keep the telemetry widget's own layout in logical pixels."""

from PySide2.QtCore import QPoint, QRectF, Qt
from PySide2.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QTransform
from PySide2.QtWidgets import QFrame, QGraphicsScene, QGraphicsView, QWidget

from .. import overlay_signal
from ..formatter import format_module_name
from ._base import Base


class InstrumentView(QGraphicsView):
    """Give native instruments a race-panel frame around their actual content."""

    def __init__(self,scene,host):
        super().__init__(scene,host)
        self.instrument = host.content
        name = host.widget_name
        self.title = format_module_name(name).upper()
        self.font_title = QFont("Segoe UI")
        self.font_title.setPixelSize(11)
        self.font_title.setWeight(QFont.DemiBold)
        self.title_width = QFontMetrics(self.font_title).horizontalAdvance(self.title) + 26
        self.field = name in ("radar","track_map","navigation","steering_wheel","friction_circle")
        self.strip = name in ("rpm_led","lift_and_coast_led","instrument")

    def instrument_rect(self,content):
        if self.field:
            return content
        if self.strip:
            return content.adjusted(-5,-4,5,4)
        width = max(content.width()+16,self.title_width)
        return QRectF((content.width()-width)/2,-23,width,content.height()+30)

    def drawBackground(self,p,exposed):
        widget = self.instrument
        if self.field or (widget.layout() and widget.layout().isEmpty()):
            return
        rect = self.sceneRect().adjusted(.6,.6,-.6,-.6)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(widget.background_alpha)
        glass = QLinearGradient(rect.topLeft(),rect.bottomRight())
        glass.setColorAt(0,QColor("#ed20262a"))
        glass.setColorAt(.52,QColor("#d012171a"))
        glass.setColorAt(1,QColor("#ac101417"))
        p.setPen(QPen(QColor("#517f8b91"),1))
        p.setBrush(glass)
        p.drawRoundedRect(rect,5,5)
        if not self.strip:
            p.setPen(QPen(QColor("#374f5b60"),1))
            p.drawLine(QPoint(round(rect.left()+8),-3),QPoint(round(rect.right()-8),-3))
        p.restore()
        p.save()
        p.fillRect(QRectF(rect.left()+4,rect.top()+4,2,rect.height()-8 if self.strip else 12),
                   QColor("#ff932e"))
        if not self.strip:
            p.setPen(QColor("#dce2e4"))
            p.setFont(self.font_title)
            p.drawText(QRectF(rect.left()+12,rect.top(),rect.width()-16,21),
                       Qt.AlignVCenter|Qt.AlignLeft,self.title)
        p.restore()


class Corner(QWidget):
    def __init__(self, host, left, top):
        super().__init__(host)
        self.host = host
        self.left = left
        self.top = top
        self.origin = None
        self.setFixedSize(12,12)
        self.setCursor(Qt.SizeFDiagCursor if left == top else Qt.SizeBDiagCursor)
        self.setToolTip("Drag to resize width and height")

    def paintEvent(self,event):
        p = QPainter(self)
        # A faint hit area is needed on transparent Windows overlays.
        p.fillRect(self.rect(),QColor("#18000000"))
        p.setPen(QPen(QColor("#b4ffac56"),1.5))
        x,y = (1 if self.left else 10),(1 if self.top else 10)
        p.drawLine(x,y, x+(6 if self.left else -6),y)
        p.drawLine(x,y, x,y+(6 if self.top else -6))

    def mousePressEvent(self,event):
        if event.button() == Qt.LeftButton:
            self.origin = event.globalPos()
            self.anchor = self.host.pos()
            self.start_size = self.host.size()
            self.start_scale = self.host.stretch()
            event.accept()

    def mouseMoveEvent(self,event):
        if self.origin is None or self.host.cfg.overlay["fixed_position"]:
            return
        delta = event.globalPos()-self.origin
        w,h = self.start_size.width(),self.start_size.height()
        sx = self.start_scale[0]*(w+(-delta.x() if self.left else delta.x()))/max(1,w)
        sy = self.start_scale[1]*(h+(-delta.y() if self.top else delta.y()))/max(1,h)
        self.host.set_stretch(sx,sy)
        self.host.move(self.anchor+QPoint(w-self.host.width() if self.left else 0,
                                          h-self.host.height() if self.top else 0))

    def mouseReleaseEvent(self,event):
        if self.origin is not None:
            self.origin = None
            self.host.wcfg.update(position_x=self.host.x(),position_y=self.host.y())
            self.host.cfg.save()


class StretchWindow(Base):
    def __init__(self,config,name,widget_class):
        super().__init__(config,name)
        self.content = widget_class(config,name)
        self.content.setParent(None)
        self.content.move(0,0)
        self.content.setAttribute(Qt.WA_NoSystemBackground)
        self.content.setAttribute(Qt.WA_TranslucentBackground)
        self._update_interval = self.content._update_interval
        self.scene = QGraphicsScene(self)
        self.view = (InstrumentView(self.scene,self) if self.content.race_style
                     else QGraphicsView(self.scene,self))
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.view.setStyleSheet("QGraphicsView {background:transparent;border:0}")
        self.view.viewport().setAutoFillBackground(False)
        self.view.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.view.setRenderHint(QPainter.SmoothPixmapTransform)
        self.proxy = self.scene.addWidget(self.content)
        self.proxy.setPos(0,0)
        if self.content.layout():
            self.content.layout().activate()
            self.content.adjustSize()
        self.corners = [Corner(self,left,top) for left in (False,True) for top in (False,True)]
        self.proxy.geometryChanged.connect(self.fit_content)
        self.fit_content()
        self.set_locked(config.overlay["fixed_position"])
        overlay_signal.locked.connect(self.set_locked)

    def set_locked(self,locked):
        for corner in self.corners:
            corner.setVisible(not locked)

    def stretch(self):
        return self.wcfg["stretch_width"],self.wcfg["stretch_height"]

    def set_stretch(self,sx,sy):
        self.wcfg["stretch_width"] = round(max(.25,min(4,sx)),4)
        self.wcfg["stretch_height"] = round(max(.25,min(4,sy)),4)
        self.fit_content()

    def fit_content(self):
        rect = self.proxy.boundingRect()
        if self.content.race_style:
            rect = self.view.instrument_rect(rect)
        sx,sy = self.stretch()
        self.view.setTransform(QTransform.fromScale(sx,sy))
        self.view.setSceneRect(rect)
        self.setFixedSize(max(1,round(rect.width()*sx)),max(1,round(rect.height()*sy)))
        self.view.setGeometry(self.rect())
        for corner in self.corners:
            corner.move(0 if corner.left else self.width()-corner.width(),
                        0 if corner.top else self.height()-corner.height())

    def timerEvent(self,event):
        radar_visible = getattr(self.content,"show_radar",None)
        self.content.timerEvent(event)
        if radar_visible is not None and radar_visible != self.content.show_radar and self.content.race_style:
            self.view.viewport().update()
        if self.content.layout() and self.content.layout().sizeHint() != self._layout_hint:
            self.content.layout().activate()
            self.content.adjustSize()
            # Qt's proxy can retain the fixed size from the initial one-row layout.
            self.proxy.setMinimumSize(self.content.minimumSize())
            self.proxy.setMaximumSize(self.content.maximumSize())
            self.proxy.resize(self.content.size())
            self._layout_hint = self.content.layout().sizeHint()

    def start(self):
        self._layout_hint = self.content.layout().sizeHint() if self.content.layout() else None
        super().start()

    def post_update(self):
        self.content.post_update()

    def stop(self):
        overlay_signal.locked.disconnect(self.set_locked)
        self.proxy.geometryChanged.disconnect(self.fit_content)
        super().stop()
