# IwaratownX

Iwara（iwara.tv）视频检索与下载的 Windows 桌面客户端：用关键词或作者名批量筛选作品，
登录后走官方 API 取下载直链，支持多线程下载、断点续传与本地缓存。

界面基于 **PyQt5**，主题取自 **QTWin11** 风格的 QSS（深色 / 浅色两套）。

> 仅供个人学习与备份使用。请遵守 Iwara 服务条款与创作者授权范围，详见文末[免责声明](#免责声明)。

## 功能

- **双数据源**：Hanime1（默认）与 Iwara，在设置里切换 `source` 后按需加载各自的搜索引擎与下载引擎。
- **关键词搜索**：按标题关键词检索，自动翻页直到取完结果。
- **作者搜索（严格模式）**：先搜作者、取第一个匹配用户，再拉取其全部作品。
- **Iwara 登录**：邮箱 + 密码换取 token，登录态写入本地配置，下次启动自动登录；支持退登清除。
- **下载**：已存在文件自动跳过；线程数可在设置里调整。
- **断点续传**：中断后保留 `.part`，下次从断点续传（最多重试 20 次；服务器不支持 Range 时自动从头开始）。
- **画质**：默认取 `Source` 原画，缺失时按 1080 / 720 / 480 / 360 降级。
- **收藏夹**：维护作者列表，统计每位作者的未下载数量并缓存。
- **本地缓存**：视频元数据落 JSON，减少重复请求。
- **主题**：QTWin11 深浅两套样式表。

## 环境要求

- Windows 10 / 11（密钥校验模块依赖 `win32api` / `win32security` / `win32service` 与注册表，其他平台不可用）
- Python 3.8+（开发环境为 3.12）

## 安装

```powershell
git clone https://github.com/ThisisYLaaa/IwaratownX.git
cd IwaratownX
python -m pip install -r requirements.txt
```

## 运行

```powershell
python run_gui.py
```

也可以直接双击 `run.cmd`：它优先使用随包运行时 `.dependence\python\`，没有则回退到系统 `python`。

三个入口的分工：

| 入口 | 作用 | 说明 |
| --- | --- | --- |
| `run_gui.py` | 直接拉起 GUI | **日常使用的主入口**，跳过授权密钥校验 |
| `start.py` | 先校验授权密钥，通过后再拉起 GUI | 发行版入口，需要同目录 `key.txt` |
| `test_login.py` | 手动跑一次 Iwara 登录 | 连通性自测，凭据只从环境变量读取 |

> 请**在项目根目录**启动：`api_client` 是以根目录为 `sys.path` 顶层模块导入的。

## 登录 Iwara

1. 先把设置里的数据源切到 Iwara（工具栏的「Iwara登录」按钮只在 Iwara 数据源下显示）；
2. 点「Iwara登录」，填写邮箱与密码，点「登录」；
3. 成功后账号信息写入本地配置，重启会自动登录；点「退登」会清空配置中的账号信息并需要重启生效。

不登录也能浏览公开结果，但订阅、需要登录态的接口会失败。

> 当前版本账号密码以明文保存在本地配置 JSON 中，见[安全提示](#安全提示)。

## 目录与文件

配置与缓存都写在**当前工作目录**（按上面的方式启动时即项目根目录）：

| 文件 | 内容 | 是否入库 |
| --- | --- | --- |
| `iwtx_st_<版本>.json` | 设置：数据源、下载路径、线程数、收藏夹、Iwara 账号 | 否（已在 `.gitignore`） |
| `iwtx_cache_<版本>.json` | 视频元数据缓存 | 否 |
| `favor_counts_<版本>.json` | 各作者未下载数量缓存 | 否 |
| `key.txt` | `start.py` 使用的授权密钥 | 否 |
| `*.part` | 下载中的临时文件（断点续传用） | 否 |

默认下载目录（可在设置里改）：`~/Hanime1_Downloads`、`~/Iwara_Downloads`。

## 配置

设置窗口可改：主机地址、Hanime1 下载路径、Iwara 下载路径、最大线程数。
其余常量集中在 `iwaratownx/config/settings.py`：

- `ST_VERSION`：版本号，同时决定上面几个 JSON 的文件名；
- `MAX_PAGE` / `MAX_THREAD`：翻页上限与默认线程数；
- `IWARA_X_VERSION_POSTFIX`（环境变量）：Iwara 下载鉴权头 `X-Version` 用的协议后缀常量。
  该值随 Iwara 前端更新可能失效，届时设环境变量覆盖即可，不必改代码。

## 常见问题

**双击 `run.cmd` 一闪而过？**
在项目根目录用命令行执行 `python run_gui.py` 看完整报错。常见原因是依赖未安装，或没在根目录启动。

**Iwara 搜索 / 下载返回 401、403？**
先确认登录态有效（token 过期需重新登录）；仍失败多半是 `X-Version` 协议后缀过期，设置 `IWARA_X_VERSION_POSTFIX` 后重试。

**下载中断了怎么办？**
重新下载同一作品即可：会读取同名 `.part` 从断点续传；服务器不支持 Range 时会自动从头开始。

**配置文件损坏？**
删掉对应的 `iwtx_*.json`，程序会按默认值重建（会丢失收藏夹与登录信息）。

**怎么走代理？**
`config/settings.py` 里的 `PROXIES` 目前只是占位常量、请求代码并未使用；需要代理请设置系统代理，或用 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量。

## 安全提示

- 账号密码以明文写入配置 JSON，请勿把该文件提交、分享或上传网盘。
- 建议用专用账号；若曾把配置或脚本外发，请及时修改 Iwara 密码。
- 仓库代码里不放任何凭据：`test_login.py` 从环境变量 `IWARA_EMAIL` / `IWARA_PASSWORD` 读取，且不打印 token。

## 项目结构

```
IwaratownX/
├─ run_gui.py            # 主入口
├─ start.py              # 带密钥校验的发行入口
├─ test_login.py         # 登录连通性自测
├─ run.cmd               # Windows 启动脚本
├─ api_client.py         # Iwara API 客户端（登录 / 搜索 / 下载）
├─ iwaratownx/
│  ├─ config/            # 常量与默认配置
│  ├─ core/              # 搜索、下载、缓存、设置、浏览器引擎
│  ├─ models/            # VideoHanime1 / VideoIwara 数据模型
│  ├─ ui/                # 主窗口、设置、收藏夹、登录窗口
│  └─ utils/             # 日志、单例、密钥校验
└─ QTWin11/              # 主题样式表
```

## 许可

本项目以 [MIT License](LICENSE) 发布，Copyright (c) 2026 ThisisYLaaa。

## 免责声明

- 本项目是第三方客户端，与 Iwara.tv 官方无关联，也未获其背书。
- 仅用于个人检索与备份**已获授权**的内容；请遵守 Iwara 服务条款、当地法律与创作者授权范围。
- 下载内容版权归原作者所有，请勿二次分发或用于商业用途。
- 使用本工具产生的账号风险、数据丢失或法律责任由使用者自行承担。
- 权利人如认为本项目不当，请联系仓库持有者处理。
