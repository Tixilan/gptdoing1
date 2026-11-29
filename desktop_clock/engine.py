"""Deterministic scheduling and duration state; no GUI or network dependencies."""
from __future__ import annotations

import ctypes
import math
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone


def elapsed_seconds():
    try:
        function = ctypes.windll.kernel32.GetTickCount64
        function.restype = ctypes.c_ulonglong
        return function() / 1000
    except AttributeError:
        return time.monotonic()


def active_seconds():
    try:
        value = ctypes.c_ulonglong()
        if ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(value)):
            return value.value / 10_000_000
    except AttributeError:
        pass
    return time.monotonic()


@dataclass
class Alarm:
    id: str
    name: str
    at: str
    date: str = ''
    weekdays: list[int] = field(default_factory=list)
    enabled: bool = True
    last_fired: str = ''

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id or len(self.id) > 100:
            raise ValueError('Invalid alarm ID')
        if not isinstance(self.name, str) or len(self.name) > 80:
            raise ValueError('Invalid alarm name')
        datetime.strptime(self.at, '%H:%M')
        if self.date:
            datetime.strptime(self.date, '%Y-%m-%d')
        if not isinstance(self.weekdays, list) or any(type(x) is not int or not 0 <= x <= 6 for x in self.weekdays):
            raise ValueError('Invalid repeat days')
        if not self.date and not self.weekdays:
            raise ValueError('Select date or weekdays')
        if type(self.enabled) is not bool or not isinstance(self.last_fired, str):
            raise ValueError('Invalid alarm state')


@dataclass
class Timer:
    id: str
    name: str
    duration: float
    remaining: float | None = None
    running: bool = False
    deadline: float = 0

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id or not isinstance(self.name, str) or len(self.name) > 80:
            raise ValueError('Invalid timer')
        if type(self.duration) not in (int, float) or not math.isfinite(self.duration) or not 1 <= self.duration <= 359999:
            raise ValueError('Invalid duration')
        if self.remaining is None:
            self.remaining = self.duration
        if type(self.remaining) not in (int, float) or not math.isfinite(self.remaining) or not 0 <= self.remaining <= self.duration:
            raise ValueError('Invalid remaining time')


@dataclass
class Focus:
    work_minutes: int = 25
    short_minutes: int = 5
    long_minutes: int = 15
    phase: str = 'work'
    completed: int = 0
    remaining: float = 1500
    running: bool = False
    deadline: float = 0
    interrupted: bool = False
    session_id: str = ''

    def phase_seconds(self):
        return {'work': self.work_minutes, 'short': self.short_minutes, 'long': self.long_minutes}[self.phase] * 60


