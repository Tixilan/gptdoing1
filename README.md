# Desktop Clock 1.1 · 时序

带 GPT 娘看板立绘的离线 Windows 时间工作台：大窗口、闹钟、倒计时、秒表、番茄钟与世界时钟。

An offline Windows time workbench with a local companion illustration: alarms, timers, stopwatch, focus sessions and world clocks.

![实际程序截图 / Actual application screenshot](docs/workbench-v1.1.png)

## 下载运行 / Download & run

1. 从 [Releases](https://github.com/Tixilan/gptdoing1/releases/latest) 下载 `DesktopClock-v1.1.0-windows-x64.zip` 及对应 `.sha256`。
2. 解压**整个文件夹**到固定位置，运行其中的 `DesktopClock.exe`。不要只复制 EXE：旁边的 `_internal` 包含 Qt 运行库和素材。
3. 不需要 Python 或管理员权限。首次运行未签名程序时 Windows 可能显示 SmartScreen 提示。

Download the ZIP from [Releases](https://github.com/Tixilan/gptdoing1/releases/latest), extract the **whole folder**, and run `DesktopClock.exe`. Keep `_internal` next to the EXE. Python and admin rights are not required. The unsigned executable may trigger SmartScreen.

校验下载 / Verify download:

```powershell
Get-FileHash .\DesktopClock-v1.1.0-windows-x64.zip -Algorithm SHA256
```

将结果与 `.sha256` 内容比较。Compare the result with the checksum file.

## 功能与操作 / Features & controls

| 页面 / Page | 功能 / Features |
|---|---|
| 总览 / Overview | 当前时间、日期、下一条提醒、运行中计时和今日统计 / Time, date, next alarm, active timers and today's focus |
| 闹钟 / Alarms | 一次性日期或按星期重复、启停、编辑、声音预览和 5 分钟贪睡 / One-time or weekly, enable/disable, edit, preview, 5-minute snooze |
| 计时 / Timers | 多任务、暂停继续、重置，预设 5/15/25/60 分钟 / Multiple timers, pause/resume/reset, presets |
| 秒表 / Stopwatch | 计时和分段记录，退出后重置 / Elapsed time and laps, reset on exit |
| 专注 / Focus | 默认 25/5/15 分钟，4 轮后长休息，手动开始下一阶段 / 25/5/15 defaults, long break after 4 rounds, manual next phase |
| 世界时钟 / World clocks | 最多 8 个 IANA 时区、离线夏令时数据 / Up to 8 IANA time zones with offline DST data |
| 设置 / Settings | 中英文、明暗主题、字号、12/24 小时、秒数日期、立绘、置顶和可选开机启动 / Language, themes, font size, format, companion, topmost, optional autostart |

主窗口默认 1280×800 逻辑像素，适配可用屏幕；宽度不足时自动收起立绘。没有单独的悬浮时钟。GPT 娘状态文案完全由本地规则生成，没有 AI 聊天或联网服务。

The default main window is 1280×800 logical pixels and adapts to available screen space. The illustration collapses on narrow windows. There is no separate floating clock. Companion text is local rule-based copy, not an AI or online service.

### 提醒边界 / Reminder behavior

- 关闭窗口会隐藏到托盘，程序继续提醒；从托盘或设置选择“退出程序”才完全退出。系统无托盘时关闭窗口会退出。
- 完全退出、关机或睡眠时不会主动触发或唤醒电脑。恢复运行后，10 分钟内错过的闹钟补响一次，更早的显示汇总。
- 多提醒集中到同一窗口，使用一个声音循环；停止声音不会更改系统静音或音量。贪睡仅对闹钟有效；退出程序不保留贪睡会话。
- 倒计时包含睡眠时长，不受手动校时影响；退出后恢复为暂停。正常退出保存，异常退出最多回退约 15 秒。
- 专注默认不自动连开下一阶段；经历睡眠的阶段不计入完成统计。统计仅显示近 7 天，记录仍保存在本机。
- 夏令时缺失的本地分钟跳过，重复分钟同一闹钟当天只触发一次。闹钟跟随系统本地时区。

Closing hides to tray; explicit Exit stops all reminders. No wake-from-sleep or background OS service. On resume, alarms missed within 10 minutes ring once; older ones are summarized. Alerts are grouped with one sound loop. Mute never changes system volume. Snooze is runtime-only. Timers count sleep and restore paused on restart, with checkpoints every 15 seconds. Focus phases interrupted by sleep are not credited; the next phase starts manually. Nonexistent DST minutes are skipped, repeated civil minutes fire only once per date.

## 隐私与本地数据 / Privacy & local data

没有账号、遥测、自动更新、剪贴板读取或联网字体。应用不主动访问互联网；Qt 本地管道仅用于唤回已运行窗口。设置与记录保存在 `%APPDATA%\DesktopClock`：

- `settings.json`：schema 2 设置；首次升级保留 `settings.v1.backup.json`。
- `state.json`：闹钟、倒计时与专注状态。
- `focus.sqlite3`：本地已完成专注记录。

No accounts, telemetry, automatic updates, clipboard access or online fonts. The app makes no Internet requests; Qt local IPC only activates an existing instance. All user data stays in the data directory above. User data and execution logs are excluded from release archives. The app does not write activity logs.

运行库和构建依赖会经过已知漏洞检查；源文件、历史文本和发行包进行脱敏敏感信息扫描。此类检查不是“绝对无漏洞”或杀毒证明。素材仅发布本地重编码、去元数据的副本，不自动发布本机原图。

Dependencies are checked for known advisories. Source/history and release contents pass redacted privacy scans. These checks are not a proof that every possible vulnerability or malware is absent. Only a metadata-free artwork derivative is distributed.

## 升级、开机启动与卸载 / Upgrade, autostart & uninstall

从 1.0.1 升级会迁移语言、主题和时间格式；旧悬浮坐标只留在备份，新窗口首次居中。先退出旧程序再运行新版本；数据格式升级后不要直接用旧程序覆盖新设置。

开机启动默认关闭，启用后创建当前用户启动目录中的 `DesktopClock.cmd`，绑定当前 EXE 路径。移动程序后需关闭再开启。卸载前在设置中取消开机启动，然后退出程序、删除解压文件夹；按需删除 `%APPDATA%\DesktopClock` 以清除个人记录。若程序已经删除，可手动移除启动目录中的 `DesktopClock.cmd`。

Exit the old version before upgrading. Version 1 settings are backed up and migrated; old floating coordinates do not position the new main window. Autostart is opt-in and tied to the EXE path. Disable it before moving or uninstalling, then exit and delete the extracted folder. Optionally delete the data directory to remove all personal records. If the app was already deleted, remove `DesktopClock.cmd` from the current-user Startup folder.

## 源码运行与构建 / Development

Windows x64, Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m desktop_clock
```

发布素材副本已在源码中。可选本机原图 `gpt娘.png` 不在发布白名单；`tools/prepare_assets.py` 会使用原图（若存在）或已有干净素材，重新去除元数据并生成提醒声音。

```powershell
$env:CLOCK_GUI_TESTS = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m desktop_clock --smoke-test
.\.venv\Scripts\python.exe tools/security_check.py
.\.venv\Scripts\python.exe tools/generate_icon.py
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm DesktopClock.spec
.\.venv\Scripts\python.exe tools/package_release.py --version 1.1.0
```

The sanitized artwork and official license texts are checked in; the original local image is not required to build. Run the commands above for tests and the portable ZIP. Packaging uses local license copies, so it does not depend on license websites being reachable. Application runtime stays offline.

普通 `main` 推送仅测试和构建；匹配应用版本的标签才发布不可覆盖的 Release。当前验证顺序为 `v1.1.0-beta.2` → 校验公开 beta 下载并运行打包程序 → `v1.1.0`。beta.1 保留用于追溯浮点舍入问题，请使用正式版。每个版本包含独立 ZIP 和 SHA-256。

Main pushes test/build only. Matching version tags produce non-overwritten releases. The beta archive is downloaded and tested before the stable tag is created. Update both package and Windows version resources for future versions. See [third-party notices](THIRD_PARTY_NOTICES.md); no open-source license is currently granted for the application itself.
