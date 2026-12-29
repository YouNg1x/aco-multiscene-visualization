# -*- coding: utf-8 -*-
"""
基于蚁群算法（ACO）的旅行商问题（TSP）核心求解模块
作者：杨译翔

特点：
1. 每次随机生成 6~12 个城市（A, B, C, ...），保证点间距合理、画面布局清晰。
2. 固定从 A 点（索引 0）出发，遍历所有城市恰好一次后返回 A 点形成闭合回路。
3. 信息素矩阵实时挥发与增强：非最优边信息素逐渐衰减至接近 0，最优边不断强化。
4. 内置 Held-Karp 动态规划精确求解（6~12 城可在毫秒级求出理论全局最优回路），方便对比收敛质量。
"""

import math
import random
from typing import List, Optional, Tuple

Point = Tuple[float, float]


def generate_cities(
    n_cities: Optional[int] = None,
    width: float = 560.0,
    height: float = 500.0,
    margin: float = 52.0,
    min_dist: float = 78.0,
    seed: Optional[int] = None,
) -> Tuple[List[str], List[Point]]:
    """随机生成 6~12 个地点，返回城市标签列表与二维坐标列表。"""
    rng = random.Random(seed)
    if n_cities is None:
        n_cities = rng.randint(6, 12)
    else:
        n_cities = max(6, min(12, n_cities))

    labels = [chr(ord("A") + i) for i in range(n_cities)]
    points: List[Point] = []

    # 拒绝采样确保城市之间保持最小间距，避免文字与圆点重叠
    cur_min = min_dist
    attempts = 0
    while len(points) < n_cities:
        x = rng.uniform(margin, width - margin)
        y = rng.uniform(margin, height - margin)
        if all(math.hypot(x - px, y - py) >= cur_min for px, py in points):
            points.append((x, y))
        attempts += 1
        if attempts > 500:
            cur_min *= 0.88
            attempts = 0

    return labels, points


def build_distance_matrix(points: List[Point]) -> List[List[float]]:
    n = len(points)
    dist = [[0.0 for _ in range(n)] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1])
            dist[i][j] = d
            dist[j][i] = d
    return dist


def held_karp_exact_tsp(dist: List[List[float]]) -> Tuple[float, List[int]]:
    """
    使用 Held-Karp 动态规划精确求解从 0 (A) 出发的 TSP 最短回路。
    城市数量在 6~12 之间时计算极快（12 城约数十毫秒）。
    """
    n = len(dist)
    if n <= 1:
        return 0.0, [0]

    # dp[(mask, j)] = (min_cost, prev_node)，mask 不含起点 0
    full_mask = (1 << (n - 1)) - 1
    INF = float("inf")
    dp = [[INF] * n for _ in range(1 << (n - 1))]
    parent = [[-1] * n for _ in range(1 << (n - 1))]

    for j in range(1, n):
        m = 1 << (j - 1)
        dp[m][j] = dist[0][j]
        parent[m][j] = 0

    for mask in range(1, full_mask + 1):
        for j in range(1, n):
            bit_j = 1 << (j - 1)
            if not (mask & bit_j):
                continue
            cost_j = dp[mask][j]
            if cost_j == INF:
                continue
            rem = full_mask ^ mask
            sub = rem
            while sub:
                low_bit = sub & -sub
                k = low_bit.bit_length()  # 城市索引 1..n-1
                nmask = mask | low_bit
                ncost = cost_j + dist[j][k]
                if ncost < dp[nmask][k]:
                    dp[nmask][k] = ncost
                    parent[nmask][k] = j
                sub ^= low_bit

    best_cost = INF
    last = 1
    for j in range(1, n):
        c = dp[full_mask][j] + dist[j][0]
        if c < best_cost:
            best_cost = c
            last = j

    # 回溯路径
    rev = [last]
    mask = full_mask
    cur = last
    while cur != 0:
        prev = parent[mask][cur]
        mask ^= 1 << (cur - 1)
        rev.append(prev)
        cur = prev
    rev.reverse()
    rev.append(0)  # 回到 A 点
    return best_cost, rev


