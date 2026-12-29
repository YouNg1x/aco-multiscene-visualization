# 基于蚁群算法的图像边缘检测动态可视化系统（EDGE_ACO）

- **作者**：杨译翔
- **运行环境**：Python 3.x（依赖 `numpy`、`opencv-python`、`pillow`、`matplotlib`）

## 效果预览

![建筑几何图像的蚁群边缘检测四联对比](aco_edge_01_building.png)

## 文件说明

- `aco_edge.py`：向量化蚁群图像边缘检测核心算法（8 邻域灰度差分 Clique + Sobel 启发值、对数软饱和信息素增强、15% 随机重投、Otsu 自动阈值、Canny/Sobel 对照）
- `edge_gui.py`：与 `TSP_ACO` / `MAZE_ACO` 统一的 Nature 极简白底中文四联可视化界面
- `test_images/`：8 张开源标准边缘检测测试图（论文采用前 5 张）
  - `01_building.jpg`：建筑几何直线与窗格边缘
  - `02_sudoku.png`：数独网格与文字轮廓
  - `03_fruits.jpg`：水果静物曲面与纹理边缘
  - `04_butterfly.jpg`：蝴蝶翅膀精细生物轮廓
  - `05_smarties.png`：光滑圆形糖果边界
  - `06_bird.jpg`、`07_cats.png`、`08_sheeps.jpg`：扩展测试图（鸟类、猫、羊群）
- `aco_edge_*.png`：一键导出的 300 DPI 高清四联论文图（5 张）

## 运行方式

```powershell
cd EDGE_ACO
python edge_gui.py
```

## 主要特性

1. **实时四联对比**：同步展示原始灰度图、蚁群信息素演化热力图（叠加活跃蚂蚁位置）、ACO 提取边缘与经典 Canny 对照。
2. **多图一键切换**：自动扫描 `test_images/` 下全部测试图并在下拉框中切换，也支持点击 **`打开本地图片...`** 测试任意自定义图片。
3. **一键导出论文图**：点击 **`导出高清论文图 (300 DPI)`** 即可输出出版级白底四联对比图。