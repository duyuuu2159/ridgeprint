> **维护地址已变更。** [查看新版源码和文档](https://github.com/duyuuu2159/opensource-lab/blob/main/kits/ridgeprint/README.zh-CN.md) · 本仓库保留原有版本与提交记录。

# RidgePrint

[English](README.md) · Python 3.10+ · MIT · 运行时零依赖

**离线 GPX → 可印刷 SVG 轨迹海报。**

| [风穿琉璃岭](examples/glasswind-zh.svg) | [跨日期变更线](examples/tide.svg) | [无海拔数据](examples/estuary.svg) |
|:---:|:---:|:---:|
| ![松林主题](examples/glasswind-zh.svg) | ![海潮主题](examples/tide.svg) | ![墨色主题](examples/estuary.svg) |

RidgePrint 把徒步或骑行 GPX 变成一个自包含矢量海报，包含：

- 正北朝向的轨迹版面、起点终点、比例尺和轨迹回声线；
- 按距离对齐的高程图，并如实标出高程数据不完整；
- 便于脚本和数据面板使用的稳定 JSON 指标；
- 识别轨段间断、跨 ±180° 经线、缺失高程、重采样以及首尾隐私裁剪；
- 完全离线、确定性输出，不需要地图瓦片、下载图片、字体文件或第三方运行时依赖。

类似等高线的线条只是轨迹的视觉回声。海报明确标注 **非地形等高线**，不把它当作地形图。

## 快速开始

需要 Python 3.10 或更高版本。源码目录内可用 `python -m pip install .`，或用下方的 wheel 安装。完全离线运行源码：设置 `$env:PYTHONPATH = "src"`，把命令改为 `python -m ridgeprint`。

```powershell
python -m pip install dist/ridgeprint-0.1.0-py3-none-any.whl
ridgeprint examples/glasswind.gpx --summary --title "风穿琉璃岭" --trim 300 --spacing 25 -o glasswind.svg --json glasswind.json
```

在浏览器或矢量编辑器中打开 `glasswind.svg`。默认是自包含的 A4 SVG。

```text
ridgeprint TRACK.gpx [选项]

-o, --output POSTER.svg       写出 SVG；使用 - 表示标准输出
--json STATS.json             写出指标 JSON；使用 - 表示标准输出
--title TITLE                 1–64 个可打印字符
--theme pine|tide|ink
--paper A4|A3
--language en|zh               海报和终端提示默认中文；JSON 键恒为英文
--summary                     成功后把路线摘要写到标准错误
--units metric|imperial
--trim METRES                 沿整段行程首尾各裁剪距离
--spacing METRES              只对地图按距离重采样；需要 --output
--force                       替换已有输出文件
```

不指定 `-o` 或 `--json` 时，指标 JSON 写到标准输出。输入和输出必须是不同文件；已有文件须显式使用 `--force`。输出先写入临时文件，再原子发布。

## 先核对，再分享

先运行 `ridgeprint examples/glasswind.gpx --summary`。终端会显示 553 个轨迹点、总里程 22.96 km、累计爬升 972.2 m。再试 `ridgeprint examples/glasswind.gpx --trim 175 --summary`：首尾各裁 175 米，里程约为 22.61 km。这里的点数来自裁剪后的轨迹，不是 `--spacing` 重采样后的图形。

摘要写到**标准错误**，不会混入标准输出的 JSON 或 SVG。`--units imperial` 只改变摘要和海报单位，JSON 仍用米。没有可计算的爬升时，摘要显示“—”，JSON 保留 `null`。输入来源和经纬度不写入摘要。要恢复英文海报和提示，加 `--language en`；Python 库的默认值不变。

## Python 库

```python
from ridgeprint import load_gpx, measure, render_svg, trim

track = load_gpx("track.gpx")
private = trim(track, 80)       # 首尾各裁剪 80 米
print(measure(private).to_dict())
svg = render_svg(private, title="North Loop", theme="tide", spacing_m=12)
```

公共 API 保持小而稳定：`Point`、`Track`、`Stats`、`load_gpx`、`measure`、`trim`、`resample`、`render_svg`。

## GPX 处理规则

支持 GPX 1.0/1.1 的 `trk/trkseg/trkpt` 与 `rte/rtept`，支持命名空间。采用流式 XML 读取，输入限制 128 MiB、点数限制 500,000，忽略航点和元数据并拒绝 DTD。轨段间断会保留为独立 SVG 路径，不会被错误算作距离。无效坐标、损坏 XML 和重复高程会报错。

缺失高程会保持未知。距离仍会计算；当没有任何相邻点同时拥有高程时，爬升和下降为 null。高程覆盖率表示两端都有高程的行程距离占比。

距离按平均半径球面计算，不计垂直距离。累计爬升和下降不做平滑，GPS 噪声可能放大数值。地图采用局部等距圆柱投影近似，不可用于导航。孤立点保留，但海报需要至少一段可辨识的移动。

## 隐私与限制

`--trim` 沿行程首尾裁剪并在边上插值坐标和高程，不跨越轨段间断。裁剪距离必须小于总距离的一半。需要更强匿名化时请另行处理文件；RidgePrint 是本地海报工具，不承诺全面隐私保护。

按路程裁剪不等于隐藏某个半径内的点，环线可能再次经过起点。输出不带原文件的轨迹名和时间，但分享前仍需检查标题和轨迹形状。字体依赖本机。每个输出文件独立发布；不使用 `--force` 时文件系统需支持硬链接。

`examples/make_demo.py` 会生成 `glasswind.gpx`、`tide.gpx`（跨日期变更线、两段轨迹）和 `estuary.gpx`（无高程）。它们都是虚构地形，不是导航数据。

## 开发

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python examples/make_demo.py
python examples/render_gallery.py
python -m pip wheel --no-deps --wheel-dir dist .
```

CI 已配置 Linux 和 Windows 下的 Python 3.10、3.12、3.14 矩阵。构建 wheel 需要 setuptools 77+；运行和测试仅用标准库。

## 许可证

MIT。
