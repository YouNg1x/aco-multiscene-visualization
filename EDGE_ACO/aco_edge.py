# -*- coding: utf-8 -*-
"""
基于蚁群算法（ACO）的图像边缘检测核心模块（NumPy 向量化加速版）
作者：杨译翔

算法参考经典 Tian et al. (2008) 蚁群图像边缘检测框架：
1. 灰度化 + 轻度高斯平滑抑制噪点。
2. 计算 8 邻域灰度差分 Clique 强度并与 Sobel 梯度融合，得到归一化启发矩阵 η(i, j)。
3. K 只蚂蚁在像素网格上按转移概率 P ∝ τ^α · η^β 移动并避开上一位置（防止来回振荡）。
4. 实时执行信息素局部增强与全局挥发，逐步突出物体真实边缘。
5. 使用 Otsu 自动阈值（或自适应分位阈值）从信息素矩阵提取清晰的二值边缘图。
6. 内置 Sobel 与 Canny 经典算子用于对照评估。
"""

import cv2
import numpy as np
from typing import Tuple

# 8 邻域偏移（上下左右 + 四角）
NEIGH_DR = np.array([-1, -1, -1, 0, 0, 1, 1, 1], dtype=np.int32)
NEIGH_DC = np.array([-1, 0, 1, -1, 1, -1, 0, 1], dtype=np.int32)


def load_gray_image(path: str, max_side: int = 200) -> Tuple[np.ndarray, np.ndarray]:
    """
    安全读取含中文路径的图片，返回 (缩放后的彩色RGB图, 缩放后的灰度图 uint8)。
    """
    # 使用 numpy fromfile + cv2.imdecode 兼容中文路径
    data = np.fromfile(path, dtype=np.uint8)
    bgr = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"无法读取图像文件: {path}")

    h, w = bgr.shape[:2]
    scale = max_side / max(h, w)
    if scale < 1.0:
        nw = max(64, int(round(w * scale)))
        nh = max(64, int(round(h * scale)))
        bgr = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return rgb, gray


def compute_heuristic(gray: np.ndarray) -> np.ndarray:
    """计算 8 邻域灰度差分 Clique 强度并与 Sobel 梯度融合，得到归一化启发值矩阵 η ∈ [0, 1]。"""
    g = cv2.GaussianBlur(gray, (3, 3), 0.8).astype(np.float32) / 255.0
    p = np.pad(g, 1, mode="edge")

    # 4 对角/正交方向灰度差之和（经典 Clique 算子）
    vc = (
        np.abs(p[:-2, :-2] - p[2:, 2:])
        + np.abs(p[:-2, 2:] - p[2:, :-2])
        + np.abs(p[1:-1, :-2] - p[1:-1, 2:])
        + np.abs(p[:-2, 1:-1] - p[2:, 1:-1])
    )
    # 融合 Sobel 梯度幅值增强连续性
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)

    vc_n = vc / (np.max(vc) + 1e-8)
    grad_n = grad / (np.max(grad) + 1e-8)
    eta = 0.55 * vc_n + 0.45 * grad_n
    # 轻微增强低对比度边缘响应
    eta = np.power(np.clip(eta, 0.0, 1.0), 0.90)
    return eta.astype(np.float32)


def compute_canny(gray: np.ndarray) -> np.ndarray:
    """经典 Canny 边缘检测对照（返回 0/255 二值图，255 为边缘）。"""
    blur = cv2.GaussianBlur(gray, (3, 3), 0.8)
    med = float(np.median(blur))
    low = int(max(15, 0.66 * med))
    high = int(min(240, 1.33 * med + 25))
    return cv2.Canny(blur, low, high)


