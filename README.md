# 家庭光伏 + 储能容量优化与经济性分析

**Home PV & Storage Optimization · v2.0**

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3572A5)](https://www.python.org/) [![PyPSA](https://img.shields.io/badge/PyPSA-1.0.7-087E85)](https://pypsa.org/) [![TensorFlow](https://img.shields.io/badge/TensorFlow-2.20-EB8A34)](https://www.tensorflow.org/)

基于 NASA POWER 气象数据，使用 pvlib 建立屋顶光伏出力模型，PyPSA 联合求解家庭光伏与电池容量，结合逐月阶梯电价分析经济性。进一步评估日前负荷预测在合成与实测数据上的效果，以及预测驱动储能控制的实际运行成本。

**[在线交互演示](https://2538126290.github.io/home-pv-storage-optimization/) · [一页技术报告](docs/technical_report.pdf) · [三分钟演示视频](docs/demo.mp4) · [简历描述](docs/resume.md) · [交互分析页](results/dashboard.html)**（下载 HTML 后双击即可离线打开）

![交互仪表板预览](docs/dashboard_preview.png)

## 1. 主要实验结果

太原 2023 年气象 8,760 h，典型合成家庭年负荷 4,800 kWh，南向屋顶 30°。山西居民阶梯电价与假设设备成本。

| 方案 | 光伏 kW | 储能 kWh | 年化成本 元/年 | 投资 元 | 简单回收期 年 |
|---|---:|---:|---:|---:|---:|
| 仅电网 | 0 | 0 | 2,847.60 | 0 | — |
| 仅光伏 | 2.27 | 0 | 2,158.63 | 7,948 | 5.99 |
| 联合优化 | **2.27** | **0** | **2,158.63** | 7,948 | 5.99 |
| 低电池成本（350元/kWh） | 3.38 | 7.92 | 1,765.48 | 14,587 | 6.11 |

基准方案年化成本较仅电网降低 **24.2%**，年度净现金节省 1,327 元，折现回收期 7.30 年，20 年 NPV 8,586 元，购电量减少 30.7%。

![年度成本对比](results/economics.png)

**为何基准储能为零？** 电池会增加资本支出、运维和充放电损耗，而阶梯电价与上网收益的价差在当前假设下无法弥补新增年化成本。降低成本时模型会主动配置储能；测试 350、550、750、1,000、1,400 元/kWh 五档价格，对应最优电池容量约 7.92、6.01、3.45、1.19、0 kWh。这些是独立求解结果，未推断未经测试的精确盈亏平衡价。

![电池成本敏感性](results/sensitivity.png)

上网价格取 0、0.15、0.30 元/kWh 时，也得到不同容量组合；当 0.30 元/kWh 时光伏达到设定的 8 kW 上限，表明结果受屋顶容量和交易价格约束。完整结果见 [export_sensitivity.csv](results/export_sensitivity.csv)。

### 太阳能模型改进

基准水平面年辐照 1,600.88 kWh/m²，Erbs 分解与南向倾斜面投影估算得到约 1,804.70 kWh/m²，考虑 Faiman 电池片温度、PVWatts 温度系数与综合损失后，每 kW 组件年发电约 1,483 kWh。旧水平辐照近似约 1,313 kWh/kW，容量优化分别给出 2.27 和 1.96 kW。见 [pv_model_sensitivity.csv](results/pv_model_sensitivity.csv)。

![低成本储能逐时充放电与SOC](results/storage_dispatch.png)

## 2. 日前24小时预测，两套数据独立评估

过去 7 个完整日的逐时负荷与已知的次日星期，预测下一日 24 小时。除了昨日、上周同小时，还纳入过去 7 日均值和岭回归（Ridge）强基线。LSTM(32) 直接多步输出。

| 方法 | 太原合成 MAE kW | 太原 RMSE kW | UCI 实测 MAE kW | UCI RMSE kW |
|---|---:|---:|---:|---:|
| 昨日同小时 | 0.1395 | 0.1849 | 0.7426 | 1.0566 |
| 上周同小时 | 0.1515 | 0.1941 | 0.7633 | 1.0601 |
| 七日均值 | 0.1102 | 0.1470 | 0.6053 | 0.8235 |
| Ridge | **0.1075** | **0.1420** | 0.5944 | 0.8059 |
| LSTM | 0.1121 | 0.1463 | **0.5720** | **0.7985** |

合成负荷上 Ridge 优于 LSTM，LSTM 相较昨日基线 MAE 降低 19.6%。UCI 单户实测数据独立重训时，LSTM 相较昨日基线 MAE 降低 23.0%，相较 Ridge 降低 3.77%。这说明模型表现依赖数据结构与规模，不能只用一个简单基线判断优势。

![两个数据集的独立预测评估](results/forecast_comparison.png)

- 太原合成训练/验证/测试为 250/54/54 天，测试 2023-11-08 至 2023-12-31，1,296 小时。
- UCI 法国实测采用单独的 2008 年 8,784 小时序列，251/54/54 天，测试 2008-11-08 起；排除 6 个分钟采样不完整的测试小时后，评估 1,290 个实测小时。
- 时间外切分，同一任务所有方法共用测试时段；LSTM 标准化使用训练期统计量，Ridge 超参数只在验证期选择，预测滚动使用此前已观测负荷。

## 3. 预测驱动的储能调度回测

容量规划与控制测试分层：全年规划拥有完全历史输入；控制实验使用预先固定的 3.5 kW 光伏与 7 kWh 电池，避免用测试日结果挑选容量。使用 54 天合成负荷时间外测试段，以历史光伏出力作为假定可知的日照输入，隔离负荷预测影响。

每天基于预测求解 24 小时 LP，依据月内累计购电、预测剩余光伏、SOC、功率与效率安排充放电；每小时以实际净负荷和电池状态限幅，剩余电力由电网补齐。连续追踪电池 SOC，初始状态和月初购电由共同热启动确定。末端 SOC 按上传配置中的统一终值估值调整净电费。

| 调度策略 | 54 天调整净电费 元 |
|---|---:|
| 实时贪心（剩余光伏充电、缺额放电） | 117.15 |
| 昨日预测驱动 | 122.33 |
| 七日均值预测驱动 | 121.07 |
| Ridge 预测驱动 | 121.11 |
| LSTM 预测驱动 | 121.29 |
| Oracle（已知次日真实负荷的参考策略） | 117.15 |

![控制策略成本](results/control_cost.png)

此处实时贪心与 Oracle 取得接近的经济结果，LSTM 在预测误差上的优势没有转化为最低净电费。阶梯价格在日内没有分时套利信号，简单的自发自用策略值得保留。净电费是这 54 天购电成本减去上网收入并调整末端储能价值，不包含资本支出，不与 1 年年化成本直接比较。

## 4. 一键复现

已在 Windows Python **3.11.9** 的独立虚拟环境实际通过安装、6 项单元测试与全量实验。依赖固定在稳定的 TensorFlow 2.20.0、PyPSA 1.0.7、pvlib 0.13.1 等版本。

Windows（已安装 Python 3.11）：

    git clone https://github.com/2538126290/home-pv-storage-optimization.git
    cd home-pv-storage-optimization
    powershell -ExecutionPolicy Bypass -File .\reproduce.ps1

Linux/macOS 需安装 Python 3.11，执行：

    bash reproduce.sh

Linux/macOS 跨平台脚本已提供，实际验证环境为 Windows。requirements-lock.txt 记录本次测试环境的传递依赖版本。第一次安装依赖需要网络，气象及实测样本均已随仓库保存，后续计算可离线运行。

使用真实家庭负荷（北京本地时间 2023 年 8,760 h）：

    powershell -ExecutionPolicy Bypass -File .\reproduce.ps1 --load-csv "D:\my_load.csv" --output my_results

CSV 列为 local_time,load_kw，按小时顺序从 2023-01-01 00:00 至 2023-12-31 23:00，负荷单位 kW。也可将文件放在 data/load.csv。config.json 可调整容量、报价、上网价、屋顶角度和储能性能。推荐另指定 --output 保存私人情景结果。

三类主要输出：

- results/scenarios.csv、battery_sensitivity.csv、export_sensitivity.csv、pv_model_sensitivity.csv
- results/forecast_metrics.csv、results/uci/forecast_metrics.csv、forecast_test.csv、lstm.keras 和 forecast_meta.json（缩放参数）
- results/control_metrics.csv、control_dispatch.csv、dispatch.csv、dispatch_cheap_battery.csv、summary.json、dashboard.html

## 5. 模型及约束

### 容量规划

目标函数：最小化 CRF × 初始投资 + 年运维 + 购电成本 − 售电收益。光伏、电池分别按 20 年及 10 年寿命、5% 折现率年化。光伏容量 0–8 kW，电池能量 0–15 kWh，功率容量由 2 h 持续时间确定。

每小时负荷平衡：光伏发电 + 网购电 + 电池放电 = 家庭负荷 + 电池充电 + 上网。SOC[t] = SOC[t−1] + η × 充电 − 放电 / η，η = 0.95，年末年初循环。光伏发电上限由光伏容量和 pvlib 单位容量出力决定。

月度购电分为前 170 kWh、接下来的 90 kWh、超过 260 kWh 部分，三档购电价格分别为 0.477、0.527、0.777 元/kWh。通过三组购电变量与月累计约束精确实现阶梯计价，不使用统一平均单价。

NPV 假设长期现金流不变、电池于第 10 年按原价更换、无残值。模型检查逐时功率及 SOC 平衡、年化费用、电费分档核算；基准最大功率残差约 2.2e−16 kW。

### 日前控制

SciPy HiGHS 对预测的日内光伏剩余和负荷缺额建立 LP。目标最小化剩余月度电费、上网机会成本及终端 SOC 调整。终值使用上网机会成本（每 kWh SOC 需损失的上网电费）和最低零售替代价值的中点；实际回放中允许充放电计划因负荷误差裁剪。该算法只允许使用剩余光伏充电、用储能填补家庭缺额，以降低电网购电并保证可行性。

## 6. 数据、参数与限制

| 参数 | 值 | 性质 |
|---|---|---|
| 气象 | 太原 37.87°N，112.55°E，2023 NASA POWER GHI、T2M | 公开历史 |
| 居民电价 | 170/260 kWh 阈值，0.477/0.527/0.777 元/kWh | 公布政策口径 |
| 家庭负荷 | 4,800 kWh/年，晨晚峰、周末、温度因素 | 合成 |
| UCI 负荷 | 2008 年法国单户分钟数据按小时均值聚合 | 公开实测预测验证 |
| 屋顶 | 朝南（180°）、倾角 30°、地表反照率 0.2 | 假设 |
| 出力 | Erbs、各向同性倾斜辐照、Faiman 组件温度、PVWatts 直流温度系数 −0.004/°C | 物理简化模型 |
| 风速与 AC 综合系数 | 1 m/s；0.86 | 假设 |
| 光伏 / 电池报价 | 3,500 元/kW；1,400 元/kWh | 假设 |
| 上网收益 | 0.15 元/kWh | 假设 |
| 运维比例 | 光伏 1%、电池 0.5%/年 | 假设 |

历史小时 GHI 按小时平均辐照使用，太阳位置取北京时间间隔中点。Erbs 分解为估算的直散射辐照，倾斜面模型未包含建筑遮挡或逆变器详细曲线。气象为公开历史再分析/卫星产品，用户家庭负荷、屋面状况及设备报价需要按实际工程替换。这里只分析并网经济性，未计入电池寿命随循环的变化、融资、补贴、税费、停电备用价值和真实并网限制。

数据来源与归属见 [data/README.md](data/README.md)：

- [NASA POWER Hourly API](https://power.larc.nasa.gov/docs/services/api/temporal/hourly/)
- [山西居民生活用电阶梯政策问答](https://xxgk.qinshui.gov.cn/qsxrmzf/zcwd_xzf/202411/t20241118_2063697.shtml)
- Hebrail, G. & Berard, A. (2006). [Individual Household Electric Power Consumption](https://doi.org/10.24432/C58K54). UCI Machine Learning Repository, CC BY 4.0（本仓库聚合了 2008 年小时负荷，法国实测仅用于预测基准）。
- [pvlib Python 文档](https://pvlib-python.readthedocs.io/en/stable/)
- [PyPSA 储能建模文档](https://docs.pypsa.org/latest/user-guide/optimization/storage/)

## 7. 代码结构

    inputs.py        # 时区、气象、负荷输入及倾斜面光伏模型
    economics.py     # 阶梯计费、投资现金流
    planning.py      # 8760小时PyPSA容量与调度规划
    forecast.py      # 无未来信息的多模型日前预测
    control.py       # 逐日LP与逐时实际校正
    charts.py        # 工程图表
    dashboard.py     # 生成单文件离线交互仪表板
    prepare_uci.py   # 原始UCI文件的小时聚合
    run.py           # 实验入口
    tests/           # 功率、SOC、计费、预测因果性和数据检查
    results/         # 全量示例输出
    docs/            # 报告、视频及简历描述

## 8. 面试与三周实施安排

| 周次 | 工作 | 验收 |
|---|---|---|
| 第一周 | 数据、屋顶出力、阶梯计费与容量模型 | 完整小时序列、纯电网基准、功率平衡 |
| 第二周 | 容量规划和敏感性、真实负荷预测基准 | 容量结果、回收期、5 个模型的时间外比较 |
| 第三周 | 预测调度回测、自动化测试、可视化与展示 | 实现后的净电费、可复现脚本、报告和视频 |

面试可围绕三个结果展开：为何储能最优容量可能为零；为何真实负荷与合成负荷模型排名不同；为何预测指标变好，储能运行费用仍需要通过控制回测单独验证。
