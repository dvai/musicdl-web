# musicdl Web

`musicdl Web` 是一个基于 [musicdl](https://github.com/CharlesPikachu/musicdl) 项目下载引擎制作的本地音乐下载工具。本项目保留并复用 `musicdl` 的核心搜索、解析、下载能力，在此基础上增加了浏览器 WebUI、本地 API 服务、下载任务队列、歌单导入、下载目录配置和桌面端打包脚本，让原本偏命令行的能力可以通过图形界面使用。

> 说明：项目核心下载能力来自 `musicdl`，本仓库主要是在其引擎基础上做 WebUI 封装和桌面化体验改造。请在遵守相关平台服务条款、版权规则和原项目许可证的前提下使用。

## 功能特性

- 基于 `musicdl` 引擎搜索、解析和下载音乐。
- 提供本地 WebUI，可在浏览器中完成搜索、筛选、选择和下载。
- 支持 QQ 音乐、网易云、咪咕、酷我、Qobuz、YouTube 等音源入口，具体可用性取决于原 `musicdl` 引擎和平台接口状态。
- 支持按歌曲名、歌手或专辑搜索。
- 支持单首下载和批量下载。
- 支持选择 FLAC 或 MP3 输出。
- MP3 输出会解析并直接下载音源提供的原生 MP3 文件，不进行 FLAC 转码，并额外保存封面图片。
- 自动保存歌词和音频标签，具体结果取决于音源返回信息。
- 支持配置下载目录。
- 支持关联网易云音乐 / QQ 音乐账号信息，用于获取个人歌单。
- 提供 macOS App 和 Windows exe 的 PyInstaller 打包脚本。

## 项目结构

```text
musicdl/                 musicdl 核心下载模块
web/                     本地 WebUI 静态资源和 API 服务
web/server.py            本地 HTTP 服务、API、搜索和下载任务调度
web/index.html           WebUI 页面入口
web/app.js               WebUI 交互逻辑
web/styles.css           WebUI 样式
tests/                   基础回归测试
tools/                   桌面端打包和独立应用启动脚本
run_web_ui.py            WebUI 本地启动入口
requirements.txt         Python 运行依赖
.musicdl-web-ui.json     本地开发配置文件
```

## 环境要求

- Python 3.10 或更高版本。
- 安装 `requirements.txt` 中的依赖。
- 原生 MP3 的可用性取决于歌曲版权、账号权限和音源接口；没有可用 MP3 链接时会明确提示。
- macOS 独立 App 需要在 macOS 上构建。
- Windows exe 需要在 Windows 上构建，当前脚本不做跨平台编译。

## 安装依赖

建议使用虚拟环境：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -U pip
.venv/bin/python -m pip install -r requirements.txt
```

Windows PowerShell 示例：

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -r requirements.txt
```

## 启动 WebUI

在项目根目录执行：

```bash
.venv/bin/python run_web_ui.py
```

然后打开：

```text
http://127.0.0.1:8765/
```

默认端口是 `8765`。如需修改端口：

```bash
MUSICDL_WEB_PORT=8766 .venv/bin/python run_web_ui.py
```

## 使用说明

1. 打开 WebUI 后，在搜索框输入歌曲名、歌手或专辑。
2. 选择需要搜索的音源和每个音源的加载数量。
3. 在搜索结果中勾选歌曲，或直接点击单首下载按钮。
4. 选择保存目录。
5. 选择输出格式：FLAC 或 MP3。
6. 等待下载任务完成，文件会保存到配置的下载目录。

歌单功能中可以关联网易云音乐 UID / 主页链接，或 QQ 号 / uin。Cookie 为可选项，主要用于访问私密歌单或需要登录态的内容；配置保存在本地，不会在界面中回显。

## 配置说明

本地开发启动时，默认配置文件为：

```text
.musicdl-web-ui.json
```

可通过环境变量修改配置和下载目录：

```bash
MUSICDL_WEB_CONFIG_PATH=/path/to/config.json \
MUSICDL_WEB_DOWNLOAD_DIR=/path/to/downloads \
.venv/bin/python run_web_ui.py
```

常用环境变量：

```text
MUSICDL_WEB_PORT          WebUI 服务端口，默认 8765
MUSICDL_WEB_UI_DIR        WebUI 静态资源目录，默认 web/
MUSICDL_WEB_REPO_ROOT     项目根目录
MUSICDL_WEB_CONFIG_PATH   配置文件路径
MUSICDL_WEB_DOWNLOAD_DIR  默认下载目录
```

## 打包为独立应用

### macOS

macOS 包需要在 macOS 上构建：

```bash
.venv/bin/python -m pip install pyinstaller
.venv/bin/python tools/build_standalone_macos_app.py
```

生成文件：

```text
dist/mac/Musicdl Web.app
dist/mac/Musicdl-Web-macOS-arm64.zip
```

### Windows

Windows exe 需要在 Windows 上构建：

```bat
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\python tools\build_windows_exe.py
```

生成文件：

```text
dist/windows/Musicdl Web/Musicdl Web.exe
dist/windows/Musicdl-Web-windows-x64.zip
```

独立应用启动后会自动打开本地网页：

```text
http://127.0.0.1:8765/
```

桌面应用默认配置保存到：

```text
macOS:   ~/Library/Application Support/Musicdl Web/config.json
Windows: %APPDATA%\Musicdl Web\config.json
```

桌面应用默认下载目录：

```text
macOS:   ~/Music/Musicdl Web Downloads
Windows: %USERPROFILE%\Music\Musicdl Web Downloads
```

## 测试

```bash
HOME=/tmp .venv/bin/python -m unittest discover tests
```

## 注意事项

- 音乐平台接口、可下载品质和歌单接口可能会随平台策略变化而失效。
- MP3 输出不会调用 `ffmpeg` 转码；个别音源的其他下载流程仍可能按 `musicdl` 上游实现依赖外部工具。
- Cookie、UID、下载目录等信息只保存在本地配置文件中，请自行保管。
- 本项目仅供学习、研究和个人合法使用，请勿用于侵犯版权或违反平台规则的用途。

## 致谢

感谢原 `musicdl` 项目提供核心音乐搜索、解析和下载能力。本项目在其基础上扩展了本地 WebUI 和桌面端使用体验。
