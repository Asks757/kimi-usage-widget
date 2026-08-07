# -*- coding: utf-8 -*-
"""
Kimi Code 用量悬浮窗（Windows）
- 任务栏右下角悬浮小窗，显示 coding plan 剩余用量
- 左键单击：立即刷新；左键双击：展开/收起详情窗口
- 右键点击：设置菜单（刷新间隔 1/5/10 分钟、不透明度、置顶等）
数据来源：https://api.kimi.com/coding/v1/usages（复用本机 Kimi Code CLI 的登录凭证）
"""
import ctypes
import json
import os
import queue
import sys
import threading
import time
import urllib.request
import urllib.parse
import webbrowser
from datetime import datetime, timezone

# ---------------------------------------------------------------- 常量

OAUTH_HOST = "https://auth.kimi.com"
TOKEN_URL = OAUTH_HOST + "/api/oauth/token"
CLIENT_ID = "17e5f671-d194-4dfb-9706-5516cb48c098"
USAGE_URL = "https://api.kimi.com/coding/v1/usages"
CONSOLE_URL = "https://www.kimi.com/code/console"
CRED_PATH = os.path.expanduser(r"~\.kimi-code\credentials\kimi-code.json")

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "kimi_usage_widget.config.json")

BG = "#16161e"
CARD = "#20202c"
BORDER = "#33334a"
TEXT = "#eaeaf2"
SUB = "#8d8da3"
GREEN = "#3fb68b"
BLUE = "#38bdf8"       # Kimi 天蓝色
ORANGE = "#e0a13e"
RED = "#e05656"
ACCENT = "#6c8cff"

# 主题色（低用量时的主色），可在右键菜单切换
THEMES = {"blue": BLUE, "green": GREEN}

FONT = "Microsoft YaHei UI"

DEFAULT_CONFIG = {
    "interval_min": 5,      # 1 / 5 / 10
    "opacity": 0.95,
    "topmost": True,
    "pos": None,            # [x, y] 记忆拖动位置
    "theme": "blue",        # blue（天蓝）/ green（绿）
    "five_h_pct": "used",   # used（已用）/ remaining（剩余）
    "show_bars": True,      # 是否显示本周/5小时进度条（关闭则只显示大数字）
}


# ---------------------------------------------------------------- 工具函数

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_credentials():
    with open(CRED_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def write_credentials(cred):
    tmp = CRED_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cred, f, indent=2)
    os.replace(tmp, CRED_PATH)


