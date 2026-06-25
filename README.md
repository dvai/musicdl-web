# musicdl Web

一个精简的本地音乐下载工具，只保留核心下载能力和 Web 界面。

## 目录结构

```text
musicdl/          核心下载模块
web/              本地 Web UI 和 API 服务
tests/            基础回归测试
run_web_ui.py     Web UI 启动入口
requirements.txt  运行依赖
```

## 启动

```bash
.venv/bin/python run_web_ui.py
```

然后打开：

```text
http://127.0.0.1:8765/
```

## 打包为 Mac 应用

本机轻量包，依赖当前项目里的 `.venv`：

```bash
.venv/bin/python tools/build_macos_app.py
```

生成的应用在：

```text
dist/Musicdl Web.app
```

双击应用后会启动本地服务，并自动打开浏览器。

独立分发包，适合发给别人直接打开：

```bash
.venv/bin/python -m pip install pyinstaller
.venv/bin/python tools/build_standalone_macos_app.py
```

生成的应用在：

```text
dist-standalone/Musicdl Web.app
```

Mac 应用默认把配置保存到：

```text
~/Library/Application Support/Musicdl Web/config.json
```

默认下载目录是：

```text
~/Music/Musicdl Web Downloads
```

## 功能

- 搜索歌曲
- 单首或批量下载
- 下载时选择 FLAC 或 MP3
- MP3 下载会额外保存封面图片
- 自动保存歌词和音频标签

## 测试

```bash
HOME=/tmp .venv/bin/python -m unittest discover tests
```
