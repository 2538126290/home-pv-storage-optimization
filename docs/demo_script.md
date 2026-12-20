# 三分钟演示双语讲稿

## 第 1 段（0–30 秒）

清晨，第一缕阳光，洒向太原的屋顶。一天的家庭用电，也随之开始。

At dawn, the first sunlight reaches the rooftops of Taiyuan. A day of household electricity use begins.

可是，光伏究竟装多少？电池，又该配多大？

But how much solar PV should we install? And how large should the battery be?

我们用八千七百六十小时的气象资料，结合合成负荷和公开实测记录，寻找答案。

We seek answers using 8,760 hours of weather data, synthetic household demand, and public measured load records.

## 第 2 段（30–60 秒）

太阳升起，光伏板开始发电。但屋顶的角度、太阳的位置，还有温度，都会影响发电量。

As the sun rises, PV panels generate power. Roof tilt, solar position and temperature all affect their output.

我们模拟朝南三十度的屋顶，建立光伏、电网、家庭负荷和电池之间的能量平衡。

We model a south-facing roof tilted at 30 degrees and balance energy among PV, the grid, household demand and batteries.

然后，让线性规划寻找全年成本最低的容量组合。

Linear programming then finds the capacity combination with the lowest annualized cost.

## 第 3 段（60–90 秒）

结果，有些出乎意料！最优光伏容量是二点二七千瓦，而电池容量，竟然是零。

The result is surprising: optimal PV capacity is 2.27 kW, while optimal battery capacity is zero.

与完全依赖电网相比，年化成本下降百分之二十四点二。投资约七千九百四十八元。

Compared with grid-only supply, annualized cost drops by 24.2%. Initial investment is about 7,948 yuan.

不到六年，就能达到简单回收。在这组价格假设下，储能的额外收益还不足以覆盖成本。

Simple payback is just under six years. Under these price assumptions, additional battery benefits do not cover its cost.

## 第 4 段（90–120 秒）

不过！当电池价格下降，故事便有了新的变化。

However, as battery prices fall, the outcome changes.

在每千瓦时三百五十元的假设情景里，最优储能容量，增加到七点九二千瓦时。

At an assumed battery price of 350 yuan per kWh, optimal storage capacity rises to 7.92 kWh.

白天积蓄的能量，到了傍晚，便缓缓释放。五档成本的对比，展示了投资选择如何改变。

Energy stored during the day is released in the evening. Five cost scenarios show how investment decisions change.

## 第 5 段（120–150 秒）

家庭用电，也有自己的节奏。清晨与傍晚的高峰，每天都有变化。

Household electricity use has its own rhythm. Morning and evening peaks vary from day to day.

我们利用过去七天的负荷预测次日。五种方法，在相同的测试时段接受检验。

We forecast the next day using seven days of historical demand, comparing five methods on the same test period.

合成负荷上，岭回归表现最好。真实记录上，长短期记忆网络的误差，比昨日基线降低约百分之二十三。

Ridge performs best on synthetic load. On measured data, LSTM reduces MAE by about 23% versus the previous-day baseline.

## 第 6 段（150–180 秒）

但，预测更准确，就一定能省下更多电费吗？

But does a more accurate forecast always mean lower electricity bills?

五十四天的回测，给出了答案。实时自发自用策略，反而取得了更低的净电费。

A 54-day backtest gives us the answer: the real-time self-consumption policy achieves a lower net electricity bill.

这就是为什么，预测和运行收益，都要接受检验。完整代码、数据和交互页面，已公开并可一键复现。

That is why forecast accuracy and operating value must both be tested. Code, data and the interactive dashboard are public and reproducible.

