"""The single-window, offline time workbench."""
from __future__ import annotations

import math
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

from PySide6.QtCore import QDate, Qt, QTimer, QTime, QTimeZone
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QAction
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QFrame, QHBoxLayout,
    QVBoxLayout, QFormLayout, QGridLayout, QStackedWidget, QScrollArea,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QDialog,
    QDialogButtonBox, QLineEdit, QTimeEdit, QDateEdit, QComboBox, QCheckBox,
    QSpinBox, QMessageBox, QListWidget, QMenu, QSystemTrayIcon,
)

from .engine import Engine, Alarm, Timer
from .store import Store, defaults
from .theme import stylesheet
from .platform import set_autostart, autostart_enabled


def asset(name):
    return Path(__file__).resolve().parent / 'assets' / name


def local_now():
    try:
        zone = bytes(QTimeZone.systemTimeZone().id()).decode()
        return datetime.now(ZoneInfo(zone))
    except (ValueError, KeyError):
        return datetime.now().astimezone()


def duration(value):
    value = max(0, math.ceil(value))
    hours, rest = divmod(value, 3600)
    minutes, seconds = divmod(rest, 60)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d}'


def clock_icon():
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor('#65518E'))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 16, 16)
    painter.setPen(QColor('#FFFFFF'))
    painter.drawEllipse(13, 13, 38, 38)
    painter.drawLine(32, 32, 32, 20)
    painter.drawLine(32, 32, 43, 38)
    painter.end()
    return QIcon(pixmap)


