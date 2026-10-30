import ctypes
import queue
import random
import re
import sys
import threading

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
    qInstallMessageHandler,
)


def _quiet_qt_font_warnings(mode, context, message):
    """QSS/폰트 혼용으로 뜨는 무해한 setPointSize 경고만 숨긴다."""
    if message and "QFont::setPointSize" in str(message):
        return
    # 그 외 Qt 메시지는 기본처럼 stderr로
    try:
        sys.stderr.write(f"{message}\n")
    except Exception:
        pass


qInstallMessageHandler(_quiet_qt_font_warnings)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

# ─────────────────────────────────────────────────────────────
#  기본 설정
# ─────────────────────────────────────────────────────────────
FONT_FAMILY = "Malgun Gothic"
TEXT_DARK = QColor("#1F2B45")
ACCENT_A = QColor(104, 150, 255)   # 파랑
ACCENT_B = QColor(150, 118, 255)   # 보라

# True로 바꾸면 Windows 11(22621+)에서 진짜 Acrylic 배경을 씁니다.
# 기본은 False: 프로그램이 직접 그린 오로라 + 블러로 어디서나 똑같이 보입니다.
USE_NATIVE_BACKDROP = False
BACKDROP_TYPE = 3          # 2 = Mica, 3 = Acrylic, 4 = Mica Alt

SHADOW = 18                # 창 바깥 그림자 여유 (네이티브 모드에서는 0)
PAD = 18                   # 카드 그림자 여유
VISIBLE_INSET = 24         # 창 가장자리에서 내용까지의 거리
RESIZE_BORDER = 10
BLUR_SCALE = 0.5           # 블러 캐시는 절반 해상도로 만들어 빠르게 처리

TITLE_QSS = f'color: #1F2B45; font-family: "{FONT_FAMILY}"; font-weight: bold; font-size: 13pt; background: transparent;'
SUBTITLE_QSS = f'color: rgba(31, 43, 69, 0.60); font-family: "{FONT_FAMILY}"; font-size: 9pt; background: transparent;'
SECTION_QSS = f'color: #1F2B45; font-family: "{FONT_FAMILY}"; font-weight: bold; font-size: 10pt; background: transparent;'
HINT_QSS = f'color: rgba(31, 43, 69, 0.72); font-family: "{FONT_FAMILY}"; font-size: 9pt; background: transparent;'
PANEL_TITLE_QSS = f'color: #1F2B45; font-family: "{FONT_FAMILY}"; font-weight: bold; font-size: 10pt; background: transparent;'

