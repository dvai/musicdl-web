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

## 打包为独立应用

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

应用启动后会打开本地网页：

```text
http://127.0.0.1:8765/
```

macOS 默认配置保存到：

```text
~/Library/Application Support/Musicdl Web/config.json
```

Windows 默认配置保存到：

```text
%APPDATA%\Musicdl Web\config.json
```

默认下载目录：

```text
~/Music/Musicdl Web Downloads
%USERPROFILE%\Music\Musicdl Web Downloads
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
