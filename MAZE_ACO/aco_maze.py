# -*- coding: utf-8 -*-
"""
20x20 复杂迷宫与改进蚁群算法（ACO）核心模块
作者：杨译翔

核心设计：
1. 地图尺寸：20x20 网格，外围为边界墙体。
2. 移动规则：严格限制上下左右 4 邻域移动，禁止斜向移动。
3. 障碍物生成：支持两种模式——
   - 带环路复杂迷宫（DFS 挖路 + 随机打通隔墙制造多分支）
   - 随机障碍物地图（按指定障碍密度随机放置障碍，BFS 自动确保起终点连通）
4. 改进 ACO 求解器：曼哈顿启发信息 + 防打转回溯 + 自环消除 + 精英强化 + 信息素上下限。
5. 内置 BFS 理论最短路径查询，用于评估蚁群算法收敛精度。
"""

from collections import deque
import random
from typing import List, Optional, Tuple

Pos = Tuple[int, int]

GRID_SIZE = 20
START_POS: Pos = (1, 1)
END_POS: Pos = (18, 18)

# 严格上下左右四方向移动（严禁斜向）
DIRS: List[Pos] = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def clone_maze(maze: List[List[int]]) -> List[List[int]]:
    return [row[:] for row in maze]


def bfs_shortest_path(
    maze: List[List[int]], start: Pos = START_POS, end: Pos = END_POS
) -> Optional[List[Pos]]:
    """使用 BFS 计算严格 4 方向移动的理论最短路径。"""
    n = len(maze)
    if maze[start[0]][start[1]] == 1 or maze[end[0]][end[1]] == 1:
        return None
    q = deque([start])
    parent = {start: None}
    while q:
        r, c = q.popleft()
        if (r, c) == end:
            path = []
            cur = end
            while cur is not None:
                path.append(cur)
                cur = parent[cur]
            path.reverse()
            return path
        for dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < n and 0 <= nc < n and maze[nr][nc] == 0 and (nr, nc) not in parent:
                parent[(nr, nc)] = (r, c)
                q.append((nr, nc))
    return None


