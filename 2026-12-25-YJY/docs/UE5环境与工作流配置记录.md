# 本机 UE5 环境搭建与抖音宣发剪辑记录

## 一、本机硬件与 Unreal Engine 5 前置软件（全部安装至 D 盘）
- **主机配置**：RTX 4070 Laptop GPU / 16 GB RAM / D 盘可用约 215 GB
- **已完成安装的组件**：
  1. **Git 2.56.1 + Git LFS 3.8.1**：`D:\Git\cmd\git.exe`
  2. **Epic Games Launcher**：`D:\EpicGames\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe`
  3. **Visual Studio 2022 Community（简体中文）**：`D:\VS2022\IDE\Common7\IDE\devenv.exe`
     - 已装 UE5 C++ 编译必需工作负载：MSVC 14.44 C++ 工具集、Windows 11 SDK、.NET 8 SDK、NuGet
  4. **Blender 5.3**：`C:\Program Files\Blender Foundation\Blender 5.3\blender.exe`
- **C 盘空间安全清理**：清理 NVIDIA DXCache（5.75 GB）、临时目录及浏览器缓存共释放 **8.67 GB**（C 盘可用空间由 2.84 GB 恢复至 11.51 GB）。
- **下一步**：打开 D 盘 Epic Games Launcher 登录下载 **Unreal Engine 5.4 / 5.5** 引擎本体至 `D:\UE5\`，即可直接导入本地 52 组 GLB/FBX 资产进入三人分工（场景建模 / UE5 灯光材质 / 玩法交互）。

## 二、抖音宣发精剪视频（因单文件超 GitHub 100 MB 限制，保留于本地桌面）
- **源素材**：`2560×1600 120fps HEVC 10-bit HDR10 (smpte2084)`
- **成片 1（主推横屏电影版）**：`桌面/文华学院_红枫校园模拟器_横屏全景精剪版.mp4`
  - 规格：`1920×1080 60fps`、`33.13 秒`、`108.43 MB`、静音（方便抖音自带配乐）
  - 调色与包装：修正 HDR10 PQ→BT.709 明亮日光曲线、2.39:1 极简电影宽银幕黑边、精简字幕（已删除多余宣传语与廉价底框）
- **成片 2（竖屏备选版）**：`桌面/文华学院_红枫校园模拟器_抖音竖屏精剪版.mp4`（9:16 静音版）
