# TiPlot AI · 无人机飞行日志复盘工具

针对无人机企业飞行复盘中需要逐项核对曲线和整理报告的需求，我在开源 TiPlot 上增加了 CSV 清洗、异常筛查和报告导出。

在同一个窗口查看飞行曲线和中文报告。导入 CSV 后，程序计算各指标的极值和发生时间，筛出本次记录中少见的数据组合。用户可以对照曲线复核，也可以选择调用第三方模型生成中文解读。

**Windows x64 · Electron · React · Plotly.js · Three.js · Python · Flask · Pandas · NumPy**

[新手指南](USER_GUIDE.md) · [模拟日志](examples/demo-synthetic.csv) · [报告示例](examples/demo-report.md) · [测试记录](TEST_REPORT.md) · [上游项目](https://github.com/tilak-io/tiplot)

![模拟日志的姿态、电压、电流曲线与本机分析报告](docs/flight-review.png)

**首次体验**　浏览器中可以直接打开上方的模拟日志和报告示例。使用桌面端请先按下方「本地复现」构建 Windows 绿色版，再按新手指南操作。

## 试着复核第 24 秒

示例 CSV 包含 601 行模拟数据，覆盖 60 秒。上图中，横滚角在第 24 秒达到 31°，同时电流达到 28 A，电压降至 19.60 V。报告将这个时间点列为优先复核项。三项变化同时出现，值得结合操作指令和电池负载检查，单凭这些数据无法判定故障原因。

1. 打开程序，在 **Loader → Browse for file** 选择 `examples/demo-synthetic.csv`。默认的本机分析无需 API Key。
2. 在 **Home** 添加时间曲线，选择 `roll_deg`、`pitch_deg`、`电池电压(V)` 和 `电流(A)`。点击 **AI 分析** 查看事件和建议。
3. 在侧栏导出 Markdown 或 PDF。再打开 [缺列样本](examples/minimal-synthetic.csv)，观察数据不足提示和上一份报告的清除。

## 二次开发内容

项目基于 Tilak.io 的开源 [TiPlot](https://github.com/tilak-io/tiplot) 1.2.5，沿用日志解析、二维曲线、三维轨迹和布局管理。此次扩展聚焦 CSV 飞行复盘。

| 模块 | 实现与取舍 |
| --- | --- |
| [字段与单位](api/ai/csv_data.py) | 识别中英文表头和常见编码，支持自定义列映射，统一时间、姿态与电气量单位。 |
| [统计与筛查](api/ai/analysis.py) | 全量有效行计算极值。对可变指标按参考标准差缩放，以第六近邻距离筛选少见组合。限制参考点和候选行数，控制长日志的计算量。 |
| [异步任务](api/ai/service.py) | 先显示本机统计，后台补充模型解读。每次导入切换任务对象，较早返回的旧日志结果不会覆盖当前报告。 |
| [第三方模型](api/ai/cloud_api.py) | 支持 DeepSeek 等兼容 Chat Completions 的 HTTPS 服务。仅发送统计摘要和相对时间，排除原始文件、坐标及原始表头。界面密钥由 Windows DPAPI 保护。 |
| [报告面板](src/components/AI/Assistant.js) | 中文设置、连接测试、手动重算与双格式导出。网络超时或服务限流时仍可查看本机统计。 |

### 从数据到报告

```mermaid
flowchart LR
    A[CSV 主日志] --> B[字段映射与单位转换]
    B --> C[二维曲线与三维视图]
    B --> D[统计与近邻筛查]
    D --> E[中文报告]
    D -. 用户启用后 .-> F[第三方 API]
    F --> E
    E --> G[Markdown / PDF]
```

## 本地复现

源码构建使用 Windows x64、Python 3.14 和 Node.js 20。以下命令在仓库根目录的 PowerShell 中执行。

```powershell
New-Item -ItemType Directory -Force .work/api-edition
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements-win.lock
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm ci --legacy-peer-deps
.\scripts\build_backend.ps1
$env:GENERATE_SOURCEMAP="false"
$env:NODE_OPTIONS="--max-old-space-size=6144"
npm run build
.\scripts\portable.ps1
& ".\dist\TiPlot AI API\TiPlot AI API.exe"
```

**可选联网分析**　在「AI 分析 → AI 设置」选择第三方 API，核对 Base URL 和 Model，输入自己的 API Key，测试并保存。服务商可能收费，启用前请确认允许外发摘要。源码运行时如需文件配置，将 [空白模板](api/ai/api_config.example.json) 复制为同目录的 `api_config.json`，只在本机填写。请勿提交密钥、个人日志或运行数据。

## 验证范围

- [15 项自动化测试](tests) 覆盖字段转换、缺失和重复数据、任务隔离、HTTPS 请求格式、密钥保护和错误处理。
- [桌面端测试](tests/desktop.cjs) 使用 Playwright 驱动绿色版 EXE，并通过本机模拟 HTTPS 服务验证自动分析、重启恢复、限流回退和导出。
- 所有示例均为模拟数据。[模拟接口报告](examples/api-demo-report.md) 用于演示显示效果。尚未用真实博睿 X9 飞行日志或付费模型账户验证。报告仅供复核，不能据此判断适航性。

## 来源与许可

保留 [上游说明](README_original.md) 和 [Apache License 2.0](LICENSE.md)。本仓库为独立二次开发版本，改动范围见上表与 [测试记录](TEST_REPORT.md)。
