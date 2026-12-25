# 2026-12-25-YJY 进度包（UE5 写实测试服 + 全校 52 组建模 + 工具链）

《红枫校园模拟器 · 文华学院》2026-12-25 至 2026-12-26 阶段交付包（提交账号：`Jiyuan07`）。
遵循仓库协作规范：**不覆盖根目录 `index.html`**，本包独立归档并可直接在线试玩。

## 在线试玩入口
- **国内免梯推荐（腾讯云 EdgeOne CDN）**：https://scratch-f79pxkpy.edgeone.dev/
- **GitHub Pages 备份入口**：https://xrf74488-hub.github.io/whai-institute/2026-12-25-YJY/ue5-test-server/

## 本包目录结构

```
2026-12-25-YJY/
├── README.md                              本说明文件
├── MANIFEST.md                            本包全部文件字节数与 SHA-256 校验表
├── docs/
│   ├── 今日全流程工作总结.md               全天工作汇总（建模/UE5渲染/操控/部署/宣发）
│   ├── 全校52组精细建模资产清单.md          31 组合入测试服清单 + 本地 52 组 GLB 完整台账
│   └── UE5环境与工作流配置记录.md          D 盘 UE5 开发环境清单与抖音成片参数
├── ue5-test-server/                       完整可运行 UE5 写实网页测试服（版本 27bc7a06）
│   ├── index.html                         入口页面（含鼠标锁定/视线飞行/5天气/防缓存拉取）
│   ├── assets/
│   │   ├── new_models_27bc7a06.bin.gz     31 组全校精修模型（502,824 面，4.24 MB，风雨操场已左转 90°）
│   │   ├── manifest.json                  31 组模型坐标、替换锚点与传送点元数据
│   │   └── audit_map.png                  建筑锚点卫星对照图
│   └── scripts/
│       ├── build_test_server.py           GLB→WebGL2 打包与 HTML 注入构建脚本
│       ├── v3_renderer.py                 V3 UE5 电影写实着色器与 Instanced 树冠引擎
│       └── server.py                      本地 gzip 测试服务器（0.0.0.0:8787）
├── ue5-concepts/                          3 张 16:9 文华学院 UE5 金秋写实概念图 + 预览页
└── previews/                              风雨操场左转 90° 实机验收截图 + 离线 3D 展厅索引页
```

## 未包含的大文件（本地保留，避免撑爆仓库）
- 原始 52 组 `.glb` 模型与贴图源文件（共 ~1.95 GB，已打包压缩进 `new_models_27bc7a06.bin.gz` 用于网页游玩，原件留存于本地桌面 `精细化渲染/主建筑模型/`）。
- 抖音横屏/竖屏精剪视频成片（108.43 MB 超过 GitHub 单文件 100 MB 上限，留存于本地桌面）。
- 重复的旧版 `v47.html`（仓库 `2026-12-25-ZRH/versions/index-v47.html` 已有完整存档，本包不重复上传）。
- 任何凭据、Token、本地日志与临时缓存（已执行敏感信息扫描）。
