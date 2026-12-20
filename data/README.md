# 数据说明

## NASA POWER 原始天气
NASA POWER Hourly Point API，longitude=112.55、latitude=37.87、community=RE、parameters=ALLSKY_SFC_SW_DWN,T2M、format=JSON、time-standard=UTC。

- nasa_20221231.json：start=20221231,end=20221231（补齐北京时间 2023 年 1 月 1 日前 8 个小时）。
- nasa_2023.json：start=20230101,end=20231231。
- 原始辐照单位 Wh/m²、温度 °C，转换为北京时间 UTC+8，检查缺值标记 -999，截取完整 8760 小时。以小时中点估算太阳位置，倾斜面出力由 pvlib 估算。
- NASA POWER 气象数据由 NASA Langley Research Center POWER Project 提供。

原始请求：
https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=ALLSKY_SFC_SW_DWN,T2M&community=RE&longitude=112.55&latitude=37.87&start=20230101&end=20231231&format=JSON&time-standard=UTC

## UCI 独立家庭实测负荷（CC BY 4.0）
数据归属：Hebrail, G. & Berard, A. (2006). Individual Household Electric Power Consumption [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C58K54.

原数据：https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption

许可证：https://creativecommons.org/licenses/by/4.0/

样本位于法国 Sceaux，原始逐分钟有功功率单位 kW。本仓库仅保留修改后的 2008 年小时聚合数据 uci_household_2008_hourly.csv，8784 小时；8767 小时完全采样，17 小时部分采样且无整小时空值。每小时负荷为有效分钟 kW 的算术平均，valid_minutes 为有效分钟数。测试误差不计部分采样小时。时间戳为原数据当地记录，不与太原气象拼接。

原始 ZIP：https://archive.ics.uci.edu/static/public/235/individual+household+electric+power+consumption.zip

复建派生数据：

    python prepare_uci.py path/to/individual+household+electric+power+consumption.zip

## 默认家庭负荷

由 inputs.py 固定随机种子生成 4800 kWh 年负荷，考虑晨晚峰、周末与温度。用户可自行提供 data/load.csv 或通过 --load-csv 路径传入自有电表数据，详见主 README。
