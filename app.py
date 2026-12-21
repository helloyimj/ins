"""II. 이 폴더의 app.py 로만 실행한다."""

from __future__ import annotations

import sys
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import paths
import version

paths.ensure_program_folder()

import glass
from glass import (
    COMBO_QSS,
    FIELD_QSS,
    FONT_FAMILY,
    HINT_QSS,
    LOG_QSS,
    PAD,
    PANEL_TITLE_QSS,
    SCHEDULE_COMBO_QSS,
    SUBTITLE_QSS,
    TITLE_QSS,
    CaptionButton,
    GlassButton,
    GlassCard,
    GlassCombo,
    LogoOrb,
    LogWriter,
    StatusChip,
    TitleBar,
    fit_combo_to_contents,
)
import work


class SecretDialog(QDialog):
    """값은 이 창에서만 받고, 저장 뒤 칸을 비운다."""

    def __init__(self, title, hint, first_placeholder, second_placeholder, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(480, 230)
        self._save = None
        self._clear = None
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        label = QLabel(hint)
        label.setWordWrap(True)
        label.setStyleSheet(HINT_QSS)
        layout.addWidget(label)
        self.first = QLineEdit()
        self.first.setPlaceholderText(first_placeholder)
        self.first.setStyleSheet(FIELD_QSS)
        self.second = QLineEdit()
        self.second.setEchoMode(QLineEdit.Password)
        self.second.setPlaceholderText(second_placeholder)
        self.second.setStyleSheet(FIELD_QSS)
        layout.addWidget(self.first)
        layout.addWidget(self.second)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(HINT_QSS)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        save = GlassButton("저장", primary=True, compact=True)
        save.clicked.connect(self._on_save)
        clear = GlassButton("지우기", compact=True)
        clear.clicked.connect(self._on_clear)
        close = GlassButton("닫기", compact=True)
        close.clicked.connect(self.reject)
        row.addWidget(save)
        row.addWidget(clear)
        row.addWidget(close)
        row.addStretch(1)
        layout.addLayout(row)

    def bind(self, save, clear):
        self._save = save
        self._clear = clear

    def _on_save(self):
        try:
            self._save(self.first.text(), self.second.text())
        except Exception as error:
            self.message.setText(str(error))
            return
        self.first.clear()
        self.second.clear()
        self.accept()

    def _on_clear(self):
        try:
            self._clear()
        except Exception as error:
            self.message.setText(str(error))
            return
        self.first.clear()
        self.second.clear()
        self.message.setText("지웠습니다.")


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("II")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.resize(980, 680)
        self.setMinimumSize(720, 460)
        self.setFont(QFont(FONT_FAMILY, 9))
        self.glass = None
        self.native = False
        self._glass_applied = False
        self._zoomed = False
        self._normal_geometry = None
        self._press_pos = None
        self._blur_cache = None
        self._blur_key = None
        self._shadow_cache = None
        self._shadow_key = None
        self.log_queue = __import__("queue").Queue()
        self.busy = False

        self.root = QVBoxLayout(self)
        self.root.setSpacing(12)
        self._apply_margins()

        self.title_bar = TitleBar()
        header = QHBoxLayout(self.title_bar)
        header.setContentsMargins(PAD, 0, PAD, 0)
        header.setSpacing(10)
        header.addWidget(LogoOrb(), 0, Qt.AlignVCenter)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.title_label = QLabel("II")
        self.title_label.setStyleSheet(TITLE_QSS)
        self.subtitle_label = QLabel(f"카테고리 사진을 피드로 예약발행  {version.APP_VERSION}")
        self.subtitle_label.setStyleSheet(SUBTITLE_QSS)
        for label in (self.title_label, self.subtitle_label):
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        title_box.addWidget(self.title_label)
        title_box.addWidget(self.subtitle_label)
        header.addLayout(title_box)
        header.addStretch(1)
        self.status_chip = StatusChip()
        header.addWidget(self.status_chip, 0, Qt.AlignVCenter)
        header.addSpacing(6)
        buttons = (CaptionButton("min"), CaptionButton("max"), CaptionButton("close"))
        buttons[0].clicked.connect(self.showMinimized)
        buttons[1].clicked.connect(self.toggle_maximize)
        buttons[2].clicked.connect(self.close)
        for button in buttons:
            header.addWidget(button, 0, Qt.AlignVCenter)
        self.root.addWidget(self.title_bar)

        topic_row = QHBoxLayout()
        topic_row.setContentsMargins(PAD, 0, PAD, 0)
        topic_row.setSpacing(10)
        category_label = QLabel("카테고리")
        category_label.setStyleSheet(HINT_QSS)
        self.category_box = GlassCombo(arrow_inset=11)
        self.category_box.setStyleSheet(COMBO_QSS)
        self.category_box.setCursor(Qt.PointingHandCursor)
        import instagram_categories

        for name in instagram_categories.CATEGORIES:
            self.category_box.addItem(name, name)
        fit_combo_to_contents(self.category_box, extra=88)
        topic_label = QLabel("주제")
        topic_label.setStyleSheet(HINT_QSS)
        self.topic = QLineEdit()
        self.topic.setPlaceholderText("주제. 국내여행은 여행지 / 지역 / 시간대. 맛집은 가게 / 지역 / 메뉴 / 특색.")
        self.topic.setStyleSheet(FIELD_QSS)
        self.topic.setClearButtonEnabled(True)
        self.auto_box = QCheckBox("자동 제작")
        self.auto_box.setStyleSheet(FIELD_QSS)
        topic_row.addWidget(category_label)
        topic_row.addWidget(self.category_box)
        topic_row.addWidget(topic_label)
        topic_row.addWidget(self.topic, 1)
        topic_row.addWidget(self.auto_box)
        self.root.addLayout(topic_row)

        import instagram_rules

        saved_rules = instagram_rules.load()
        rule_row = QHBoxLayout()
        rule_row.setContentsMargins(PAD, 0, PAD, 0)
        rule_row.setSpacing(10)

        def _add_combo(label, box):
            title = QLabel(label)
            title.setStyleSheet(HINT_QSS)
            rule_row.addWidget(title)
            rule_row.addWidget(box)

        self.carousel_box = GlassCombo(arrow_inset=11)
        self.carousel_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.carousel_box.setCursor(Qt.PointingHandCursor)
        for count in range(1, 21):
            self.carousel_box.addItem(f"{count}장", count)
        self.carousel_box.setCurrentIndex(max(0, self.carousel_box.findData(saved_rules["carousel"])))
        fit_combo_to_contents(self.carousel_box, extra=64)
        _add_combo("게시물당 사진", self.carousel_box)

        self.tag_box = GlassCombo(arrow_inset=11)
        self.tag_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.tag_box.setCursor(Qt.PointingHandCursor)
        self.tag_box.addItem("태그 끄기", 0)
        for count in range(1, 6):
            self.tag_box.addItem(f"태그 {count}", count)
        self.tag_box.setCurrentIndex(max(0, self.tag_box.findData(0)))
        fit_combo_to_contents(self.tag_box, extra=64)
        _add_combo("해시태그", self.tag_box)

        self.per_day_box = GlassCombo(arrow_inset=11)
        self.per_day_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.per_day_box.setCursor(Qt.PointingHandCursor)
        for count in range(1, 6):
            self.per_day_box.addItem(f"하루 {count}", count)
        self.per_day_box.setCurrentIndex(max(0, self.per_day_box.findData(saved_rules["posts_per_day"])))
        fit_combo_to_contents(self.per_day_box, extra=64)
        _add_combo("하루", self.per_day_box)

        self.mode_box = GlassCombo(arrow_inset=11)
        self.mode_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.mode_box.setCursor(Qt.PointingHandCursor)
        self.mode_box.addItem("시간대", "window")
        self.mode_box.addItem("고정시각", "fixed")
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(saved_rules["mode"])))
        fit_combo_to_contents(self.mode_box, extra=64)
        _add_combo("예약", self.mode_box)

        self.jitter_box = GlassCombo(arrow_inset=11)
        self.jitter_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.jitter_box.setCursor(Qt.PointingHandCursor)
        for minutes in (0, 5, 10, 12, 15, 30):
            self.jitter_box.addItem(f"±{minutes}분", minutes)
        self.jitter_box.setCurrentIndex(max(0, self.jitter_box.findData(saved_rules["jitter_minutes"])))
        fit_combo_to_contents(self.jitter_box, extra=56)
        _add_combo("흔들림", self.jitter_box)

        self.retry_box = GlassCombo(arrow_inset=11)
        self.retry_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.retry_box.setCursor(Qt.PointingHandCursor)
        self.retry_box.addItem("즉시", 0)
        for minutes in (15, 30, 60):
            self.retry_box.addItem(f"{minutes}분", minutes)
        self.retry_box.setCurrentIndex(max(0, self.retry_box.findData(saved_rules["retry_minutes"])))
        fit_combo_to_contents(self.retry_box, extra=56)
        _add_combo("재시도", self.retry_box)
        retry_now = GlassButton("다시 시도")
        retry_now.clicked.connect(self.run_retry_now)
        rule_row.addWidget(retry_now)
        rule_row.addStretch(1)
        self.root.addLayout(rule_row)

        button_row = QHBoxLayout()
        button_row.setContentsMargins(PAD, 0, PAD, 0)
        button_row.setSpacing(12)
        now_button = GlassButton("즉시발행", primary=True)
        now_button.clicked.connect(self.run_now)
        button_row.addWidget(now_button)
        row_buttons = [now_button]

        self.day_box = GlassCombo(arrow_inset=11)
        self.day_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.day_box.setCursor(Qt.PointingHandCursor)
        for days in range(work.SCHEDULE_DAY_MIN, work.SCHEDULE_DAY_MAX + 1):
            self.day_box.addItem("당일" if days == 0 else f"+{days}일", days)
        default_idx = self.day_box.findData(1)
        self.day_box.setCurrentIndex(default_idx if default_idx >= 0 else 0)
        fit_combo_to_contents(self.day_box, extra=76)
        button_row.addWidget(self.day_box)

        self.count_box = GlassCombo(arrow_inset=11)
        self.count_box.setStyleSheet(SCHEDULE_COMBO_QSS)
        self.count_box.setCursor(Qt.PointingHandCursor)
        for count in work.SCHEDULE_COUNT_OPTIONS:
            self.count_box.addItem(f"{count}개", count)
        count_idx = self.count_box.findData(work.SCHEDULE_COUNT)
        self.count_box.setCurrentIndex(count_idx if count_idx >= 0 else 0)
        fit_combo_to_contents(self.count_box, extra=76)
        button_row.addWidget(self.count_box)

        schedule_button = GlassButton("예약발행", primary=True)
        schedule_button.clicked.connect(self.run_schedule)
        button_row.addWidget(schedule_button)
        row_buttons.append(schedule_button)
        folder_button = GlassButton("폴더발행")
        folder_button.clicked.connect(self.run_folder)
        button_row.addWidget(folder_button)
        row_buttons.append(folder_button)
        photo_button = GlassButton("사진추가")
        photo_button.clicked.connect(self.open_photos)
        button_row.addWidget(photo_button)
        row_buttons.append(photo_button)
        connect_button = GlassButton("로그인")
        connect_button.clicked.connect(self.open_connect)
        button_row.addWidget(connect_button)
        row_buttons.append(connect_button)

        self.pause_button = GlassButton("일시정지")
        self.pause_button.clicked.connect(self.toggle_pause)
        self.pause_button.setEnabled(False)
        button_row.addWidget(self.pause_button)
        row_buttons.append(self.pause_button)
        self.stop_button = GlassButton("종료")
        self.stop_button.clicked.connect(self.request_stop_work)
        self.stop_button.setEnabled(False)
        button_row.addWidget(self.stop_button)
        row_buttons.append(self.stop_button)
        button_row.addStretch(1)
        update_button = GlassButton("업데이트")
        update_button.clicked.connect(self.run_update)
        button_row.addWidget(update_button)
        row_buttons.append(update_button)
        clear_button = GlassButton("로그 지우기")
        clear_button.clicked.connect(lambda: self.log_box.clear())
        button_row.addWidget(clear_button)
        row_buttons.append(clear_button)
        for button in row_buttons:
            button.setFixedWidth(max(52, button.sizeHint().width() - 20))
        self.root.addLayout(button_row)

        self.log_panel = GlassCard(radius=28)
        panel_layout = QVBoxLayout(self.log_panel)
        panel_layout.setContentsMargins(PAD + 22, PAD + 10, PAD + 18, PAD + 16)
        panel_layout.setSpacing(8)
        panel_title = QLabel("활동 로그")
        panel_title.setStyleSheet(PANEL_TITLE_QSS)
        panel_layout.addWidget(panel_title)
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFrameShape(QFrame.NoFrame)
        self.log_box.setStyleSheet(LOG_QSS)
        self.log_box.setAttribute(Qt.WA_TranslucentBackground, True)
        self.log_box.viewport().setAutoFillBackground(False)
        self.log_box.document().setMaximumBlockCount(5000)
        panel_layout.addWidget(self.log_box, 1)
        self.root.addWidget(self.log_panel, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.pump)
        self.timer.start(200)
        self.due_timer = QTimer(self)
        self.due_timer.setInterval(60_000)
        self.due_timer.timeout.connect(self.flush_due)
        self.due_timer.start()
        self._pending_update = None
        self._log_state()
        threading.Thread(target=self._announce_update, daemon=True).start()

    def _margin(self):
        return 0 if (self._zoomed or self.native) else glass.SHADOW

    def _apply_margins(self):
        margin = self._margin()
        edge = margin + glass.VISIBLE_INSET - PAD
        self.root.setContentsMargins(edge, margin + 18, edge, margin + 8)

    def shape_rect(self):
        from PySide6.QtCore import QRectF

        margin = self._margin()
        return QRectF(self.rect()).adjusted(margin, margin, -margin, -margin)

    def shape_radius(self):
        if self._zoomed:
            return 0
        return 22 if self.native else 30

    def blurred_background(self):
        from PySide6.QtGui import QImage, QPainter

        key = (self.width(), self.height(), self._margin(), self.native)
        if self._blur_cache is None or key != self._blur_key:
            width = max(1, int(self.width() * glass.BLUR_SCALE))
            height = max(1, int(self.height() * glass.BLUR_SCALE))
            image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(glass.BLUR_SCALE, glass.BLUR_SCALE)
            painter.fillRect(self.shape_rect(), QColor(228, 228, 252))
            glass.paint_aurora(painter, self.shape_rect(), self.native)
            painter.end()
            self._blur_cache = glass.blur_image(image, 14)
            self._blur_key = key
        return self._blur_cache, glass.BLUR_SCALE

    def showEvent(self, event):
        super().showEvent(event)
        if not self._glass_applied:
            self._glass_applied = True
            if glass.USE_NATIVE_BACKDROP:
                self.glass = glass.enable_native_glass(self)
                self.native = self.glass == "win11"
                self._apply_margins()
            self.update()

    def paintEvent(self, event):
        from PySide6.QtCore import QPointF, QRectF, QSize
        from PySide6.QtGui import QBrush, QLinearGradient, QPainter, QPainterPath, QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = self.shape_rect()
        radius = self.shape_radius()
        if not self._zoomed and not self.native:
            key = (int(rect.width()), int(rect.height()))
            if key != self._shadow_key:
                self._shadow_cache = glass.make_shadow(QSize(*key), radius, 14, QColor(60, 72, 140, 95))
                self._shadow_key = key
            shadow, pad = self._shadow_cache
            painter.drawImage(QPointF(rect.left() - pad, rect.top() - pad + 9), shadow)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setClipPath(path)
        glass.paint_aurora(painter, rect, self.native)
        painter.fillPath(path, glass.noise_brush())
        sheen = QRectF(rect.left(), rect.top(), rect.width(), rect.height() * 0.30)
        gloss = QLinearGradient(sheen.topLeft(), sheen.bottomLeft())
        gloss.setColorAt(0.0, QColor(255, 255, 255, 90))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(sheen, QBrush(gloss))
        painter.setClipping(False)
        rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
        rim.setColorAt(0.0, QColor(255, 255, 255, 245))
        rim.setColorAt(0.45, QColor(255, 255, 255, 90))
        rim.setColorAt(1.0, QColor(255, 255, 255, 190))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QBrush(rim), 1.6))
        painter.drawPath(path)

    def toggle_maximize(self):
        if self._zoomed:
            self._zoomed = False
            self._apply_margins()
            if self._normal_geometry is not None:
                self.setGeometry(self._normal_geometry)
            return
        self._normal_geometry = self.geometry()
        self._zoomed = True
        self._apply_margins()
        self.setGeometry(self.screen().availableGeometry())

    def _edge_flags(self, pos):
        if self._zoomed or self.isMaximized() or self.isFullScreen():
            return False, False, False, False
        margin = glass.RESIZE_BORDER
        return pos.x() <= margin, pos.x() >= self.width() - margin, pos.y() <= margin, pos.y() >= self.height() - margin

    def mouseMoveEvent(self, event):
        if self._press_pos is not None and event.buttons() & Qt.LeftButton:
            moved = event.globalPosition().toPoint() - self._press_pos
            if moved.manhattanLength() > 4:
                self._press_pos = None
                handle = self.windowHandle()
                if handle:
                    handle.startSystemMove()
                event.accept()
                return
        left, right, top, bottom = self._edge_flags(event.position().toPoint())
        if (left and top) or (right and bottom):
            self.setCursor(Qt.SizeFDiagCursor)
        elif (right and top) or (left and bottom):
            self.setCursor(Qt.SizeBDiagCursor)
        elif left or right:
            self.setCursor(Qt.SizeHorCursor)
        elif top or bottom:
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._zoomed:
            left, right, top, bottom = self._edge_flags(event.position().toPoint())
            if left or right or top or bottom:
                edges = None
                for flag, edge in (
                    (left, Qt.Edge.LeftEdge),
                    (right, Qt.Edge.RightEdge),
                    (top, Qt.Edge.TopEdge),
                    (bottom, Qt.Edge.BottomEdge),
                ):
                    if flag:
                        edges = edge if edges is None else edges | edge
                handle = self.windowHandle()
                if edges is not None and handle:
                    handle.startSystemResize(edges)
                    event.accept()
                    return
            self._press_pos = event.globalPosition().toPoint()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._press_pos = None
        super().mouseReleaseEvent(event)

    @staticmethod
    def _log_color(text):
        if "❌" in text or "오류" in text or "실패" in text:
            return "#D6455D"
        if "⚠" in text:
            return "#C47F1A"
        if "✅" in text or "완료" in text or "끝났" in text or "연결됨" in text:
            return "#1B9A78"
        return "#243044"

    def append_log(self, text):
        bar = self.log_box.verticalScrollBar()
        stick = bar.value() >= bar.maximum() - 4
        cursor = QTextCursor(self.log_box.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        for line in text.splitlines(keepends=True):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(self._log_color(line)))
            cursor.insertText(line, fmt)
        if stick:
            bar.setValue(bar.maximum())

    def _log_state(self):
        import instagram_folder
        import instagram_queue
        import ii_ai

        ai = "AI 계정 저장됨" if ii_ai.cloudflare_ready() else "AI 계정을 읽지 못했습니다."
        self.append_log(f"{ai}\n")
        import instagram_library
        import instagram_secrets

        instagram_library.photos_root()
        if instagram_secrets.connected():
            import instagram_token

            line = instagram_token.status_line()
            if line:
                self.append_log(line + "\n")
        else:
            self.append_log("장기 토큰은 없습니다. 발행은 크롬 로그인으로 합니다.\n")
        for name in instagram_library.instagram_categories.CATEGORIES:
            count = len(instagram_library.pending_images(name))
            videos = len(instagram_library.pending_videos(name))
            if count or videos:
                extra = f", 영상 {videos}개" if videos else ""
                self.append_log(f"  photos\\{name} 사진 {count}장{extra}\n")
        try:
            jobs = instagram_folder.discover_jobs()
        except Exception as error:
            self.append_log(f"{error}\n")
            jobs = []
        if not jobs:
            self.append_log(
                "ig_inbox 가 비어 있습니다. 크롬은 열리지 않았고, 지금 입력할 창도 없습니다.\n"
                "photos\\카테고리 에 사진을 넣거나, 주제를 적고 자동 제작을 켜세요.\n"
            )
        for job in jobs:
            mark = "발행됨" if job["published"] else job["kind"]
            err = f" / {job['error']}" if job["error"] else ""
            cap = "캡션 있음" if job["caption"] else "캡션 없음"
            self.append_log(f"  {job['name']} · {mark} · {cap}{err}\n")
        for line in instagram_queue.describe():
            self.append_log(f"  예약 {line}\n")

    def set_busy(self, busy):
        self.busy = busy
        self.pause_button.setEnabled(busy)
        self.stop_button.setEnabled(busy)
        if not busy:
            self.pause_button.setText("일시정지")
        self.status_chip.set_mode("busy" if busy else "idle")

    def toggle_pause(self):
        if not self.busy:
            self.append_log("진행 중인 작업이 없습니다.\n")
            return
        if work.is_paused():
            work.resume_work()
            self.pause_button.setText("일시정지")
            self.status_chip.set_mode("busy")
            self.append_log("이어하기. 다음부터 진행합니다.\n")
            return
        work.request_pause()
        self.pause_button.setText("이어하기")
        self.status_chip.set_mode("paused")
        self.append_log("일시정지 요청. 지금 건이 끝나면 멈춥니다.\n")

    def request_stop_work(self):
        if not self.busy:
            self.append_log("진행 중인 작업이 없습니다.\n")
            return
        work.request_stop()
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.status_chip.set_mode("idle")
        self.append_log("종료 요청. 지금 건을 마친 뒤 작업을 끝냅니다.\n")

    def run_task(self, task, note):
        if self.busy:
            self.append_log("이미 작업이 진행 중입니다.\n")
            return
        work.clear_stop()
        work.resume_work()
        self.set_busy(True)
        self.append_log(note)
        self._task_ok = True

        def runner():
            previous = sys.stdout
            sys.stdout = LogWriter(self.log_queue)
            try:
                task()
            except work.WorkStopped as error:
                self._task_ok = False
                print(f"\n⏹ {error}\n")
            except Exception as error:
                self._task_ok = False
                print(f"\n❌ {error}\n")
            finally:
                sys.stdout = previous
                self.log_queue.put("\x00done")

        threading.Thread(target=runner, daemon=True).start()

    def pump(self):
        done = False
        chunks = []
        while not self.log_queue.empty():
            item = self.log_queue.get()
            if item == "\x00done":
                done = True
            else:
                chunks.append(item)
        if chunks:
            self.append_log("".join(chunks))
        if not done:
            return
        stopped = work.is_stop_requested()
        failed = not getattr(self, "_task_ok", True)
        work.resume_work()
        work.clear_stop()
        self.set_busy(False)
        pending = self._pending_update
        self._pending_update = None
        if stopped:
            self.append_log("\n끝났습니다. 중간에 멈췄습니다.\n")
        elif failed:
            self.append_log("\n끝났습니다. 인스타그램 예약에는 들어가지 않았습니다.\n")
        else:
            self.append_log("\n끝났습니다.\n")
        if pending and not stopped and not failed:
            self._confirm_update(pending)
        if getattr(self, "_close_when_idle", False):
            self._close_when_idle = False
            self.close()

    def closeEvent(self, event):
        if self.busy:
            work.request_stop()
            self.append_log("종료 요청. 지금 건이 끝나면 창을 닫습니다.\n")
            self._close_when_idle = True
            event.ignore()
            return
        event.accept()

    def _selected_day(self):
        data = self.day_box.currentData()
        return work.normalize_schedule_day_offset(0 if data is None else data)

    def _selected_count(self):
        data = self.count_box.currentData()
        return work.normalize_schedule_count(work.SCHEDULE_COUNT if data is None else data)

    def _selected_category(self):
        data = self.category_box.currentData()
        return data if data else self.category_box.currentText()

    def _current_rules(self):
        tag_count = int(self.tag_box.currentData() or 0)
        per_day = self.per_day_box.currentData()
        return {
            "carousel": int(self.carousel_box.currentData() or 1),
            "hashtag_count": tag_count,
            "hashtags_on": tag_count > 0,
            "posts_per_day": int(per_day or 1),
            "mode": self.mode_box.currentData() or "window",
            "jitter_minutes": int(self.jitter_box.currentData() or 0),
            "retry_minutes": int(self.retry_box.currentData() or 30),
        }

    def run_retry_now(self):
        if self.busy:
            self.append_log("이미 작업이 진행 중입니다.\n")
            return
        import instagram_actions

        self.run_task(
            lambda: instagram_actions.retry_due(ignore_time=True),
            "실패한 글을 지금 다시 올립니다. 크롬이 열릴 수 있습니다.\n",
        )

    def run_now(self):
        import instagram_actions
        import instagram_library

        topic = self.topic.text().strip()
        auto = self.auto_box.isChecked()
        category = self._selected_category()
        spec = self._current_rules()
        if auto:
            note = "주제 글로 사진과 캡션을 만들어 바로 올립니다. 크롬이 열리면 2단계 인증은 그 창에서 직접 하세요.\n"
        elif instagram_library.pending_images(category) or instagram_library.pending_videos(category):
            note = "즉시발행을 진행합니다. 크롬이 열리면 2단계 인증은 그 창에서 직접 하세요.\n"
        else:
            note = "올릴 사진이 없으면 크롬은 열리지 않습니다.\n"
        self.run_task(
            lambda: instagram_actions.publish_now(topic, auto, category, spec),
            note,
        )

    def run_schedule(self):
        import instagram_actions

        topic = self.topic.text().strip()
        auto = self.auto_box.isChecked()
        day = self._selected_day()
        count = self._selected_count()
        category = self._selected_category()
        spec = self._current_rules()
        self.run_task(
            lambda: instagram_actions.schedule(day, count, topic, auto, category, spec),
            "주제 글로 고른 개수만큼 사진을 만들어 예약합니다. 크롬이 열리면 2단계 인증은 직접 하세요.\n"
            if auto
            else "폴더 사진을 예약 시각에 올립니다. 크롬이 열리면 2단계 인증은 직접 하세요.\n",
        )

    def open_photos(self):
        """선택한 카테고리의 사진 폴더를 탐색기로 연다."""
        import os

        import instagram_categories
        import instagram_library

        category = instagram_categories.normalize(self._selected_category())
        instagram_library.photos_root()
        path = os.path.join(paths.app_dir(), "photos", category)
        os.makedirs(path, exist_ok=True)
        try:
            os.startfile(path)
        except Exception as error:
            self.append_log(f"폴더를 열지 못했습니다: {error}\n")
            return
        self.append_log(f"photos\\{category} 폴더를 열었습니다. 사진을 넣고 다시 발행하세요.\n")

    def run_folder(self):
        if self.busy:
            self.append_log("이미 작업이 진행 중입니다.\n")
            return
        import instagram_actions
        import instagram_folder

        chosen = QFileDialog.getExistingDirectory(
            self,
            "글 txt와 사진이 들어 있는 폴더",
            instagram_folder.inbox_root(),
        )
        if not chosen:
            self.append_log("폴더발행을 취소했습니다.\n")
            return
        box = QMessageBox(self)
        box.setWindowTitle("폴더발행")
        box.setText("이 폴더에 넣어 둔 글과 사진을 올립니다.")
        now_button = box.addButton("즉시발행", QMessageBox.ButtonRole.AcceptRole)
        later_button = box.addButton("예약발행", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is not now_button and clicked is not later_button:
            self.append_log("폴더발행을 취소했습니다.\n")
            return
        day = self._selected_day()
        spec = self._current_rules()
        if clicked is now_button:
            self.append_log(f"폴더발행 즉시: {chosen}\n")
            self.run_task(
                lambda: instagram_actions.publish_prepared(chosen, None, spec),
                "폴더에 넣어 둔 글과 사진을 바로 올립니다.\n",
            )
            return
        self.append_log(f"폴더발행 예약: {chosen}\n")
        self.run_task(
            lambda: instagram_actions.publish_prepared(chosen, day, spec),
            "폴더에 넣어 둔 글과 사진을 고른 날짜로 예약합니다.\n",
        )

    def open_connect(self):
        import instagram_chrome

        self.run_task(
            instagram_chrome.login,
            "크롬을 엽니다. 2단계 인증은 그 창에서 직접 마치세요. 비밀번호는 프로그램이 받지 않습니다.\n",
        )

    def open_ai(self):
        import ii_ai

        dialog = SecretDialog(
            "II AI",
            "캡션과 자동 제작 사진에 쓰는 Cloudflare 계정입니다. 저장하면 칸을 비웁니다.",
            "Cloudflare 계정 ID",
            "Cloudflare API 토큰",
            self,
        )
        dialog.bind(ii_ai.save_cloudflare, ii_ai.clear_cloudflare)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            self._log_state()
            return
        self.append_log("AI 설정을 저장했습니다.\n")

    def _announce_update(self):
        import ii_update

        note = ii_update.check()
        if note:
            self.log_queue.put(note + "\n")

    def run_update(self):
        if self.busy:
            self.append_log("작업 중에는 업데이트할 수 없습니다.\n")
            return
        self._pending_update = None
        self.run_task(self._prepare_update, "업데이트를 확인합니다.\n")

    def _prepare_update(self):
        import ii_update

        self._pending_update = ii_update.prepare()

    def _confirm_update(self, payload):
        import ii_update

        answer = QMessageBox.question(
            self,
            "II 업데이트",
            "새 버전을 받았습니다. 프로그램을 닫고 파일을 바꾼 뒤 다시 엽니다.\n사진, 로그인, 예약 목록은 그대로 둡니다.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.append_log("업데이트를 보류했습니다.\n")
            return
        ii_update.launch_apply(payload)
        self.append_log("업데이트를 적용하고 프로그램을 다시 엽니다.\n")
        self.close()

    def flush_due(self):
        if self.busy:
            return
        import instagram_actions
        import instagram_token

        line = instagram_token.status_line()
        if line and line != getattr(self, "_token_line", ""):
            self._token_line = line
            self.append_log(line + "\n")
        if instagram_actions.has_due_retry():
            self.run_task(
                instagram_actions.retry_due,
                "실패한 발행을 다시 시도합니다. 크롬이 열릴 수 있습니다.\n",
            )


def main_window():
    if getattr(sys, "frozen", False):
        import ii_pack

        ii_pack.install()
    glass.qInstallMessageHandler(glass._quiet_qt_font_warnings)
    application = QApplication.instance() or QApplication(sys.argv)
    application.setFont(QFont(FONT_FAMILY, 9))
    window = MainWindow()
    window.show()
    application.exec()


if __name__ == "__main__":
    main_window()