def compute_sobel(gray: np.ndarray) -> np.ndarray:
    """经典 Sobel 梯度二值边缘对照（返回 0/255 二值图，255 为边缘）。"""
    blur = cv2.GaussianBlur(gray, (3, 3), 0.8)
    gx = cv2.Sobel(blur, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy)
    mag_u8 = np.clip(mag / (np.max(mag) + 1e-8) * 255.0, 0, 255).astype(np.uint8)
    _, bw = cv2.threshold(mag_u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return bw


class AntColonyEdgeDetector:
    """向量化蚁群算法图像边缘检测器。"""

    def __init__(
        self,
        gray: np.ndarray,
        n_ants: int = 1600,
        max_iter: int = 20,
        steps_per_iter: int = 32,
        alpha: float = 0.65,
        beta: float = 2.0,
        rho: float = 0.10,
        psi: float = 0.10,
        tau_init: float = 0.12,
        seed: int = 42,
    ):
        self.gray = gray.copy()
        self.h, self.w = gray.shape
        self.n_ants = n_ants
        self.max_iter = max_iter
        self.steps_per_iter = steps_per_iter
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self.psi = psi
        self.tau_init = tau_init
        self.seed = seed

        self.eta = compute_heuristic(self.gray)
        self.canny_edge = compute_canny(self.gray)
        self.sobel_edge = compute_sobel(self.gray)
        self.reset()

    def set_image(self, gray: np.ndarray):
        self.gray = gray.copy()
        self.h, self.w = gray.shape
        self.eta = compute_heuristic(self.gray)
        self.canny_edge = compute_canny(self.gray)
        self.sobel_edge = compute_sobel(self.gray)
        self.reset()

    def reset(self):
        self.rng = np.random.default_rng(self.seed)
        self.pheromone = np.full((self.h, self.w), self.tau_init, dtype=np.float32)
        self.iteration = 0
        self.last_ant_positions: np.ndarray = np.empty((0, 2), dtype=np.int32)
        self.edge_binary = np.zeros((self.h, self.w), dtype=np.uint8)
        self.history_edge_ratio = []
        self.history_mean_tau = []

        # 初始化蚂蚁位置（一半随机均匀覆盖全局，一半按启发值倾向落在潜在边缘附近，加速收敛）
        n_total = max(50, self.n_ants)
        n_rand = n_total // 2
        n_edge = n_total - n_rand

        r_rand = self.rng.integers(1, self.h - 1, size=n_rand)
        c_rand = self.rng.integers(1, self.w - 1, size=n_rand)

        inner_eta = self.eta[1:-1, 1:-1].ravel()
        prob = inner_eta + 1e-4
        prob = prob / np.sum(prob)
        idx_edge = self.rng.choice(len(inner_eta), size=n_edge, replace=True, p=prob)
        iw = self.w - 2
        r_edge = (idx_edge // iw) + 1
        c_edge = (idx_edge % iw) + 1

        self.ant_r = np.concatenate([r_rand, r_edge]).astype(np.int32)
        self.ant_c = np.concatenate([c_rand, c_edge]).astype(np.int32)
        self.prev_r = self.ant_r.copy()
        self.prev_c = self.ant_c.copy()

    def step_iteration(self) -> dict:
        """执行一代向量化蚁群游走与信息素更新。"""
        if len(self.ant_r) != self.n_ants:
            # 参数改变时动态调整蚁群数量，保留现有信息素图
            self.ant_r = self.rng.integers(1, self.h - 1, size=self.n_ants).astype(np.int32)
            self.ant_c = self.rng.integers(1, self.w - 1, size=self.n_ants).astype(np.int32)
            self.prev_r = self.ant_r.copy()
            self.prev_c = self.ant_c.copy()

        self.iteration += 1
        # 预计算吸引力矩阵 τ^α · η^β
        attract = (
            np.power(np.maximum(self.pheromone, 1e-4), self.alpha)
            * np.power(np.maximum(self.eta, 1e-5), self.beta)
        ).astype(np.float32)

        delta_tau = np.zeros_like(self.pheromone)
        h_lim = self.h - 1
        w_lim = self.w - 1
        n_ants = len(self.ant_r)
        ant_idx = np.arange(n_ants)

        for _ in range(self.steps_per_iter):
            # 取每只蚂蚁 8 邻域坐标 (n_ants, 8)
            nr = self.ant_r[:, None] + NEIGH_DR[None, :]
            nc = self.ant_c[:, None] + NEIGH_DC[None, :]
            valid = (nr >= 0) & (nr <= h_lim) & (nc >= 0) & (nc <= w_lim)
            nr_clip = np.clip(nr, 0, h_lim)
            nc_clip = np.clip(nc, 0, w_lim)

            w = attract[nr_clip, nc_clip]
            # 禁止出界；大幅降低立即回退到上一步的概率
            not_back = ~((nr_clip == self.prev_r[:, None]) & (nc_clip == self.prev_c[:, None]))
            w = w * valid * np.where(not_back, 1.0, 0.05)

            w_sum = np.sum(w, axis=1, keepdims=True)
            zero_mask = (w_sum[:, 0] <= 1e-12)
            if np.any(zero_mask):
                w[zero_mask] = valid[zero_mask].astype(np.float32)
                w_sum = np.sum(w, axis=1, keepdims=True)

            cdf = np.cumsum(w / (w_sum + 1e-12), axis=1)
            u = self.rng.random(size=(n_ants, 1))
            choice = np.argmax(cdf >= u, axis=1)

            self.prev_r = self.ant_r.copy()
            self.prev_c = self.ant_c.copy()
            self.ant_r = nr_clip[ant_idx, choice]
            self.ant_c = nc_clip[ant_idx, choice]

            # 局部信息素释放（边缘启发值越高的像素留下更多信息素）
            deposit = self.eta[self.ant_r, self.ant_c]
            np.add.at(delta_tau, (self.ant_r, self.ant_c), deposit)

        # 全局信息素更新与挥发；使用 np.log1p 限幅防止极强角点信息素爆炸造成蚂蚁过度抱团
        # 每代给 delta_tau 做软饱和压制，保证弱/中等边缘同样清晰连续
        soft_delta = np.log1p(delta_tau * 3.0)
        self.pheromone = (1.0 - self.rho) * self.pheromone + self.psi * soft_delta + self.rho * self.tau_init * 0.4
        np.clip(self.pheromone, 1e-4, 4.5, out=self.pheromone)

        # 每代结束后有 15% 的蚂蚁随机重投到潜在边缘，防止全局蚂蚁都挤在局部热点
        n_respawn = max(20, int(n_ants * 0.15))
        respawn_idx = self.rng.choice(n_ants, size=n_respawn, replace=False)
        inner_eta = self.eta[1:-1, 1:-1].ravel()
        prob = np.power(inner_eta + 1e-4, 1.3)
        prob = prob / np.sum(prob)
        picked = self.rng.choice(len(inner_eta), size=n_respawn, replace=True, p=prob)
        iw = self.w - 2
        self.ant_r[respawn_idx] = (picked // iw) + 1
        self.ant_c[respawn_idx] = (picked % iw) + 1
        self.prev_r[respawn_idx] = self.ant_r[respawn_idx]
        self.prev_c[respawn_idx] = self.ant_c[respawn_idx]

        # 记录部分蚂蚁当前位置用于画面动态微粒展示
        show_n = min(140, n_ants)
        self.last_ant_positions = np.stack([self.ant_r[:show_n], self.ant_c[:show_n]], axis=1)

        # 生成当前代二值边缘图（Otsu 自动阈值 + 轻微去孤立噪点）
        self.edge_binary = self.extract_binary_edges()
        edge_ratio = float(np.mean(self.edge_binary > 0) * 100.0)
        mean_tau = float(np.mean(self.pheromone))
        self.history_edge_ratio.append(edge_ratio)
        self.history_mean_tau.append(mean_tau)

        return {
            "iteration": self.iteration,
            "edge_ratio_pct": edge_ratio,
            "mean_tau": mean_tau,
        }

    def get_pheromone_norm(self) -> np.ndarray:
        """对信息素图做对数动态范围压缩与分位数归一化，突出完整连续轮廓。"""
        log_tau = np.log1p(np.maximum(self.pheromone - self.tau_init * 0.4, 0.0) * 6.0)
        p_low = float(np.percentile(log_tau, 35))
        p_high = float(np.percentile(log_tau, 99.0))
        span = max(p_high - p_low, 1e-5)
        norm = np.clip((log_tau - p_low) / span, 0.0, 1.0)
        return np.power(norm, 0.90)

    def extract_binary_edges(self) -> np.ndarray:
        """使用自适应双阈值（Otsu 引导）从信息素矩阵提取连续清晰的二值边缘。"""
        norm = self.get_pheromone_norm()
        u8 = np.clip(norm * 255.0, 0, 255).astype(np.uint8)
        otsu_t, _ = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        t_high = max(75, int(otsu_t * 1.15))
        t_low = max(42, int(otsu_t * 0.74))

        strong = (u8 >= t_high)
        weak = (u8 >= t_low)
        # 滞后连接：保留与强边缘 8 邻域连通的所有弱边缘，显著提高轮廓连续性
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(weak.astype(np.uint8), connectivity=8)
        strong_labels = np.unique(labels[strong])
        strong_labels = strong_labels[strong_labels > 0]

        cleaned = np.zeros_like(u8)
        keep = np.isin(labels, strong_labels)
        cleaned[keep] = 255
        # 过滤极小孤立噪点
        num_l2, lbl2, st2, _ = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
        out = np.zeros_like(u8)
        for lbl in range(1, num_l2):
            if st2[lbl, cv2.CC_STAT_AREA] >= 4:
                out[lbl2 == lbl] = 255
        return out
