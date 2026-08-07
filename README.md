# Kimi Usage Widget

Kimi Code 用量悬浮窗（Windows 桌面小工具）：在任务栏右下角常驻一个小窗，实时显示 Kimi Code coding plan 的剩余用量。

## 功能

- 悬浮小窗常驻桌面右下角，显示本周 / 每 5 小时的用量
- **左键单击**：立即刷新数据
- **左键双击**：展开 / 收起详情窗口
- **右键点击**：设置菜单（刷新间隔 1 / 5 / 10 分钟、不透明度、置顶、主题色等）
- 数据来源为官方接口 `https://api.kimi.com/coding/v1/usages`，复用本机 Kimi Code CLI 的登录凭证，无需额外登录

## 运行环境

- Windows 10 / 11
- Python 3.10+（仅标准库 + tkinter，无第三方依赖）
- 已在本机登录过 [Kimi Code CLI](https://www.kimi.com/code)（凭证位于 `~/.kimi-code/credentials/kimi-code.json`）

## 直接使用（Python）

```bash
python kimi_usage_widget.py
```

## 打包为 exe

无需安装 Python 的分发方式，运行：

```bat
build_exe.bat
```

会自动创建 `.venv`、安装 PyInstaller，并把产物拍平到 `dist/`：

- `dist\KimiUsageWidget.exe`（依赖 `dist\_internal\`，移动时需整目录一起）
- 双击 `启动悬浮窗.vbs` 可无窗口静默启动

## 配置文件

首次运行后会在程序同目录生成 `kimi_usage_widget.config.json`，保存刷新间隔、透明度、窗口位置、主题等偏好设置。该文件不入库。

## 许可证

[MIT](LICENSE)
