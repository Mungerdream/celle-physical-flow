# 恢复清单（Actions 额度用尽后从这里接着跑）

2026-11-30 13:20Z 起，私有仓库 2,000 分钟/月额度耗尽：所有作业 **2 秒结束、0 个步骤**，
日志 `BlobNotFound`（作业从未启动）。GitHub 状态页全绿，与代码无关。

## 恢复方式（二选一）

**A. 转公开（推荐）**：公开仓库标准 runner 分钟数免费不限量，一条命令即生效：

```bash
python -c "
import sys;sys.path.insert(0,'tools');import gh_api as g, json
print(g.call('/repos/%s'%g.REPO, method='PATCH', body=json.dumps({'private': False})))
"
```
仓库里 0 个 CellE 专有文件（EPFL 公开 RTL + 自研工具 + 结果 + sky130 公开流程配置，4.5 MB）。

**B. 等下个计费周期**额度重置（无需任何操作）。

## 欠跑的 3 组确认（约 40 分钟）

`sin@84`、`log2@84/88`、`square@90/91` 目前只有 place-only 探针数据，需要 DRC=0 确认：

```bash
python -c "
import sys,json;sys.path.insert(0,'tools');import gh_api as g
body=json.dumps({'ref':'main','inputs':{'designs':'sin,log2,square','libs':'basic,full','utils':'84,88,90,91'}})
print(g.call('/repos/%s/actions/workflows/bgroup-ladder.yml/dispatches'%g.REPO, method='POST', body=body))
"
```

判据与回退：
- 全部终点重跑后 `drc_errors=0` → η 表（RESULTS-pass8 §2）直接进论文。
- **square 风险最高**：探针点实例利用率 basic 92.9% / full 94.0%，而历史上 sky130 最高成功值是
  voter/full 的 92.1%。若 90/91 布线不通，终点回退到最后一个 DRC=0 的档位并重算 η。
- 若 `sin@84` 也不通（两库同点，探针时 inst util 86.8% / 88.0%，风险低），sin 的 η 需改用较低档。

## 数据在哪（都不依赖 Actions 产物）

| 内容 | 位置 |
|---|---|
| 17 设计逻辑面积 | `synth-all.csv`、`_synth17/*/synth.csv` |
| 阶梯/探针逐行数据 | `runs-ladder.csv`、`_recovered/*.csv` |
| 若产物丢失 | `python tools/rows_from_logs.py <run_id> --jobs "(sin," -o _recovered/sin.csv` |
| 探针（place-only）行 | `_recovered/probe*.csv`（含 `[ERROR XXX-nnnn]` 原文） |

## 本次会话产出的工具

| 工具 | 用途 |
|---|---|
| `tools/synth_row.py` | 从 `1_2_yosys.v` + Liberty 算逻辑面积与复合占比（Liberty 的 cell 名带引号，必须 strip） |
| `tools/synth_report.py` | 17 设计逻辑面积表 + Δ + 复合占比 |
| `tools/eta_from_runs.py` | 从 CSV 出 η、k、同 util 对照（`util` 是实例利用率，请求值在 notes 的 `u=NN`） |
| `tools/rows_from_logs.py` | 配额爆掉时从 job 日志重建行 |
| `tools/pull_artifacts.py` | 批量拉产物（带 `.done` 标记跳过） |
| `.github/workflows/bgroup-probe.yml` | 只跑到 placement 找终点，比完整流程省 3—5 倍 |
| `.github/workflows/bgroup-ladder.yml` | 显式 util 阶梯，逐档记录（含失败原因） |