def refresh_token(cred):
    """用 refresh_token 换新 token 并回写凭证文件（与 CLI 行为一致）。"""
    data = urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "grant_type": "refresh_token",
        "refresh_token": cred["refresh_token"],
    }).encode()
    req = urllib.request.Request(
        TOKEN_URL, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        resp = json.loads(r.read())
    new = dict(cred)
    new.update(resp)
    if "expires_in" in resp:
        new["expires_at"] = int(time.time()) + int(resp["expires_in"])
    write_credentials(new)
    return new


def ensure_fresh_token():
    """返回可用 access_token；过期则刷新，刷新冲突时重读文件重试一次。"""
    cred = load_credentials()
    if cred.get("expires_at", 0) - time.time() > 60:
        return cred["access_token"]
    try:
        cred = refresh_token(cred)
    except Exception:
        # 可能 CLI 同时刷新了导致旧 refresh_token 失效，重读文件再试
        cred = load_credentials()
        if cred.get("expires_at", 0) - time.time() > 60:
            return cred["access_token"]
        cred = refresh_token(cred)
    return cred["access_token"]


def _get_json(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def fetch_usage():
    """拉取用量，返回规整后的 dict；失败抛出异常。"""
    token = ensure_fresh_token()
    try:
        raw = _get_json(USAGE_URL, token)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            token = refresh_token(load_credentials())["access_token"]
            raw = _get_json(USAGE_URL, token)
        else:
            raise

    def parse_block(b):
        limit = int(b.get("limit", 0) or 0)
        used = int(b.get("used", 0) or 0)
        remaining = int(b.get("remaining", max(limit - used, 0)) or 0)
        reset = b.get("resetTime", "")
        reset_local = ""
        if reset:
            try:
                dt = datetime.fromisoformat(reset.replace("Z", "+00:00"))
                reset_local = dt.astimezone().strftime("%m-%d %H:%M")
            except Exception:
                reset_local = reset
        return {"limit": limit, "used": used, "remaining": remaining,
                "reset": reset_local,
                "used_pct": (used / limit * 100) if limit else 0}

    weekly = parse_block(raw.get("usage", {}) or {})
    five_h = {"limit": 0, "used": 0, "remaining": 0, "reset": "", "used_pct": 0}
    for item in raw.get("limits", []) or []:
        w = item.get("window", {}) or {}
        if w.get("duration") == 300 and w.get("timeUnit") == "TIME_UNIT_MINUTE":
            five_h = parse_block(item.get("detail", {}) or {})
            break

    return {
        "weekly": weekly,
        "five_h": five_h,
        "fetched_at": time.time(),
    }


def pct_color(used_pct, low=BLUE):
    if used_pct >= 85:
        return RED
    if used_pct >= 60:
        return ORANGE
    return low


def work_area():
    """返回任务栏之外的工作区 (left, top, right, bottom)。"""
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
    rc = RECT()
    try:
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
        if rc.right > rc.left:
            return rc.left, rc.top, rc.right, rc.bottom
    except Exception:
        pass
    import tkinter as tk
    r = tk.Tk(); r.withdraw()
    w, h = r.winfo_screenwidth(), r.winfo_screenheight()
    r.destroy()
    return 0, 0, w, h


def set_dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


# ---------------------------------------------------------------- GUI

import tkinter as tk

WIDGET_W, WIDGET_H = 216, 72
WIDGET_NW = 88            # 只显示大数字时的窄版宽度（略宽于高，接近方形）
DETAIL_W, DETAIL_H = 316, 268
CORNER_R = 18             # 悬浮窗圆角半径
DETAIL_CORNER_R = 16      # 详情窗圆角半径
TRANS_KEY = "#ff00ff"     # 透明色键：窗口中此颜色的像素会被抠掉（圆角外区域透明）


def rounded_rect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class UsageWidget:
    def __init__(self):
        self.cfg = load_config()
        self.q = queue.Queue()
        self.stop_event = threading.Event()
        self.wake_event = threading.Event()
        self.usage = None
        self.error = None
        self.detail = None

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", self.cfg["topmost"])
        self.root.attributes("-alpha", self.cfg["opacity"])
        self.root.configure(bg=TRANS_KEY)
        self.root.attributes("-transparentcolor", TRANS_KEY)  # 圆角外区域真透明
        self.root.title("Kimi 用量")

        self._drag = None
        self._click_job = None   # 单击延迟任务（等待双击判定）
        self._dbl = False        # 双击后的第二次 release 忽略标记
        self.low_color = THEMES.get(self.cfg.get("theme"), BLUE)
        self._place_initial()

        self.cv = tk.Canvas(self.root, width=WIDGET_W, height=WIDGET_H,
                            bg=TRANS_KEY, highlightthickness=0, bd=0)
        self.cv.pack()
        self._bind(self.cv)

        self._build_menu()
        self._draw_widget()

        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()
        self.root.after(150, self._poll_queue)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    # ---------------- 布局/绘制 ----------------

    def _widget_width(self):
        return WIDGET_W if self.cfg.get("show_bars", True) else WIDGET_NW

    def _apply_geometry(self):
        """按当前模式调整窗口与画布宽度（保持现有位置）。"""
        w = self._widget_width()
        self.root.geometry(f"{w}x{WIDGET_H}")
        self.cv.config(width=w)

    def _place_initial(self):
        w = self._widget_width()
        if self.cfg.get("pos"):
            x, y = self.cfg["pos"]
        else:
            l, t, r, b = work_area()
            x = r - w - 14
            y = b - WIDGET_H - 14
        self.root.geometry(f"{w}x{WIDGET_H}+{x}+{y}")

    def _bind(self, widget):
        widget.bind("<ButtonPress-1>", self._on_press)
        widget.bind("<B1-Motion>", self._on_drag)
        widget.bind("<ButtonRelease-1>", self._on_release)
        widget.bind("<Double-Button-1>", self._on_double_click)
        widget.bind("<Button-3>", self._on_right_click)

    def _draw_widget(self):
        cv = self.cv
        w = self._widget_width()
        cv.delete("all")
        rounded_rect(cv, 1, 1, w - 2, WIDGET_H - 2, CORNER_R,
                     fill=CARD, outline=BORDER, width=1)

        if self.error:
            cv.create_text(16, 22, anchor="w", text="Kimi 用量",
                           font=(FONT, -12), fill=SUB)
            cv.create_text(16, 46, anchor="w", text="获取失败，左键重试",
                           font=(FONT, -12), fill=RED)
            cv.create_text(w - 18, 36, anchor="e", text="!",
                           font=(FONT, -26, "bold"), fill=RED)
            return

        u = self.usage
        if not u:
            cv.create_text(w // 2, WIDGET_H // 2, text="加载中…",
                           font=(FONT, -13), fill=SUB)
            return

        wk, fh = u["weekly"], u["five_h"]
        color = pct_color(fh["used_pct"], self.low_color)

        # 大数字：5 小时窗口百分比（已用/剩余可在右键菜单切换）
        if self.cfg.get("five_h_pct") == "remaining":
            pct = (fh["remaining"] / fh["limit"] * 100) if fh["limit"] else 0
            label = "5小时剩余"
        else:
            pct = fh["used_pct"]
            label = "5小时已用"

        if not self.cfg.get("show_bars", True):
            # 窄版：只显示居中的大数字
            cv.create_text(w // 2, 26, text=f"{pct:.0f}%",
                           font=(FONT, -26, "bold"), fill=color)
            cv.create_text(w // 2, 52, text=label,
                           font=(FONT, -11), fill=SUB)
            return

        cv.create_text(16, 24, anchor="w", text=f"{pct:.0f}%",
                       font=(FONT, -26, "bold"), fill=color)
        cv.create_text(17, 50, anchor="w", text=label,
                       font=(FONT, -11), fill=SUB)

        # 右侧两条迷你进度条
        x0, x1 = 92, w - 14
        self._mini_bar(cv, x0, x1, 20, "本周", wk)
        self._mini_bar(cv, x0, x1, 46, "5小时", fh)

    def _mini_bar(self, cv, x0, x1, y, label, blk):
        cv.create_text(x0, y - 8, anchor="w", text=label,
                       font=(FONT, -13), fill=SUB)
        pct = blk["used_pct"]
        txt = f'{blk["used"]}/{blk["limit"]}' if blk["limit"] else "--"
        cv.create_text(x1, y - 8, anchor="e", text=txt,
                       font=(FONT, -13), fill=SUB)
        rounded_rect(cv, x0, y, x1, y + 6, 3, fill="#2b2b3d", outline="")
        if blk["limit"]:
            fx = x0 + max(6, (x1 - x0) * min(pct, 100) / 100)
            rounded_rect(cv, x0, y, min(fx, x1), y + 6, 3,
                         fill=pct_color(pct, self.low_color), outline="")

    # ---------------- 详情窗口 ----------------

    def toggle_detail(self):
        if self.detail and self.detail.winfo_exists():
            self.detail.destroy()
            self.detail = None
        else:
            self._open_detail()

    def _open_detail(self):
        win = tk.Toplevel(self.root)
        self.detail = win
        win.title("Kimi 用量详情")
        win.overrideredirect(True)
        win.attributes("-topmost", self.cfg["topmost"])
        win.attributes("-alpha", self.cfg["opacity"])
        win.configure(bg=TRANS_KEY)
        win.attributes("-transparentcolor", TRANS_KEY)

        wx = self.root.winfo_x()
        wy = self.root.winfo_y()
        l, t, r, b = work_area()
        x = min(max(wx + self._widget_width() - DETAIL_W, l + 8), r - DETAIL_W - 8)
        y = wy - DETAIL_H - 10
        if y < t + 8:
            y = wy + WIDGET_H + 10
        win.geometry(f"{DETAIL_W}x{DETAIL_H}+{x}+{y}")

        cv = tk.Canvas(win, width=DETAIL_W, height=DETAIL_H,
                       bg=TRANS_KEY, highlightthickness=0, bd=0)
        cv.pack()
        cv.bind("<ButtonPress-1>", self._detail_press)
        cv.bind("<B1-Motion>", self._detail_drag)
        self._detail_drag_data = None
        self._draw_detail(cv, win)

    def _draw_detail(self, cv, win):
        cv.delete("all")
        rounded_rect(cv, 1, 1, DETAIL_W - 2, DETAIL_H - 2, DETAIL_CORNER_R,
                     fill=CARD, outline=BORDER, width=1)
        cv.create_text(18, 24, anchor="w", text="Kimi Code 用量",
                       font=(FONT, -15, "bold"), fill=TEXT)
        close = cv.create_text(DETAIL_W - 20, 24, anchor="e", text="✕",
                               font=(FONT, -15), fill=SUB)
        cv.tag_bind(close, "<Button-1>", lambda e: self.toggle_detail())

        if self.error:
            cv.create_text(DETAIL_W // 2, 130, text=self.error,
                           font=(FONT, -12), fill=RED, width=DETAIL_W - 50)
            self._detail_footer(cv, win)
            return
        if not self.usage:
            cv.create_text(DETAIL_W // 2, 130, text="加载中…",
                           font=(FONT, -13), fill=SUB)
            return

        u = self.usage
        y = 58
        y = self._detail_block(cv, y, "本周配额（每 7 天刷新）", u["weekly"])
        y = self._detail_block(cv, y + 6, "5 小时滚动窗口", u["five_h"])

        self._detail_footer(cv, win)

    def _detail_block(self, cv, y, title, blk):
        cv.create_text(18, y, anchor="w", text=title, font=(FONT, -11), fill=SUB)
        if not blk["limit"]:
            cv.create_text(18, y + 22, anchor="w", text="暂无数据",
                           font=(FONT, -12), fill=SUB)
            return y + 44
        big = f'{blk["remaining"]}'
        cv.create_text(18, y + 26, anchor="w", text=big,
                       font=(FONT, -21, "bold"), fill=pct_color(blk["used_pct"], self.low_color))
        cv.create_text(18 + 14 + len(big) * 11, y + 30, anchor="w",
                       text=f'剩余 / 共 {blk["limit"]}（已用 {blk["used"]}）',
                       font=(FONT, -11), fill=SUB)
        x0, x1 = 18, DETAIL_W - 18
        by = y + 46
        rounded_rect(cv, x0, by, x1, by + 8, 4, fill="#2b2b3d", outline="")
        fx = x0 + max(8, (x1 - x0) * min(blk["used_pct"], 100) / 100)
        rounded_rect(cv, x0, by, min(fx, x1), by + 8, 4,
                     fill=pct_color(blk["used_pct"], self.low_color), outline="")
        reset = f'重置时间：{blk["reset"]}' if blk["reset"] else ""
        cv.create_text(x1, by + 22, anchor="e", text=reset,
                       font=(FONT, -11), fill=SUB)
        return by + 34

    def _detail_footer(self, cv, win):
        ts = time.strftime("%H:%M:%S",
                           time.localtime(self.usage["fetched_at"])) if self.usage else "--:--:--"
        cv.create_text(18, DETAIL_H - 18, anchor="w", text=f"更新于 {ts}",
                       font=(FONT, -11), fill=SUB)
        btn = cv.create_text(DETAIL_W - 18, DETAIL_H - 18, anchor="e",
                             text="⟳ 立即刷新", font=(FONT, -12), fill=ACCENT)
        cv.tag_bind(btn, "<Button-1>", lambda e: self.refresh_now())

    def _detail_press(self, e):
        self._detail_drag_data = (e.x_root - self.detail.winfo_x(),
                                  e.y_root - self.detail.winfo_y())

    def _detail_drag(self, e):
        if self._detail_drag_data and self.detail:
            dx, dy = self._detail_drag_data
            self.detail.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    # ---------------- 交互 ----------------

    def _on_press(self, e):
        self._drag = (e.x_root - self.root.winfo_x(),
                      e.y_root - self.root.winfo_y(), e.x_root, e.y_root)

    def _on_drag(self, e):
        if not self._drag:
            return
        dx, dy, sx, sy = self._drag
        if abs(e.x_root - sx) + abs(e.y_root - sy) > 4:
            self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    def _on_release(self, e):
        moved = False
        if self._drag:
            _, _, sx, sy = self._drag
            moved = abs(e.x_root - sx) + abs(e.y_root - sy) > 4
        if moved:
            self.cfg["pos"] = [self.root.winfo_x(), self.root.winfo_y()]
            save_config(self.cfg)
        elif self._dbl:
            # 双击的第二次 release，忽略
            self._dbl = False
        else:
            # 单击：延迟触发刷新，若期间双击则取消
            if self._click_job:
                self.root.after_cancel(self._click_job)
            self._click_job = self.root.after(300, self._on_single_click)
        self._drag = None

    def _on_single_click(self):
        self._click_job = None
        self.refresh_now()

    def _on_double_click(self, e):
        # 取消待触发的单击刷新，改为展开/收起详情
        if self._click_job:
            self.root.after_cancel(self._click_job)
            self._click_job = None
        self._dbl = True
        self.toggle_detail()

    def _on_right_click(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

    def _build_menu(self):
        m = tk.Menu(self.root, tearoff=0, bg=CARD, fg=TEXT,
                    activebackground=ACCENT, activeforeground="#ffffff",
                    bd=1, relief="flat")
        m.add_command(label="立即刷新", command=self.refresh_now)

        sub = tk.Menu(m, tearoff=0, bg=CARD, fg=TEXT,
                      activebackground=ACCENT, activeforeground="#ffffff")
        self.interval_var = tk.IntVar(value=self.cfg["interval_min"])
        for n in (1, 5, 10):
            sub.add_radiobutton(label=f"{n} 分钟", variable=self.interval_var,
                                value=n, command=self._set_interval)
        m.add_cascade(label="刷新间隔", menu=sub)

        sub2 = tk.Menu(m, tearoff=0, bg=CARD, fg=TEXT,
                       activebackground=ACCENT, activeforeground="#ffffff")
        self.opacity_var = tk.DoubleVar(value=self.cfg["opacity"])
        for label, v in (("100%", 1.0), ("95%", 0.95), ("90%", 0.90),
                         ("85%", 0.85), ("80%", 0.80), ("70%", 0.70),
                         ("60%", 0.60), ("50%", 0.50), ("40%", 0.40)):
            sub2.add_radiobutton(label=label, variable=self.opacity_var,
                                 value=v, command=self._set_opacity)
        m.add_cascade(label="不透明度", menu=sub2)

        sub3 = tk.Menu(m, tearoff=0, bg=CARD, fg=TEXT,
                       activebackground=ACCENT, activeforeground="#ffffff")
        self.theme_var = tk.StringVar(value=self.cfg.get("theme", "blue"))
        for label, v in (("天蓝色", "blue"), ("绿色", "green")):
            sub3.add_radiobutton(label=label, variable=self.theme_var,
                                 value=v, command=self._set_theme)
        m.add_cascade(label="主题色", menu=sub3)

        sub4 = tk.Menu(m, tearoff=0, bg=CARD, fg=TEXT,
                       activebackground=ACCENT, activeforeground="#ffffff")
        self.five_h_pct_var = tk.StringVar(value=self.cfg.get("five_h_pct", "used"))
        for label, v in (("已用百分比", "used"), ("剩余百分比", "remaining")):
            sub4.add_radiobutton(label=label, variable=self.five_h_pct_var,
                                 value=v, command=self._set_five_h_pct)
        m.add_cascade(label="5小时大数字", menu=sub4)

        self.bars_var = tk.BooleanVar(value=self.cfg.get("show_bars", True))
        m.add_checkbutton(label="显示用量进度条", variable=self.bars_var,
                          command=self._set_show_bars)

        self.top_var = tk.BooleanVar(value=self.cfg["topmost"])
        m.add_checkbutton(label="窗口置顶", variable=self.top_var,
                          command=self._set_topmost)
        m.add_separator()
        m.add_command(label="打开 Kimi 用量控制台",
                      command=lambda: webbrowser.open(CONSOLE_URL))
        m.add_separator()
        m.add_command(label="退出", command=self.quit)
        self.menu = m

    def _set_interval(self):
        self.cfg["interval_min"] = self.interval_var.get()
        save_config(self.cfg)
        self.wake_event.set()

    def _set_opacity(self):
        self.cfg["opacity"] = self.opacity_var.get()
        save_config(self.cfg)
        self.root.attributes("-alpha", self.cfg["opacity"])
        if self.detail and self.detail.winfo_exists():
            self.detail.attributes("-alpha", self.cfg["opacity"])

    def _set_topmost(self):
        self.cfg["topmost"] = self.top_var.get()
        save_config(self.cfg)
        self.root.attributes("-topmost", self.cfg["topmost"])
        if self.detail and self.detail.winfo_exists():
            self.detail.attributes("-topmost", self.cfg["topmost"])

    def _set_theme(self):
        self.cfg["theme"] = self.theme_var.get()
        save_config(self.cfg)
        self.low_color = THEMES.get(self.cfg["theme"], BLUE)
        self._draw_widget()
        if self.detail and self.detail.winfo_exists():
            cv = self.detail.winfo_children()[0]
            self._draw_detail(cv, self.detail)

    def _set_five_h_pct(self):
        self.cfg["five_h_pct"] = self.five_h_pct_var.get()
        save_config(self.cfg)
        self._draw_widget()

    def _set_show_bars(self):
        self.cfg["show_bars"] = self.bars_var.get()
        save_config(self.cfg)
        self._apply_geometry()
        self._draw_widget()

    # ---------------- 数据刷新 ----------------

    def refresh_now(self):
        self.wake_event.set()

    def _worker_loop(self):
        while not self.stop_event.is_set():
            try:
                data = fetch_usage()
                self.q.put(("ok", data))
            except FileNotFoundError:
                self.q.put(("err", "未找到 Kimi Code 登录凭证\n请先在 CLI 中执行 /login"))
            except Exception as e:
                msg = str(e)
                if len(msg) > 60:
                    msg = msg[:60] + "…"
                self.q.put(("err", "获取失败：" + msg))
            # 等待下一个周期（可被“立即刷新”唤醒）
            self.wake_event.clear()
            self.wake_event.wait(self.cfg["interval_min"] * 60)

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "ok":
                    self.usage = payload
                    self.error = None
                else:
                    self.error = payload
                self._draw_widget()
                if self.detail and self.detail.winfo_exists():
                    cv = self.detail.winfo_children()[0]
                    self._draw_detail(cv, self.detail)
        except queue.Empty:
            pass
        if not self.stop_event.is_set():
            self.root.after(150, self._poll_queue)

    # ---------------- 退出 ----------------

    def quit(self):
        self.stop_event.set()
        self.wake_event.set()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    set_dpi_aware()
    UsageWidget().run()
