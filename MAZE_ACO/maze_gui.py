# -*- coding: utf-8 -*-
"""
Nature 期刊极简风格（中文版）—— 20×20 迷宫蚁群最优路径搜索可视化系统
作者：杨译翔

运行方式：
    python maze_gui.py

特性：
1. 纯白极简学术风格（与 TSP_ACO 统一），全部中文界面。
2. 20×20 复杂网格迷宫，蚂蚁严格只能上下左右 4 方向移动。
3. 支持“随机障碍物”和“随机复杂迷宫”两种随机生成方式，也可鼠标点击自由编辑墙体。
4. 实时展示信息素热力底色、多只蚂蚁连续游走动画、收敛曲线以及一键导出 300 DPI 高清论文图。
"""

import math
import os
import time
import tkinter as tk
from tkinter import messagebox, ttk

from aco_maze import (
    AntColonyMazeSolver,
    END_POS,
    GRID_SIZE,
    START_POS,
    generate_complex_maze,
    generate_random_obstacles,
)

# ---------- 与 TSP_ACO 统一的 Nature 极简白底学术配色 ----------
BG_WIN = "#FFFFFF"
BG_PLOT = "#FFFFFF"
BG_PANEL = "#F8FAFC"
BORDER = "#CBD5E1"
AXIS_COLOR = "#1E293B"
GRID_LINE = "#E2E8F0"
TEXT_DARK = "#0F172A"
TEXT_MUTED = "#475569"

WALL_COLOR = "#334155"      # 冷深灰障碍墙
CELL_EMPTY = "#FFFFFF"      # 通道白底
COLOR_START = "#0F766E"     # 起点 S（深青绿）
COLOR_END = "#B91C1C"       # 终点 E（学术朱红）
COLOR_BEST = "#B91C1C"      # 全局最优路径（学术朱红）
COLOR_ITER = "#1F4E79"      # 本代最优路径（深海蓝）
COLOR_PH = "#1F4E79"        # 信息素热力主色（深海蓝）
COLOR_REF = "#0F766E"       # 精确最短参考线（深青绿）

ANT_COLORS = ["#B91C1C", "#1F4E79", "#0F766E", "#64748B", "#7C3AED"]

FONT_CN = "Microsoft YaHei UI"
FONT_SANS = "Arial"


def blend_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return f"#{int(r1 + (r2 - r1) * t):02x}{int(g1 + (g2 - g1) * t):02x}{int(b1 + (b2 - b1) * t):02x}"


class ACOMazeNatureApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("基于蚁群算法的 20×20 迷宫最优路径搜索可视化 — 学术简约风格")
        self.root.configure(bg=BG_WIN)
        self.root.resizable(False, False)

        self.grid_size = GRID_SIZE
        self.cell_size = 25
        self.pad = 12
        self.canvas_px = self.grid_size * self.cell_size + self.pad * 2

        # 初始生成一个 20x20 随机复杂带环迷宫
        self.maze = generate_complex_maze(self.grid_size, START_POS, END_POS, braid_prob=0.25)
        self.solver = AntColonyMazeSolver(
            self.maze, start=START_POS, end=END_POS, n_ants=36, max_iter=80
        )

        self.is_running = False
        self.animating = False
        self.anim_step = 0.0
        self.anim_paths = []
        self.anim_max_len = 0
        self.after_id = None
        self.start_wall = 0.0
        self.elapsed = 0.0

        self.cell_rects = [[None for _ in range(self.grid_size)] for _ in range(self.grid_size)]
        self.dynamic_ids = []

        self._build_ui()
        self._draw_static_grid()
        self._draw_chart()
        self._update_panel("就绪")
        # 窗口打开后自动启动演示动画
        self.root.after(420, self._auto_start)

    def _auto_start(self):
        if not self.is_running and self.solver.iteration == 0:
            self.toggle_run()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        main = tk.Frame(self.root, bg=BG_WIN, padx=16, pady=12)
        main.pack(fill="both", expand=True)

        # 顶部标题栏
        hdr = tk.Frame(main, bg=BG_WIN)
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            hdr,
            text="蚁群算法求解 20×20 迷宫最优路径",
            font=(FONT_CN, 13, "bold"),
            fg=TEXT_DARK,
            bg=BG_WIN,
        ).pack(side="left")
        tk.Label(
            hdr,
            text="仅限上下左右移动 · 点击格子可编辑障碍",
            font=(FONT_CN, 9),
            fg=TEXT_MUTED,
            bg=BG_WIN,
        ).pack(side="right", pady=(3, 0))

        body = tk.Frame(main, bg=BG_WIN)
        body.pack(fill="both", expand=True)

        # 左侧迷宫画布
        left = tk.Frame(body, bg=BG_WIN)
        left.pack(side="left", padx=(0, 14))

        self.canvas = tk.Canvas(
            left,
            width=self.canvas_px,
            height=self.canvas_px,
            bg=BG_PLOT,
            highlightthickness=0,
            cursor="hand2",
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_canvas_click)

        leg = tk.Frame(left, bg=BG_WIN)
        leg.pack(fill="x", pady=(4, 0))
        for col, txt, is_line in (
            (COLOR_START, "起点 S", False),
            (COLOR_END, "终点 E", False),
            (WALL_COLOR, "障碍物", False),
            ("#93B4D1", "信息素", False),
            (COLOR_ITER, "本代最优", True),
            (COLOR_BEST, "全局最优", True),
        ):
            sw = tk.Canvas(leg, width=16, height=12, bg=BG_WIN, highlightthickness=0)
            if is_line:
                sw.create_line(1, 6, 15, 6, fill=col, width=2.4 if col == COLOR_BEST else 1.5)
            else:
                sw.create_rectangle(2, 2, 12, 10, fill=col, outline=BORDER)
            sw.pack(side="left", padx=(6, 2))
            tk.Label(leg, text=txt, font=(FONT_CN, 8), fg=TEXT_MUTED, bg=BG_WIN).pack(
                side="left", padx=(0, 6)
            )

        # 右侧控制与监控面板
        right = tk.Frame(body, bg=BG_WIN, width=326)
        right.pack(side="left", fill="y")

        tk.Label(
            right, text="收敛曲线", font=(FONT_CN, 11, "bold"), fg=TEXT_DARK, bg=BG_WIN
        ).pack(anchor="w", pady=(0, 4))

        self.chart_w = 318
        self.chart_h = 165
        self.chart = tk.Canvas(
            right, width=self.chart_w, height=self.chart_h, bg=BG_PLOT, highlightthickness=0
        )
        self.chart.pack(pady=(0, 8))

        # 简洁指标表格
        tbl_wrap = tk.Frame(right, bg=BG_PANEL, bd=1, relief="solid")
        tbl_wrap.pack(fill="x", pady=(0, 8))
        tbl = tk.Frame(tbl_wrap, bg=BG_PANEL, padx=10, pady=7)
        tbl.pack(fill="x")

        self.v_status = tk.StringVar()
        self.v_iter = tk.StringVar()
        self.v_reached = tk.StringVar()
        self.v_iter_best = tk.StringVar()
        self.v_global_best = tk.StringVar()
        self.v_ref_best = tk.StringVar()
        self.v_time = tk.StringVar()

        for i, (k, var, col) in enumerate((
            ("运行状态", self.v_status, COLOR_START),
            ("当前迭代", self.v_iter, TEXT_DARK),
            ("抵达蚂蚁", self.v_reached, TEXT_DARK),
            ("本代最短", self.v_iter_best, COLOR_ITER),
            ("全局最优", self.v_global_best, COLOR_BEST),
            ("理论最短", self.v_ref_best, COLOR_REF),
            ("累计耗时", self.v_time, TEXT_MUTED),
        )):
            tk.Label(tbl, text=k, font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_PANEL).grid(
                row=i, column=0, sticky="w", pady=1
            )
            tk.Label(tbl, textvariable=var, font=(FONT_CN, 9, "bold"), fg=col, bg=BG_PANEL).grid(
                row=i, column=1, sticky="w", padx=(14, 0), pady=1
            )

        # 参数区
        pf = tk.Frame(right, bg=BG_WIN)
        pf.pack(fill="x", pady=(0, 6))

        self.v_ants = tk.IntVar(value=36)
        self.v_max_iter = tk.IntVar(value=80)
        self.v_alpha = tk.DoubleVar(value=1.1)
        self.v_beta = tk.DoubleVar(value=2.6)
        self.v_rho = tk.DoubleVar(value=0.22)
        self.v_speed = tk.IntVar(value=72)

        for lbl, var, mn, mx, inc, r, c in (
            ("蚂蚁数", self.v_ants, 10, 100, 2, 0, 0),
            ("最大迭代", self.v_max_iter, 20, 250, 10, 0, 2),
            ("α", self.v_alpha, 0.2, 4.0, 0.1, 1, 0),
            ("β", self.v_beta, 0.5, 5.0, 0.1, 1, 2),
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

        # 控制按钮栏
        bf = tk.Frame(right, bg=BG_WIN)
        bf.pack(fill="x", pady=(4, 0))
        self.btn_start = self._btn(bf, "开始", COLOR_ITER, "#163A5A", "#FFFFFF", self.toggle_run)
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=3)
        self._btn(bf, "单步", BG_PANEL, "#E2E8F0", TEXT_DARK, self.single_step, border=True).grid(
            row=0, column=1, sticky="ew", pady=3
        )
        self._btn(bf, "随机障碍物", BG_PANEL, "#E2E8F0", TEXT_DARK, self.new_random_obstacles, border=True).grid(
            row=1, column=0, sticky="ew", padx=(0, 5), pady=3
        )
        self._btn(bf, "随机复杂迷宫", BG_PANEL, "#E2E8F0", TEXT_DARK, self.new_complex_maze, border=True).grid(
            row=1, column=1, sticky="ew", pady=3
        )
        self._btn(bf, "重置蚁群", BG_PANEL, "#E2E8F0", TEXT_DARK, self.reset_colony, border=True).grid(
            row=2, column=0, sticky="ew", padx=(0, 5), pady=3
        )
        self._btn(bf, "清空内墙", BG_PANEL, "#E2E8F0", TEXT_DARK, self.clear_inner_walls, border=True).grid(
            row=2, column=1, sticky="ew", pady=3
        )
        self._btn(
            bf, "导出高清论文图 (300 DPI)", COLOR_BEST, "#991B1B", "#FFFFFF", self.export_figure
        ).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(5, 0))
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

    # ---------- 迷宫网格与动画绘制 ----------
    def _bounds(self, r: int, c: int):
        x0 = self.pad + c * self.cell_size
        y0 = self.pad + r * self.cell_size
        return x0, y0, x0 + self.cell_size, y0 + self.cell_size

    def _center(self, r: float, c: float):
        return self.pad + (c + 0.5) * self.cell_size, self.pad + (r + 0.5) * self.cell_size

    def _draw_static_grid(self):
        self.canvas.delete("all")
        self.dynamic_ids.clear()

        for r in range(self.grid_size):
            for c in range(self.grid_size):
                x0, y0, x1, y1 = self._bounds(r, c)
                if self.maze[r][c] == 1:
                    rect = self.canvas.create_rectangle(
                        x0, y0, x1, y1, fill=WALL_COLOR, outline="#475569", width=0.6
                    )
                else:
                    rect = self.canvas.create_rectangle(
                        x0, y0, x1, y1, fill=CELL_EMPTY, outline=GRID_LINE, width=0.6
                    )
                self.cell_rects[r][c] = rect

        # 外部精细学术框线
        self.canvas.create_rectangle(
            self.pad,
            self.pad,
            self.pad + self.grid_size * self.cell_size,
            self.pad + self.grid_size * self.cell_size,
            outline=AXIS_COLOR,
            width=1.2,
        )
        self._update_heatmap()
        self._draw_markers_on_top()

    def _update_heatmap(self):
        max_tau = max(
            (
                self.solver.pheromone[r][c]
                for r in range(self.grid_size)
                for c in range(self.grid_size)
                if self.maze[r][c] == 0
            ),
            default=1.0,
        )
        min_tau = self.solver.tau_min
        span = max(max_tau - min_tau, 0.4)

        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if self.maze[r][c] == 1 or (r, c) in (START_POS, END_POS):
                    continue
                if self.solver.iteration == 0:
                    self.canvas.itemconfig(self.cell_rects[r][c], fill=CELL_EMPTY)
                else:
                    ratio = (self.solver.pheromone[r][c] - min_tau) / span
                    s = math.pow(max(0.0, min(1.0, ratio)), 0.75)
                    col = blend_hex("#FFFFFF", "#7DA3C6", s * 0.85)
                    self.canvas.itemconfig(self.cell_rects[r][c], fill=col)

    def _clear_dynamic(self):
        for iid in self.dynamic_ids:
            self.canvas.delete(iid)
        self.dynamic_ids.clear()

    def _draw_polyline(self, path, color, width, dash=None):
        if not path or len(path) < 2:
            return
        coords = []
        for r, c in path:
            coords.extend(self._center(r, c))
        kw = dict(fill=color, width=width, capstyle="round", joinstyle="round")
        if dash:
            kw["dash"] = dash
        self.dynamic_ids.append(self.canvas.create_line(*coords, **kw))

    def _draw_markers_on_top(self):
        for pos, col, txt in ((START_POS, COLOR_START, "S"), (END_POS, COLOR_END, "E")):
            x0, y0, x1, y1 = self._bounds(pos[0], pos[1])
            self.dynamic_ids.append(
                self.canvas.create_rectangle(
                    x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill=col, outline="#FFFFFF", width=1.0
                )
            )
            cx, cy = self._center(pos[0], pos[1])
            self.dynamic_ids.append(
                self.canvas.create_text(
                    cx, cy, text=txt, fill="#FFFFFF", font=(FONT_SANS, 9, "bold")
                )
            )

    def _draw_animation_frame(self, step_f: float):
        self._clear_dynamic()
        if self.solver.best_path:
            self._draw_polyline(self.solver.best_path, COLOR_BEST, 3.0)
        if self.solver.last_iter_best_path and self.solver.last_iter_best_path != self.solver.best_path:
            self._draw_polyline(self.solver.last_iter_best_path, COLOR_ITER, 1.5, dash=(4, 3))

        for idx, path in enumerate(self.anim_paths[:5]):
            if len(path) < 2:
                continue
            col = ANT_COLORS[idx % len(ANT_COLORS)]
            max_i = len(path) - 1
            cf = min(step_f, float(max_i))
            i0 = int(cf)
            frac = cf - i0
            if i0 < max_i:
                r = path[i0][0] + (path[i0 + 1][0] - path[i0][0]) * frac
                c = path[i0][1] + (path[i0 + 1][1] - path[i0][1]) * frac
            else:
                r, c = float(path[max_i][0]), float(path[max_i][1])

            tail_start = max(0, i0 - 6)
            tpts = []
            for p in path[tail_start : i0 + 1]:
                tpts.extend(self._center(p[0], p[1]))
            cx, cy = self._center(r, c)
            tpts.extend([cx, cy])
            if len(tpts) >= 4:
                self.dynamic_ids.append(
                    self.canvas.create_line(*tpts, fill=col, width=2.2, capstyle="round", joinstyle="round")
                )
            rad = 4.2 if idx == 0 else 3.2
            self.dynamic_ids.append(
                self.canvas.create_oval(
                    cx - rad, cy - rad, cx + rad, cy + rad, fill=col, outline="#FFFFFF", width=0.9
                )
            )
        self._draw_markers_on_top()

    def _draw_resting(self):
        self._clear_dynamic()
        if self.solver.last_iter_best_path and self.solver.last_iter_best_path != self.solver.best_path:
            self._draw_polyline(self.solver.last_iter_best_path, COLOR_ITER, 1.5, dash=(4, 3))
        if self.solver.best_path:
            self._draw_polyline(self.solver.best_path, COLOR_BEST, 3.2)
        self._draw_markers_on_top()

    # ---------- 收敛曲线 ----------
    def _draw_chart(self):
        cv = self.chart
        cv.delete("all")
        w, h = self.chart_w, self.chart_h
        pl, pr, pt, pb = 42, 12, 14, 28

        cv.create_line(pl, pt, pl, h - pb, fill=AXIS_COLOR, width=1)
        cv.create_line(pl, h - pb, w - pr, h - pb, fill=AXIS_COLOR, width=1)

        hb = self.solver.history_best
        hi = self.solver.history_iter_best
        vals = [v for v in (hb + hi) if v is not None]
        if self.solver.ref_length is not None:
            vals.append(self.solver.ref_length)

        if not hb or not vals:
            cv.create_text(
                w / 2, (pt + h - pb) / 2, text="等待迭代数据...", fill=TEXT_MUTED, font=(FONT_CN, 9)
            )
            return

        y_min = max(0, min(vals) - 4)
        y_max = max(vals) + 6
        if y_max <= y_min:
            y_max = y_min + 10
        n_total = max(len(hb), 10)

        def to_xy(i, v):
            x = pl + (i / max(n_total - 1, 1)) * (w - pl - pr)
            y = h - pb - ((v - y_min) / (y_max - y_min)) * (h - pt - pb)
            return x, y

        for tv in (y_min, (y_min + y_max) / 2, y_max):
            _, ty = to_xy(0, tv)
            cv.create_line(pl, ty, w - pr, ty, fill="#F1F5F9", width=0.8)
            cv.create_text(pl - 5, ty, text=f"{int(tv)}", anchor="e", font=(FONT_SANS, 7), fill=TEXT_DARK)

        if self.solver.ref_length is not None:
            _, ry = to_xy(0, self.solver.ref_length)
            cv.create_line(pl, ry, w - pr, ry, fill=COLOR_REF, width=1.1, dash=(4, 3))
            cv.create_text(
                w - pr - 2, ry - 7, text=f"理论最短 = {self.solver.ref_length}",
                anchor="e", font=(FONT_CN, 7), fill=COLOR_REF,
            )

        pi = []
        for i, v in enumerate(hi):
            if v is not None:
                pi.extend(to_xy(i, v))
        if len(pi) >= 4:
            cv.create_line(*pi, fill="#94A3B8", width=1.2)

        pb_pts = []
        for i, v in enumerate(hb):
            if v is not None:
                pb_pts.extend(to_xy(i, v))
        if len(pb_pts) >= 4:
            cv.create_line(*pb_pts, fill=COLOR_BEST, width=2.0)

        cv.create_text((pl + w - pr) / 2, h - 8, text="迭代次数", font=(FONT_CN, 8), fill=TEXT_DARK)
        cv.create_text(pl + 4, pt - 6, text="路径步数", anchor="w", font=(FONT_CN, 8), fill=TEXT_MUTED)

    def _update_panel(self, status_text: str):
        self.v_status.set(status_text)
        self.v_iter.set(f"{self.solver.iteration} / {self.solver.max_iter}")
        self.v_reached.set(f"{self.solver.last_reached_count} / {self.solver.n_ants}")
        self.v_iter_best.set(
            f"{self.solver.last_iter_best_len} 步" if self.solver.last_iter_best_len is not None else "—"
        )
        self.v_global_best.set(
            f"{self.solver.best_length} 步" if self.solver.best_length is not None else "—"
        )
        self.v_ref_best.set(
            f"{self.solver.ref_length} 步" if self.solver.ref_length is not None else "不可达"
        )
        self.v_time.set(f"{self.elapsed:.1f} s")

    def _sync_params(self):
        try:
            self.solver.n_ants = max(6, min(120, int(self.v_ants.get())))
            self.solver.max_iter = max(10, min(400, int(self.v_max_iter.get())))
            self.solver.alpha = max(0.1, float(self.v_alpha.get()))
            self.solver.beta = max(0.1, float(self.v_beta.get()))
            self.solver.rho = max(0.01, min(0.95, float(self.v_rho.get())))
        except (ValueError, tk.TclError):
            pass

    # ---------- 动画调度 ----------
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
            self.anim_step += 0.4 + (speed / 100.0) * 2.2
            self.elapsed = time.perf_counter() - self.start_wall
            self._draw_animation_frame(self.anim_step)
            self._update_panel("迭代寻优中...")
            if self.anim_step >= self.anim_max_len:
                self.animating = False
                self._draw_resting()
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
        self._update_heatmap()
        self._draw_chart()

        paths = []
        if self.solver.last_iter_best_path:
            paths.append(self.solver.last_iter_best_path)
        for p in self.solver.last_ant_paths:
            if len(paths) >= 5:
                break
            if p not in paths:
                paths.append(p)

        self.anim_paths = paths
        self.anim_max_len = max((len(p) - 1 for p in paths), default=0)
        self.anim_step = 0.0

        if speed >= 96 and self.anim_max_len > 0:
            self._draw_resting()
            self._update_panel("高速收敛中...")
            self._schedule(25)
        elif self.anim_max_len > 0:
            self.animating = True
            self._schedule(16)
        else:
            self._schedule(25)

    def _finish(self):
        self.is_running = False
        self.animating = False
        self.btn_start.config(text="开始", bg=COLOR_ITER, activebackground="#163A5A")
        is_opt = (
            self.solver.best_length is not None
            and self.solver.ref_length is not None
            and self.solver.best_length == self.solver.ref_length
        )
        self._update_panel("已收敛（理论最优）" if is_opt else "已收敛")

    # ---------- 交互控制 ----------
    def toggle_run(self):
        if self.solver.ref_length is None:
            messagebox.showwarning("不可达", "起点 S 到终点 E 被障碍物完全阻断，请移除部分障碍或重新生成。")
            return
        if self.is_running:
            self._stop()
            self._update_panel("已暂停")
        else:
            if self.solver.iteration >= self.solver.max_iter:
                self.solver.reset()
                self.elapsed = 0.0
                self._draw_static_grid()
                self._draw_chart()
            self._sync_params()
            self.start_wall = time.perf_counter() - self.elapsed
            self.is_running = True
            self.btn_start.config(text="暂停", bg=COLOR_BEST, activebackground="#991B1B")
            self._tick()

    def single_step(self):
        self._stop()
        if self.solver.ref_length is None:
            messagebox.showwarning("不可达", "起点 S 到终点 E 不连通。")
            return
        self._sync_params()
        t0 = time.perf_counter()
        self.solver.step_iteration()
        self.elapsed += time.perf_counter() - t0
        self._update_heatmap()
        self._draw_resting()
        self._draw_chart()
        self._update_panel(f"已完成第 {self.solver.iteration} 代")

    def reset_colony(self):
        self._stop()
        self._sync_params()
        self.solver.reset()
        self.elapsed = 0.0
        self._draw_static_grid()
        self._draw_chart()
        self._update_panel("已重置信息素")

    def new_random_obstacles(self):
        self._stop()
        self.maze = generate_random_obstacles(self.grid_size, START_POS, END_POS, density=0.31)
        self.solver.set_maze(self.maze)
        self.elapsed = 0.0
        self._draw_static_grid()
        self._draw_chart()
        self._update_panel("已生成随机障碍物地图")

    def new_complex_maze(self):
        self._stop()
        self.maze = generate_complex_maze(self.grid_size, START_POS, END_POS, braid_prob=0.25)
        self.solver.set_maze(self.maze)
        self.elapsed = 0.0
        self._draw_static_grid()
        self._draw_chart()
        self._update_panel("已生成新的 20×20 迷宫")

    def clear_inner_walls(self):
        self._stop()
        self.maze = [
            [1 if (r == 0 or r == self.grid_size - 1 or c == 0 or c == self.grid_size - 1) else 0
             for c in range(self.grid_size)]
            for r in range(self.grid_size)
        ]
        self.solver.set_maze(self.maze)
        self.elapsed = 0.0
        self._draw_static_grid()
        self._draw_chart()
        self._update_panel("已清空内墙，可点击绘制")

    def _on_canvas_click(self, event):
        c = (event.x - self.pad) // self.cell_size
        r = (event.y - self.pad) // self.cell_size
        if not (1 <= r < self.grid_size - 1 and 1 <= c < self.grid_size - 1):
            return
        if (r, c) in (START_POS, END_POS):
            return
        self._stop()
        self.maze[r][c] = 0 if self.maze[r][c] == 1 else 1
        self.solver.set_maze(self.maze)
        self.elapsed = 0.0
        self._draw_static_grid()
        self._draw_chart()
        self._update_panel("已更新障碍并重置" if self.solver.ref_length is not None else "警告：起终点不可达")

    def export_figure(self):
        """导出 300 DPI Nature 极简白底中文双联论文图。"""
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import numpy as np
        except ImportError:
            messagebox.showerror("缺少依赖", "导出 300 DPI PNG 需要安装 matplotlib 和 numpy。")
            return

        plt.rcParams["font.family"] = "sans-serif"
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 4.3), gridspec_kw={"width_ratios": [1.12, 1.0]})
        fig.patch.set_facecolor("white")

        n = self.grid_size
        arr = np.zeros((n, n, 3), dtype=float)
        max_tau = max(
            (self.solver.pheromone[r][c] for r in range(n) for c in range(n) if self.maze[r][c] == 0),
            default=1.0,
        )
        span = max(max_tau - self.solver.tau_min, 0.4)
        for r in range(n):
            for c in range(n):
                if self.maze[r][c] == 1:
                    arr[r, c] = (0.20, 0.25, 0.33)  # #334155
                else:
                    if self.solver.iteration == 0:
                        arr[r, c] = (1.0, 1.0, 1.0)
                    else:
                        ratio = (self.solver.pheromone[r][c] - self.solver.tau_min) / span
                        s = math.pow(max(0.0, min(1.0, ratio)), 0.75) * 0.75
                        arr[r, c] = (1.0 - s * 0.51, 1.0 - s * 0.36, 1.0 - s * 0.22)

        ax1.imshow(arr, origin="upper", interpolation="nearest")
        if self.solver.best_path:
            rs = [p[0] for p in self.solver.best_path]
            cs = [p[1] for p in self.solver.best_path]
            ax1.plot(cs, rs, color=COLOR_BEST, lw=2.2, zorder=3, label="全局最优路径")
        ax1.scatter([START_POS[1]], [START_POS[0]], s=80, c=COLOR_START, edgecolors="white", zorder=4, label="起点 S")
        ax1.scatter([END_POS[1]], [END_POS[0]], s=80, c=COLOR_END, edgecolors="white", zorder=4, label="终点 E")
        ax1.set_xticks(np.arange(-0.5, n, 1), minor=True)
        ax1.set_yticks(np.arange(-0.5, n, 1), minor=True)
        ax1.grid(which="minor", color="#CBD5E1", linewidth=0.45)
        ax1.tick_params(which="minor", length=0)
        ax1.set_xticks([0, 5, 10, 15, 19])
        ax1.set_yticks([0, 5, 10, 15, 19])
        best_s = f"{self.solver.best_length} 步" if self.solver.best_length is not None else "—"
        ax1.set_title(f"20×20 迷宫蚁群最优路径（{best_s}）", fontsize=10.5, fontweight="bold", pad=8)

        # (b) 收敛曲线
        hb = self.solver.history_best
        hi = self.solver.history_iter_best
        if hb:
            iters = list(range(1, len(hb) + 1))
            hi_x = [iters[i] for i, v in enumerate(hi) if v is not None]
            hi_y = [v for v in hi if v is not None]
            hb_x = [iters[i] for i, v in enumerate(hb) if v is not None]
            hb_y = [v for v in hb if v is not None]
            if hi_x:
                ax2.plot(hi_x, hi_y, color="#94A3B8", lw=1.0, label="本代最短")
            if hb_x:
                ax2.plot(hb_x, hb_y, color=COLOR_BEST, lw=2.0, label="全局最优")
        if self.solver.ref_length is not None:
            ax2.axhline(self.solver.ref_length, color=COLOR_REF, ls="--", lw=1.2, label=f"理论最短 ({self.solver.ref_length})")
        ax2.set_xlabel("迭代次数", fontsize=9.5)
        ax2.set_ylabel("路径步数", fontsize=9.5)
        ax2.set_title("收敛曲线", fontsize=10.5, fontweight="bold", pad=8)
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)
        ax2.grid(color="#F1F5F9", linewidth=0.6)
        ax2.legend(frameon=False, fontsize=8, loc="upper right")

        out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aco_maze_20x20.png")
        plt.tight_layout(w_pad=2.2)
        plt.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
        plt.close(fig)
        messagebox.showinfo("导出成功", f"已导出 300 DPI 高清论文图：\n{out_path}")

    def _stop(self):
        if self.is_running:
            self.is_running = False
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
                self.after_id = None
        self.animating = False
        self.btn_start.config(text="开始", bg=COLOR_ITER, activebackground="#163A5A")


def main():
    root = tk.Tk()
    ACOMazeNatureApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