class Illustration(QLabel):
    def __init__(self):
        super().__init__()
        self.original = QPixmap(str(asset('mascot.png')))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(120, 180)
        self.setAccessibleName('GPT companion illustration')

    def resizeEvent(self, event):
        if not self.original.isNull():
            self.setPixmap(self.original.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
        super().resizeEvent(event)


class AlarmDialog(QDialog):
    def __init__(self, window, alarm=None):
        super().__init__(window)
        self.w = window
        t = window.t
        self.setWindowTitle(t('编辑闹钟' if alarm else '新增闹钟', 'Edit alarm' if alarm else 'New alarm'))
        self.resize(440, 390)
        form = QFormLayout(self)
        self.name = QLineEdit(alarm.name if alarm else '')
        self.name.setMaxLength(80)
        self.at = QTimeEdit(QTime.fromString(alarm.at, 'HH:mm') if alarm else QTime.currentTime().addSecs(60))
        self.at.setDisplayFormat('HH:mm')
        self.repeat = QComboBox()
        self.repeat.addItems([t('仅一次', 'Once'), t('按星期重复', 'Weekly')])
        self.repeat.setCurrentIndex(1 if alarm and alarm.weekdays and not alarm.date else 0)
        self.day = QDateEdit(QDate.fromString(alarm.date, 'yyyy-MM-dd') if alarm and alarm.date else QDate.currentDate())
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat('yyyy-MM-dd')
        form.addRow(t('名称', 'Name'), self.name)
        form.addRow(t('时间', 'Time'), self.at)
        form.addRow(t('重复', 'Repeat'), self.repeat)
        form.addRow(t('日期', 'Date'), self.day)
        days_widget = QWidget()
        days_layout = QHBoxLayout(days_widget)
        days_layout.setContentsMargins(0, 0, 0, 0)
        self.days = []
        for i, names in enumerate(zip(['一', '二', '三', '四', '五', '六', '日'], ['M', 'T', 'W', 'T', 'F', 'S', 'S'])):
            check = QCheckBox(t(*names))
            check.setAccessibleName(t(f'星期{names[0]}', ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][i]))
            check.setChecked(i in (alarm.weekdays if alarm else [0, 1, 2, 3, 4]))
            self.days.append(check)
            days_layout.addWidget(check)
        form.addRow(t('星期', 'Days'), days_widget)
        self.repeat.currentIndexChanged.connect(lambda i: (self.day.setEnabled(i == 0), days_widget.setEnabled(i == 1)))
        self.day.setEnabled(self.repeat.currentIndex() == 0)
        days_widget.setEnabled(self.repeat.currentIndex() == 1)
        self.error = QLabel()
        self.error.setWordWrap(True)
        form.addRow(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.id = alarm.id if alarm else uuid.uuid4().hex

    def validate(self):
        t = self.w.t
        if self.repeat.currentIndex() and not any(c.isChecked() for c in self.days):
            self.error.setText(t('请至少选择一天。', 'Select at least one weekday.'))
            return
        if not self.repeat.currentIndex():
            candidate = datetime.combine(self.day.date().toPython(), self.at.time().toPython(), local_now().tzinfo)
            if candidate.timestamp() <= local_now().timestamp():
                self.error.setText(t('请选择将来的日期和时间。', 'Choose a future date and time.'))
                return
        self.accept()

    def value(self):
        return Alarm(self.id, self.name.text().strip() or self.w.t('闹钟', 'Alarm'),
                     self.at.time().toString('HH:mm'),
                     date=self.day.date().toString('yyyy-MM-dd') if not self.repeat.currentIndex() else '',
                     weekdays=[i for i, check in enumerate(self.days) if check.isChecked()] if self.repeat.currentIndex() else [])


class AlertDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.w = window
        self.events = []
        self.setWindowTitle(window.t('时间提醒', 'Time reminder'))
        self.resize(480, 320)
        layout = QVBoxLayout(self)
        self.list = QListWidget()
        layout.addWidget(self.list)
        hint = QLabel(window.t('一次处理所有到期提醒；静音不会改变系统音量。', 'Handle due reminders together. Muting never changes system volume.'))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        row = QHBoxLayout()
        for title, callback in [(window.t('闹钟贪睡 5 分钟', 'Snooze alarms 5 min'), self.snooze),
                                (window.t('停止声音', 'Mute'), window.stop_sound),
                                (window.t('全部已知晓', 'Dismiss all'), self.accept)]:
            button = QPushButton(title)
            button.clicked.connect(callback)
            row.addWidget(button)
        layout.addLayout(row)

    def add(self, event):
        self.events.append(event)
        self.list.addItem(self.w.event_text(event))

    def snooze(self):
        for event in self.events:
            if event['kind'] == 'alarm':
                self.w.engine.snooze(event['id'])
        self.accept()

    def done(self, result):
        self.w.stop_sound()
        self.w.alert = None
        super().done(result)


class MainWindow(QMainWindow):
    def __init__(self, store=None, testing=False):
        super().__init__()
        self.store = store or Store()
        self.testing = testing
        self.engine = Engine(wall=local_now)
        self.engine.restore(self.store.state)
        if self.engine.recovered_invalid:
            self.store.notice('corrupt')
        self.alert = None
        self.exiting = False
        self.silent = False
        self.setWindowIcon(clock_icon())
        self.tray = None
        self.navigation_index = 0
        self.make_ui()
        self.restore_geometry()
        self.make_tray()
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self.tick)
        self.tick_timer.start(250)
        self.checkpoint = QTimer(self)
        self.checkpoint.timeout.connect(self.save)
        self.checkpoint.start(15000)
        self.tick()

    def t(self, chinese, english):
        return chinese if self.store.settings['language'] == 'zh-CN' else english

    def button(self, title, callback, primary=False):
        widget = QPushButton(title)
        if primary:
            widget.setObjectName('primary')
        widget.clicked.connect(callback)
        return widget

    def label(self, value='', name=None):
        widget = QLabel(value)
        widget.setTextFormat(Qt.TextFormat.PlainText)
        if name:
            widget.setObjectName(name)
        widget.setWordWrap(True)
        return widget

    def page(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(18)
        layout.addWidget(self.label(title, 'heading'))
        layout.addWidget(self.label(subtitle, 'subtle'))
        return page, layout

    def table(self, headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setMinimumHeight(180)
        return table

    def make_ui(self):
        t = self.t
        self.setWindowTitle(t('桌面时钟 · 时间工作台', 'Desktop Clock · Time workbench'))
        root = QWidget()
        root.setObjectName('root')
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 20, 0)
        outer.setSpacing(24)
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(176)
        navigation = QVBoxLayout(sidebar)
        navigation.setContentsMargins(18, 28, 18, 20)
        navigation.setSpacing(12)
        navigation.addWidget(self.label(t('时序', 'Daylight'), 'brand'))
        navigation.addWidget(self.label('Desktop Clock 1.1', 'subtle'))
        navigation.addSpacing(24)
        self.nav_buttons = []
        names = [t('总览', 'Overview'), t('闹钟', 'Alarms'), t('计时工具', 'Timers'),
                 t('专注', 'Focus'), t('世界时钟', 'World clocks'), t('设置', 'Settings')]
        for index, name in enumerate(names):
            button = self.button(name, lambda checked=False, i=index: self.navigate(i))
            button.setCheckable(True)
            self.nav_buttons.append(button)
            navigation.addWidget(button)
        navigation.addStretch()
        navigation.addWidget(self.label(t('离线运行\n时间留给重要的事', 'Offline by design\nTime for what matters'), 'subtle'))
        outer.addWidget(sidebar)
        self.stack = QStackedWidget()
        for factory in (self.overview_page, self.alarm_page, self.timer_page, self.focus_page, self.world_page, self.settings_page):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(factory())
            self.stack.addWidget(scroll)
        outer.addWidget(self.stack, 1)
        self.mascot_panel = QFrame()
        self.mascot_panel.setObjectName('mascotPanel')
        self.mascot_panel.setFixedWidth(272)
        mascot_layout = QVBoxLayout(self.mascot_panel)
        mascot_layout.setContentsMargins(14, 20, 14, 14)
        mascot_layout.addWidget(self.label(t('GPT 娘', 'GPT companion'), 'mascotName'))
        self.bubble = self.label('', 'bubble')
        mascot_layout.addWidget(self.bubble)
        mascot_layout.addWidget(Illustration(), 1)
        outer.addWidget(self.mascot_panel)
        previous = self.takeCentralWidget()
        self.setCentralWidget(root)
        if previous:
            previous.deleteLater()
        self.navigate(self.navigation_index)
        self.apply_theme()
        self.update_rows()
        self.update_statistics()
        self.update_notice()

    def navigate(self, index):
        self.navigation_index = index
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)

    def overview_page(self):
        t = self.t
        page, layout = self.page(t('把时间，留在眼前', 'Make room for your time'),
                                 t('今天的节奏，从这里开始。', 'Your day, at a glance.'))
        self.clock_label = self.label('', 'clock')
        self.date_label = self.label('', 'subtle')
        layout.addWidget(self.clock_label)
        layout.addWidget(self.date_label)
        self.summary = self.label()
        layout.addWidget(self.summary)
        actions = QHBoxLayout()
        actions.addWidget(self.button(t('新增闹钟', 'New alarm'), self.add_alarm, True))
        actions.addWidget(self.button(t('开始计时', 'New timer'), self.add_timer))
        actions.addWidget(self.button(t('进入专注', 'Focus'), lambda: self.navigate(3)))
        layout.addLayout(actions)
        layout.addSpacing(20)
        self.today_stats = self.label()
        layout.addWidget(self.today_stats)
        layout.addWidget(self.label(t('接下来的时间', 'Coming up'), 'heading'))
        self.agenda = self.label()
        layout.addWidget(self.agenda)
        layout.addWidget(self.label(t('从一个小目标开始：添加提醒，或进入专注页面开始一轮专注。',
                                      'Start small: add a reminder, or open Focus to begin one session.'), 'subtle'))
        self.notice_label = self.label('', 'notice')
        layout.addWidget(self.notice_label)
        layout.addStretch()
        layout.addWidget(self.label(t('关闭窗口后隐藏至托盘；托盘中“退出”将停止所有提醒。',
                                      'Closing hides to tray. Exit from the tray stops all reminders.'), 'subtle'))
        return page

    def alarm_page(self):
        t = self.t
        page, layout = self.page(t('闹钟', 'Alarms'), t('一次或每周重复。系统睡眠时不会主动唤醒电脑。',
                                                   'One-time or weekly. This app does not wake a sleeping PC.'))
        row = QHBoxLayout()
        for title, callback in [(t('新增', 'Add'), self.add_alarm), (t('编辑', 'Edit'), self.edit_alarm),
                                (t('启用 / 停用', 'Enable / disable'), self.toggle_alarm), (t('删除', 'Delete'), self.delete_alarm),
                                (t('试听', 'Preview sound'), self.preview_sound)]:
            row.addWidget(self.button(title, callback))
        layout.addLayout(row)
        self.alarm_table = self.table([t('名称', 'Name'), t('时间', 'Time'), t('日期 / 星期', 'Date / days'), t('状态', 'State')])
        self.alarm_table.doubleClicked.connect(self.edit_alarm)
        layout.addWidget(self.alarm_table)
        return page

    def timer_page(self):
        t = self.t
        page, layout = self.page(t('计时工具', 'Timers & stopwatch'), t('倒计时包含睡眠时间，退出后恢复为暂停。',
                                                                      'Timers include sleep; restarting restores them paused.'))
        row = QHBoxLayout()
        for title, callback in [(t('新增计时', 'New timer'), self.add_timer), (t('开始 / 暂停', 'Start / pause'), self.toggle_timer),
                                (t('重置', 'Reset'), self.reset_timer), (t('删除', 'Delete'), self.delete_timer)]:
            row.addWidget(self.button(title, callback))
        layout.addLayout(row)
        self.timer_table = self.table([t('名称', 'Name'), t('剩余时间', 'Remaining'), t('状态', 'State')])
        layout.addWidget(self.timer_table, 2)
        layout.addWidget(self.label(t('秒表', 'Stopwatch'), 'heading'))
        self.stopwatch_label = self.label('00:00:00', 'clock')
        layout.addWidget(self.stopwatch_label)
        row = QHBoxLayout()
        row.addWidget(self.button(t('开始 / 暂停', 'Start / pause'), self.engine.toggle_stopwatch))
        row.addWidget(self.button(t('记一圈', 'Lap'), self.lap))
        row.addWidget(self.button(t('重置秒表', 'Reset stopwatch'), self.reset_stopwatch))
        layout.addLayout(row)
        self.lap_list = QListWidget()
        self.lap_list.setMaximumHeight(100)
        layout.addWidget(self.lap_list)
        return page

    def focus_page(self):
        t = self.t
        page, layout = self.page(t('专注一件事', 'One thing at a time'),
                                 t('25 分钟专注，5 分钟休息。下一阶段由你开启。', '25 minutes of focus, 5 of rest. Start each phase when ready.'))
        self.focus_phase = self.label('', 'heading')
        self.focus_time = self.label('', 'clock')
        layout.addWidget(self.focus_phase)
        layout.addWidget(self.focus_time)
        row = QHBoxLayout()
        row.addWidget(self.button(t('开始 / 继续', 'Start / continue'), self.start_focus, True))
        row.addWidget(self.button(t('暂停', 'Pause'), self.pause_focus))
        row.addWidget(self.button(t('重置阶段', 'Reset phase'), self.reset_focus))
        layout.addLayout(row)
        row = QHBoxLayout()
        self.focus_spins = []
        f = self.engine.focus
        for name, value in [(t('专注', 'Focus'), f.work_minutes), (t('短休息', 'Short break'), f.short_minutes), (t('长休息', 'Long break'), f.long_minutes)]:
            row.addWidget(self.label(name))
            spin = QSpinBox()
            spin.setRange(1, 180)
            spin.setSuffix(t(' 分', ' min'))
            spin.setValue(value)
            self.focus_spins.append(spin)
            row.addWidget(spin)
        row.addWidget(self.button(t('应用', 'Apply'), self.apply_focus))
        layout.addLayout(row)
        layout.addWidget(self.label(t('每完成 4 轮提供长休息；跨睡眠的专注阶段记为中断，不计入完成统计。',
                                      'A long break after 4 rounds. Focus interrupted by sleep is not credited.'), 'subtle'))
        self.stats_table = self.table([t('日期', 'Date'), t('完成次数', 'Sessions'), t('专注分钟', 'Minutes')])
        layout.addWidget(self.stats_table)
        return page

    def world_page(self):
        t = self.t
        page, layout = self.page(t('世界时钟', 'World clocks'), t('离线时区数据，自动处理夏令时。最多 8 个时区。',
                                                             'Offline time zone data with DST. Up to 8 time zones.'))
        row = QHBoxLayout()
        row.addWidget(self.button(t('添加时区', 'Add time zone'), self.add_zone, True))
        row.addWidget(self.button(t('移除所选', 'Remove selected'), self.remove_zone))
        layout.addLayout(row)
        self.world_table = self.table([t('时区', 'Time zone'), t('日期与时间', 'Date & time'), t('相对本地', 'From local')])
        layout.addWidget(self.world_table)
        return page

    def settings_page(self):
        t = self.t
        page, layout = self.page(t('你的时间，你的方式', 'Make it yours'), t('所有设置仅保存在这台电脑上。', 'All settings stay on this computer.'))
        form = QFormLayout()
        language = QComboBox()
        language.addItems(['中文', 'English'])
        language.setCurrentIndex(0 if self.store.settings['language'] == 'zh-CN' else 1)
        language.currentIndexChanged.connect(lambda i: self.change('language', 'zh-CN' if i == 0 else 'en', rebuild=True))
        form.addRow(t('语言', 'Language'), language)
        theme = QComboBox()
        theme.addItems([t('跟随系统', 'System'), t('浅色', 'Light'), t('深色', 'Dark')])
        theme.setCurrentIndex(['system', 'light', 'dark'].index(self.store.settings['theme']))
        theme.currentIndexChanged.connect(lambda i: self.change('theme', ['system', 'light', 'dark'][i]))
        form.addRow(t('主题', 'Theme'), theme)
        hours = QComboBox()
        hours.addItems([t('24 小时制', '24-hour'), t('12 小时制', '12-hour')])
        hours.setCurrentIndex(1 if self.store.settings['time_format'] == '12h' else 0)
        hours.currentIndexChanged.connect(lambda i: self.change('time_format', '12h' if i else '24h'))
        form.addRow(t('时间格式', 'Time format'), hours)
        font = QSpinBox()
        font.setRange(24, 80)
        font.setValue(self.store.settings['font_size'])
        font.valueChanged.connect(lambda value: self.change('font_size', value))
        form.addRow(t('时钟字号', 'Clock font size'), font)
        for key, title in [('show_seconds', t('显示秒数', 'Show seconds')), ('show_date', t('显示日期', 'Show date')),
                           ('mascot', t('显示 GPT 娘', 'Show companion')), ('always_on_top', t('窗口置顶', 'Always on top')),
                           ('sound', t('提醒声音', 'Reminder sound'))]:
            box = QCheckBox(title)
            box.setChecked(self.store.settings[key])
            box.toggled.connect(lambda checked, k=key: self.change(k, checked))
            form.addRow(box)
        startup = QCheckBox(t('登录 Windows 时启动', 'Start when signing in to Windows'))
        startup.setChecked(autostart_enabled())
        startup.toggled.connect(lambda checked: self.toggle_startup(startup, checked))
        form.addRow(startup)
        layout.addLayout(form)
        layout.addWidget(self.label(t('开机启动绑定当前 EXE 路径。移动程序后请关闭再开启此选项。',
                                      'Autostart uses this EXE path. Toggle it again after moving the app.'), 'subtle'))
        row = QHBoxLayout()
        row.addWidget(self.button(t('试听声音', 'Preview sound'), self.preview_sound))
        row.addWidget(self.button(t('恢复界面默认设置', 'Reset appearance'), self.reset_settings))
        row.addWidget(self.button(t('退出程序', 'Exit application'), self.exit_app))
        layout.addLayout(row)
        layout.addWidget(self.label(t('完全离线 · 无遥测 · 无自动更新\n退出后不再提醒；无需管理员权限。',
                                      'Offline · No telemetry · No automatic updates\nReminders stop on exit. No admin rights needed.'), 'subtle'))
        layout.addStretch()
        return page

    def restore_geometry(self):
        screen = QApplication.primaryScreen().availableGeometry()
        saved = self.store.settings['window']
        self.resize(min(saved['width'], screen.width() - 32), min(saved['height'], screen.height() - 32))
        self.setMinimumSize(min(900, screen.width() - 32), min(600, screen.height() - 32))
        x, y = saved.get('x'), saved.get('y')
        if x is not None and y is not None:
            self.move(x, y)
        else:
            self.move(screen.center() - self.rect().center())
        self.keep_visible()

    def keep_visible(self):
        screens = QApplication.screens()
        geometry = self.frameGeometry()
        for screen in screens:
            overlap = screen.availableGeometry().intersected(geometry)
            if overlap.width() >= 100 and overlap.height() >= 100:
                return
        area = QApplication.primaryScreen().availableGeometry()
        self.resize(min(self.width(), area.width() - 24), min(self.height(), area.height() - 24))
        self.move(area.center() - self.rect().center())

    def resizeEvent(self, event):
        if hasattr(self, 'mascot_panel'):
            self.mascot_panel.setVisible(self.store.settings['mascot'] and self.width() >= 1100)
        super().resizeEvent(event)

    def apply_theme(self):
        from PySide6.QtGui import QGuiApplication
        mode = self.store.settings['theme']
        dark = mode == 'dark' or (mode == 'system' and QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark)
        self.setStyleSheet(stylesheet(dark))
        self.clock_label.setStyleSheet(f'font-size: {self.store.settings["font_size"]}px;')
        self.mascot_panel.setVisible(self.store.settings['mascot'] and self.width() >= 1100)
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.store.settings['always_on_top'])
        if visible:
            self.show()

    def change(self, key, value, rebuild=False):
        self.store.settings[key] = value
        if rebuild:
            self.make_ui()
            self.make_tray()
        else:
            self.apply_theme()
        self.save()
        self.tick()

    def reset_settings(self):
        zones = self.store.settings['zones']
        self.store.settings = defaults()
        self.store.settings['zones'] = zones
        self.make_ui()
        self.make_tray()
        self.save()

    def toggle_startup(self, box, checked):
        try:
            set_autostart(checked)
        except (OSError, ValueError):
            box.blockSignals(True)
            box.setChecked(False)
            box.blockSignals(False)
            self.inform(self.t('无法修改开机启动。请使用发布版，并检查文件夹权限。', 'Could not change autostart. Use the packaged version and check folder permissions.'))

    def inform(self, message):
        QMessageBox.information(self, self.t('提示', 'Information'), message)

    def selected(self, table):
        row = table.currentRow()
        item = table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def add_alarm(self):
        if len(self.engine.alarms) >= 100:
            self.inform(self.t('最多保存 100 个闹钟。', 'Up to 100 alarms.'))
            return
        dialog = AlarmDialog(self)
        if dialog.exec():
            self.engine.alarms.append(dialog.value())
            self.save()
            self.update_rows()

    def edit_alarm(self, *_):
        selected = self.selected(self.alarm_table)
        alarm = next((a for a in self.engine.alarms if a.id == selected), None)
        if alarm:
            dialog = AlarmDialog(self, alarm)
            if dialog.exec():
                replacement = dialog.value()
                replacement.enabled = alarm.enabled
                replacement.last_fired = alarm.last_fired
                self.engine.alarms[self.engine.alarms.index(alarm)] = replacement
                self.save()
                self.update_rows()

    def toggle_alarm(self):
        selected = self.selected(self.alarm_table)
        for alarm in self.engine.alarms:
            if alarm.id == selected:
                alarm.enabled = not alarm.enabled
                self.engine.snoozes.pop(alarm.id, None)
        self.save()
        self.update_rows()

    def delete_alarm(self):
        selected = self.selected(self.alarm_table)
        self.engine.alarms = [a for a in self.engine.alarms if a.id != selected]
        self.engine.snoozes.pop(selected, None)
        self.save()
        self.update_rows()

    def add_timer(self):
        if len(self.engine.timers) >= 100:
            self.inform(self.t('最多保存 100 个计时器。', 'Up to 100 timers.'))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t('新增倒计时', 'New timer'))
        form = QFormLayout(dialog)
        name = QLineEdit()
        name.setMaxLength(80)
        form.addRow(self.t('名称', 'Name'), name)
        values = []
        for title, maximum, initial in [(self.t('小时', 'Hours'), 99, 0), (self.t('分钟', 'Minutes'), 59, 5), (self.t('秒', 'Seconds'), 59, 0)]:
            spin = QSpinBox()
            spin.setRange(0, maximum)
            spin.setValue(initial)
            form.addRow(title, spin)
            values.append(spin)
        presets = QHBoxLayout()
        for minutes in (5, 15, 25, 60):
            presets.addWidget(self.button(f'{minutes} min', lambda checked=False, m=minutes: [s.setValue(v) for s, v in zip(values, (m // 60, m % 60, 0))]))
        form.addRow(presets)
        error = QLabel()
        form.addRow(error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        def accept():
            if any(v.value() for v in values):
                dialog.accept()
            else:
                error.setText(self.t('时长至少 1 秒。', 'Duration must be at least 1 second.'))
        buttons.accepted.connect(accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            seconds = values[0].value() * 3600 + values[1].value() * 60 + values[2].value()
            self.engine.timers.append(Timer(uuid.uuid4().hex, name.text().strip() or self.t('倒计时', 'Timer'), seconds))
            self.save()
            self.update_rows()

    def toggle_timer(self):
        selected = self.selected(self.timer_table)
        timer = next((x for x in self.engine.timers if x.id == selected), None)
        if timer:
            (self.engine.pause_timer if timer.running else self.engine.start_timer)(selected)
            self.save()

    def reset_timer(self):
        selected = self.selected(self.timer_table)
        if selected:
            self.engine.reset_timer(selected)
            self.save()

    def delete_timer(self):
        selected = self.selected(self.timer_table)
        self.engine.timers = [x for x in self.engine.timers if x.id != selected]
        self.save()
        self.update_rows()

    def lap(self):
        if self.engine.stopwatch_running:
            self.engine.laps.append(self.engine.stopwatch_value())
            self.lap_list.addItem(f'{len(self.engine.laps):02d}     {duration(self.engine.laps[-1])}')

    def reset_stopwatch(self):
        self.engine.stopwatch_running = False
        self.engine.stopwatch_elapsed = 0
        self.engine.laps.clear()
        self.lap_list.clear()

    def start_focus(self):
        self.engine.start_focus()
        self.save()

    def pause_focus(self):
        self.engine.pause_focus()
        self.save()

    def reset_focus(self):
        self.engine.reset_focus()
        self.save()

    def apply_focus(self):
        self.engine.pause_focus()
        f = self.engine.focus
        f.work_minutes, f.short_minutes, f.long_minutes = [spin.value() for spin in self.focus_spins]
        self.engine.reset_focus()
        self.save()

    def add_zone(self):
        if len(self.store.settings['zones']) >= 8:
            self.inform(self.t('最多添加 8 个时区。', 'Up to 8 time zones.'))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t('添加时区', 'Add time zone'))
        form = QFormLayout(dialog)
        combo = QComboBox()
        combo.setEditable(True)
        combo.addItems(sorted(available_timezones()))
        combo.setCurrentText('Asia/Shanghai')
        form.addRow(self.t('搜索 IANA 时区', 'Search IANA time zone'), combo)
        error = QLabel()
        form.addRow(error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        def accept():
            if combo.currentText() not in available_timezones():
                error.setText(self.t('请选择有效时区。', 'Choose a valid time zone.'))
            elif combo.currentText() in self.store.settings['zones']:
                error.setText(self.t('此时区已添加。', 'Time zone already added.'))
            else:
                dialog.accept()
        buttons.accepted.connect(accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            self.store.settings['zones'].append(combo.currentText())
            self.save()
            self.update_rows()

    def remove_zone(self):
        selected = self.selected(self.world_table)
        if selected and selected in self.store.settings['zones']:
            self.store.settings['zones'].remove(selected)
            self.save()
            self.update_rows()

    def fill(self, table, rows):
        selected = self.selected(table)
        table.setRowCount(len(rows))
        for row, (identifier, values) in enumerate(rows):
            for col, text in enumerate(values):
                item = QTableWidgetItem(str(text))
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, identifier)
                table.setItem(row, col, item)
            if identifier == selected:
                table.selectRow(row)

    def update_rows(self):
        t = self.t
        days = ['一', '二', '三', '四', '五', '六', '日'] if self.store.settings['language'] == 'zh-CN' else ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        self.fill(self.alarm_table, [(a.id, [a.name, a.at, a.date or ' '.join(days[i] for i in a.weekdays),
                                           t('启用', 'Enabled') if a.enabled else t('停用', 'Disabled')]) for a in self.engine.alarms])
        self.fill(self.timer_table, [(x.id, [x.name, duration(x.remaining), t('运行中', 'Running') if x.running else t('暂停 / 已到期', 'Paused / finished')]) for x in self.engine.timers])
        now = local_now()
        rows = [('local', [t('本地', 'Local'), now.strftime('%Y-%m-%d %H:%M:%S'), '—'])]
        for zone in self.store.settings['zones']:
            when = now.astimezone(ZoneInfo(zone))
            difference = (when.utcoffset() - now.utcoffset()).total_seconds() / 3600
            rows.append((zone, [zone, when.strftime('%Y-%m-%d %H:%M:%S'), f'{difference:+g} h']))
        self.fill(self.world_table, rows)

    def update_statistics(self):
        today = local_now().date().isoformat()
        rows = self.store.statistics(today)
        self.fill(self.stats_table, [(day, [day, count, round(seconds / 60, 1)]) for day, count, seconds in rows])
        _, count, seconds = rows[-1]
        self.today_stats.setText(self.t(f'今日已完成 {count} 次专注，共 {seconds // 60} 分钟。',
                                       f'Today: {count} focus sessions, {seconds // 60} minutes.'))

    def update_notice(self):
        messages = {
            'storage': self.t('无法保存部分数据。请检查数据文件夹权限；当前仍可使用。', 'Some data could not be saved. Check data folder permissions; you can continue using the app.'),
            'corrupt': self.t('部分配置无效，已恢复可用的默认值。', 'Some saved data was invalid; usable defaults were restored.'),
            'migrated': self.t('旧版配置已迁移，并保留了一份备份。', 'Previous settings were migrated and a backup was preserved.'),
        }
        self.notice_label.setText('\n'.join(messages[c] for c in self.store.notices if c in messages))
        self.notice_label.setVisible(bool(self.notice_label.text()))

    def event_text(self, event):
        names = {
            'alarm': self.t('闹钟', 'Alarm'), 'timer': self.t('倒计时结束', 'Timer finished'),
            'missed': self.t('错过的提醒', 'Missed reminder'), 'focus_complete': self.t('专注完成', 'Focus completed'),
            'focus_interrupted': self.t('阶段已到期，睡眠中断未计入专注', 'Phase finished; sleep interruption not credited'),
            'break_complete': self.t('休息结束', 'Break finished'),
        }
        name = event.get('name', '') if event['kind'] in ('alarm', 'timer', 'missed') else ''
        return f"{names[event['kind']]}  {name}".strip()

    def start_sound(self):
        if self.silent or not self.store.settings['sound']:
            return
        try:
            import winsound
            winsound.PlaySound(str(asset('reminder.wav')), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
        except (ImportError, RuntimeError):
            QApplication.beep()

    def stop_sound(self):
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except (ImportError, RuntimeError):
            pass

    def preview_sound(self):
        self.start_sound()
        QTimer.singleShot(2000, self.stop_sound)

    def tick(self):
        events = self.engine.poll()
        for event in events:
            if event['kind'] == 'focus_complete':
                self.store.record_focus(event['id'], event['day'], event['seconds'])
        if events:
            self.save()
            self.update_statistics()
            if not self.testing:
                if self.alert is None:
                    self.alert = AlertDialog(self)
                for event in events:
                    self.alert.add(event)
                self.alert.show()
                self.alert.raise_()
                if any(e['kind'] != 'missed' for e in events):
                    self.start_sound()
                if self.tray:
                    self.tray.showMessage(self.t('时间提醒', 'Time reminder'), self.t('有到期提醒，请打开工作台查看。', 'Reminders are due. Open the workbench to review.'))
        now = local_now()
        fmt = '%H:%M' if self.store.settings['time_format'] == '24h' else '%I:%M'
        if self.store.settings['show_seconds']:
            fmt += ':%S'
        if self.store.settings['time_format'] == '12h':
            fmt += ' %p'
        self.clock_label.setText(now.strftime(fmt))
        self.date_label.setText(now.strftime('%Y-%m-%d') + '   ' + self.t(['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'][now.weekday()], now.strftime('%A')))
        self.date_label.setVisible(self.store.settings['show_date'])
        f = self.engine.focus
        phase = {'work': self.t('专注', 'Focus'), 'short': self.t('短休息', 'Short break'), 'long': self.t('长休息', 'Long break')}[f.phase]
        self.focus_phase.setText(phase + self.t(f' · 已完成 {f.completed} 轮', f' · {f.completed} rounds completed'))
        self.focus_time.setText(duration(f.remaining))
        self.stopwatch_label.setText(duration(self.engine.stopwatch_value()))
        if not hasattr(self, 'last_second') or self.last_second != now.replace(microsecond=0):
            self.last_second = now.replace(microsecond=0)
            self.update_rows()
        if getattr(self, 'statistics_day', None) != now.date():
            self.statistics_day = now.date()
            self.update_statistics()
        active_count = sum(timer.running for timer in self.engine.timers)
        alarm_count = sum(alarm.enabled for alarm in self.engine.alarms)
        upcoming = self.next_alarm_label(now)
        self.summary.setText(self.t(f'{alarm_count} 个启用的闹钟　{active_count} 个正在计时\n下一条：{upcoming}',
                                    f'{alarm_count} enabled alarms   {active_count} running timers\nNext: {upcoming}'))
        entries = [f'{a.at}   {a.name}' for a in self.engine.alarms if a.enabled][:4]
        entries.extend(f'{duration(timer.remaining)}   {timer.name}' for timer in self.engine.timers if timer.running)
        self.agenda.setText('\n'.join(entries[:6]) or self.t('暂无安排。点击“新增闹钟”设置第一条提醒。', 'No reminders yet. Choose New alarm to schedule your first one.'))
        if f.running:
            message = self.t('专注时，让我替你留意时间。', 'Stay with your work. I’ll keep an eye on the time.')
        elif active_count:
            message = self.t('倒计时正在进行，慢慢来。', 'Your timers are running. Take it one step at a time.')
        else:
            message = self.t('早上好，新的一天开始了。' if now.hour < 12 else '留一点时间，给重要的事。',
                             'Good morning. A fresh day awaits.' if now.hour < 12 else 'Make a little time for what matters.')
        self.bubble.setText(message)

    def next_alarm_label(self, now):
        candidates = []
        for alarm in self.engine.alarms:
            if not alarm.enabled:
                continue
            hour, minute = map(int, alarm.at.split(':'))
            if alarm.date:
                day = datetime.strptime(alarm.date, '%Y-%m-%d').date()
                value = datetime(day.year, day.month, day.day, hour, minute, tzinfo=now.tzinfo)
                if value.timestamp() > now.timestamp():
                    candidates.append((value.timestamp(), value.strftime('%m-%d %H:%M') + '  ' + alarm.name))
                continue
            for offset in range(8):
                day = now.date() + timedelta(days=offset)
                if alarm.date and alarm.date != day.isoformat():
                    continue
                if not alarm.date and day.weekday() not in alarm.weekdays:
                    continue
                value = datetime(day.year, day.month, day.day, hour, minute, tzinfo=now.tzinfo)
                if value.timestamp() > now.timestamp():
                    candidates.append((value.timestamp(), value.strftime('%m-%d %H:%M') + '  ' + alarm.name))
                    break
        return min(candidates)[1] if candidates else self.t('暂无', 'None scheduled')

    def save(self):
        rect = self.normalGeometry() if self.isMaximized() else self.geometry()
        self.store.settings['window'] = {'width': rect.width(), 'height': rect.height(), 'x': rect.x(), 'y': rect.y()}
        self.store.save(self.engine.snapshot())
        self.update_notice()

    def make_tray(self):
        if self.testing or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        if self.tray:
            self.tray.hide()
            self.tray.deleteLater()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(self.t('桌面时钟 · 点击打开', 'Desktop Clock · Click to open'))
        menu = QMenu(self)
        show = menu.addAction(self.t('显示工作台', 'Open workbench'))
        show.triggered.connect(self.reveal)
        mute = menu.addAction(self.t('暂停提示音', 'Mute reminders'))
        mute.setCheckable(True)
        mute.setChecked(self.silent)
        mute.toggled.connect(self.mute)
        menu.addSeparator()
        menu.addAction(self.t('退出程序', 'Exit application')).triggered.connect(self.exit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.reveal() if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.show()

    def mute(self, value):
        self.silent = value
        if value:
            self.stop_sound()

    def reveal(self):
        self.showNormal()
        self.keep_visible()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.exiting or self.testing or self.tray is None:
            if not self.exiting:
                self.save()
            event.accept()
        else:
            self.save()
            self.hide()
            event.ignore()

    def exit_app(self):
        self.exiting = True
        self.stop_sound()
        self.tick_timer.stop()
        self.checkpoint.stop()
        self.save()
        if self.tray:
            self.tray.hide()
        self.store.close()
        self.close()
        if not self.testing:
            QApplication.quit()
