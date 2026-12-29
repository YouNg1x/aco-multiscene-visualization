# -*- coding: utf-8 -*-
"""
Nature 期刊风格 —— 基于蚁群算法（ACO）的旅行商问题（TSP）动态可视化系统
作者：杨译翔

运行方式：
    python tsp_gui.py

设计特点：
1. Nature 经典白底极简学术风格（纯白背景、精细坐标轴、克制的学术配色）。
2. 每次启动随机生成 6~12 个地点（A, B, C, ...），固定从 A 出发并回到 A。
3. 信息素浓淡通过颜色饱和度与线宽连续映射；非最优边随挥发逐渐淡出直至消失。
4. 支持一键导出 300 DPI 论文级高清图片（含最优路线图 + 收敛曲线）。
"""

import math
import os
import time
import tkinter as tk
from tkinter import messagebox, ttk

from aco_tsp import AntColonyTSPSolver, generate_cities

# ---------- Nature 期刊极简学术配色 ----------
BG_WIN = "#FFFFFF"          # 纯白背景
BG_PLOT = "#FFFFFF"         # 绘图区纯白
BG_PANEL = "#F8FAFC"        # 极浅灰辅助栏
BORDER = "#CBD5E1"          # 细灰边框
AXIS_COLOR = "#1E293B"      # 坐标轴深灰黑
GRID_COLOR = "#F1F5F9"      # 极淡辅助网格
TEXT_DARK = "#0F172A"       # 主文字
TEXT_MUTED = "#475569"      # 次要文字

# 学术低饱和色板
COLOR_START = "#0F766E"     # 起点 A（深青绿 / Teal）
COLOR_CITY = "#1F4E79"      # 其他城市（深海蓝 / Navy）
COLOR_BEST = "#B91C1C"      # 全局最优回路（学术朱红 / Crimson）
COLOR_ITER = "#64748B"      # 本代探索（冷灰蓝）
COLOR_PH_HIGH = "#1F4E79"   # 高信息素边（深蓝）
COLOR_PH_LOW = "#E2E8F0"    # 低信息素边（极淡灰）
COLOR_EXACT = "#0F766E"     # 精确解参考线（青绿）

FONT_SANS = "Arial"
FONT_CN = "Microsoft YaHei UI"


def blend_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return f"#{int(r1 + (r2 - r1) * t):02x}{int(g1 + (g2 - g1) * t):02x}{int(b1 + (b2 - b1) * t):02x}"


class ACOTSPNatureApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("基于蚁群算法的旅行商问题（TSP）动态可视化 — 学术简约风格")
        self.root.configure(bg=BG_WIN)
        self.root.resizable(False, False)

        # 逻辑坐标系：0 ~ 1000（标准学术图坐标范围）
        self.coord_max = 1000.0
        self.canvas_w = 600
        self.canvas_h = 500
        self.pad_l, self.pad_r, self.pad_t, self.pad_b = 68, 24, 34, 48

        self.labels, self.points = generate_cities(
            n_cities=None,
            width=self.coord_max,
            height=self.coord_max,
            margin=90,
            min_dist=135,
        )
        self.solver = AntColonyTSPSolver(
            self.labels, self.points, n_ants=30, max_iter=70, alpha=1.0, beta=3.5, rho=0.18
        )

        self.is_running = False
        self.animating = False
        self.anim_progress = 0.0
        self.anim_tours = []
        self.after_id = None
        self.start_wall = 0.0
        self.elapsed = 0.0

        self._build_ui()
        self._render_scene(show_ants=False)
        self._draw_chart()
        self._update_panel("就绪")
        # 打开窗口后自动启动迭代演示
        self.root.after(400, self._auto_start)

    def _auto_start(self):
        if not self.is_running and self.solver.iteration == 0:
            self.toggle_run()

    # ---------- 逻辑坐标 <-> 画布像素 ----------
    def _to_px(self, x: float, y: float):
        pw = self.canvas_w - self.pad_l - self.pad_r
        ph = self.canvas_h - self.pad_t - self.pad_b
        px = self.pad_l + (x / self.coord_max) * pw
        py = self.pad_t + ((self.coord_max - y) / self.coord_max) * ph
        return px, py

    # ---------- UI 构建（极简白底论文排版） ----------
    def _build_ui(self):
        main = tk.Frame(self.root, bg=BG_WIN, padx=16, pady=12)
        main.pack(fill="both", expand=True)

        # 顶部简洁标题行
        hdr = tk.Frame(main, bg=BG_WIN)
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            hdr,
            text="蚁群算法求解旅行商问题（TSP）",
            font=(FONT_CN, 13, "bold"),
            fg=TEXT_DARK,
            bg=BG_WIN,
        ).pack(side="left")
        tk.Label(
            hdr,
            text="线条深浅与粗细表示信息素浓度",
            font=(FONT_CN, 9),
            fg=TEXT_MUTED,
            bg=BG_WIN,
        ).pack(side="right", pady=(3, 0))

        body = tk.Frame(main, bg=BG_WIN)
        body.pack(fill="both", expand=True)

        # 左侧主图（标准论文坐标框）
        left = tk.Frame(body, bg=BG_WIN)
        left.pack(side="left", padx=(0, 14))
        self.canvas = tk.Canvas(
            left, width=self.canvas_w, height=self.canvas_h, bg=BG_PLOT, highlightthickness=0
        )
        self.canvas.pack()

        # 图例行（学术横排）
        leg = tk.Frame(left, bg=BG_WIN)
        leg.pack(fill="x", pady=(2, 0))
        for col, txt, is_line in (
            (COLOR_START, "起点/终点 A", False),
            (COLOR_CITY, "地点节点", False),
            (COLOR_PH_HIGH, "信息素轨迹", True),
            (COLOR_BEST, "全局最优回路", True),
        ):
            sw = tk.Canvas(leg, width=18, height=12, bg=BG_WIN, highlightthickness=0)
            if is_line:
                sw.create_line(1, 6, 17, 6, fill=col, width=2.4 if col == COLOR_BEST else 1.4)
            else:
                sw.create_oval(4, 2, 12, 10, fill=col, outline="#FFFFFF", width=0.8)
            sw.pack(side="left", padx=(8, 3))
            tk.Label(leg, text=txt, font=(FONT_CN, 8), fg=TEXT_MUTED, bg=BG_WIN).pack(
                side="left", padx=(0, 8)
            )

        # 右侧极简指标与收敛图面板
        right = tk.Frame(body, bg=BG_WIN, width=320)
        right.pack(side="left", fill="y")

        # 面板标题
        b_hdr = tk.Frame(right, bg=BG_WIN)
        b_hdr.pack(fill="x", pady=(0, 4))
        tk.Label(
            b_hdr, text="收敛曲线", font=(FONT_CN, 11, "bold"), fg=TEXT_DARK, bg=BG_WIN
        ).pack(side="left")

        self.chart_w = 312
        self.chart_h = 185
        self.chart = tk.Canvas(
            right, width=self.chart_w, height=self.chart_h, bg=BG_PLOT, highlightthickness=0
        )
        self.chart.pack(pady=(0, 10))

        # 简洁指标表格（细顶/底线，模仿论文三线表）
        tbl_wrap = tk.Frame(right, bg=BG_PANEL, bd=1, relief="solid", highlightbackground=BORDER)
        tbl_wrap.pack(fill="x", pady=(0, 10))
        tbl = tk.Frame(tbl_wrap, bg=BG_PANEL, padx=10, pady=8)
        tbl.pack(fill="x")

        self.v_status = tk.StringVar()
        self.v_cities = tk.StringVar()
        self.v_iter = tk.StringVar()
        self.v_iter_len = tk.StringVar()
        self.v_best_len = tk.StringVar()
        self.v_exact_len = tk.StringVar()
        self.v_best_tour = tk.StringVar()

        rows = [
            ("运行状态", self.v_status, COLOR_START),
            ("地点数量", self.v_cities, TEXT_DARK),
            ("当前迭代", self.v_iter, TEXT_DARK),
            ("本代最短", self.v_iter_len, TEXT_MUTED),
            ("全局最优", self.v_best_len, COLOR_BEST),
            ("精确最优", self.v_exact_len, COLOR_EXACT),
        ]
        for i, (k, var, col) in enumerate(rows):
            tk.Label(tbl, text=k, font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_PANEL).grid(
                row=i, column=0, sticky="w", pady=1
            )
            tk.Label(tbl, textvariable=var, font=(FONT_CN, 9, "bold"), fg=col, bg=BG_PANEL).grid(
                row=i, column=1, sticky="w", padx=(14, 0), pady=1
            )

        tk.Frame(tbl, bg=BORDER, height=1).grid(row=len(rows), column=0, columnspan=2, sticky="ew", pady=5)
        tk.Label(tbl, text="最优路线", font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_PANEL).grid(
            row=len(rows) + 1, column=0, sticky="nw"
        )
        tk.Label(
            tbl,
            textvariable=self.v_best_tour,
            font=(FONT_SANS, 8, "bold"),
            fg=COLOR_BEST,
            bg=BG_PANEL,
            wraplength=210,
            justify="left",
        ).grid(row=len(rows) + 1, column=1, sticky="w", padx=(14, 0))

        # 精简参数行
        pf = tk.Frame(right, bg=BG_WIN)
        pf.pack(fill="x", pady=(0, 8))
        self.v_ants = tk.IntVar(value=30)
        self.v_max_iter = tk.IntVar(value=70)
        self.v_alpha = tk.DoubleVar(value=1.0)
        self.v_beta = tk.DoubleVar(value=3.5)
        self.v_rho = tk.DoubleVar(value=0.18)
        self.v_speed = tk.IntVar(value=65)

        for lbl, var, mn, mx, inc, r, c in (
            ("蚂蚁数", self.v_ants, 8, 80, 2, 0, 0),
            ("最大迭代", self.v_max_iter, 20, 200, 10, 0, 2),
            ("α", self.v_alpha, 0.2, 4.0, 0.1, 1, 0),
            ("β", self.v_beta, 0.5, 6.0, 0.1, 1, 2),
            ("ρ", self.v_rho, 0.05, 0.7, 0.05, 2, 0),
        ):
            tk.Label(pf, text=lbl, font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_WIN).grid(
                row=r, column=c, sticky="w", pady=2
            )
            tk.Spinbox(
                pf, from_=mn, to=mx, increment=inc, textvariable=var, width=6,
                font=(FONT_SANS, 9), bg=BG_PANEL, fg=TEXT_DARK,
                relief="solid", bd=1, command=self._sync_params,
            ).grid(row=r, column=c + 1, sticky="w", padx=(5, 16), pady=2)

        tk.Label(pf, text="速度", font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_WIN).grid(
            row=2, column=2, sticky="w", pady=2
        )
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TScale", background=BG_WIN, troughcolor=BORDER)
        ttk.Scale(pf, from_=10, to=100, variable=self.v_speed, orient="horizontal", length=66).grid(
            row=2, column=3, sticky="w", padx=(5, 0), pady=2
        )

        # 简洁学术按钮栏
        bf = tk.Frame(right, bg=BG_WIN)
        bf.pack(fill="x", pady=(4, 0))
        self.btn_start = self._btn(bf, "开始", COLOR_CITY, "#163A5A", "#FFFFFF", self.toggle_run)
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=3)
        self._btn(bf, "单步", BG_PANEL, "#E2E8F0", TEXT_DARK, self.single_step, border=True).grid(
            row=0, column=1, sticky="ew", pady=3
        )
        self._btn(bf, "重置", BG_PANEL, "#E2E8F0", TEXT_DARK, self.reset_colony, border=True).grid(
            row=1, column=0, sticky="ew", padx=(0, 5), pady=3
        )
        self._btn(bf, "随机新地点 (6–12)", BG_PANEL, "#E2E8F0", TEXT_DARK, self.new_cities, border=True).grid(
            row=1, column=1, sticky="ew", pady=3
        )
        self._btn(
            bf, "导出高清论文图 (300 DPI)", COLOR_BEST, "#991B1B", "#FFFFFF", self.export_figure
        ).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        bf.columnconfigure(0, weight=1)
        bf.columnconfigure(1, weight=1)

    def _btn(self, parent, text, bg, abg, fg, cmd, border=False):
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            font=(FONT_CN, 9, "bold"),
            fg=fg,
            bg=bg,
            activebackground=abg,
            activeforeground=fg,
            relief="solid" if border else "flat",
            bd=1 if border else 0,
            cursor="hand2",
            pady=5,
        )

    # ---------- 学术主图渲染 ----------
    def _draw_axes(self, cv: tk.Canvas):
        x0, y0 = self.pad_l, self.pad_t
        x1, y1 = self.canvas_w - self.pad_r, self.canvas_h - self.pad_b

        # 极淡网格与刻度
        for val in range(0, 1001, 200):
            px, py = self._to_px(val, val)
            cv.create_line(px, y0, px, y1, fill=GRID_COLOR, width=0.8)
            cv.create_line(x0, py, x1, py, fill=GRID_COLOR, width=0.8)
            # X 刻度
            cv.create_line(px, y1, px, y1 + 4, fill=AXIS_COLOR, width=1)
            cv.create_text(px, y1 + 14, text=str(val), font=(FONT_SANS, 8), fill=TEXT_DARK)
            # Y 刻度
            cv.create_line(x0 - 4, py, x0, py, fill=AXIS_COLOR, width=1)
            cv.create_text(x0 - 9, py, text=str(val), anchor="e", font=(FONT_SANS, 8), fill=TEXT_DARK)

        # 四周极细边框（经典 Matplotlib / Nature 框线）
        cv.create_rectangle(x0, y0, x1, y1, outline=AXIS_COLOR, width=1.1)
        cv.create_text((x0 + x1) / 2, y1 + 32, text="横坐标 x", font=(FONT_CN, 9), fill=TEXT_DARK)
        cv.create_text(18, (y0 + y1) / 2, text="纵坐标 y", font=(FONT_CN, 9), fill=TEXT_DARK, angle=90)

    def _render_scene(self, show_ants: bool = False, progress: float = 0.0, converged: bool = False):
        cv = self.canvas
        cv.delete("all")
        self._draw_axes(cv)

        n = self.solver.n
        pts = [self._to_px(x, y) for (x, y) in self.solver.points]
        ph = self.solver.pheromone

        max_tau = max((ph[i][j] for i in range(n) for j in range(i + 1, n)), default=1.0)
        min_tau = self.solver.tau_min
        span = max(max_tau - min_tau, 0.01)

        best_edges = set()
        if self.solver.best_tour:
            for k in range(len(self.solver.best_tour) - 1):
                u, v = self.solver.best_tour[k], self.solver.best_tour[k + 1]
                best_edges.add((min(u, v), max(u, v)))

        # 1) 信息素边（淡 -> 浓，过淡直接隐藏）
        edges = []
        for i in range(n):
            for j in range(i + 1, n):
                ratio = (ph[i][j] - min_tau) / span
                edges.append((ratio, i, j))
        edges.sort(key=lambda x: x[0])

        hide_thresh = 0.14 if converged else (0.05 if self.solver.iteration > 3 else 0.0)
        for ratio, i, j in edges:
            if (i, j) in best_edges:
                continue
            if ratio < hide_thresh:
                continue
            if self.solver.iteration == 0:
                col = "#E2E8F0"
                w = 0.7
            else:
                s = math.pow(max(0.0, min(1.0, ratio)), 1.45)
                col = blend_hex("#EEF2F6", COLOR_PH_HIGH, 0.08 + 0.85 * s)
                w = 0.6 + 2.4 * s
            cv.create_line(pts[i][0], pts[i][1], pts[j][0], pts[j][1], fill=col, width=w)

        # 2) 全局最优回路（学术朱红实线 + 简洁箭头）
        if self.solver.best_tour:
            bt = self.solver.best_tour
            coords = []
            for idx in bt:
                coords.extend([pts[idx][0], pts[idx][1]])
            cv.create_line(*coords, fill=COLOR_BEST, width=2.4, capstyle="round", joinstyle="round")

        # 3) 蚂蚁游走动态轨迹（极简细点）
        if show_ants and self.anim_tours:
            for a_idx, tour in enumerate(self.anim_tours[:3]):
                acol = COLOR_BEST if a_idx == 0 else COLOR_ITER
                max_seg = len(tour) - 1
                pf = min(progress, float(max_seg))
                i0 = int(pf)
                frac = pf - i0
                if i0 < max_seg:
                    p1, p2 = pts[tour[i0]], pts[tour[i0 + 1]]
                    ax = p1[0] + (p2[0] - p1[0]) * frac
                    ay = p1[1] + (p2[1] - p1[1]) * frac
                else:
                    ax, ay = pts[tour[-1]]
                if a_idx == 0:
                    cv.create_line(
                        pts[tour[i0]][0], pts[tour[i0]][1], ax, ay, fill=COLOR_BEST, width=1.6, dash=(3, 2)
                    )
                rad = 4.2 if a_idx == 0 else 3.0
                cv.create_oval(ax - rad, ay - rad, ax + rad, ay + rad, fill=acol, outline="#FFFFFF", width=0.8)

        # 4) 城市节点与字母标签（清爽论文圆点 + 外侧标签）
        for i, (px, py) in enumerate(pts):
            is_start = (i == 0)
            rad = 9.0 if is_start else 7.0
            fcol = COLOR_START if is_start else COLOR_CITY
            cv.create_oval(px - rad, py - rad, px + rad, py + rad, fill=fcol, outline="#FFFFFF", width=1.5)
            # 标签放在圆点右上微偏，清晰不压线
            cv.create_text(
                px, py - rad - 9,
                text=self.solver.labels[i],
                fill=TEXT_DARK,
                font=(FONT_CN, 9, "bold"),
            )

        # 左下角极简论文角标（复刻 Nature 图注信息）
        best_s = f"{self.solver.best_length:.1f}" if self.solver.best_length is not None else "—"
        cv.create_text(
            self.pad_l + 10,
            self.canvas_h - self.pad_b - 12,
            text=f"迭代次数: {self.solver.iteration}    最短距离 = {best_s}",
            anchor="w",
            font=(FONT_CN, 9),
            fill=COLOR_BEST,
        )

    def _draw_chart(self):
        cv = self.chart
        cv.delete("all")
        w, h = self.chart_w, self.chart_h
        pl, pr, pt, pb = 42, 12, 14, 30

        cv.create_line(pl, pt, pl, h - pb, fill=AXIS_COLOR, width=1)
        cv.create_line(pl, h - pb, w - pr, h - pb, fill=AXIS_COLOR, width=1)

        hb = self.solver.history_best
        hi = self.solver.history_iter_best
        if not hb:
            cv.create_text(w / 2, (pt + h - pb) / 2, text="等待迭代数据...", fill=TEXT_MUTED, font=(FONT_CN, 9))
            return

        vals = hb + hi + [self.solver.exact_length]
        y_min = max(0.0, min(vals) * 0.92)
        y_max = max(vals) * 1.05
        if y_max <= y_min:
            y_max = y_min + 10.0
        n_total = max(len(hb), 10)

        def to_xy(i, v):
            x = pl + (i / max(n_total - 1, 1)) * (w - pl - pr)
            y = h - pb - ((v - y_min) / (y_max - y_min)) * (h - pt - pb)
            return x, y

        for tv in (y_min, (y_min + y_max) / 2, y_max):
            _, ty = to_xy(0, tv)
            cv.create_line(pl, ty, w - pr, ty, fill=GRID_COLOR, width=0.8)
            cv.create_text(pl - 5, ty, text=f"{int(tv)}", anchor="e", font=(FONT_SANS, 7), fill=TEXT_DARK)

        # 精确最优参考虚线
        _, ey = to_xy(0, self.solver.exact_length)
        cv.create_line(pl, ey, w - pr, ey, fill=COLOR_EXACT, width=1.1, dash=(4, 3))
        cv.create_text(
            w - pr - 2, ey - 7, text=f"精确解 = {self.solver.exact_length:.1f}",
            anchor="e", font=(FONT_CN, 7), fill=COLOR_EXACT,
        )

        pts_i = []
        for i, v in enumerate(hi):
            pts_i.extend(to_xy(i, v))
        if len(pts_i) >= 4:
            cv.create_line(*pts_i, fill="#94A3B8", width=1.2)

        pts_b = []
        for i, v in enumerate(hb):
            pts_b.extend(to_xy(i, v))
        if len(pts_b) >= 4:
            cv.create_line(*pts_b, fill=COLOR_BEST, width=2.0)

        cv.create_text((pl + w - pr) / 2, h - 9, text="迭代次数", font=(FONT_CN, 8), fill=TEXT_DARK)
        cv.create_text(pl + 4, pt - 6, text="路径总长度", anchor="w", font=(FONT_CN, 8), fill=TEXT_MUTED)

    def _update_panel(self, status_text: str):
        self.v_status.set(status_text)
        self.v_cities.set(f"{self.solver.n}  (A – {self.solver.labels[-1]})")
        self.v_iter.set(f"{self.solver.iteration} / {self.solver.max_iter}")
        self.v_iter_len.set(
            f"{self.solver.last_iter_best_len:.1f}" if self.solver.last_iter_best_len is not None else "—"
        )
        self.v_best_len.set(
            f"{self.solver.best_length:.1f}" if self.solver.best_length is not None else "—"
        )
        self.v_exact_len.set(f"{self.solver.exact_length:.1f}")
        self.v_best_tour.set(self.solver.tour_to_str(self.solver.best_tour))

    def _sync_params(self):
        try:
            self.solver.n_ants = max(6, min(100, int(self.v_ants.get())))
            self.solver.max_iter = max(10, min(500, int(self.v_max_iter.get())))
            self.solver.alpha = max(0.1, float(self.v_alpha.get()))
            self.solver.beta = max(0.1, float(self.v_beta.get()))
            self.solver.rho = max(0.01, min(0.95, float(self.v_rho.get())))
        except (ValueError, tk.TclError):
            pass

    # ---------- 动画控制 ----------
    def _schedule(self, delay_ms: int):
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
        self.after_id = self.root.after(delay_ms, self._tick)

    def _tick(self):
        self.after_id = None
        if not self.is_running:
            return
        speed = max(10, min(100, int(self.v_speed.get())))
        if self.animating:
            self.anim_progress += 0.16 + (speed / 100.0) * 0.55
            self.elapsed = time.perf_counter() - self.start_wall
            self._render_scene(show_ants=True, progress=self.anim_progress, converged=False)
            self._update_panel("迭代寻优中...")
            if self.anim_progress >= self.solver.n:
                self.animating = False
                if self.solver.iteration >= self.solver.max_iter:
                    self._finish()
                    return
                self._schedule(18)
            else:
                self._schedule(20)
            return

        if self.solver.iteration >= self.solver.max_iter:
            self._finish()
            return

        self._sync_params()
        self.solver.step_iteration()
        self.elapsed = time.perf_counter() - self.start_wall
        self._draw_chart()
        self.anim_tours = self.solver.last_ant_tours
        self.anim_progress = 0.0

        if speed >= 96:
            self._render_scene(show_ants=False, converged=(self.solver.iteration >= self.solver.max_iter))
            self._update_panel("高速收敛中...")
            self._schedule(28)
        else:
            self.animating = True
            self._schedule(16)

    def _finish(self):
        self.is_running = False
        self.animating = False
        self.btn_start.config(text="开始", bg=COLOR_CITY, activebackground="#163A5A")
        self._render_scene(show_ants=False, converged=True)
        is_exact = (
            self.solver.best_length is not None
            and abs(self.solver.best_length - self.solver.exact_length) < 1e-3
        )
        self._update_panel("已收敛（达到精确最优）" if is_exact else "已收敛")

    def toggle_run(self):
        if self.is_running:
            self._stop()
            self._update_panel("已暂停")
        else:
            if self.solver.iteration >= self.solver.max_iter:
                self.solver.reset()
                self.elapsed = 0.0
                self._draw_chart()
            self._sync_params()
            self.start_wall = time.perf_counter() - self.elapsed
            self.is_running = True
            self.btn_start.config(text="暂停", bg=COLOR_BEST, activebackground="#991B1B")
            self._tick()

    def single_step(self):
        self._stop()
        self._sync_params()
        self.solver.step_iteration()
        self._render_scene(show_ants=False, converged=(self.solver.iteration >= self.solver.max_iter))
        self._draw_chart()
        self._update_panel(f"已完成第 {self.solver.iteration} 代")

    def reset_colony(self):
        self._stop()
        self._sync_params()
        self.solver.reset()
        self.elapsed = 0.0
        self._render_scene(show_ants=False, converged=False)
        self._draw_chart()
        self._update_panel("已重置信息素")

    def new_cities(self):
        self._stop()
        self.labels, self.points = generate_cities(
            n_cities=None, width=self.coord_max, height=self.coord_max, margin=90, min_dist=135
        )
        self._sync_params()
        self.solver.set_cities(self.labels, self.points)
        self.elapsed = 0.0
        self._render_scene(show_ants=False, converged=False)
        self._draw_chart()
        self._update_panel(f"已生成 {self.solver.n} 个新地点")

    def export_figure(self):
        """导出 300 DPI Nature 期刊风格双联高清图（路径收敛图 + 收敛曲线）。"""
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            messagebox.showerror("缺少依赖", "导出 300 DPI PNG 需要安装 matplotlib。")
            return

        plt.rcParams["font.family"] = "sans-serif"
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
        plt.rcParams["axes.linewidth"] = 0.9

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 4.2), gridspec_kw={"width_ratios": [1.35, 1.0]})
        fig.patch.set_facecolor("white")

        n = self.solver.n
        pts = self.solver.points
        ph = self.solver.pheromone
        max_tau = max((ph[i][j] for i in range(n) for j in range(i + 1, n)), default=1.0)
        min_tau = self.solver.tau_min
        span = max(max_tau - min_tau, 0.01)

        best_edges = set()
        if self.solver.best_tour:
            for k in range(len(self.solver.best_tour) - 1):
                u, v = self.solver.best_tour[k], self.solver.best_tour[k + 1]
                best_edges.add((min(u, v), max(u, v)))

        # (a) 信息素与最优回路
        for i in range(n):
            for j in range(i + 1, n):
                if (i, j) in best_edges:
                    continue
                ratio = (ph[i][j] - min_tau) / span
                if ratio < 0.12:
                    continue
                s = math.pow(max(0.0, min(1.0, ratio)), 1.45)
                ax1.plot(
                    [pts[i][0], pts[j][0]], [pts[i][1], pts[j][1]],
                    color=COLOR_PH_HIGH, alpha=0.06 + 0.72 * s, lw=0.5 + 1.8 * s, zorder=1,
                )

        if self.solver.best_tour:
            xs = [pts[i][0] for i in self.solver.best_tour]
            ys = [pts[i][1] for i in self.solver.best_tour]
            ax1.plot(xs, ys, color=COLOR_BEST, lw=2.0, zorder=2, label="Optimal tour")

        for i, (x, y) in enumerate(pts):
            is_s = (i == 0)
            ax1.scatter(
                [x], [y], s=68 if is_s else 46,
                c=COLOR_START if is_s else COLOR_CITY,
                edgecolors="white", linewidths=0.9, zorder=3,
            )
            ax1.text(x, y + 26, self.solver.labels[i], ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=TEXT_DARK)

        best_s = f"{self.solver.best_length:.1f}" if self.solver.best_length is not None else "—"
        ax1.text(
            0.03, 0.03, f"迭代次数: {self.solver.iteration}    最短距离 = {best_s}",
            transform=ax1.transAxes, fontsize=8.5, color=COLOR_BEST,
        )
        ax1.set_xlim(0, 1000)
        ax1.set_ylim(0, 1000)
        ax1.set_xlabel("横坐标 x", fontsize=9.5)
        ax1.set_ylabel("纵坐标 y", fontsize=9.5)
        ax1.set_title("蚁群算法求解旅行商问题（TSP）", fontsize=10.5, fontweight="bold", pad=8)
        ax1.text(-0.14, 1.06, "a", transform=ax1.transAxes, fontsize=13, fontweight="bold", va="top")
        ax1.tick_params(labelsize=8)
        ax1.grid(color="#F1F5F9", linewidth=0.6)

        # (b) 收敛曲线
        if self.solver.history_best:
            iters = list(range(1, len(self.solver.history_best) + 1))
            ax2.plot(iters, self.solver.history_iter_best, color="#94A3B8", lw=1.0, label="本代最优")
            ax2.plot(iters, self.solver.history_best, color=COLOR_BEST, lw=1.9, label="全局最优")
            ax2.axhline(self.solver.exact_length, color=COLOR_EXACT, ls="--", lw=1.1, label=f"精确最优 ({self.solver.exact_length:.1f})")
            ax2.legend(frameon=False, fontsize=8, loc="upper right")
        ax2.set_xlabel("迭代次数", fontsize=9.5)
        ax2.set_ylabel("路径总长度", fontsize=9.5)
        ax2.set_title("收敛曲线", fontsize=10.5, fontweight="bold", pad=8)
        ax2.text(-0.18, 1.06, "b", transform=ax2.transAxes, fontsize=13, fontweight="bold", va="top")
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)
        ax2.tick_params(labelsize=8)
        ax2.grid(color="#F1F5F9", linewidth=0.6)

        out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aco_tsp_figure.png")
        plt.tight_layout(w_pad=2.4)
        plt.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
        plt.close(fig)
        messagebox.showinfo("导出成功", f"已导出 300 DPI Nature 风格论文图：\n{out_path}")

    def _stop(self):
        if self.is_running:
            self.is_running = False
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
                self.after_id = None
        self.animating = False
        self.btn_start.config(text="开始", bg=COLOR_CITY, activebackground="#163A5A")


def main():
    root = tk.Tk()
    ACOTSPNatureApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
