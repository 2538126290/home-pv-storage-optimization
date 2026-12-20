# 数据说明

NASA POWER Hourly Point API，坐标 longitude=112.55 latitude=37.87，community=RE，parameters=ALLSKY_SFC_SW_DWN,T2M，format=JSON，time-standard=UTC。

- nasa_20221231.json: start=20221231, end=20221231（补齐北京时间 2023 年 1 月 1 日前 8 小时）
- nasa_2023.json: start=20230101, end=20231231

源数据单位通过 JSON 的 parameters 字段定义（辐照 Wh/m²，温度 °C）。程序转换为 UTC+8、检查缺失标记 -999 并截选 8760 小时。

请求示例：
https://power.larc.nasa.gov/api/temporal/hourly/point?parameters=ALLSKY_SFC_SW_DWN,T2M&community=RE&longitude=112.55&latitude=37.87&start=20230101&end=20231231&format=JSON&time-standard=UTC

NASA POWER 气象数据由 NASA Langley Research Center POWER Project 提供。家庭负荷默认由程序按固定随机种子生成，用户可自备 load.csv，格式见主 README。
