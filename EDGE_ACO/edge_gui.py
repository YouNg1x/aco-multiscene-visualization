# -*- coding: utf-8 -*-
"""
Nature 期刊极简风格（中文版）—— 基于蚁群算法的图像边缘检测动态可视化系统
作者：杨译翔

运行方式：
    python edge_gui.py

特性：
1. 与 TSP_ACO、MAZE_ACO 完全统一的纯白极简学术中文 UI。
2. 实时四联展示：原图 / 蚁群信息素演化热力图（含活跃蚂蚁位置） / ACO 提取边缘 / Canny 对照。
3. 自动加载 test_images/ 下的全部测试图（论文采用其中 5 张经典 OpenCV 图：建筑、数独、水果、蝴蝶、糖果），支持一键切换或导入本地任意图片。
4. 支持一键导出 300 DPI 高清四联论文图（PNG）。
"""

import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageDraw, ImageTk

from aco_edge import AntColonyEdgeDetector, load_gray_image

# ---------- 统一 Nature 极简白底学术配色 ----------
BG_WIN = "#FFFFFF"
BG_PANEL = "#F8FAFC"
BORDER = "#CBD5E1"
AXIS_COLOR = "#1E293B"
TEXT_DARK = "#0F172A"
TEXT_MUTED = "#475569"

COLOR_START = "#0F766E"     # 深青绿
COLOR_NAVY = "#1F4E79"      # 深海蓝
COLOR_CRIMSON = "#B91C1C"   # 学术朱红

FONT_CN = "Microsoft YaHei UI"
FONT_SANS = "Arial"

IMG_DISP_SIZE = 246  # 每个子图显示边长（2x2 布局紧凑清晰）

FRIENDLY_NAMES = {
    "01_building.jpg": "建筑几何（building）",
    "02_sudoku.png": "数独网格（sudoku）",
    "03_fruits.jpg": "水果静物（fruits）",
    "04_butterfly.jpg": "蝴蝶纹理（butterfly）",
    "05_smarties.png": "圆形糖果（smarties）",
}


def gray_to_navy_heatmap(norm_01: np.ndarray) -> np.ndarray:
    """将 [0, 1] 信息素矩阵映射为极简白 -> 淡青蓝 -> 深海蓝的 Nature 风格热力图 (RGB uint8)。"""
    s = np.clip(norm_01, 0.0, 1.0)
    # 白色 (255,255,255) -> 深海蓝 (18, 52, 86)
    r = (255.0 * (1.0 - s) + 18.0 * s).astype(np.uint8)
    g = (255.0 * (1.0 - s) + 52.0 * s).astype(np.uint8)
    b = (255.0 * (1.0 - s) + 86.0 * s).astype(np.uint8)
    return np.stack([r, g, b], axis=-1)


def edge_to_paper_rgb(bw: np.ndarray, ink_rgb=(15, 23, 42)) -> np.ndarray:
    """白底深墨色边缘图，极简干净、适合论文直出。"""
    rgb = np.full((bw.shape[0], bw.shape[1], 3), 255, dtype=np.uint8)
    mask = bw > 0
    rgb[mask] = ink_rgb
    return rgb


def fit_to_square(arr: np.ndarray, box_size: int = IMG_DISP_SIZE) -> Image.Image:
    """等比例缩放并居中贴到纯白方框中，保持原始宽高比不变形。"""
    im = Image.fromarray(arr)
    w, h = im.size
    scale = min(box_size / w, box_size / h)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    im_r = im.resize((nw, nh), Image.Resampling.BILINEAR)
    bg = Image.new("RGB", (box_size, box_size), (255, 255, 255))
    ox, oy = (box_size - nw) // 2, (box_size - nh) // 2
    bg.paste(im_r, (ox, oy))
    return bg


class ACOEdgeNatureApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("基于蚁群算法的图像边缘检测动态可视化 — 学术简约风格")
        self.root.configure(bg=BG_WIN)
        self.root.resizable(False, False)

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.test_dir = os.path.join(self.base_dir, "test_images")

        # 扫描测试图片列表
        self.img_map = {}
        if os.path.isdir(self.test_dir):
            for fn in sorted(os.listdir(self.test_dir)):
                if fn.lower().endswith((".png", ".jpg", ".jpeg", ".bmp")):
                    label = FRIENDLY_NAMES.get(fn, fn)
                    self.img_map[label] = os.path.join(self.test_dir, fn)

        if not self.img_map:
            messagebox.showerror("未找到测试图片", f"请确认目录存在测试图片：\n{self.test_dir}")
            root.destroy()
            return

        first_label = list(self.img_map.keys())[0]
        self.current_path = self.img_map[first_label]
        self.rgb_img, self.gray_img = load_gray_image(self.current_path, max_side=200)
        self.detector = AntColonyEdgeDetector(
            self.gray_img, n_ants=1600, max_iter=20, steps_per_iter=32, alpha=0.65, beta=2.0, rho=0.10
        )

        self.is_running = False
        self.after_id = None
        self.start_wall = 0.0
        self.elapsed = 0.0
        self._photo_refs = {}

        self._build_ui(first_label)
        self._refresh_views(show_ants=False)
        self._update_panel("就绪")
        # 窗口打开后自动启动演示
        self.root.after(420, self._auto_start)

    def _auto_start(self):
        if not self.is_running and self.detector.iteration == 0:
            self.toggle_run()

    # ---------- UI 构建 ----------
    def _build_ui(self, first_label: str):
        main = tk.Frame(self.root, bg=BG_WIN, padx=16, pady=12)
        main.pack(fill="both", expand=True)

        # 顶部标题栏
        hdr = tk.Frame(main, bg=BG_WIN)
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            hdr,
            text="蚁群算法图像边缘检测",
            font=(FONT_CN, 13, "bold"),
            fg=TEXT_DARK,
            bg=BG_WIN,
        ).pack(side="left")
        tk.Label(
            hdr,
            text="红点表示当前活跃蚂蚁 · 信息素越浓轮廓越清晰",
            font=(FONT_CN, 9),
            fg=TEXT_MUTED,
            bg=BG_WIN,
        ).pack(side="right", pady=(3, 0))

        body = tk.Frame(main, bg=BG_WIN)
        body.pack(fill="both", expand=True)

        # 左侧 2x2 四联画布
        grid = tk.Frame(body, bg=BG_WIN)
        grid.pack(side="left", padx=(0, 14))

        self.img_labels = {}
        panels = [
            ("orig", "原始灰度图", 0, 0),
            ("pheromone", "蚁群信息素热力图（实时演化）", 0, 1),
            ("aco", "ACO 边缘检测结果（Otsu 阈值）", 1, 0),
            ("canny", "经典 Canny 算子对照", 1, 1),
        ]
        for key, title, r, c in panels:
            card = tk.Frame(grid, bg=BG_WIN)
            card.grid(row=r, column=c, padx=(0, 10 if c == 0 else 0), pady=(0, 8 if r == 0 else 0))
            tk.Label(card, text=title, font=(FONT_CN, 9, "bold"), fg=TEXT_DARK, bg=BG_WIN).pack(
                anchor="w", pady=(0, 2)
            )
            box = tk.Frame(card, bg=BG_WIN, bd=1, relief="solid", highlightbackground=AXIS_COLOR)
            box.pack()
            lbl = tk.Label(box, bg=BG_WIN, bd=0)
            lbl.pack()
            self.img_labels[key] = lbl

        # 右侧控制栏
        right = tk.Frame(body, bg=BG_WIN, width=285)
        right.pack(side="left", fill="y")

        # 测试图片选择
        tk.Label(right, text="选择测试图片", font=(FONT_CN, 9, "bold"), fg=TEXT_DARK, bg=BG_WIN).pack(
            anchor="w", pady=(0, 3)
        )
        self.v_img_choice = tk.StringVar(value=first_label)
        combo = ttk.Combobox(
            right,
            textvariable=self.v_img_choice,
            values=list(self.img_map.keys()),
            state="readonly",
            font=(FONT_CN, 9),
        )
        combo.pack(fill="x", pady=(0, 10))
        combo.bind("<<ComboboxSelected>>", self._on_select_image)

        # 指标表格
        tbl_wrap = tk.Frame(right, bg=BG_PANEL, bd=1, relief="solid")
        tbl_wrap.pack(fill="x", pady=(0, 10))
        tbl = tk.Frame(tbl_wrap, bg=BG_PANEL, padx=10, pady=8)
        tbl.pack(fill="x")

        self.v_status = tk.StringVar()
        self.v_size = tk.StringVar()
        self.v_iter = tk.StringVar()
        self.v_edge_ratio = tk.StringVar()
        self.v_canny_ratio = tk.StringVar()
        self.v_mean_tau = tk.StringVar()
        self.v_time = tk.StringVar()

        for i, (k, var, col) in enumerate((
            ("运行状态", self.v_status, COLOR_START),
            ("处理尺寸", self.v_size, TEXT_DARK),
            ("当前迭代", self.v_iter, TEXT_DARK),
            ("ACO 边缘占比", self.v_edge_ratio, COLOR_CRIMSON),
            ("Canny 占比", self.v_canny_ratio, COLOR_NAVY),
            ("平均信息素", self.v_mean_tau, TEXT_MUTED),
            ("累计耗时", self.v_time, TEXT_MUTED),
        )):
            tk.Label(tbl, text=k, font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_PANEL).grid(
                row=i, column=0, sticky="w", pady=1.5
            )
            tk.Label(tbl, textvariable=var, font=(FONT_CN, 9, "bold"), fg=col, bg=BG_PANEL).grid(
                row=i, column=1, sticky="w", padx=(14, 0), pady=1.5
            )

        # 算法参数
        tk.Label(right, text="算法参数", font=(FONT_CN, 9, "bold"), fg=TEXT_DARK, bg=BG_WIN).pack(
            anchor="w", pady=(0, 4)
        )
        pf = tk.Frame(right, bg=BG_WIN)
        pf.pack(fill="x", pady=(0, 8))

        self.v_ants = tk.IntVar(value=1600)
        self.v_max_iter = tk.IntVar(value=20)
        self.v_steps = tk.IntVar(value=32)
        self.v_alpha = tk.DoubleVar(value=0.65)
        self.v_beta = tk.DoubleVar(value=2.0)
        self.v_rho = tk.DoubleVar(value=0.10)
        self.v_speed = tk.IntVar(value=65)

        for lbl, var, mn, mx, inc, r, c in (
            ("蚂蚁数", self.v_ants, 200, 2500, 100, 0, 0),
            ("迭代数", self.v_max_iter, 5, 60, 5, 0, 2),
            ("每代步", self.v_steps, 10, 60, 2, 1, 0),
            ("α", self.v_alpha, 0.2, 4.0, 0.1, 1, 2),
            ("β", self.v_beta, 0.5, 5.0, 0.1, 2, 0),
            ("ρ", self.v_rho, 0.02, 0.5, 0.02, 2, 2),
        ):
            tk.Label(pf, text=lbl, font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_WIN).grid(
                row=r, column=c, sticky="w", pady=2
            )
            tk.Spinbox(
                pf, from_=mn, to=mx, increment=inc, textvariable=var, width=6,
                font=(FONT_SANS, 9), bg=BG_PANEL, fg=TEXT_DARK,
                relief="solid", bd=1, command=self._sync_params,
            ).grid(row=r, column=c + 1, sticky="w", padx=(4, 12), pady=2)

        tk.Label(pf, text="速度", font=(FONT_CN, 9), fg=TEXT_MUTED, bg=BG_WIN).grid(
            row=3, column=0, sticky="w", pady=(5, 2)
        )
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TScale", background=BG_WIN, troughcolor=BORDER)
        ttk.Scale(pf, from_=10, to=100, variable=self.v_speed, orient="horizontal").grid(
            row=3, column=1, columnspan=3, sticky="ew", padx=(4, 4), pady=(5, 2)
        )

        # 按钮区
        bf = tk.Frame(right, bg=BG_WIN)
        bf.pack(fill="x", pady=(6, 0))
        self.btn_start = self._btn(bf, "开始", COLOR_NAVY, "#163A5A", "#FFFFFF", self.toggle_run)
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=3)
        self._btn(bf, "单步", BG_PANEL, "#E2E8F0", TEXT_DARK, self.single_step, border=True).grid(
            row=0, column=1, sticky="ew", pady=3
        )
        self._btn(bf, "重置", BG_PANEL, "#E2E8F0", TEXT_DARK, self.reset_detector, border=True).grid(
            row=1, column=0, sticky="ew", padx=(0, 5), pady=3
        )
        self._btn(bf, "打开本地图片...", BG_PANEL, "#E2E8F0", TEXT_DARK, self.open_local_image, border=True).grid(
            row=1, column=1, sticky="ew", pady=3
        )
        self._btn(
            bf, "导出高清论文图 (300 DPI)", COLOR_CRIMSON, "#991B1B", "#FFFFFF", self.export_figure
        ).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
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

    # ---------- 画面刷新 ----------
    def _set_panel_img(self, key: str, pil_img: Image.Image):
        photo = ImageTk.PhotoImage(pil_img)
        self._photo_refs[key] = photo
        self.img_labels[key].config(image=photo)

    def _refresh_views(self, show_ants: bool = True):
        # 1. 原图（灰度）
        orig_rgb = np.stack([self.detector.gray] * 3, axis=-1)
        self._set_panel_img("orig", fit_to_square(orig_rgb))

        # 2. 信息素热力图（迭代中叠加少量活跃蚂蚁朱红光点）
        ph_rgb = gray_to_navy_heatmap(self.detector.get_pheromone_norm())
        if self.detector.iteration == 0:
            ph_rgb[:] = 250
        ph_pil = fit_to_square(ph_rgb)
        if show_ants and len(self.detector.last_ant_positions) > 0:
            draw = ImageDraw.Draw(ph_pil)
            h, w = self.detector.h, self.detector.w
            scale = min(IMG_DISP_SIZE / w, IMG_DISP_SIZE / h)
            ox = (IMG_DISP_SIZE - int(round(w * scale))) // 2
            oy = (IMG_DISP_SIZE - int(round(h * scale))) // 2
            for r, c in self.detector.last_ant_positions:
                px = ox + c * scale
                py = oy + r * scale
                draw.ellipse((px - 1.6, py - 1.6, px + 1.6, py + 1.6), fill=(185, 28, 28))
        self._set_panel_img("pheromone", ph_pil)

        # 3. ACO 提取边缘（白底深墨色）
        aco_rgb = edge_to_paper_rgb(self.detector.edge_binary, ink_rgb=(185, 28, 28))
        self._set_panel_img("aco", fit_to_square(aco_rgb))

        # 4. Canny 经典对照（白底深灰蓝）
        canny_rgb = edge_to_paper_rgb(self.detector.canny_edge, ink_rgb=(31, 78, 121))
        self._set_panel_img("canny", fit_to_square(canny_rgb))

    def _update_panel(self, status_text: str):
        self.v_status.set(status_text)
        self.v_size.set(f"{self.detector.w} × {self.detector.h}")
        self.v_iter.set(f"{self.detector.iteration} / {self.detector.max_iter}")
        e_r = float(np.mean(self.detector.edge_binary > 0) * 100.0)
        c_r = float(np.mean(self.detector.canny_edge > 0) * 100.0)
        self.v_edge_ratio.set(f"{e_r:.1f}%" if self.detector.iteration > 0 else "—")
        self.v_canny_ratio.set(f"{c_r:.1f}%")
        self.v_mean_tau.set(f"{float(np.mean(self.detector.pheromone)):.3f}")
        self.v_time.set(f"{self.elapsed:.2f} s")

    def _sync_params(self):
        try:
            self.detector.n_ants = max(100, min(3000, int(self.v_ants.get())))
            self.detector.max_iter = max(5, min(100, int(self.v_max_iter.get())))
            self.detector.steps_per_iter = max(5, min(80, int(self.v_steps.get())))
            self.detector.alpha = max(0.1, float(self.v_alpha.get()))
            self.detector.beta = max(0.1, float(self.v_beta.get()))
            self.detector.rho = max(0.01, min(0.8, float(self.v_rho.get())))
        except (ValueError, tk.TclError):
            pass

    # ---------- 动画调度 ----------
    def _tick(self):
        self.after_id = None
        if not self.is_running:
            return
        if self.detector.iteration >= self.detector.max_iter:
            self.is_running = False
            self.btn_start.config(text="开始", bg=COLOR_NAVY, activebackground="#163A5A")
            self._refresh_views(show_ants=False)
            self._update_panel("检测完成")
            return

        self._sync_params()
        self.detector.step_iteration()
        self.elapsed = time.perf_counter() - self.start_wall
        self._refresh_views(show_ants=True)
        self._update_panel("蚁群描边中...")

        speed = max(10, min(100, int(self.v_speed.get())))
        delay = int(max(20, 420 - speed * 3.8))
        self.after_id = self.root.after(delay, self._tick)

    def _stop(self):
        if self.is_running:
            self.is_running = False
            if self.after_id is not None:
                self.root.after_cancel(self.after_id)
                self.after_id = None
        self.btn_start.config(text="开始", bg=COLOR_NAVY, activebackground="#163A5A")

    # ---------- 按钮回调 ----------
    def toggle_run(self):
        if self.is_running:
            self._stop()
            self._update_panel("已暂停")
        else:
            if self.detector.iteration >= self.detector.max_iter:
                self.detector.reset()
                self.elapsed = 0.0
            self._sync_params()
            self.start_wall = time.perf_counter() - self.elapsed
            self.is_running = True
            self.btn_start.config(text="暂停", bg=COLOR_CRIMSON, activebackground="#991B1B")
            self._tick()

    def single_step(self):
        self._stop()
        self._sync_params()
        t0 = time.perf_counter()
        self.detector.step_iteration()
        self.elapsed += time.perf_counter() - t0
        self._refresh_views(show_ants=True)
        self._update_panel(f"已完成第 {self.detector.iteration} 代")

    def reset_detector(self):
        self._stop()
        self._sync_params()
        self.detector.reset()
        self.elapsed = 0.0
        self._refresh_views(show_ants=False)
        self._update_panel("已重置信息素")

    def _load_image_path(self, path: str):
        self._stop()
        try:
            self.rgb_img, self.gray_img = load_gray_image(path, max_side=200)
        except Exception as e:
            messagebox.showerror("加载失败", str(e))
            return
        self.current_path = path
        self._sync_params()
        self.detector.set_image(self.gray_img)
        self.elapsed = 0.0
        self._refresh_views(show_ants=False)
        self._update_panel("已切换图片")

    def _on_select_image(self, _evt=None):
        label = self.v_img_choice.get()
        if label in self.img_map:
            self._load_image_path(self.img_map[label])

    def open_local_image(self):
        path = filedialog.askopenfilename(
            title="选择测试图片",
            filetypes=[("图片文件", "*.png *.jpg *.jpeg *.bmp *.tif"), ("所有文件", "*.*")],
        )
        if path:
            self._load_image_path(path)

    def export_figure(self):
        """导出 300 DPI Nature 风格四联高清论文图。"""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        plt.rcParams["font.family"] = "sans-serif"
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

        fig, axes = plt.subplots(1, 4, figsize=(12.4, 3.45))
        fig.patch.set_facecolor("white")

        items = [
            (axes[0], self.detector.gray, "gray", "原始灰度图"),
            (axes[1], gray_to_navy_heatmap(self.detector.get_pheromone_norm()), None, f"ACO 信息素热力图（第 {self.detector.iteration} 代）"),
            (axes[2], edge_to_paper_rgb(self.detector.edge_binary, (185, 28, 28)), None, "ACO 边缘检测结果"),
            (axes[3], edge_to_paper_rgb(self.detector.canny_edge, (31, 78, 121)), None, "经典 Canny 对照"),
        ]
        for ax, img, cmap, title in items:
            ax.imshow(img, cmap=cmap)
            ax.set_title(title, fontsize=10, fontweight="bold", pad=7)
            ax.set_xticks([])
            ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_edgecolor("#1E293B")
                sp.set_linewidth(0.9)

        stem = os.path.splitext(os.path.basename(self.current_path))[0]
        out_path = os.path.join(self.base_dir, f"aco_edge_{stem}.png")
        plt.tight_layout(w_pad=1.3)
        plt.savefig(out_path, dpi=300, facecolor="white", bbox_inches="tight")
        plt.close(fig)
        messagebox.showinfo("导出成功", f"已导出 300 DPI 四联高清论文图：\n{out_path}")


def main():
    root = tk.Tk()
    ACOEdgeNatureApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
