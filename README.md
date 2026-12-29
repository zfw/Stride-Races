# 行迹 · 赛事日历

[查看赛历](https://zfw.github.io/Stride-Races/) · [越野跑订阅](https://zfw.github.io/Stride-Races/calendar/trail.ics) · [马拉松订阅](https://zfw.github.io/Stride-Races/calendar/marathon.ics) · [全部赛事订阅](https://zfw.github.io/Stride-Races/calendar/all.ics)

在日历应用中新增订阅，粘贴上方任一 ICS 链接。导入文件只得到当次快照。比赛按举办地日期显示为全天事件，多日赛包含最后一天。日期待定和只公布月份的比赛保留在网页，待具体日期明确后加入订阅。标记为取消的赛事带有标准取消状态，显示方式取决于客户端。

[版本](https://zfw.github.io/Stride-Races/api/version.json)记录格式版本、最近一次内容更新、赛事数、文件长度和 SHA-256。[公开数据](https://zfw.github.io/Stride-Races/api/races.json)中同一场赛事可能有多条消息。排除 isSummary 后，按 eventKey（缺省用 id）合并，第一条的 first 和 last 为起止日。assets 仅列公开来源地址，文件名中的摘要可用于核对下载内容。

公开资料按日核对，有变化才发布。组别、日期、报名和装备要求请以当届组委会最新公告为准。欢迎用 Issues 提供赛事名称和公开出处纠错，请勿提交个人资料或私人轨迹。

## 自动更新

[GitHub Actions](https://github.com/zfw/Stride-Races/actions/workflows/races.yml) 每天北京时间 22:37 计划运行，也支持手动运行。读取 [越野赛历](https://github.com/Nikiwang92/Trail-Running-calendar) 和 [路跑赛历](https://github.com/Eris819/marathon-calendar) 的公开数据。每次检查完整来源，仅将有变化的赛事事实写入日历。上游代码不执行，图片、个人资料、原始抓取文件均不入库。

- 按年份和来源链接识别相同赛事，再核对日期、类别和名称。保留人工核对的多组别对应关系。来源撤下不等于取消。改期或报名调整只更新先前仍与上游一致的字段，保留已核验的官方资料。多义记录请看运行日志。
- 单个来源失败时保留其旧数据，另一个来源仍可更新。两者均失败则停止，网站保留上次发布。运行摘要显示各来源的有效、新增和更新数。
- 工作流按需提交公开日历和采集指纹，再将网页、JSON 和 ICS 显式部署到 Pages。采集指纹只包含计数、公开赛事标识和摘要。网站可独立使用，无需登录或连接私人设备。

在仓库根目录运行 `python3 -B -m unittest discover -s collector -v` 做离线测试，运行 `python3 -B collector/update.py` 可在本地刷新。手工勘误前先拉取最新 main，保留既有赛事标识。
