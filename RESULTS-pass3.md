# 组 B · 第三轮（外框紧缩扫描：把"最小可实现核心区"测出来）

平台 GitHub Actions + `openroad/orfs:latest`；sky130hd；虚拟时钟 100 ns、负载 50 fF、`PLACE_DENSITY=0.65`、
seed 1；三套库（basic / full）在同一设计内只改 `CORE_UTILIZATION`。
数据来源：`runs-sweep.csv`（53 行）＝三轮扫描去重合并；每行都由 `tools/collect.py` 从 DEF/report 直接读出，
脚本只需 34 KB 的 job 日志即可复算（`tools/sweep_report.py`），**不需要下载 718 MB 的 DEF/GDS 产物**。

## 0. 上一轮为什么白跑：方向错了

`CORE_UTILIZATION = 设计面积 / 核心区面积`，所以 util 越低框**越大**。第二轮跑的 50→30
（priority/basic 核心区 6349.8 → 10462.5 µm²）全在安全侧，20 组 DRC 全 0、η 恒 0.97—1.08。
判据：**阶梯推进时核心区在变大，方向就错了**。

## 1. 三个终点（各自最后一个 DRC=0 的档）

| 设计 | 库 | 最后 DRC=0 | 核心区 µm² | instance util | k = Core/逻辑面积 | 下一档的失败原因 |
|---|---|---|---|---|---|---|
| priority | basic | util 72 | **4354.18** | 0.8842 | 1.3298 | 73: GPL-0301 容量 >100% |
| priority | full | util 71 | **3661.01** | 0.8964 | 1.3502 | 72: GPL-0301 容量 >100% |
| voter | basic | util 85 | **93469.6** | 0.9174 | 1.1629 | 90: GPL-0301 容量 100.217% |
| voter | full | util 85 | **85414.4** | 0.9215 | 1.1624 | 90: PPL-0024 引脚位不足（1003 > 985，需周长 1364 µm 而只有 1151 µm） |

## 2. η：两个口径

Δ逻辑（full 相对 basic）：priority **−17.195%**，voter **−8.579%**（两轮完全复现，与 util 无关）。

| 设计 | 口径 | Δ版图 | η |
|---|---|---|---|
| priority | 同 util=71 | −16.495% | **0.959** |
| priority | 各自终点（basic@72 vs full@71） | −15.920% | **0.926** |
| voter | 同 util=80 | −8.519% | **0.993** |
| voter | 各自终点（两边都在 85） | −8.618% | **1.005** |

## 3. 核心结论：η 不是常数，它的偏离量等于「最小核心区/逻辑面积」之比的变化

定义 k(lib, design) = core_min / A_logic：

- priority：k_basic = 1.3298，k_full = 1.3502 → k 比值 **1.0154**（+1.54%）→ η = **0.926**
- voter：k_basic = 1.1629，k_full = 1.1624 → k 比值 **0.9996**（−0.04%）→ η = **1.005**

即 **η ≈ 1 + (Δk/k)/(ΔA_logic/A_logic)**（忽略二阶项）。
这给出一个可检验的机制解释：复合单元换库后，逻辑面积降 17.2%，但 full 库在收缩时"每单位逻辑面积需要的核心区"
多了 1.5%（碎片/更大单元的形状），所以只有 92.6% 传导到版图；voter 的 k 几乎不变，面积收益全额兑现。

k 本身**与库无关地由设计决定**：priority 的最小核心区是逻辑面积的 1.33 倍，voter 是 1.16 倍。
所以"能塞多满"是设计的属性，"能省多少逻辑面积"才是库的属性 —— 两者相乘才是版图收益。

## 4. 失效边界的两种机制（论文必须分开写）

1. **单元容量**（GPL-0301，要求利用率 > 100%）：priority 两库、voter/basic。撞墙时 instance util 已到 0.88—0.92。
2. **引脚周长**（PPL-0024，IO 引脚位不够）：voter/full 在 util 90 先撞这个，单元容量还没到极限。

证据：同一个 voter、同一个 util=90，basic 报 `Utilization 100.217 % exceeds 100%`，
full 报 `Number of IO pins (1003) exceeds maximum number of available positions (985)`。
`max` 三轮前的失败（643 端口 vs 560 位）是同一类机制的极端例子。

## 5. 尚未做

1. **odb 逐引脚对账**：`openroad -no_init -exit` 在镜像里静默无输出；几何自检（364,345 引脚按朝向落框内，越界 0）已过，
   但与 odb 的逐引脚中心比对仍缺。
2. **max**：643 端口需要单独 `CORE_UTILIZATION≈0.35` 或显式 `DIE_AREA`；现有三行都是 fail。
3. **asap7 + CellE 自带 base/扩展库**：27.2% 那条线还没在同库同设计下复算；sky130 的 η=0.93—1.00 不能直接外推。
4. 时序全程是 area-driven（WNS +84…+90 ns），只能当护栏，不能声称时序无损。
5. `voter/basic/75` 与 `voter/basic/80` 之间的两档曾各有一个 job 跑到 70 分钟未收敛（高利用率细节布线），
   因为终点取"最后一个成功档"，不影响结论，但报告里要写明这两档是跑不完被丢弃的，不是没跑。

## 6. 复现

```bash
python tools/sweep_report.py <run_id>     # 读 job 日志 → 表 + η + 边界；34 KB/组
python tools/merge_sweeps.py              # 三轮结果合并成 runs-sweep.csv，按 (design,lib,util) 去重
```

Workflow：`bgroup-shrink.yml`（反向，留作负结果）、`bgroup-shrink-up.yml`（55–75）、
`bgroup-shrink-pin.yml`（71–74 / 70–85）、`bgroup-shrink-pin2.yml`（85–90）。
`bgroup-main` / `bgroup-lib-matrix` / `bgroup-diag-basic` 已改为仅 `workflow_dispatch`，不再被 push 触发。
