import os
import queue
import sys
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal, QThread, QSize
from PySide6.QtGui import QPixmap, QFont, QIcon, QColor, QPalette
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QPushButton, QRadioButton, QScrollArea, QSlider,
                               QTextEdit, QVBoxLayout, QWidget)

import netease

APP_TITLE = "网易云动态头像 & 歌单封面"
APP_VERSION = "1.0.0"
REPO = "https://github.com/SSZJDDM/NeteaseDynamic-Avatar-and-Playlistcover"


def res_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


class Worker(QThread):
    result = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.q = queue.Queue()
        self.session = None

    def submit(self, tag, fn):
        self.q.put((tag, fn))

    def run(self):
        try:
            while not self.isInterruptionRequested():
                try:
                    tag, fn = self.q.get(timeout=0.2)
                except queue.Empty:
                    continue
                try:
                    if self.session is None:
                        self.session = netease.NeteaseSession()
                        netease.dbg("session starting")
                        self.session.start()
                        netease.dbg("session started")
                    out = fn(self.session)
                    self.result.emit(tag, {"ok": True, "data": out})
                except Exception as e:
                    self.result.emit(tag, {"ok": False, "error": str(e)})
        finally:
            if self.session:
                self.session.close()


QSS = """
QMainWindow, QWidget#root { background: #f4f7fc; }
QFrame#card { background: rgba(255,255,255,238); border: 1px solid #e9f0f9; border-radius: 18px; }
QLabel#h1 { font-size: 20px; font-weight: 700; color: #1f2a3d; }
QLabel#sub { font-size: 12px; color: #8c99ad; }
QLabel#step { font-size: 11px; color: #b9c5d6; }
QLabel#h2 { font-size: 15px; font-weight: 700; color: #1f2a3d; }
QLabel#hint { font-size: 12px; color: #8c99ad; }
QLabel#meta { font-size: 12px; color: #8c99ad; }
QLabel#name { font-size: 14px; font-weight: 600; color: #1f2a3d; }
QLabel#result { font-size: 12px; color: #56657c; }
QLabel#status { font-size: 12px; color: #8c99ad; }
QLabel#account { background: #ffffff; border: 1px solid #e4ecf7; border-radius: 15px; padding: 6px 14px; font-size: 12px; color: #56657c; }
QLabel#qr { background: #f8fbff; border: 1px solid #eef3fa; border-radius: 14px; }
QPushButton { font-family: "Microsoft YaHei UI"; }
QPushButton#ghost { border: 1px solid #dde6f2; background: #ffffff; color: #5c6b80; border-radius: 9px; padding: 6px 12px; font-size: 12px; }
QPushButton#ghost:hover { background: #f6f9ff; border-color: #cfe0f4; color: #3e70cd; }
QPushButton#primary { border: 0; border-radius: 11px; padding: 11px 16px; font-size: 14px; font-weight: 700; color: #ffffff;
                      background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #e8544e, stop:1 #c81010); }
QPushButton#primary:disabled { background: #e6ecf5; color: #a8b4c6; }
QPushButton#primary:hover:!disabled { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ef625c, stop:1 #d31414); }
QComboBox { border: 1px solid #dde6f2; border-radius: 9px; padding: 6px 9px; background: #fff; font-size: 12px; color: #33405a; }
QComboBox::drop-down { border: 0; width: 18px; }
QComboBox QAbstractItemView { border: 1px solid #dde6f2; background: #fff; selection-background-color: #fff0ef; selection-color: #c81010; }
QRadioButton { font-size: 13px; color: #56657c; padding: 8px 14px; border: 1px solid #dde6f2; border-radius: 11px; background: #fff; }
QRadioButton:checked { border-color: #f0b4b0; background: #fff5f4; color: #c81010; font-weight: 700; }
QRadioButton::indicator { width: 0; height: 0; }
QCheckBox { font-size: 12px; color: #56657c; }
QSlider::groove:horizontal { height: 4px; background: #e6ecf5; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: #e8544e; }
QTextEdit#log { background: #f8fbff; border: 1px solid #eef3fa; border-radius: 12px; font-family: Consolas; font-size: 12px; color: #4a5a72; padding: 8px; }
QFrame#qrwrap { background: #f8fbff; border: 1px solid #eef3fa; border-radius: 14px; }
QFrame#thumb { background: #f8fbff; border: 1px dashed #d9e4f2; border-radius: 14px; }
QFrame#plpreview { background: #f8fbff; border: 1px solid #eef3fa; border-radius: 12px; }
QLabel#foot { font-size: 11px; color: #a7b4c6; }
QLabel#footlink { font-size: 11px; color: #3e70cd; }
QLabel#plcover { background: #e9f0f9; border-radius: 8px; color: #aab6c8; font-size: 11px; }
QLabel#plname { font-size: 12px; color: #33405a; }
QLineEdit#idinput { border: 1px solid #dde6f2; border-radius: 9px; padding: 7px 10px; font-size: 12px; background: #fff; color: #33405a; }
QLineEdit#idinput:focus { border-color: #f0b4b0; }
QListWidget#pllist { background: #f8fbff; border: 1px solid #eef3fa; border-radius: 10px; font-size: 12px; color: #33405a; outline: none; }
QListWidget#pllist::item { padding: 5px 6px; border-radius: 7px; }
QListWidget#pllist::item:selected { background: #fff0ef; color: #c81010; }
QListWidget#pllist::item:hover { background: #eef5ff; }
"""


