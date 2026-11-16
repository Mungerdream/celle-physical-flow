# celle-physical-flow — 单元复合 · 面积传导率 η 的物理层实测

课题：「单元复合能不能让电路更小 —— 从逻辑到版图的面积传导率与阈值效应」
（北大第三十五届挑战杯正赛·自然科学类学术论文，指导教师 孙广宇）

本仓库只放**流水线与脚本**，不放论文。所有数字都能由 Actions 的 artifact 复算。

## 这条链跑在哪里

本机（Windows，无管理员、无 Docker、无 WSL、OpenROAD 无 Windows 原生版）跑不了 APR，
所以物理实现跑在 **GitHub Actions 的 ubuntu-22.04 runner + `openroad/orfs` 官方镜像**里：
4 核 / 16 GB / 14 GB 盘，单跑一轮 RTL→GDS（含 route + GDS + SPEF）约 70 秒到十几分钟。

工作流：`.github/workflows/bgroup-lib-matrix.yml`（矩阵 = 库 × 设计，种子在 `experiments.json` 里）

## 一轮实验做什么

```
裁库(trim_lib.py) → 综合(Yosys/ABC) → 布局布线(ORFS) → DEF
   ↓                    ↓                  ↓            ↓
 lib/lef 清单      逻辑面积(.lib 求和)   核心区面积    引脚密度网格
```

产出的 15 字段一行写进 `runs.csv`（只追加，失败也留 `status=fail`）。

## 三查（缺一条不进 runs.csv）

| 检查 | 判据 | 实现 |
|---|---|---|
| 单元数 | 保留下来的 .lib 单元必须**都有** LEF 几何（merged LEF 是超集，含 ef/fill/tap） | `trim_report.json.check_count_ok` |
| 文本 | 输出里的 cell 块数 == 保留数（`full` 预设必须与输入逐字节相同） | `trim_report.json.check_text_ok` |
| 面积 | DEF `ROWS` 重算核心区 == `6_report.json`（±0.5%） | `check_run.py` |
| 产物 | `6_finish.rpt` 非空、WNS 可读、DRC 有数 | `check_run.py` |

## 目录

```
tools/
  trim_lib.py      白名单裁 .lib/.lef（basic / full-lite / full-minus-a 家族制）
  lefdef.py        LEF/DEF 解析、8 朝向变换、网格落桶（纯 stdlib）
  pin_density.py   2.5/5/10 µm 三档网格引脚密度
  odb_dump.py      在容器里跑：导出 OpenROAD 自己的 per-pin bbox 作 ground truth
  check_orient.py  逐引脚对账（我们的坐标 vs odb），按朝向分组报误差
  collect.py       run 目录 → runs.csv 一行
  check_run.py     三查
  eta_report.py    runs.csv → η 表
  run_queue.py     run_id 生成 / 矩阵调度 / 本地并行 / --emit-matrix
  test_lefdef.py   朝向变换单元测试（不依赖数据）
designs/adder128/  ORFS 设计配置（CORE_UTILIZATION=0.50, PLACE_DENSITY=0.65）
rtl/               EPFL 组合基准（来自 CellE 复现包 data/asap7/verilogs）
experiments.json   实验矩阵（第一轮：adder128 × 3 库 × seed 1）
bgroup/            组 B 第一轮说明
```

## 固定量（三套库之间唯一变的是复合单元）

`CORE_UTILIZATION=0.50`、`PLACE_DENSITY=0.65`、虚拟时钟 100 ns、
输出负载 50 fF（5 pF 会让 resizer 把 128 个输出驱动器全部撑大，面积虚增 ~90%）。

## η 定义

```
ΔA_logic  = (A_logic_basic  - A_logic_lib ) / A_logic_basic
ΔA_layout = (A_layout_basic - A_layout_lib) / A_layout_basic
η = ΔA_layout / ΔA_logic
```
面积收益只在 WNS 不劣化、DRC 无违例的前提下算数。
