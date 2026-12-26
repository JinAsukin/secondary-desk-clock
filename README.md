# 副屏时钟（Secondary Desk Clock）

> **未完善，仅满足自用。** 本项目按个人双屏环境随手迭代，功能只覆盖自己的使用习惯；接口、配置项和交互随时可能变动，不保证在其他屏幕布局、DPI 或系统版本下表现一致。仅供参考与自行改造，不建议当作稳定生产工具依赖。

一个给 Windows 副屏用的极简常驻桌面时钟：纯 Win32 / GDI+ 软件渲染，不调用浏览器内核、不做 GPU 合成、无第三方运行时依赖，显存增量为 0。

## 便携版（解压即用）

> GitHub 仓库仅包含源码与文档，不含编译产物 `DeskClock.exe`；按文末「从源码运行与打包」可自行生成同款单文件便携版。

目录内容：

| 文件 | 说明 |
|---|---|
| `DeskClock.exe` | 单文件便携程序，双击运行，无需安装 Python |
| `clock.ini` | 配置文件，与 exe 同目录；程序启动读取、面板调整自动写回，删除后恢复默认 |
| `clock.ico` | 托盘与快捷方式图标，可用同名文件替换 |
| `README.md` / `LICENSE` | 说明与 MIT 协议 |

## 功能

- 时间与日期显示，可选显示秒
- 窗口比例：默认宽屏 / 4:3 / 16:9 / 16:10，与大小滑块（50%–140%）联动
- **背景透明度与文字透明度独立调节**
- 窗口置顶、鼠标穿透（不挡副屏操作）
- 绝对像素坐标 `X / Y` 定位，或一键「居中副屏」
- 面板内「开机自启」「开始菜单入口」开关：创建 / 删除 Windows 原生 `.lnk` 快捷方式，取消时只删自己创建的那一个，不动其他启动项
- 单实例运行，配置持久化到 `clock.ini`

## 热键

| 快捷键 | 作用 |
|---|---|
| `Ctrl + Alt + S` | 显示 / 隐藏设置面板 |
| `Ctrl + Alt + T` | 切换窗口置顶 |
| `Ctrl + Alt + Q` | 退出时钟 |

## 已知限制

- **托盘图标点击不可靠**：在部分 Win11 多屏布局下 Shell 不投递托盘回调，因此可靠入口是 `Ctrl + Alt + S`，托盘仅作状态指示；面板提示文字已按此说明。
- 仅支持 Windows（依赖 Win32 API 与 GDI+）。
- 便携版是 PyInstaller onefile 单文件，首次启动需向临时目录解包，约 1 秒。
- 常驻私有内存约 20–25 MB（主要是 Python 运行时本身），CPU 每秒重绘一次文字，占用极低。
- 代码未做完整异常处理与多语言适配，属于自用半成品。

## 从源码运行与打包

需要 Windows + Python 3.10+（仅用标准库）：

```bash
pythonw desk_clock.pyw
```

打包成单文件便携版：

```bash
pip install pyinstaller
pyinstaller --noconfirm --onefile --noconsole --icon clock.ico --add-data "clock.ico;." --name DeskClock desk_clock.pyw
```

程序区分「源码运行」与「打包运行」：打包后 `clock.ini`、图标和快捷方式目标都基于 exe 所在目录，不会写进临时解包目录。

## 协议

MIT License，详见 [LICENSE](LICENSE)。
