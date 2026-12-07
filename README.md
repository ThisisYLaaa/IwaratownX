# IwaratownX v3.0.0

面向 **Hanime1.me** 与 **Iwara.tv** 的现代桌面视频检索与多线程高速下载工具，基于 **PySide6** 与 **Antigravity 视觉风格** 全面重构，采用 **GPL-3.0** 开源协议发布。

---

## ✨ v3.0.0 核心特性

- **Antigravity 极简流体界面**
  - 原生支持 **Obsidian 深色**（默认）与 **Pearl 浅色** 双主题一键切换，自动适配 Windows 11 原生沉浸式标题栏。
  - 统一左侧导航栏单窗工作台（**探索视频 / 下载队列 / 作者收藏 / 设置维护**），搭配页面微距淡入滑动、弹性分段胶囊、平滑渐变流光进度条与浮动 Toast 胶囊提示。
- **双平台高效引擎**
  - **Hanime1.me**：`CloudScraper` 直连 + `DrissionPage` 冷却自动回退、`lxml` 极速解析、繁体/简体播放量与赞助商过滤、`yt-dlp` 分片并发下载。
  - **Iwara.tv**：重构的线程安全 `IwaraApiClient`，支持多任务真正并行下载、HTTP `Range` 断点续传、画质优先级选择（`Source / 1080 / 720 / 480 / 360`）与异步登录/即时退登。
- **更快的性能与更好的人类交互**
  - `QAbstractTableModel` + 批量 `os.scandir()` 磁盘状态检测，支持标题/作者/日期即时过滤、状态筛选胶囊、多列排序、右键快捷菜单与状态内嵌迷你进度条。
  - 独立下载队列视图：实时显示速率与进度，支持动态调整并发线程数（即时生效）、单任务取消与失败重试。
  - 收藏夹支持平台独立管理、内联添加、批量文本编辑、并发检查未下载数与双击作者一键搜索。
  - 自动无感迁移旧版 `v2.0.0` 配置与缓存文件至本地 `data/` 目录（`data/` 已默认加入 `.gitignore`）。
  - 快捷键：`Ctrl+F` 快速搜索、`Ctrl+1~4` 切换页面、`Ctrl+D` 下载选中。

---

## 🚀 运行方式

### 环境要求
- Windows 10 / 11（或支持 PySide6 的桌面环境）
- Python 3.10+（推荐直接使用系统 Conda `base` 环境）

### 安装依赖（如尚未安装）
```bash
pip install -r requirements.txt
```

### 启动应用
- **直接双击 `run_gui.py`**（关联系统 Python 环境即可秒开）
- 或双击 `run.cmd` / 命令行执行：
```bash
python run_gui.py
```

---

## 📖 使用指南

1. **切换平台**：点击左上角 `Hanime1 | Iwara` 分段胶囊即可切换平台，切换后保留各自当前会话的搜索结果。
2. **探索与下载**：
   - 输入作者名或关键词回车搜索；开启「严格搜索 / 作者搜索」可精确锁定目标作者。
   - 支持 `Ctrl` / `Shift` 多选或点击「下载未下载」批量入队；双击行可在浏览器打开视频详情页，右键支持快捷收藏与复制链接。
3. **收藏夹查新**：在「作者收藏」页可管理常看作者，点击「批量检查未下载」并发统计更新，双击作者行直接跳转搜索。
4. **Iwara 登录与缓存修复**：均已整合至「设置维护」页——支持异步登录与即时退出登录，并提供一键扫描修复异常日期/重复前缀文件名。

---

## 🗂️ 目录结构

```text
IwaratownX/
├── run_gui.py                  # GUI 直接启动入口
├── run.cmd                     # Windows 批处理启动脚本
├── pyproject.toml              # 项目与测试配置
├── requirements.txt            # 依赖列表
├── LICENSE                     # GPL-3.0 开源协议
├── iwaratownx/
│   ├── config/                 # 常量与默认配置
│   ├── models/                 # VideoHanime1 / VideoIwara 数据模型
│   ├── core/                   # 搜索、下载、并发队列、缓存与设置引擎
│   ├── ui/                     # PySide6 Antigravity 主题、动画、页面与主窗
│   └── utils/                  # 原子 I/O、线程安全单例与彩色日志
└── tests/                      # 单元测试与 UI 冒烟测试
```

---

## 🧪 运行测试

```bash
pytest -v
```

---

## 📜 开源协议与联系

- 本项目基于 **[GNU General Public License v3.0 (GPL-3.0)](LICENSE)** 开源。
- 作者 Bilibili：[Leaked翼龙](https://space.bilibili.com/616045770)
- 交流 QQ 群：[点击加入](https://qm.qq.com/q/UBxusSD3MI)