SCROLL_QSS = """
QScrollBar:vertical { background: transparent; width: 10px; margin: 6px 2px; }
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 0.85);
    border: 1px solid rgba(120, 135, 190, 0.35);
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 1.0); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""

LOG_QSS = f"""
QTextEdit {{
    background: transparent;
    border: none;
    color: #243044;
    font-family: "{FONT_FAMILY}";
    font-size: 9pt;
    selection-background-color: rgba(150, 120, 255, 110);
}}
""" + SCROLL_QSS

FIELD_QSS = f"""
QLineEdit {{
    background: rgba(255, 255, 255, 0.55);
    border: 1px solid rgba(255, 255, 255, 0.70);
    border-top: 1.5px solid rgba(255, 255, 255, 0.95);
    border-radius: 14px;
    padding: 7px 12px;
    color: #1F2B45;
    font-family: "{FONT_FAMILY}";
    font-size: 9pt;
}}
QLineEdit:hover {{ background: rgba(255, 255, 255, 0.72); }}
QLineEdit:focus {{
    background: rgba(255, 255, 255, 0.96);
    border: 1.5px solid rgba(120, 130, 255, 0.95);
}}
QCheckBox {{
    color: #1F2B45;
    font-family: "{FONT_FAMILY}";
    font-size: 9pt;
    background: transparent;
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border-radius: 5px;
    border: 1px solid rgba(110, 125, 185, 0.65);
    background: rgba(255, 255, 255, 0.75);
}}
QCheckBox::indicator:checked {{
    background: rgb(120, 130, 255);
    border: 1px solid rgb(100, 112, 240);
}}
"""

COMBO_QSS = f"""
QComboBox {{
    background: rgba(255, 255, 255, 0.58);
    border: 1px solid rgba(255, 255, 255, 0.75);
    border-top: 1.5px solid rgba(255, 255, 255, 0.95);
    border-radius: 15px;
    padding: 6px 34px 6px 16px;
    color: #1F2B45;
    font-family: "{FONT_FAMILY}";
    font-size: 9pt;
    font-weight: bold;
    min-width: 120px;
    min-height: 26px;
}}
QComboBox:hover {{ background: rgba(255, 255, 255, 0.78); }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{
    background: rgba(250, 249, 255, 0.98);
    border: 1px solid rgba(200, 192, 235, 0.9);
    color: #1F2B45;
    selection-background-color: rgba(190, 185, 255, 0.55);
    selection-color: #1F2B45;
    outline: none;
    padding: 4px;
}}
"""

# 예약 날짜/개수 콤보: 글자폭 + 여백만 (카테고리 콤보와 분리)
SCHEDULE_COMBO_QSS = f"""
QComboBox {{
    background: rgba(255, 255, 255, 0.58);
    border: 1px solid rgba(255, 255, 255, 0.75);
    border-top: 1.5px solid rgba(255, 255, 255, 0.95);
    border-radius: 15px;
    padding: 6px 14px 6px 8px;
    color: #1F2B45;
    font-family: "{FONT_FAMILY}";
    font-size: 9pt;
    font-weight: bold;
    min-width: 0px;
    min-height: 26px;
}}
QComboBox:hover {{ background: rgba(255, 255, 255, 0.78); }}
QComboBox::drop-down {{
    border: none;
    width: 12px;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background: rgba(250, 249, 255, 0.98);
    border: 1px solid rgba(200, 192, 235, 0.9);
    color: #1F2B45;
    selection-background-color: rgba(190, 185, 255, 0.55);
    selection-color: #1F2B45;
    outline: none;
    padding: 4px;
}}
"""

SECTION_BOX_QSS = """
QFrame#section {
    background: rgba(255, 255, 255, 0.34);
    border: 1px solid rgba(255, 255, 255, 0.65);
    border-top: 1.5px solid rgba(255, 255, 255, 0.92);
    border-radius: 18px;
}
"""


# ─────────────────────────────────────────────────────────────
#  유리 효과의 핵심 도구들
# ─────────────────────────────────────────────────────────────
def blur_image(image, radius):
    """QImage에 가우시안 블러를 먹여 새 QImage로 돌려준다."""
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(QPixmap.fromImage(image))
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius)
    effect.setBlurHints(QGraphicsBlurEffect.QualityHint)
    item.setGraphicsEffect(effect)
    scene.addItem(item)
    out = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    scene.render(painter, QRectF(out.rect()), QRectF(image.rect()))
    painter.end()
    return out


def make_shadow(size, radius, blur, color):
    """둥근 사각형 그림자 이미지. 안쪽은 비워서 반투명 유리 아래가 어두워지지 않게 한다."""
    pad = blur * 2
    img = QImage(size.width() + pad * 2, size.height() + pad * 2, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    body = QRectF(pad, pad, size.width(), size.height())
    painter.drawRoundedRect(body, radius, radius)
    painter.end()
    img = blur_image(img, blur)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
    painter.setPen(Qt.NoPen)
    painter.setBrush(Qt.black)
    painter.drawRoundedRect(body.translated(0, -9), radius, radius)
    painter.end()
    return img, pad


_NOISE = None


def noise_brush():
    """아주 얇은 입자 질감. 서리 낀 유리 느낌을 만든다."""
    global _NOISE
    if _NOISE is None:
        rng = random.Random(7)
        img = QImage(96, 96, QImage.Format_ARGB32)
        for y in range(96):
            for x in range(96):
                v = 255 if rng.random() > 0.5 else 0
                img.setPixel(x, y, QColor(v, v, v, rng.randint(0, 8)).rgba())
        _NOISE = QPixmap.fromImage(img)
    return QBrush(_NOISE)


# 오로라 구슬: (x비율, y비율, 반지름비율, RGB)
AURORA_ORBS = (
    (0.10, 0.10, 0.36, (128, 176, 255)),
    (0.90, 0.16, 0.32, (184, 156, 255)),
    (0.78, 0.94, 0.38, (255, 170, 208)),
    (0.18, 0.92, 0.28, (136, 226, 206)),
    (0.52, 0.48, 0.20, (166, 200, 255)),
)
ORB_ALPHA = 185   # 구슬 진하기. 낮출수록 연해짐 (0~255)


def paint_aurora(painter, rect, native=False):
    """유리 뒤에 깔리는 색 구슬 배경. 이게 있어야 유리가 '유리'로 보인다."""
    base_alpha = 110 if native else 255
    base = QLinearGradient(rect.topLeft(), rect.bottomRight())
    base.setColorAt(0.0, QColor(226, 238, 255, base_alpha))
    base.setColorAt(0.5, QColor(240, 235, 255, base_alpha))
    base.setColorAt(1.0, QColor(255, 236, 244, base_alpha))
    painter.fillRect(rect, QBrush(base))
    unit = min(rect.width(), rect.height())
    painter.setPen(Qt.NoPen)
    for fx, fy, fr, (r, g, b) in AURORA_ORBS:
        cx = rect.left() + fx * rect.width()
        cy = rect.top() + fy * rect.height()
        radius = fr * unit
        glow = QRadialGradient(cx, cy, radius)
        glow.setColorAt(0.0, QColor(r, g, b, ORB_ALPHA))
        glow.setColorAt(0.68, QColor(r, g, b, int(ORB_ALPHA * 0.85)))
        glow.setColorAt(1.0, QColor(r, g, b, 0))
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)


def enable_native_glass(widget):
    """Windows 11 / 10 네이티브 블러. 성공하면 'win11' 또는 'win10', 실패하면 None."""
    if sys.platform != "win32":
        return None
    try:
        hwnd = ctypes.c_void_p(int(widget.winId()))
        build = sys.getwindowsversion().build
        if build >= 22621:
            dwm = ctypes.windll.dwmapi

            class MARGINS(ctypes.Structure):
                _fields_ = [
                    ("cxLeftWidth", ctypes.c_int),
                    ("cxRightWidth", ctypes.c_int),
                    ("cyTopHeight", ctypes.c_int),
                    ("cyBottomHeight", ctypes.c_int),
                ]

            dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
            dwm.DwmSetWindowAttribute.restype = ctypes.c_long
            dwm.DwmExtendFrameIntoClientArea.argtypes = [ctypes.c_void_p, ctypes.POINTER(MARGINS)]
            dwm.DwmExtendFrameIntoClientArea.restype = ctypes.c_long

            def put(attr, value):
                stored = ctypes.c_int(value)
                return dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(stored), ctypes.sizeof(stored))

            dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(-1, -1, -1, -1)))
            put(20, 0)                      # 라이트 모드
            put(33, 2)                      # 창 모서리 둥글게
            if put(38, BACKDROP_TYPE) == 0:  # 배경 효과
                return "win11"
    except Exception as error:
        print(f"유리 효과 적용 실패: {error}")
    return None


class LogWriter:
    def __init__(self, log_queue):
        self.log_queue = log_queue

    def write(self, text):
        if text:
            self.log_queue.put(text)

    def flush(self):
        pass


# ─────────────────────────────────────────────────────────────
#  위젯
# ─────────────────────────────────────────────────────────────
class GlassCard(QFrame):
    """뒤 배경을 실제로 블러해서 보여 주는 서리 유리 카드."""

    def __init__(self, radius=26, parent=None):
        super().__init__(parent)
        self.radius = radius
        self._shadow = None
        self._shadow_key = None
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def body_rect(self):
        return QRectF(self.rect()).adjusted(PAD, PAD - 6, -PAD, -PAD - 2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = self.body_rect()
        key = (int(rect.width()), int(rect.height()))
        if key != self._shadow_key:
            self._shadow = make_shadow(QSize(*key), self.radius, 18, QColor(70, 82, 150, 85))
            self._shadow_key = key
        shadow, pad = self._shadow
        painter.drawImage(QPointF(rect.left() - pad, rect.top() - pad + 9), shadow)

        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)

        # 1) 뒤 배경을 블러한 조각을 잘라서 깐다 → 진짜 유리 느낌
        window = self.window()
        if hasattr(window, "blurred_background"):
            image, scale = window.blurred_background()
            origin = self.mapTo(window, QPoint(0, 0))
            source = QRectF(
                (origin.x() + rect.left()) * scale,
                (origin.y() + rect.top()) * scale,
                rect.width() * scale,
                rect.height() * scale,
            )
            painter.save()
            painter.setClipPath(path)
            painter.drawImage(rect, image, source)
            painter.restore()

        # 2) 흰 안개
        mist = QLinearGradient(rect.topLeft(), rect.bottomRight())
        mist.setColorAt(0.0, QColor(255, 255, 255, 125))
        mist.setColorAt(0.5, QColor(255, 255, 255, 78))
        mist.setColorAt(1.0, QColor(255, 255, 255, 98))
        painter.fillPath(path, QBrush(mist))
        painter.fillPath(path, noise_brush())

        # 3) 위쪽 빛 반사
        painter.save()
        painter.setClipPath(path)
        sheen = QRectF(rect.left(), rect.top(), rect.width(), rect.height() * 0.38)
        gloss = QLinearGradient(sheen.topLeft(), sheen.bottomLeft())
        gloss.setColorAt(0.0, QColor(255, 255, 255, 105))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(sheen, QBrush(gloss))
        painter.restore()

        # 4) 테두리: 왼쪽 위는 밝고 오른쪽 아래는 은은하게
        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 245))
        rim.setColorAt(0.5, QColor(255, 255, 255, 90))
        rim.setColorAt(1.0, QColor(255, 255, 255, 170))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QBrush(rim), 1.4))
        painter.drawPath(path)


class GlassButton(QPushButton):
    """부드럽게 떠오르는 젤 유리 버튼."""

    def __init__(self, text, primary=False, compact=False, parent=None):
        super().__init__(text, parent)
        self.primary = primary
        self._t = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._set_t)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(32 if compact else 42)
        self.setFont(QFont(FONT_FAMILY, 9 if compact else 10, QFont.Bold))

    def _set_t(self, value):
        self._t = float(value)
        self.update()

    def _fade(self, target):
        self._anim.stop()
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(target)
        self._anim.start()

    def sizeHint(self):
        # 본문 버튼은 좌우 패딩을 조금 줄여 폭을 좁힌다(대략 -20px).
        pad = 28 if self.height() < 40 else 24
        width = QFontMetrics(self.font()).horizontalAdvance(self.text()) + pad
        return QSize(max(width, 72 if self.height() < 40 else 84), self.height())

    def enterEvent(self, event):
        self._fade(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._fade(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.5)
        t = self._t
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -5)
        if self.isDown():
            rect.translate(0, 1.5)
        radius = rect.height() / 2

        shade = QPainterPath()
        shade.addRoundedRect(rect.translated(0, 3), radius, radius)
        painter.fillPath(shade, QColor(70, 88, 170, int(34 + 26 * t)))

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        lift = int(34 * t) if not self.isDown() else -22
        body = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self.primary:
            a = QColor(ACCENT_A)
            b = QColor(ACCENT_B)
            if t > 0:
                a = a.lighter(100 + int(10 * t))
                b = b.lighter(100 + int(10 * t))
            a.setAlpha(245)
            b.setAlpha(240)
            body.setColorAt(0.0, a)
            body.setColorAt(1.0, b)
        else:
            body.setColorAt(0.0, QColor(255, 255, 255, min(255, 205 + lift)))
            body.setColorAt(0.55, QColor(248, 246, 255, min(255, 160 + lift)))
            body.setColorAt(1.0, QColor(255, 255, 255, min(255, 120 + lift)))
        painter.fillPath(path, QBrush(body))

        painter.save()
        painter.setClipPath(path)
        shine = QRectF(rect.left() + 8, rect.top() + 2, rect.width() - 16, rect.height() * 0.46)
        gloss = QLinearGradient(shine.topLeft(), shine.bottomLeft())
        gloss.setColorAt(0.0, QColor(255, 255, 255, 170 if self.primary else 210))
        gloss.setColorAt(0.55, QColor(255, 255, 255, 50 if self.primary else 70))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        shine_path = QPainterPath()
        shine_path.addRoundedRect(shine, shine.height() / 2, shine.height() / 2)
        painter.fillPath(shine_path, QBrush(gloss))
        painter.restore()

        rim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 255, 255, 255))
        rim.setColorAt(1.0, QColor(255, 255, 255, 130))
        painter.setPen(QPen(QBrush(rim), 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

        painter.setFont(self.font())
        if self.primary:
            painter.setPen(QColor(40, 50, 120, 70))
            painter.drawText(rect.translated(0, 1), Qt.AlignCenter, self.text())
            painter.setPen(QColor(255, 255, 255))
        else:
            painter.setPen(TEXT_DARK)
        painter.drawText(rect, Qt.AlignCenter, self.text())


class CaptionButton(QPushButton):
    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self._hover = False
        self.setFixedSize(32, 32)
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        is_close = self.kind == "close"
        fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        if is_close and self._hover:
            fill.setColorAt(0.0, QColor(255, 168, 184, 240))
            fill.setColorAt(1.0, QColor(236, 96, 128, 230))
        else:
            alpha = 235 if self._hover else 175
            fill.setColorAt(0.0, QColor(255, 255, 255, alpha))
            fill.setColorAt(1.0, QColor(255, 255, 255, max(alpha // 2, 0)))
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(QColor(255, 255, 255, 240), 1.3))
        painter.drawEllipse(rect)
        highlight = QRectF(rect.left() + 6, rect.top() + 3, rect.width() * 0.55, rect.height() * 0.38)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 150))
        painter.drawEllipse(highlight)

        color = QColor(255, 255, 255) if (is_close and self._hover) else TEXT_DARK
        pen = QPen(color, 1.7)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        c = rect.center()
        if self.kind == "min":
            painter.drawLine(QPointF(c.x() - 5, c.y() + 1), QPointF(c.x() + 5, c.y() + 1))
        elif self.kind == "max":
            painter.drawRoundedRect(QRectF(c.x() - 5, c.y() - 5, 10, 10), 2.5, 2.5)
        else:
            painter.drawLine(QPointF(c.x() - 4.5, c.y() - 4.5), QPointF(c.x() + 4.5, c.y() + 4.5))
            painter.drawLine(QPointF(c.x() - 4.5, c.y() + 4.5), QPointF(c.x() + 4.5, c.y() - 4.5))


class LogoOrb(QWidget):
    """제목 옆의 작은 유리 구슬."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 38)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(90, 100, 190, 40))
        painter.drawEllipse(rect.translated(0, 2.5))
        body = QRadialGradient(rect.center() + QPointF(-4, -5), rect.width() * 0.75)
        body.setColorAt(0.0, QColor(190, 214, 255))
        body.setColorAt(0.55, ACCENT_A)
        body.setColorAt(1.0, ACCENT_B)
        painter.setBrush(QBrush(body))
        painter.setPen(QPen(QColor(255, 255, 255, 235), 1.5))
        painter.drawEllipse(rect)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 170))
        painter.drawEllipse(QRectF(rect.left() + 6, rect.top() + 3.5, rect.width() * 0.52, rect.height() * 0.30))


