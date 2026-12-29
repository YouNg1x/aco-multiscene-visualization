# 基于蚁群优化算法的多场景求解与动态可视化研究

**Ant Colony Optimization for Multi-Scenario Problem Solving & Dynamic Visualization**

[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](#快速开始)

> 作者：杨译翔　|　人工智能课程设计与算法实践项目

围绕蚁群优化算法（Ant Colony Optimization, ACO），针对 **离散栅格寻路 — 图论闭合回路 — 连续像素空间特征感知** 三类典型任务，分别设计并实现了三个集「算法求解 + 实时动态可视化 + 论文级图像导出」于一体的交互式系统：

| 子系统 | 求解问题 | 核心改进策略 | 对照基准 | 入口 |
| --- | --- | --- | --- | --- |
| **MAZE_ACO** | 20×20 迷宫最优路径 | 严格四方向、曼哈顿启发、访问惩罚、栈去环、精英强化、信息素上下限 | BFS 理论最短路径 | `python maze_gui.py` |
| **TSP_ACO** | 6~12 城旅行商问题 | 排序递减释放、精英强化、2-opt 局部优化、渐隐信息素 | Held-Karp 精确最优解 | `python tsp_gui.py` |
| **EDGE_ACO** | 灰度图像边缘检测 | 8 邻域 Clique 差分 + Sobel 融合启发、信息素对数软饱和、15% 随机重投、Otsu 阈值 | Canny 算子 | `python edge_gui.py` |

![20×20 迷宫最优路径与信息素热力分布](MAZE_ACO/aco_maze_20x20.png)

![10 城 TSP 最优回路与收敛曲线](TSP_ACO/aco_tsp_figure.png)

![建筑几何图像的蚁群边缘检测四联对比](EDGE_ACO/aco_edge_01_building.png)

> 三套系统共用统一的 Nature 学术白底中文界面（深海蓝 `#1F4E79`、学术朱红 `#B91C1C`、深青绿 `#0F766E`），打开即自动播放演化动画，并支持一键导出 300 DPI 论文图。

## 主要结果

- **MAZE_ACO**：随机障碍地图（$p_{obs}=0.31$）中 100% 抵达终点并精确命中 BFS 理论最短路径（38 步，相对误差 0.00%）；复杂带环迷宫求得 38 步（理论最优 36 步，相对偏差 5.56%）。
- **TSP_ACO**：6 / 8 / 10 / 12 城实例均以 0.00% 相对误差收敛至 Held-Karp 精确最优；10 城消融实验中，纯 ACO 平均误差 15.01%，引入 2-opt 后降至 0.00%；最终边平均信息素浓度为非最优边的 5.01×～8.44×。
- **EDGE_ACO**：5 张 OpenCV 标准图像上，1600 只蚂蚁 × 20 代单图耗时 247.3～285.7 ms，边缘占比约为 Canny 的 1.7～2.9 倍，轮廓连续完整。

完整推导、参数配置与消融实验见论文：[docs/ACO_MultiScene_Research.pdf](docs/ACO_MultiScene_Research.pdf)

## 仓库结构

```text
aco-multiscene-visualization/
├── MAZE_ACO/                  # 20×20 迷宫路径规划
│   ├── aco_maze.py            # 迷宫生成、BFS 基准、改进 ACO 求解器
│   ├── maze_gui.py            # 动态可视化界面
│   ├── aco_maze_20x20.png     # 300 DPI 论文图
│   └── README.md
├── TSP_ACO/                   # 旅行商问题
│   ├── aco_tsp.py             # 城市生成、欧氏距离矩阵、Held-Karp、ACO 求解器
│   ├── tsp_gui.py             # 动态可视化界面
│   ├── aco_tsp_figure.png     # 300 DPI 论文图
│   └── README.md
├── EDGE_ACO/                  # 图像边缘检测
│   ├── aco_edge.py            # NumPy 向量化 ACO 边缘检测、Otsu 阈值、Canny/Sobel 对照
│   ├── edge_gui.py            # 四联动态可视化界面
│   ├── test_images/           # 8 张开源测试图（论文采用前 5 张）
│   ├── aco_edge_0*.png        # 300 DPI 论文图（5 张）
│   └── README.md
├── docs/
│   └── ACO_MultiScene_Research.pdf   # 研究论文（摘要、算法、实验、结论）
├── requirements.txt
├── LICENSE
└── README.md
```

## 快速开始

环境要求：Python 3.8+（Windows 推荐，界面使用 `Microsoft YaHei UI` 字体；Linux/macOS 可运行核心算法，界面字体需自行调整）。

```bash
git clone https://github.com/YouNg1x/aco-multiscene-visualization.git
cd aco-multiscene-visualization
pip install -r requirements.txt

# 分别运行三套可视化系统
python MAZE_ACO/maze_gui.py
python TSP_ACO/tsp_gui.py
python EDGE_ACO/edge_gui.py
```

> `TSP_ACO` 与 `MAZE_ACO` 的运行与求解仅依赖标准库 `tkinter`；仅当点击「导出高清论文图」时才需要 `matplotlib` 与 `numpy`。`EDGE_ACO` 需要 `numpy`、`opencv-python`、`pillow`、`matplotlib`。

## 实验参数一览

| 系统 | 蚂蚁数 $K$ | 最大迭代 | $\alpha$ | $\beta$ | $\rho$ | 单步/限幅 | 其他 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| MAZE_ACO | 36 | 80 | 1.10 | 2.60 | 0.22 | $S_{max}=420$ | $Q=120$，精英权重 0.75 |
| TSP_ACO | 30 | 70 | 1.00 | 3.50 | 0.18 | $[0.005,\,25.0]$ | $Q=220$，精英 0.75，2-opt |
| EDGE_ACO | 1600 | 20 | 0.65 | 2.00 | 0.10 | 32 步/代 | $\psi=0.10$，15% 重投 |

## 使用说明

- **MAZE_ACO**：一键切换「随机障碍物 / 随机复杂迷宫」，鼠标左键可自由增删墙体。
- **TSP_ACO**：每次启动或点击「随机新地点」随机生成 6~12 个不重叠地点（A、B、C…），固定从 A 出发并回到 A。
- **EDGE_ACO**：下拉框切换 `test_images/` 测试图，或点击「打开本地图片...」导入任意图片。

## 声明

- `EDGE_ACO/test_images/` 中的测试图片来自 OpenCV 官方开源示例，仅用于算法测试与教学演示，版权归原作者所有。
- 本项目为课程设计与算法研究用途，欢迎学习与交流；转载请注明作者与出处。

## License

[MIT License](LICENSE) © 2026 杨译翔 (YouNg1x)