class AntColonyTSPSolver:
    """蚁群算法（ACO）旅行商问题求解器（固定从 A=0 出发并回到 A）。"""

    def __init__(
        self,
        labels: List[str],
        points: List[Point],
        n_ants: int = 30,
        max_iter: int = 70,
        alpha: float = 1.0,
        beta: float = 3.5,
        rho: float = 0.18,
        q_val: float = 220.0,
        tau_init: float = 1.5,
        tau_min: float = 0.005,
        tau_max: float = 25.0,
    ):
        self.labels = labels[:]
        self.points = points[:]
        self.n = len(points)
        self.dist = build_distance_matrix(points)

        self.n_ants = n_ants
        self.max_iter = max_iter
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self.q_val = q_val
        self.tau_init = tau_init
        self.tau_min = tau_min
        self.tau_max = tau_max

        self.reset()

    def set_cities(self, labels: List[str], points: List[Point]):
        self.labels = labels[:]
        self.points = points[:]
        self.n = len(points)
        self.dist = build_distance_matrix(points)
        self.reset()

    def reset(self):
        # 初始给所有边均匀的低信息素，让初期能看到多条探索路线，随后非最优边逐渐淡出
        self.pheromone: List[List[float]] = [
            [self.tau_init if i != j else 0.0 for j in range(self.n)]
            for i in range(self.n)
        ]
        self.iteration = 0
        self.best_tour: Optional[List[int]] = None
        self.best_length: Optional[float] = None
        self.last_iter_best_tour: Optional[List[int]] = None
        self.last_iter_best_len: Optional[float] = None
        self.last_iter_avg_len: Optional[float] = None
        self.last_ant_tours: List[List[int]] = []

        self.history_best: List[float] = []
        self.history_iter_best: List[float] = []

        self.exact_length, self.exact_tour = held_karp_exact_tsp(self.dist)

    def _tour_length(self, tour: List[int]) -> float:
        total = 0.0
        for i in range(len(tour) - 1):
            total += self.dist[tour[i]][tour[i + 1]]
        return total

    def _two_opt(self, tour: List[int]) -> List[int]:
        """经典 2-opt 局部优化：消除闭合回路中的自交叉线段，提升 ACO 收敛质量。"""
        best = tour[:]
        n = len(best) - 1  # 末尾回到起点 A
        improved = True
        while improved:
            improved = False
            for i in range(1, n - 1):
                for j in range(i + 1, n):
                    a, b = best[i - 1], best[i]
                    c, d = best[j], best[j + 1]
                    if self.dist[a][c] + self.dist[b][d] + 1e-9 < self.dist[a][b] + self.dist[c][d]:
                        best[i : j + 1] = reversed(best[i : j + 1])
                        improved = True
        return best

    def _construct_tour(self) -> List[int]:
        """单只蚂蚁从 A (0) 出发构建闭合回路。"""
        start = 0
        tour = [start]
        unvisited = set(range(1, self.n))
        cur = start

        while unvisited:
            candidates = list(unvisited)
            weights = []
            for nxt in candidates:
                tau = max(self.pheromone[cur][nxt], self.tau_min)
                eta = 1.0 / (self.dist[cur][nxt] + 1e-6)
                weights.append((tau ** self.alpha) * (eta ** self.beta))
            total_w = sum(weights)
            if total_w <= 0:
                chosen = random.choice(candidates)
            else:
                pick = random.random() * total_w
                acc = 0.0
                chosen = candidates[-1]
                for nxt, w in zip(candidates, weights):
                    acc += w
                    if acc >= pick:
                        chosen = nxt
                        break
            tour.append(chosen)
            unvisited.remove(chosen)

        tour.append(start)  # 回到 A 点
        return tour

    def step_iteration(self) -> dict:
        """执行一代迭代：构造路径 -> 挥发 -> 释放信息素 -> 精英强化。"""
        self.iteration += 1
        tours = [self._construct_tour() for _ in range(self.n_ants)]
        lengths = [self._tour_length(t) for t in tours]

        best_idx = min(range(len(lengths)), key=lambda i: lengths[i])
        # 对本代最优蚂蚁执行轻量 2-opt 局部优化（经典的 ACO+2-opt 混合策略）
        iter_best_tour = self._two_opt(tours[best_idx]) if self.iteration >= 2 else tours[best_idx]
        iter_best_len = self._tour_length(iter_best_tour)
        iter_avg_len = sum(lengths) / len(lengths)

        if self.best_length is None or iter_best_len < self.best_length:
            self.best_length = iter_best_len
            self.best_tour = iter_best_tour[:]

        # 1. 挥发（非最优边会不断趋近于 tau_min -> 视觉上越来越淡直至消失）
        for i in range(self.n):
            for j in range(i + 1, self.n):
                val = max(self.tau_min, self.pheromone[i][j] * (1.0 - self.rho))
                self.pheromone[i][j] = val
                self.pheromone[j][i] = val

        # 2. 仅让本代排名前 3 的优质蚂蚁按递减权重释放信息素，让非最优边随挥发明显淡出
        ranked = sorted(zip(lengths, tours), key=lambda x: x[0])
        for rank, (length, tour) in enumerate(ranked[:3]):
            weight = (1.0, 0.35, 0.15)[rank]
            delta = weight * (self.q_val / max(length, 1.0))
            for k in range(len(tour) - 1):
                u, v = tour[k], tour[k + 1]
                nv = min(self.tau_max, self.pheromone[u][v] + delta)
                self.pheromone[u][v] = nv
                self.pheromone[v][u] = nv

        # 3. 精英蚂蚁策略：对全局最优回路持续加强，形成强烈的正反馈收敛效果
        if self.best_tour is not None and self.best_length is not None:
            elite_delta = 0.75 * (self.q_val / max(self.best_length, 1.0))
            for k in range(len(self.best_tour) - 1):
                u, v = self.best_tour[k], self.best_tour[k + 1]
                nv = min(self.tau_max, self.pheromone[u][v] + elite_delta)
                self.pheromone[u][v] = nv
                self.pheromone[v][u] = nv

        self.last_iter_best_tour = iter_best_tour
        self.last_iter_best_len = iter_best_len
        self.last_iter_avg_len = iter_avg_len
        self.last_ant_tours = [t for _, t in ranked[:6]]

        self.history_best.append(self.best_length)
        self.history_iter_best.append(iter_best_len)

        return {
            "iteration": self.iteration,
            "iter_best_len": iter_best_len,
            "iter_avg_len": iter_avg_len,
            "global_best_len": self.best_length,
            "exact_len": self.exact_length,
            "best_tour_str": self.tour_to_str(self.best_tour),
        }

    def tour_to_str(self, tour: Optional[List[int]]) -> str:
        if not tour:
            return "—"
        return " → ".join(self.labels[i] for i in tour)