class Card(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")


class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1380, 940)
        self.setMinimumSize(1200, 820)
        icon_path = res_path("assets/icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.session_state = {"uid": 0, "nickname": "", "converted": None, "playlists": []}
        self._login_action = None
        self._last_poll = None
        self._last_target = "avatar"
        self._frames = []
        self._frame_idx = 0
        self._preview_token = 0
        self.worker = Worker()
        self.worker.result.connect(self.on_result)
        self.worker.start()

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 18, 24, 20)
        outer.setSpacing(14)

        # header
        head = QHBoxLayout()
        head.setSpacing(12)
        logo = QLabel()
        if os.path.exists(icon_path):
            logo.setPixmap(QPixmap(icon_path).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(logo)
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        h1 = QLabel("网易云动态头像 & 歌单封面")
        h1.setObjectName("h1")
        sub = QLabel("v" + APP_VERSION + " · 动态头像 · 动态歌单封面")
        sub.setObjectName("sub")
        tbox.addWidget(h1)
        tbox.addWidget(sub)
        head.addLayout(tbox)
        head.addStretch(1)
        self.account_label = QLabel("● 未登录")
        self.account_label.setObjectName("account")
        head.addWidget(self.account_label)
        outer.addLayout(head)

        grid = QGridLayout()
        grid.setSpacing(14)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 0)
        grid.setRowStretch(1, 1)
        outer.addLayout(grid, 1)

        grid.addWidget(self.build_login_card(), 0, 0, Qt.AlignLeft | Qt.AlignTop)
        grid.addWidget(self.build_footer(), 1, 0, Qt.AlignLeft | Qt.AlignBottom)
        grid.addWidget(self.build_image_card(), 0, 1)
        grid.addWidget(self.build_log_card(), 1, 1)
        grid.addWidget(self.build_upload_card(), 0, 2, 2, 1, Qt.AlignLeft | Qt.AlignTop)

        self.login_hint.setText("正在启动内置浏览器…")
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(2200)
        self.poll_timer.setSingleShot(True)
        self.poll_timer.timeout.connect(self.poll_qr)
        self.start_login_action("account", lambda s: s.account())

    # ---------------- cards ----------------
    def build_footer(self):
        box = QWidget()
        box.setFixedWidth(318)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(6, 0, 6, 4)
        lay.setSpacing(3)
        title = QLabel("网易云动态头像 v" + APP_VERSION)
        title.setObjectName("foot")
        link = QLabel('<a href="' + REPO + '" style="color:#3e70cd;text-decoration:none">'
                     'github.com/SSZJDDM/' + '​' +
                     'NeteaseDynamic-Avatar-and-Playlistcover</a>')
        link.setWordWrap(True)
        link.setObjectName("footlink")
        link.setOpenExternalLinks(True)
        link.setTextInteractionFlags(Qt.TextBrowserInteraction)
        note = QLabel("MIT License · 与网易云音乐官方无关")
        note.setObjectName("foot")
        note.setWordWrap(True)
        title.setWordWrap(True)
        for w in (title, link, note):
            lay.addWidget(w)
        return box

    def build_login_card(self):
        card = Card()
        card.setFixedWidth(330)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(12)

        top = QHBoxLayout()
        st = QLabel("01")
        st.setObjectName("step")
        tt = QLabel("扫码登录")
        tt.setObjectName("h2")
        top.addWidget(st)
        top.addWidget(tt)
        top.addStretch(1)
        self.qr_refresh = QPushButton("刷新")
        self.qr_refresh.setObjectName("ghost")
        self.qr_refresh.clicked.connect(self.refresh_qr)
        top.addWidget(self.qr_refresh)
        lay.addLayout(top)

        self.login_tip = QLabel("用网易云音乐 App 扫码后，在手机上点确认")
        self.login_tip.setObjectName("hint")
        self.login_tip.setWordWrap(True)
        lay.addWidget(self.login_tip)

        self.qr_label = QLabel("正在获取二维码…")
        self.qr_label.setObjectName("qr")
        self.qr_label.setAlignment(Qt.AlignCenter)
        self.qr_label.setFixedSize(280, 280)
        wrap = QFrame()
        wrap.setObjectName("qrwrap")
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.addWidget(self.qr_label, 0, Qt.AlignCenter)
        lay.addWidget(wrap, 0, Qt.AlignHCenter)

        self.login_hint = QLabel("用网易云音乐 App 扫一扫")
        self.login_hint.setObjectName("hint")
        self.login_hint.setWordWrap(True)
        lay.addWidget(self.login_hint)

        self.browser_login = QPushButton("在网易云官网窗口登录")
        self.browser_login.setObjectName("ghost")
        self.browser_login.clicked.connect(self.do_browser_login)
        lay.addWidget(self.browser_login)

        self.login_tip2 = QLabel("已经是登录状态时，扫码前会自动退出旧会话")
        self.login_tip2.setObjectName("hint")
        self.login_tip2.setWordWrap(True)
        lay.addWidget(self.login_tip2)
        lay.addStretch(1)
        return card

    def build_image_card(self):
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        st = QLabel("02")
        st.setObjectName("step")
        tt = QLabel("动图转换")
        tt.setObjectName("h2")
        top.addWidget(st)
        top.addWidget(tt)
        top.addStretch(1)
        self.pick_btn = QPushButton("选择图片（GIF / WebP）")
        self.pick_btn.setObjectName("ghost")
        self.pick_btn.clicked.connect(self.pick_file)
        top.addWidget(self.pick_btn)
        lay.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.thumb = QFrame()
        self.thumb.setObjectName("thumb")
        self.thumb.setFixedSize(96, 96)
        tl = QVBoxLayout(self.thumb)
        tl.setContentsMargins(0, 0, 0, 0)
        self.thumb_img = QLabel("GIF / WebP")
        self.thumb_img.setAlignment(Qt.AlignCenter)
        self.thumb_img.setStyleSheet("color:#aab6c8;font-size:11px;")
        tl.addWidget(self.thumb_img)
        row.addWidget(self.thumb)

        meta = QVBoxLayout()
        meta.setSpacing(6)
        self.file_name = QLabel("尚未选择文件")
        self.file_name.setObjectName("name")
        self.file_info = QLabel("支持 GIF / 动图 WebP，输出会自动压到 5MB 以内")
        self.file_info.setObjectName("meta")
        meta.addWidget(self.file_name)
        meta.addWidget(self.file_info)
        meta.addStretch(1)
        row.addLayout(meta, 1)
        lay.addLayout(row)

        settings = QHBoxLayout()
        settings.setSpacing(12)
        lbl1 = QLabel("输出尺寸")
        lbl1.setObjectName("meta")
        self.size_box = QComboBox()
        self.size_box.setMinimumWidth(168)
        for text, val in [("原始尺寸（不缩放）", 0), ("240 × 240（头像）", 240), ("640 × 640（歌单封面）", 640),
                          ("400 × 400", 400), ("800 × 800", 800)]:
            self.size_box.addItem(text, val)
        lbl2 = QLabel("画质")
        lbl2.setObjectName("meta")
        self.quality = QSlider(Qt.Horizontal)
        self.quality.setRange(40, 95)
        self.quality.setValue(78)
        self.quality.setFixedWidth(110)
        self.quality_val = QLabel("78")
        self.quality_val.setObjectName("meta")
        self.quality.valueChanged.connect(lambda v: self.quality_val.setText(str(v)))
        self.square = QCheckBox("裁成正方形")
        self.square.setChecked(True)
        settings.addWidget(lbl1)
        settings.addWidget(self.size_box)
        settings.addSpacing(6)
        settings.addWidget(lbl2)
        settings.addWidget(self.quality)
        settings.addWidget(self.quality_val)
        settings.addSpacing(6)
        settings.addWidget(self.square)
        settings.addStretch(1)
        lay.addLayout(settings)

        self.convert_btn = QPushButton("转换成动画 WebP")
        self.convert_btn.setObjectName("primary")
        self.convert_btn.clicked.connect(self.do_convert)
        lay.addWidget(self.convert_btn)

        outrow = QHBoxLayout()
        outrow.setSpacing(8)
        self.open_dir_btn = QPushButton("打开所在文件夹")
        self.open_dir_btn.setObjectName("ghost")
        self.open_dir_btn.setEnabled(False)
        self.open_dir_btn.clicked.connect(self.open_output_dir)
        self.save_as_btn = QPushButton("另存为…")
        self.save_as_btn.setObjectName("ghost")
        self.save_as_btn.setEnabled(False)
        self.save_as_btn.clicked.connect(self.save_output_as)
        outrow.addWidget(self.open_dir_btn)
        outrow.addWidget(self.save_as_btn)
        outrow.addStretch(1)
        lay.addLayout(outrow)

        self.result_label = QLabel("")
        self.result_label.setObjectName("result")
        self.result_label.setWordWrap(True)
        lay.addWidget(self.result_label)
        lay.addStretch(1)
        return card

    def build_upload_card(self):
        card = Card()
        card.setFixedWidth(330)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        st = QLabel("03")
        st.setObjectName("step")
        tt = QLabel("上传")
        tt.setObjectName("h2")
        top.addWidget(st)
        top.addWidget(tt)
        top.addStretch(1)
        lay.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.rb_avatar = QRadioButton("换头像")
        self.rb_avatar.setChecked(True)
        self.rb_playlist = QRadioButton("换歌单封面")
        self.rb_avatar.toggled.connect(self.on_target_change)
        row.addWidget(self.rb_avatar)
        row.addWidget(self.rb_playlist)
        lay.addLayout(row)

        self.pl_input = QLineEdit()
        self.pl_input.setPlaceholderText("粘贴歌单 ID 或编辑页链接，自动识别")
        self.pl_input.setObjectName("idinput")
        self.pl_input.returnPressed.connect(self.lookup_playlist)
        self.pl_lookup = QPushButton("识别")
        self.pl_lookup.setObjectName("ghost")
        self.pl_lookup.clicked.connect(self.lookup_playlist)
        self.pl_input_row = QHBoxLayout()
        self.pl_input_row.setSpacing(8)
        self.pl_input_row.addWidget(self.pl_input, 1)
        self.pl_input_row.addWidget(self.pl_lookup)
        lay.addLayout(self.pl_input_row)

        self.pl_preview = QFrame()
        self.pl_preview.setObjectName("plpreview")
        pl_prev = QHBoxLayout(self.pl_preview)
        pl_prev.setContentsMargins(8, 8, 8, 8)
        pl_prev.setSpacing(10)
        self.pl_cover = QLabel()
        self.pl_cover.setFixedSize(52, 52)
        self.pl_cover.setObjectName("plcover")
        self.pl_cover.setAlignment(Qt.AlignCenter)
        self.pl_name = QLabel("未选择歌单")
        self.pl_name.setObjectName("plname")
        self.pl_name.setWordWrap(True)
        pl_prev.addWidget(self.pl_cover)
        pl_prev.addWidget(self.pl_name, 1)
        self.pl_preview.setVisible(False)

        self.pl_toggle = QPushButton("我的歌单 ▾")
        self.pl_toggle.setObjectName("ghost")
        self.pl_toggle.setCheckable(True)
        self.pl_toggle.toggled.connect(self.toggle_playlist_list)
        self.pl_reload = QPushButton("刷新")
        self.pl_reload.setObjectName("ghost")
        self.pl_reload.clicked.connect(self.load_playlists)
        self.pl_toggle_row = QHBoxLayout()
        self.pl_toggle_row.setSpacing(8)
        self.pl_toggle_row.addWidget(self.pl_toggle, 1)
        self.pl_toggle_row.addWidget(self.pl_reload)
        lay.addLayout(self.pl_toggle_row)

        self.pl_list = QListWidget()
        self.pl_list.setObjectName("pllist")
        self.pl_list.setIconSize(QSize(30, 30))
        self.pl_list.setMaximumHeight(420)
        self.pl_list.setMinimumHeight(220)
        self.pl_list.setVisible(False)
        self.pl_list.itemClicked.connect(self.on_pl_item)
        lay.addWidget(self.pl_list)

        lay.addWidget(self.pl_preview)
        self.set_playlist_visible(False)

        self.upload_btn = QPushButton("上传")
        self.upload_btn.setObjectName("primary")
        self.upload_btn.setEnabled(False)
        self.upload_btn.clicked.connect(self.do_upload)
        lay.addWidget(self.upload_btn)

        self.logout_btn = QPushButton("退出登录")
        self.logout_btn.setObjectName("ghost")
        self.logout_btn.setVisible(False)
        self.logout_btn.clicked.connect(self.do_logout)
        lay.addWidget(self.logout_btn)

        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        lay.addStretch(1)
        return card

    def build_log_card(self):
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        tt = QLabel("日志")
        tt.setObjectName("h2")
        top.addWidget(tt)
        top.addStretch(1)
        clear = QPushButton("清空")
        clear.setObjectName("ghost")
        clear.clicked.connect(lambda: self.log.clear())
        top.addWidget(clear)
        lay.addLayout(top)
        self.log = QTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        lay.addWidget(self.log, 1)
        return card

    def closeEvent(self, event):
        self.poll_timer.stop()
        if self.worker.isRunning():
            if not self.worker.isInterruptionRequested():
                self.setEnabled(False)
                self.worker.finished.connect(self.close)
                self.worker.requestInterruption()
            event.ignore()
        else:
            event.accept()

    # ---------------- helpers ----------------
    def log_line(self, text, err=False):
        color = "#c81010" if err else "#4a5a72"
        stamp = time.strftime("%H:%M:%S")
        self.log.append('<span style="color:#aab6c8">' + stamp + '</span> '
                        '<span style="color:' + color + '">' + str(text).replace("<", "&lt;") + '</span>')

    def set_playlist_visible(self, visible):
        for w in (self.pl_reload, self.pl_input, self.pl_lookup, self.pl_toggle):
            w.setVisible(visible)
        if not visible:
            self.pl_list.setVisible(False)
            self.pl_preview.setVisible(False)
            self.pl_toggle.setChecked(False)

    def toggle_playlist_list(self, checked):
        self.pl_list.setVisible(bool(checked) and self.rb_playlist.isChecked())
        if checked and self.pl_list.count() == 0:
            self.load_playlists()

    def on_pl_item(self, item):
        data = item.data(Qt.UserRole) or {}
        if data:
            self.show_playlist(data)

    def lookup_playlist(self):
        import re
        raw = (self.pl_input.text() or "").strip()
        m = re.search(r"(\d{5,})", raw)
        if not m:
            self.log_line("请输入歌单 ID，或粘贴歌单编辑页链接", True)
            return
        pid = m.group(1)
        self.pl_name.setText("正在识别歌单…")
        self.pl_preview.setVisible(True)
        self.worker.submit("pldetail", lambda s: s.playlist_detail(pid))

    def show_playlist(self, data):
        self.session_state["playlist"] = data
        self.pl_preview.setVisible(True)
        name = data.get("name") or "未命名歌单"
        extra = []
        if data.get("creator"):
            extra.append(data["creator"])
        if data.get("count"):
            extra.append("%d 首" % data["count"])
        self.pl_name.setText(name + ("\n" + " · ".join(extra) if extra else ""))
        cover = data.get("cover")
        if cover:
            pm = QPixmap()
            if pm.loadFromData(cover):
                self.pl_cover.setPixmap(pm.scaled(52, 52, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        else:
            self.pl_cover.setText("封面")
        self.log_line("识别到歌单：%s（ID %s）" % (name, data.get("id")))
        self.status.setText("")
        self.update_upload_state()

    def set_login_controls_enabled(self, enabled):
        self.qr_refresh.setEnabled(enabled)
        self.browser_login.setEnabled(enabled)
        self.logout_btn.setEnabled(enabled)

    def start_login_action(self, tag, fn):
        if self._login_action not in (None, "poll"):
            return False
        self.poll_timer.stop()
        self._login_action = tag
        self.set_login_controls_enabled(False)
        self.worker.submit(tag, fn)
        return True

    def refresh_qr(self):
        if self.start_login_action("qr", lambda s: s.new_qr()):
            self.clear_account()
            self._last_poll = None
            self.qr_label.setText("正在获取二维码…")

    def do_logout(self):
        if self.start_login_action("logout", lambda s: s.logout()):
            self.login_hint.setText("正在退出登录…")

    def do_browser_login(self):
        if self.start_login_action("browserlogin", lambda s: s.login_via_browser(self.worker.isInterruptionRequested)):
            self.clear_account()
            self.qr_label.setText("请使用浏览器窗口扫码")
            self.log_line("打开浏览器窗口，请在弹出的窗口里扫码登录网易云…")
            self.login_hint.setText("在弹出的浏览器窗口里扫码并确认")

    def poll_qr(self):
        if self.session_state["uid"] or self._login_action is not None:
            return
        self._login_action = "poll"
        self.worker.submit("poll", lambda s: s.poll())

    def clear_account(self):
        self.session_state.update(uid=0, nickname="", playlist=None, playlists=[])
        self.account_label.setText("● 未登录")
        self.account_label.setStyleSheet("")
        self.logout_btn.setVisible(False)
        self.pl_list.clear()
        self.pl_list.setVisible(False)
        self.pl_preview.setVisible(False)
        self.pl_toggle.setChecked(False)
        self.pl_toggle.setText("我的歌单 ▾")
        self.update_upload_state()

    def on_target_change(self, *args):
        is_pl = self.rb_playlist.isChecked()
        self.set_playlist_visible(is_pl)
        if is_pl and self._last_target != "playlist":
            self._last_target = "playlist"
            self.pl_name.setText("未选择歌单")
            self.load_playlists()
        elif not is_pl:
            self._last_target = "avatar"
        self.update_upload_state()

    def update_upload_state(self):
        conv = self.session_state.get("converted")
        logged = bool(self.session_state.get("uid"))
        if self.rb_playlist.isChecked():
            pl = self.session_state.get("playlist") or {}
            ok_target = bool(pl.get("id"))
        else:
            ok_target = True
        btn = getattr(self, "upload_btn", None)
        if btn is None or getattr(self, "status", None) is None:
            return
        self.upload_btn.setEnabled(bool(conv and logged and ok_target))
        if self.rb_playlist.isChecked() and not ok_target:
            self.status.setText("先识别或选择一张歌单，再上传")
        elif self.status.text().startswith("先识别"):
            self.status.setText("")

    # ---------------- actions ----------------
    def pick_file(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "选择动图", "", "动图 (*.gif *.webp *.png *.apng *.jpg *.jpeg)")
        if not path:
            return
        self.load_file(path)

    def load_file(self, path):
        self.selected = path
        self.session_state["converted"] = None
        self.upload_btn.setEnabled(False)
        self.result_label.setText("")
        self.file_name.setText(os.path.basename(path))
        try:
            from PIL import Image
            im = Image.open(path)
            frames = getattr(im, "n_frames", 1)
            size_bytes = os.path.getsize(path)
            fmt = (im.format or "").lower()
            self.file_info.setText("%d × %d · %d 帧 · %.1f KB · %s" % (im.width, im.height, frames, size_bytes / 1024.0, fmt))
            if fmt == "webp":
                too_big = size_bytes > 5 * 1024 * 1024
                self.session_state["converted"] = {
                    "path": path, "bytes": size_bytes, "frames": frames,
                    "width": im.width, "height": im.height, "quality": 0,
                    "too_big": too_big, "direct": True,
                }
                self.open_dir_btn.setEnabled(True)
                self.save_as_btn.setEnabled(True)
                self.update_upload_state()
                self.convert_btn.setText("改成别的尺寸 / 压缩")
                if too_big:
                    body = ('<span style="color:#c81010">原文件 %.1f KB，超过 5MB 上传限制，请先点下面的按钮压缩</span>'
                            % (size_bytes / 1024.0))
                elif frames > 1:
                    body = ('<span style="color:#1c8a53">原文件模式：这张 WebP 会原样上传，不做任何重新编码</span><br>'
                            '<span style="color:#8c99ad">%d 帧 · %.1f KB · %s</span>'
                            % (frames, size_bytes / 1024.0, path))
                else:
                    body = ('<span style="color:#c81010">这是静态 WebP（只有 1 帧），上传后不会动</span><br>'
                            '<span style="color:#8c99ad">文件：%s</span>' % path)
                self.result_label.setText(body)
                self.log_line("原文件模式：%s（%d 帧，%.1f KB），可直接上传" % (os.path.basename(path), frames, size_bytes / 1024.0))
            else:
                self.convert_btn.setText("转换成动画 WebP")
                hint = "静态图，上传后不会动" if frames <= 1 else "转换后会自动压到 5MB 以内"
                self.result_label.setText('<span style="color:#8c99ad">%s，点「转换成动画 WebP」</span>' % hint)
        except Exception as e:
            self.file_info.setText("读取失败：%s" % e)
        self.set_thumb(path)
        if frames > 1:
            self.file_info.setText(self.file_info.text() + " · 动图预览中")
            self.worker.submit("frames", lambda s, p=path: netease.decode_frames(p))

    def play_frames(self, frames):
        self._frames = frames or []
        self._frame_idx = 0
        self._preview_token += 1
        if self._frames:
            self._tick(self._preview_token)

    def _tick(self, token):
        if token != self._preview_token or not self._frames:
            return
        data, delay = self._frames[self._frame_idx % len(self._frames)]
        self._frame_idx += 1
        pm = QPixmap()
        if pm.loadFromData(data) and not pm.isNull():
            self.thumb_img.setPixmap(pm.scaled(92, 92, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.thumb_img.setText("")
        QTimer.singleShot(max(20, delay), lambda: self._tick(token))

    def set_thumb(self, path_or_pixmap):
        pm = QPixmap()
        if isinstance(path_or_pixmap, QPixmap):
            pm = path_or_pixmap
        else:
            pm = QPixmap(path_or_pixmap)
        if not pm.isNull():
            self.thumb_img.setPixmap(pm.scaled(92, 92, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.thumb_img.setText("")

    def open_output_dir(self):
        conv = self.session_state.get("converted")
        if not conv:
            return
        import subprocess
        path = conv["path"]
        try:
            subprocess.Popen(['explorer', '/select,', os.path.normpath(path)])
        except Exception:
            try:
                os.startfile(os.path.dirname(path))
            except Exception as e:
                self.log_line("打开文件夹失败：%s" % e, True)

    def save_output_as(self):
        conv = self.session_state.get("converted")
        if not conv:
            return
        from PySide6.QtWidgets import QFileDialog
        import shutil
        src = conv["path"]
        default = os.path.join(os.path.expanduser("~"), os.path.basename(src))
        target, _ = QFileDialog.getSaveFileName(self, "另存为", default, "动画 WebP (*.webp)")
        if not target:
            return
        try:
            shutil.copyfile(src, target)
            self.log_line("已另存为 " + target)
            self.result_label.setText(self.result_label.text() + '<br><span style="color:#1c8a53">已保存到 ' + target + '</span>')
        except Exception as e:
            self.log_line("另存失败：%s" % e, True)

    def do_convert(self):
        if not getattr(self, "selected", None):
            self.log_line("先选一张动图", True)
            return
        size = self.size_box.currentData()
        quality = self.quality.value()
        square = self.square.isChecked()
        src = self.selected
        self.convert_btn.setEnabled(False)
        self.result_label.setText("正在转换…")
        self.worker.submit("convert", lambda s: netease.convert_gif(src, size, quality, square))

    def load_playlists(self):
        if not self.session_state["uid"]:
            self.log_line("还没登录，先扫码", True)
            return
        uid = self.session_state["uid"]
        self.worker.submit("playlists", lambda s: s.playlists(uid))

    def do_upload(self):
        conv = self.session_state["converted"]
        if not conv:
            self.log_line("先选一张图", True)
            return
        if conv.get("too_big"):
            self.log_line("原文件超过 5MB，先点「改成别的尺寸 / 压缩」", True)
            return
        kind = "avatar" if self.rb_avatar.isChecked() else "playlist"
        plid = ""
        if kind == "playlist":
            cur = (self.session_state.get("playlist") or {}).get("id")
            plid = str(cur or "")
            if not plid:
                self.log_line("先识别或选择一张歌单", True)
                return
        self.upload_btn.setEnabled(False)
        self.status.setText("上传中…")
        self.log_line("开始上传到" + ("头像" if kind == "avatar" else "歌单封面"))
        path = conv["path"]
        self.worker.submit("upload", lambda s: s.upload(path, kind, plid))

    # ---------------- results ----------------
    def on_result(self, tag, payload):
        if self.worker.isInterruptionRequested():
            return
        if tag in ("account", "qr", "poll", "qraccount", "logout", "browserlogin"):
            if tag != self._login_action:
                return
            self._login_action = None
            self.set_login_controls_enabled(True)
        if not payload.get("ok"):
            self.log_line("%s 失败：%s" % (tag, payload.get("error")), True)
            if tag == "qr":
                self.qr_label.setText("获取二维码失败\n检查网络后点刷新")
                self.login_hint.setText("可重新获取二维码，或在浏览器窗口扫码")
            elif tag in ("account", "qraccount", "browserlogin"):
                self.refresh_qr()
            elif tag == "poll":
                self.poll_timer.start()
            elif tag == "logout":
                self.login_hint.setText("退出登录失败，请重试")
            if tag == "upload":
                self.status.setText("失败")
                self.update_upload_state()
            if tag == "convert":
                self.convert_btn.setEnabled(True)
            return
        data = payload.get("data")

        if tag == "qr":
            pm = QPixmap()
            pm.loadFromData(data)
            self.qr_label.setPixmap(pm.scaled(250, 250, Qt.KeepAspectRatio, Qt.FastTransformation))
            self.login_hint.setText("用网易云音乐 App 右上角扫一扫")
            self.log_line("二维码已生成，等待扫码")
            self.poll_timer.start()
        elif tag == "poll":
            code = data
            if code != self._last_poll:
                self._last_poll = code
                if code == 802:
                    self.log_line("已扫码，等待手机点确认")
                elif code == 803:
                    self.log_line("手机已确认，正在取登录态")
                elif code == 800:
                    self.log_line("二维码过期，已自动刷新")
                elif code == 801:
                    self.log_line("等待扫码…")
            if code == 800:
                self.login_hint.setText("二维码已过期，正在刷新…")
                self.refresh_qr()
            elif code == 801:
                self.login_hint.setText("等待扫码…")
            elif code == 802:
                self.login_hint.setText("已扫码，请在手机上确认")
            elif code == 803:
                self.login_hint.setText("手机已确认，正在验证账号…")
                self.start_login_action("qraccount", lambda s: s.account())
            elif code == 804:
                self.qr_label.setText("网易云要求完成设备验证")
                self.login_hint.setText("点击下方按钮，在网易云官网窗口完成验证")
                self.log_line("网易云要求进一步验证，请在官网窗口完成", True)
            elif code == 805:
                self.qr_label.setText("网易云网页加载登录失败")
                self.login_hint.setText("请刷新二维码，或在网易云官网窗口登录")
                self.log_line("网易云网页登录加载失败", True)
            if code not in (800, 803, 804, 805):
                self.poll_timer.start()
        elif tag in ("account", "qraccount", "browserlogin"):
            account = data or {}
            uid = int(account.get("uid") or 0)
            if not uid:
                if tag != "account":
                    self.log_line("未读取到账号，请重新扫码", True)
                self.refresh_qr()
                return
            nickname = account.get("nickname") or ""
            self.session_state["uid"] = uid
            self.session_state["nickname"] = nickname
            self.account_label.setText("● " + (nickname or "已登录"))
            self.account_label.setStyleSheet("color:#1c8a53;")
            self.qr_label.setText("已登录")
            self.login_hint.setText("已登录：" + (nickname or str(uid)))
            self.logout_btn.setVisible(True)
            self.update_upload_state()
            self.load_playlists()
            if tag != "account":
                self.log_line("浏览器登录成功" if tag == "browserlogin" else "扫码登录成功")
        elif tag == "convert":
            self.convert_btn.setEnabled(True)
            self.session_state["converted"] = data
            frames = data["frames"]
            ok = frames > 1 and not data["too_big"]
            txt = ("已生成动画 WebP · %d × %d · %d 帧 · %.1f KB · 画质 %d"
                   % (data["width"], data["height"], frames, data["bytes"] / 1024.0, data["quality"]))
            if frames <= 1:
                txt += " （只有 1 帧，不会动）"
            if data["too_big"]:
                txt += " （仍超过 5MB，请调低尺寸/画质）"
            self.result_label.setText(('<span style="color:%s">%s</span><br><span style="color:#8c99ad">保存位置：%s</span>'
                                       % ("#1c8a53" if ok else "#c81010", txt, data["path"])))
            self.result_label.setToolTip(data["path"])
            self.open_dir_btn.setEnabled(True)
            self.save_as_btn.setEnabled(True)
            self.log_line(txt + " → " + data["path"])
            self.update_upload_state()
            if data.get("frames", 0) > 1:
                self.worker.submit("frames", lambda s, p=data["path"]: netease.decode_frames(p))
        elif tag == "logout":
            self.clear_account()
            self.login_hint.setText("已退出登录")
            self.log_line("已退出登录")
            self.refresh_qr()
        elif tag == "captcha":
            ok = bool((data or {}).get("ok"))
            self.sms_status.setText("验证码已发送，请查收短信" if ok else ("发送失败：" + str((data or {}).get("message") or (data or {}).get("code"))))
            self.log_line("发送验证码 " + ("成功" if ok else "失败"))
        elif tag == "phonelogin":
            uid = int(((data or {}).get("uid")) or 0)
            self.session_state["uid"] = uid
            self.session_state["nickname"] = ((data or {}).get("nickname")) or ""
            if uid:
                self.account_label.setText("● " + (self.session_state["nickname"] or "已登录"))
                self.account_label.setStyleSheet("color:#1c8a53;")
                self.login_hint.setText("已登录：" + (self.session_state["nickname"] or str(uid)))
                self.logout_btn.setVisible(True)
                self.sms_status.setText("登录成功")
                self.load_playlists()
                self.update_upload_state()
                self.poll_timer.stop()
                self.log_line("验证码登录成功")
            else:
                self.sms_status.setText("登录失败")
        elif tag == "frames":
            if data:
                self.play_frames(data)
                self.log_line("预览：已解码 %d 帧" % len(data))
        elif tag == "pldetail":
            self.show_playlist(data)
        elif tag == "playlists":
            items = [p for p in (data or []) if p.get("mine")]
            self.session_state["playlists"] = items
            self.pl_list.clear()
            for p in items:
                text = "%s（%d 首）" % (p["name"], p.get("count", 0))
                item = QListWidgetItem(text)
                cover = p.get("cover_bytes")
                if cover:
                    pm = QPixmap()
                    if pm.loadFromData(cover):
                        item.setIcon(QIcon(pm.scaled(30, 30, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)))
                item.setData(Qt.UserRole, {"id": p["id"], "name": p["name"], "count": p.get("count", 0), "cover": cover})
                self.pl_list.addItem(item)
            self.pl_toggle.setText("我的歌单（%d）▾" % len(items))
            if items and self.rb_playlist.isChecked():
                self.pl_toggle.setChecked(True)
                self.pl_list.setVisible(True)
            if items:
                self.log_line("读取到 %d 个自建歌单" % len(items))
                self.pl_list.setCurrentRow(0)
                self.show_playlist(self.pl_list.item(0).data(Qt.UserRole))
            else:
                self.log_line("没有找到可编辑的歌单", True)
            self.update_upload_state()
        elif tag == "upload":
            for line in (data.get("logs") or []):
                self.log_line(line)
            if data.get("ok"):
                self.status.setText("成功：动画在线上保住了 🎉")
                self.log_line("完成：动画帧数=%s" % data.get("frames"))
            else:
                self.status.setText("失败，看日志")
            self.update_upload_state()


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setApplicationName("网易云动态头像")
    app.setStyleSheet(QSS)
    win = App()
    win.show()
    pick = None
    for a in sys.argv:
        if a.startswith("--pick="):
            pick = a.split("=", 1)[1]
    if pick:
        QTimer.singleShot(2500, lambda: win.load_file(pick))
    if "--demo" in sys.argv:
        def _demo():
            win.rb_playlist.setChecked(True)
            win.on_result("playlists", {"ok": True, "data": [
                {"id": 9372714996, "name": "好听funk", "count": 123, "mine": True, "cover_bytes": None},
                {"id": 9216231859, "name": "中文歌", "count": 65, "mine": True, "cover_bytes": None},
                {"id": 3143833470, "name": "G狗的全面", "count": 13, "mine": True, "cover_bytes": None},
                {"id": 1, "name": "纯音乐", "count": 14, "mine": True, "cover_bytes": None},
                {"id": 2, "name": "Minecraft经典歌曲", "count": 14, "mine": True, "cover_bytes": None},
            ]})
            win.pl_toggle.setChecked(True)
        QTimer.singleShot(3500, _demo)
    for a in sys.argv:
        if a.startswith("--playlist="):
            pid = a.split("=", 1)[1]
            def _lookup(pid=pid):
                win.rb_playlist.setChecked(True)
                win.pl_input.setText(pid)
                win.lookup_playlist()
            QTimer.singleShot(3500, _lookup)

    shot = None
    delay = 20000
    for a in sys.argv:
        if a.startswith("--shot="):
            shot = a.split("=", 1)[1]
        if a.startswith("--shot-delay="):
            delay = int(a.split("=", 1)[1])
    if shot:
        def grab():
            win.grab().save(shot)
            app.quit()
        QTimer.singleShot(delay, grab)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