class StatusChip(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = "idle"
        self._pulse = 0.0
        self.setFixedSize(112, 30)
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(1200)
        self._anim.setLoopCount(-1)
        self._anim.valueChanged.connect(self._tick)

    def _tick(self, value):
        self._pulse = float(value)
        self.update()

    def set_mode(self, mode):
        self._mode = mode
        if mode == "busy":
            self._anim.start()
        else:
            self._anim.stop()
            self._pulse = 0.0
        self.update()

    def set_busy(self, busy):
        self.set_mode("busy" if busy else "idle")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        fill.setColorAt(0.0, QColor(255, 255, 255, 235))
        fill.setColorAt(1.0, QColor(236, 244, 255, 160))
        painter.fillPath(path, QBrush(fill))
        painter.setPen(QPen(QColor(255, 255, 255, 245), 1.3))
        painter.drawPath(path)
        painter.setPen(Qt.NoPen)
        if self._mode == "paused":
            dot, label = QColor(230, 160, 60), "일시정지"
        elif self._mode == "busy":
            dot, label = QColor(130, 110, 255), "작업 중"
        else:
            dot, label = QColor(70, 196, 160), "대기 중"
        center = QPointF(rect.left() + 18, rect.center().y())
        if self._mode == "busy":
            ring = QColor(dot)
            ring.setAlpha(int(130 * (1 - self._pulse)))
            painter.setBrush(ring)
            painter.drawEllipse(center, 4.5 + 6 * self._pulse, 4.5 + 6 * self._pulse)
        painter.setBrush(dot)
        painter.drawEllipse(center, 4.5, 4.5)
        painter.setPen(TEXT_DARK)
        painter.setFont(QFont(FONT_FAMILY, 9, QFont.Bold))
        text_rect = QRectF(rect.left() + 30, rect.top(), rect.width() - 36, rect.height())
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, label)


class GlassCombo(QComboBox):
    """QSS로 드롭다운을 꾸미면 화살표가 사라져서 직접 그린다."""

    def __init__(self, parent=None, arrow_inset=20):
        super().__init__(parent)
        self._arrow_inset = arrow_inset

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(TEXT_DARK, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        cx, cy = self.width() - self._arrow_inset, self.height() / 2
        painter.drawPolyline([QPointF(cx - 3.5, cy - 2), QPointF(cx, cy + 2), QPointF(cx + 3.5, cy - 2)])


def fit_combo_to_contents(combo, extra=34):
    """콤보 폭을 가장 긴 항목 글자폭 + 화살표/여백으로 맞춘다."""
    font = combo.font()
    font.setBold(True)
    fm = QFontMetrics(font)
    widest = 0
    for index in range(combo.count()):
        widest = max(widest, fm.horizontalAdvance(combo.itemText(index)))
    combo.setFixedWidth(max(widest + extra, 96))


class TitleBar(QWidget):
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.window().toggle_maximize()
            event.accept()