def generate_complex_maze(
    size: int = GRID_SIZE,
    start: Pos = START_POS,
    end: Pos = END_POS,
    braid_prob: float = 0.24,
    seed: Optional[int] = None,
) -> List[List[int]]:
    """
    生成 20x20 复杂带环路迷宫（多分支、多死胡同、多条长短可选路径）。
    偶数尺寸下额外打通靠近终点 (size-2, size-2) 的通道以确保连通。
    """
    rng = random.Random(seed)
    for _ in range(30):
        maze = [[1 for _ in range(size)] for _ in range(size)]

        def carve(r: int, c: int):
            maze[r][c] = 0
            dirs = [(-2, 0), (2, 0), (0, -2), (0, 2)]
            rng.shuffle(dirs)
            for dr, dc in dirs:
                nr, nc = r + dr, c + dc
                if 1 <= nr < size - 1 and 1 <= nc < size - 1 and maze[nr][nc] == 1:
                    maze[r + dr // 2][c + dc // 2] = 0
                    carve(nr, nc)

        carve(start[0], start[1])
        maze[start[0]][start[1]] = 0
        maze[end[0]][end[1]] = 0
        # 偶数尺寸 20x20 时，(18, 18) 与奇数列不直接对齐，打开其相邻格衔接迷宫骨架
        maze[end[0] - 1][end[1]] = 0
        maze[end[0]][end[1] - 1] = 0

        # 随机打通若干隔墙制造环路（让蚁群有真正的长短路径对比）
        for r in range(1, size - 1):
            for c in range(1, size - 1):
                if maze[r][c] == 1 and rng.random() < braid_prob:
                    horiz = maze[r][c - 1] == 0 and maze[r][c + 1] == 0
                    vert = maze[r - 1][c] == 0 and maze[r + 1][c] == 0
                    if horiz or vert:
                        maze[r][c] = 0

        if bfs_shortest_path(maze, start, end) is not None:
            return maze

    # 兜底返回随机障碍地图
    return generate_random_obstacles(size, start, end, density=0.30, seed=seed)


def generate_random_obstacles(
    size: int = GRID_SIZE,
    start: Pos = START_POS,
    end: Pos = END_POS,
    density: float = 0.31,
    seed: Optional[int] = None,
) -> List[List[int]]:
    """随机放置障碍物生成 20x20 地图，自动验证起点到终点严格 4 方向连通。"""
    rng = random.Random(seed)
    for _ in range(80):
        maze = [
            [1 if (r == 0 or r == size - 1 or c == 0 or c == size - 1) else 0 for c in range(size)]
            for r in range(size)
        ]
        for r in range(1, size - 1):
            for c in range(1, size - 1):
                if (r, c) in (start, end):
                    continue
                if rng.random() < density:
                    maze[r][c] = 1
        # 确保起终点周围至少不被完全封死
        maze[start[0]][start[1]] = 0
        maze[end[0]][end[1]] = 0
        path = bfs_shortest_path(maze, start, end)
        # 要求路径长度至少比曼哈顿距离略长或存在障碍绕行
        if path is not None and len(path) - 1 >= abs(end[0] - start[0]) + abs(end[1] - start[1]):
            return maze

    return [
        [1 if (r == 0 or r == size - 1 or c == 0 or c == size - 1) else 0 for c in range(size)]
        for r in range(size)
    ]


def simplify_path(path: List[Pos]) -> List[Pos]:
    """消除路径中的自环与折返。"""
    stack: List[Pos] = []
    pos_index = {}
    for p in path:
        if p in pos_index:
            idx = pos_index[p]
            while len(stack) > idx + 1:
                removed = stack.pop()
                del pos_index[removed]
        else:
            pos_index[p] = len(stack)
            stack.append(p)
    return stack


class AntColonyMazeSolver:
    """面向 20x20 复杂迷宫的改进蚁群算法求解器（仅上下左右 4 方向）。"""

    def __init__(
        self,
        maze: List[List[int]],
        start: Pos = START_POS,
        end: Pos = END_POS,
        n_ants: int = 36,
        max_iter: int = 80,
        alpha: float = 1.1,
        beta: float = 2.6,
        rho: float = 0.22,
        q_val: float = 120.0,
        tau_init: float = 1.0,
        tau_min: float = 0.03,
        tau_max: float = 22.0,
        max_steps: int = 420,
    ):
        self.maze = clone_maze(maze)
        self.size = len(self.maze)
        self.start = start
        self.end = end

        self.n_ants = n_ants
        self.max_iter = max_iter
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self.q_val = q_val
        self.tau_init = tau_init
        self.tau_min = tau_min
        self.tau_max = tau_max
        self.max_steps = max_steps

        self.reset()

    def set_maze(self, maze: List[List[int]]):
        self.maze = clone_maze(maze)
        self.size = len(self.maze)
        self.reset()

    def reset(self):
        self.pheromone: List[List[float]] = [
            [self.tau_init if self.maze[r][c] == 0 else 0.0 for c in range(self.size)]
            for r in range(self.size)
        ]
        self.iteration = 0
        self.best_path: Optional[List[Pos]] = None
        self.best_length: Optional[int] = None
        self.last_iter_best_path: Optional[List[Pos]] = None
        self.last_iter_best_len: Optional[int] = None
        self.last_iter_avg_len: Optional[float] = None
        self.last_reached_count = 0
        self.last_ant_paths: List[List[Pos]] = []

        self.history_best: List[Optional[int]] = []
        self.history_iter_best: List[Optional[int]] = []

        self.ref_shortest = bfs_shortest_path(self.maze, self.start, self.end)
        self.ref_length: Optional[int] = (len(self.ref_shortest) - 1) if self.ref_shortest else None

    def _heuristic(self, pos: Pos) -> float:
        """曼哈顿距离启发值（严格匹配 4 方向网格移动）。"""
        dist = abs(pos[0] - self.end[0]) + abs(pos[1] - self.end[1])
        return 1.0 / (dist + 1.0)

    def _neighbors(self, pos: Pos) -> List[Pos]:
        r, c = pos
        res = []
        for dr, dc in DIRS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.size and 0 <= nc < self.size and self.maze[nr][nc] == 0:
                res.append((nr, nc))
        return res

    def _run_single_ant(self) -> Tuple[List[Pos], bool]:
        cur = self.start
        raw_path: List[Pos] = [cur]
        visit_count = {cur: 1}
        reached = False

        for _ in range(self.max_steps):
            if cur == self.end:
                reached = True
                break
            nbrs = self._neighbors(cur)
            if not nbrs:
                break

            unvisited = [p for p in nbrs if p not in visit_count]
            candidates = unvisited if unvisited else nbrs

            weights = []
            for p in candidates:
                tau = max(self.pheromone[p[0]][p[1]], self.tau_min)
                eta = self._heuristic(p)
                penalty = 1.0 if p in unvisited else (1.0 / (1.0 + 3.5 * visit_count[p]))
                weights.append((tau ** self.alpha) * (eta ** self.beta) * penalty)

            total_w = sum(weights)
            if total_w <= 0:
                nxt = random.choice(candidates)
            else:
                pick = random.random() * total_w
                acc = 0.0
                nxt = candidates[-1]
                for p, w in zip(candidates, weights):
                    acc += w
                    if acc >= pick:
                        nxt = p
                        break

            cur = nxt
            raw_path.append(cur)
            visit_count[cur] = visit_count.get(cur, 0) + 1

        if cur == self.end:
            reached = True
        clean_path = simplify_path(raw_path) if reached else raw_path
        return clean_path, reached

    def step_iteration(self) -> dict:
        self.iteration += 1
        ant_paths: List[List[Pos]] = []
        reached_paths: List[List[Pos]] = []

        for _ in range(self.n_ants):
            path, reached = self._run_single_ant()
            ant_paths.append(path)
            if reached:
                reached_paths.append(path)

        # 1. 信息素挥发
        for r in range(self.size):
            for c in range(self.size):
                if self.maze[r][c] == 0:
                    self.pheromone[r][c] = max(
                        self.tau_min, self.pheromone[r][c] * (1.0 - self.rho)
                    )

        iter_best_path = None
        iter_best_len = None
        iter_avg_len = None

        # 2. 按前若干优质成功蚂蚁释放信息素（越短释放越浓）
        if reached_paths:
            ranked = sorted(reached_paths, key=lambda p: len(p))
            iter_best_path = ranked[0]
            iter_best_len = len(iter_best_path) - 1
            iter_avg_len = sum(len(p) - 1 for p in reached_paths) / len(reached_paths)

            top_k = max(3, len(ranked) // 3)
            for idx, p in enumerate(ranked[:top_k]):
                length = len(p) - 1
                weight = 1.0 if idx == 0 else (0.5 / idx)
                delta = weight * (self.q_val / max(length, 1))
                for r, c in p:
                    self.pheromone[r][c] = min(self.tau_max, self.pheromone[r][c] + delta)

            if self.best_length is None or iter_best_len < self.best_length:
                self.best_length = iter_best_len
                self.best_path = iter_best_path[:]

        # 3. 精英强化全局最优路径，加快正反馈收敛
        if self.best_path is not None and self.best_length is not None:
            elite_delta = 0.75 * (self.q_val / max(self.best_length, 1))
            for r, c in self.best_path:
                self.pheromone[r][c] = min(self.tau_max, self.pheromone[r][c] + elite_delta)

        self.last_iter_best_path = iter_best_path
        self.last_iter_best_len = iter_best_len
        self.last_iter_avg_len = iter_avg_len
        self.last_reached_count = len(reached_paths)
        self.last_ant_paths = reached_paths if reached_paths else ant_paths

        self.history_best.append(self.best_length)
        self.history_iter_best.append(iter_best_len)

        return {
            "iteration": self.iteration,
            "reached": self.last_reached_count,
            "iter_best_len": iter_best_len,
            "global_best_len": self.best_length,
            "ref_length": self.ref_length,
        }
