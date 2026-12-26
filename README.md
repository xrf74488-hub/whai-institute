# WHAI Institute（文华 AI 研究所）

三人接力共用仓库：《红枫校园模拟器 · 文华学院》网页版 3D 校园游戏。

- **点开即玩**：https://xrf74488-hub.github.io/whai-institute/
- **当前成品**：v46（雪天红枫、九号 Mz、步道乐跑、食堂室内、游戏手机），即根目录 `index.html`
- **下一单**：v47，见 `docs/任务单-v47.md`（等涵涵点头才跑）

## 目录结构

```
whai-institute/
├── index.html          当前成品 v46，GitHub Pages 入口，不要改名
├── README.md           本文件：仓库总目录，每个文件是什么都在下面
├── docs/               全部文字资料：规划 / 任务单 / 验收 / 调研 / 报告
└── materials/          图片素材画廊：平面图 / 七栋建筑 / 校园截图
```

## 接力规则（额度控制）

1. **先查仓库已有什么**：跑之前先 pull 最新版、看本 README 目录和 `docs/` 已有文档，谁跑谁在群里说一声，避免撞车。
2. **只做新内容，不重复**：仓库里已有的规划/素材/验收不要重做、不要重读全量、不要重复上传；只补缺的、只改任务单点名的。重复内容就是白烧额度。
3. **任务单写死**：开跑前任务单写清目标 / 只改哪 / 禁止动什么 / 验收标准，素材一次喂齐（点名读哪几份文档、看哪几张图），不让 Codex 自己乱跑乱找。
4. **一单停**：一次只跑一单，做完验收、push 新版 + 验收报告、群里报版本号就停；不连跑下一版，不顺手加活。下一单等涵涵点头。
5. **额度见底保成品**：中途额度不够，先保已落盘可运行版并报告停在哪一步，不硬撑烧完。
6. 素材、规划、验收都进仓库，不只存本地；不上传旧版成品大文件（v41–v45 的 html）、原始运行日志、逐帧原图，成品只留根目录 `index.html` 一份。

## docs/ 每个文件是什么

### 规划
| 文件 | 是什么 |
|---|---|
| `完整规划-剩余版.md` | 只留未完成项的完整规划，按成品倒推分版（先看这个） |
| `V4开发计划.md` | 涵涵原版 V4 正式开发计划 |
| `V4开发计划-优化版.md` | 优化排法版：白模校准、手机操作提前、性能预算前置 |
| `V4现状清单.md` | V4.0 摸底清单：建筑/道路/树木数量、配色问题、涵涵逐项校准记录 |
| `全流程总结-从接入Codex开始.md` | 从接入 Codex 开始的全部流程、提示词、版本史、额度账 |
| `同步数据包-对话总结.md` | 同步给新账号/新成员的对话总结数据包 |

### 任务单（发给 Codex 的一单一份）
| 文件 | 是什么 |
|---|---|
| `任务单-v47.md` | **下一单**：九号仪表实时刷新、极速 80 码、去档位纯轮盘、勤仁坡植被校准 |
| `任务单-v46.md` | v46 任务单（雪天/九号/乐跑/食堂，已完成） |
| `任务单-剩余规划全量.md` | v44→v46 全量剩余规划任务单（已完成） |
| `GPT任务单-这一版.md` | 早期直接发送版任务单，配合还原资料包使用 |
| `hongfeng-v45-resume-brief.md` | v45 额度重置续跑简报 |

### 验收与报告
| 文件 | 是什么 |
|---|---|
| `验收-v46.md` | v46 验收报告：改了什么、证据、待真机项 |
| `验收-v45.md` | v45 验收报告：北门三通道、地标精修 |
| `codex-v44-report.txt` | Codex v44 执行报告原文 |
| `codex-v45-report.txt` | Codex v45 执行报告原文 |
| `codex-v46-report.txt` | Codex v46 执行报告原文 |

### 调研与素材说明
| 文件 | 是什么 |
|---|---|
| `还原资料包.md` | 还原唯一事实来源：涵涵标注 + 航拍逐帧 + 调研汇总 |
| `网上补素材与一次喂齐包-v45v46.md` | 网上补的素材 + 九号规格 + 一次喂齐 Codex 的读法 |
| `research-layout.md` | 校园总体布局与地图调研 |
| `research-buildings.md` | 主要建筑外观调研 |
| `research-terrain.md` | 地形、植被、水体、道路调研 |
| `素材索引.md` | materials/ 各画廊与实景定位记录索引 |
| `红枫项目转移账号-安装清单.md` | 换账号/换电脑要装什么：uv、Blender、blender-mcp、Node、Sculta 及地址 |
| `素材更新-20261223-精渲与实拍补库.md` | 2026-12-23 晚新增精渲、新版模型预览、实景照片与平面图定位记录的来源与口径 |

## materials/ 每个文件是什么

精渲影集内嵌第 16、17 景的高清 PNG 和实景对照照片，约 28 MB。其他画廊沿用宽度不超过 1100px 的压缩参考图。

| 文件 | 是什么 |
|---|---|
| `plan-gallery.html` | 平面图画廊（8 张）：官方平面图、平面图-中部/图例/西北/南部、地图边界、俯视数据图 |
| `buildings-gallery.html` | 七栋主建筑 3D 预览（10 张）：总览、图书馆（正立面/俯视）、笃志楼、博学楼、艺术楼、体育馆、工程实训楼、行政楼 |
| `campus-gallery.html` | 校园截图与验收图（24 张）：V4 现状截图 11 张、航拍逐帧拼图 8 张、v45/v46 验收图 5 张 |
| `README.md` | materials 目录说明 |
| `final-renders-gallery.html` | [17 景精渲与实景对照](https://xrf74488-hub.github.io/whai-institute/materials/final-renders-gallery.html) · 7 栋主建筑、8 组建筑与地标、红枫大道和室外篮球场。含 44 张实景参考照片，可放大或离线查看。 |
| `model-detail-gallery.html` | **新增** 主建筑模型细节预览 15 张：整体、近景、图书馆侧墙 |
| `photo-buildings-gallery.html` | **新增** 七栋主要建筑实景照片 22 张（多视角；官网原片+官方号体育馆补充） |
| `other-buildings-gallery.html` | **新增** 校门与其他建筑续编 18 张（北门4/西南门2/风雨操场2/人文学部2/综合楼与文新园2/学术报告厅2/校训石3/学生公寓12栋1） |
| `photo-location-index.csv` 等 | **新增** 实景图平面图定位记录：40张逐图编号表、对照说明、图例、官网34张对照 |
| `文华取景素材-2026-12-26/` | 2026-12-26 实地取景素材：244 个文件（219 照片+25 视频）按 13 个区域打包的共享副本 zip，图片长边1920px、视频17个原文件+8个压缩副本，原图在涵涵电脑 |

在线看图（GitHub Pages）：
- https://xrf74488-hub.github.io/whai-institute/materials/plan-gallery.html
- https://xrf74488-hub.github.io/whai-institute/materials/buildings-gallery.html
- https://xrf74488-hub.github.io/whai-institute/materials/campus-gallery.html
- https://xrf74488-hub.github.io/whai-institute/materials/final-renders-gallery.html
- https://xrf74488-hub.github.io/whai-institute/materials/model-detail-gallery.html
- https://xrf74488-hub.github.io/whai-institute/materials/photo-buildings-gallery.html
- https://xrf74488-hub.github.io/whai-institute/materials/other-buildings-gallery.html