class Engine:
    def __init__(self, wall=None, elapsed=elapsed_seconds, active=active_seconds):
        self.wall = wall or (lambda: datetime.now().astimezone())
        self.elapsed = elapsed
        self.active = active
        self.last_wall = self.wall()
        self.previous_elapsed = self.elapsed()
        self.previous_active = self.active()
        self.alarms = []
        self.timers = []
        self.focus = Focus()
        self.snoozes = {}
        self.stopwatch_running = False
        self.stopwatch_elapsed = 0.0
        self.stopwatch_start = 0.0
        self.laps = []
        self.recovered_invalid = False

    def start_timer(self, timer_id):
        timer = next(x for x in self.timers if x.id == timer_id)
        if timer.running:
            return
        if timer.remaining <= 0:
            timer.remaining = timer.duration
        timer.deadline = self.elapsed() + timer.remaining
        timer.running = True

    def pause_timer(self, timer_id):
        timer = next(x for x in self.timers if x.id == timer_id)
        if timer.running:
            timer.remaining = min(timer.duration, max(0, timer.deadline - self.elapsed()))
            timer.running = False

    def reset_timer(self, timer_id):
        timer = next(x for x in self.timers if x.id == timer_id)
        timer.running = False
        timer.remaining = timer.duration

    def start_focus(self):
        f = self.focus
        if f.running:
            return
        if f.remaining <= 0:
            if f.phase == 'work':
                f.phase = 'long' if f.completed and f.completed % 4 == 0 else 'short'
            else:
                f.phase = 'work'
            f.remaining = f.phase_seconds()
        if f.phase == 'work' and not f.session_id:
            f.session_id = uuid.uuid4().hex
        f.deadline = self.elapsed() + f.remaining
        f.running = True
        self.previous_elapsed = self.elapsed()
        self.previous_active = self.active()

    def pause_focus(self):
        f = self.focus
        if f.running:
            f.remaining = min(f.phase_seconds(), max(0, f.deadline - self.elapsed()))
            f.running = False

    def reset_focus(self):
        self.focus.running = False
        self.focus.remaining = self.focus.phase_seconds()
        self.focus.interrupted = False
        self.focus.session_id = ''

    def stopwatch_value(self):
        return self.stopwatch_elapsed + (self.elapsed() - self.stopwatch_start if self.stopwatch_running else 0)

    def toggle_stopwatch(self):
        if self.stopwatch_running:
            self.stopwatch_elapsed = self.stopwatch_value()
        else:
            self.stopwatch_start = self.elapsed()
        self.stopwatch_running = not self.stopwatch_running

    def snooze(self, alarm_id):
        self.snoozes[alarm_id] = self.elapsed() + 300

    def poll(self):
        now, elapsed, active = self.wall(), self.elapsed(), self.active()
        events = []
        start_ts, now_ts = self.last_wall.timestamp(), now.timestamp()
        for alarm in self.alarms:
            if not alarm.enabled or now_ts <= start_ts:
                continue
            first = max(self.last_wall.astimezone(now.tzinfo).date(), now.date() - timedelta(days=7))
            dates = [datetime.strptime(alarm.date, '%Y-%m-%d').date()] if alarm.date else [first + timedelta(days=i) for i in range((now.date() - first).days + 1)]
            for day in dates:
                if (alarm.date and alarm.date != day.isoformat()) or (not alarm.date and day.weekday() not in alarm.weekdays):
                    continue
                if alarm.last_fired >= day.isoformat():
                    continue
                hour, minute = map(int, alarm.at.split(':'))
                candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=now.tzinfo)
                # Roundtrip excludes nonexistent spring-forward civil times.
                roundtrip = candidate.astimezone(timezone.utc).astimezone(now.tzinfo)
                if (roundtrip.hour, roundtrip.minute) != (hour, minute):
                    continue
                stamp = candidate.timestamp()
                if start_ts < stamp <= now_ts:
                    alarm.last_fired = day.isoformat()
                    events.append({'kind': 'alarm' if now_ts - stamp <= 600 else 'missed', 'id': alarm.id, 'name': alarm.name})
                    if alarm.date:
                        alarm.enabled = False
        for alarm_id, deadline in list(self.snoozes.items()):
            if elapsed >= deadline:
                alarm = next((a for a in self.alarms if a.id == alarm_id), None)
                if alarm:
                    events.append({'kind': 'alarm', 'id': alarm.id, 'name': alarm.name})
                del self.snoozes[alarm_id]
        for timer in self.timers:
            if timer.running:
                timer.remaining = min(timer.duration, max(0, timer.deadline - elapsed))
                if not timer.remaining:
                    timer.running = False
                    events.append({'kind': 'timer', 'id': timer.id, 'name': timer.name})
        f = self.focus
        if f.running:
            if (elapsed - self.previous_elapsed) - (active - self.previous_active) > 3:
                f.interrupted = True
            f.remaining = min(f.phase_seconds(), max(0, f.deadline - elapsed))
            if not f.remaining:
                f.running = False
                if f.interrupted:
                    events.append({'kind': 'focus_interrupted', 'id': f.session_id, 'name': f.phase})
                elif f.phase == 'work':
                    f.completed += 1
                    events.append({'kind': 'focus_complete', 'id': f.session_id, 'name': f.phase,
                                   'seconds': f.work_minutes * 60, 'day': now.date().isoformat()})
                else:
                    events.append({'kind': 'break_complete', 'id': '', 'name': f.phase})
                f.session_id = ''
                f.interrupted = False
        self.last_wall = now
        self.previous_elapsed, self.previous_active = elapsed, active
        return events

    def snapshot(self):
        timers = []
        for timer in self.timers:
            value = asdict(timer)
            if timer.running:
                value['remaining'] = min(timer.duration, max(0, timer.deadline - self.elapsed()))
            value.update(running=False, deadline=0)
            timers.append(value)
        focus = asdict(self.focus)
        if self.focus.running:
            focus['remaining'] = min(self.focus.phase_seconds(), max(0, self.focus.deadline - self.elapsed()))
        focus.update(running=False, deadline=0)
        return {'version': 2, 'alarms': [asdict(a) for a in self.alarms], 'timers': timers, 'focus': focus}

    def restore(self, state):
        for name, cls in [('alarms', Alarm), ('timers', Timer)]:
            values = state.get(name, [])
            if not isinstance(values, list):
                self.recovered_invalid = True
                continue
            seen = set()
            for value in values[:100]:
                try:
                    item = cls(**value)
                    if item.id in seen:
                        raise ValueError('Duplicate ID')
                    seen.add(item.id)
                    if isinstance(item, Timer):
                        item.running = False
                        item.deadline = 0
                    getattr(self, name).append(item)
                except (TypeError, ValueError, OverflowError, AttributeError):
                    self.recovered_invalid = True
        value = state.get('focus', {})
        try:
            focus = Focus(**value)
            if any(type(v) is not int or not 1 <= v <= 180 for v in (focus.work_minutes, focus.short_minutes, focus.long_minutes)):
                raise ValueError('Invalid focus durations')
            if focus.phase not in ('work', 'short', 'long') or type(focus.completed) is not int or focus.completed < 0:
                raise ValueError('Invalid focus phase')
            if type(focus.remaining) not in (int, float) or not math.isfinite(focus.remaining) or not 0 <= focus.remaining <= focus.phase_seconds():
                raise ValueError('Invalid focus remaining')
            focus.running = False
            focus.deadline = 0
            self.focus = focus
        except (TypeError, ValueError, AttributeError):
            self.recovered_invalid = True
