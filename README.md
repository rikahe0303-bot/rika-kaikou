# 我的开口

用自己的声音，说自己的话。紫蓝玻璃风格的声音工作台，包含 Mac 桌面入口、本地制作服务和个人声音 Skill。

- **网站主页：** [rikahe0303-bot.github.io/rika-kaikou](https://rikahe0303-bot.github.io/rika-kaikou/)
- **制作入口：** [开启我的声音之旅](https://rikahe0303-bot.github.io/rika-kaikou/studio.html)
- **源码：** [rikahe0303-bot/rika-kaikou](https://github.com/rikahe0303-bot/rika-kaikou)

在线页面提供首页、流程介绍和桌面入口。声音克隆由 Apple 芯片 Mac 上的本地 Python/MLX 运行；GitHub Pages 不运行模型或 Python 服务。首次生成可能需要下载模型，录音、声音包和成品保存在本机。

## 制作流程

1. **录音与参考**：5 秒房间声、四种中文讲法各三遍、六条对照句和两条自由说，共 21 条必录；英文组可选。
2. **盲听选声音**：使用没念过的新稿，各参考生成同一内容；统一响度、打乱顺序、隐藏名称后亲自选择。
3. **文稿与配音**：每句四遍，先试听约 30–60 秒小样（短稿整篇），确认后生成全文。
4. **回听与改稿**：逐句确认读音、音色与衔接。修改拗口句子后重新确认小样；未改句子复用缓存并保留候选。
5. **后期与导出**：字级对齐、停顿规整、变速不变调、逐句响度规整，测量实际 WAV 后试听整条。
6. **可选音效**：可以跳过；加音效后重新检查并试听，保留干净版。

每页点击「检查并进入下一步」。前端提示缺项，服务端也会拦截跳步；原录音或选定声音改变后会重新核验。语音识别、独立 WavLM 声纹和音高只作辅助，音色、情绪、多音字和自然度需要本人听完确认。

## 安装与运行

环境：Apple 芯片 Mac、Python 3.12、Node.js、FFmpeg 和 Xcode Command Line Tools。模型依赖按 `desktop/runtime-requirements.txt` 固定。

```sh
git clone https://github.com/rikahe0303-bot/rika-kaikou.git
cd rika-kaikou

# 没有 Homebrew 的工具时，先安装对应工具
brew install uv ffmpeg node
uv venv --python 3.12 "$HOME/Library/Application Support/我的开口/venv"
uv pip install --python "$HOME/Library/Application Support/我的开口/venv/bin/python" -r desktop/runtime-requirements.txt

# 检查环境
"$HOME/Library/Application Support/我的开口/venv/bin/python" skill/tools/doctor.py

# 构建桌面入口；需要已安装 Xcode Command Line Tools
python3 desktop/build.py
```

构建后双击桌面上的「我的开口.app」。首次录音时允许麦克风。网页上的「打开桌面版」使用 `rikakaikou://studio`，需先启动一次新构建的应用完成系统注册。

也可以在项目目录执行 `python3 server.py`，然后打开 [本机工作台](http://127.0.0.1:8770/)。`KAIKOU_PYTHON`、`KAIKOU_PORT`、`KAIKOU_DATA` 可以覆盖音频 Python、端口和项目目录。

## 文件与数据

| 内容 | 位置 |
| --- | --- |
| 首页与本机工作台 | `index.html`、`studio.html`、`studio.css`、`studio.js` |
| 本地服务与检查 | `server.py`、`audition_flow.py`、`workflow.py`、`speaker_qc.py` |
| 个人 Skill | `skill/SKILL.md`、`skill/docs/`、`skill/tools/` |
| 桌面入口源码 | `desktop/` |
| GitHub Pages 构建 | `scripts/build_public.py`、`dist/` |
| 自动发布 | `.github/workflows/pages.yml` |
| 本机项目 | `~/Library/Application Support/我的开口/projects/` |
| 桌面运行文件与日志 | `~/Library/Application Support/我的开口/runtime/` |

源码目录中的 `projects/` 链接到本机项目目录。录音、测试材料、模型、声音包、成品、密钥和本机路径配置不提交到 GitHub。关闭桌面窗口后服务继续运行，后台制作任务不会因此丢失。

## 发布网站

推送到 `main` 后，GitHub Actions 只构建并发布 `dist/`。仓库 Settings → Pages → Source 选择 GitHub Actions。

```sh
python3 scripts/build_public.py
```

这是静态网站构建命令，不启动声音服务。修改本地桌面版后，重新运行 `python3 desktop/build.py`，再重启桌面应用使新入口生效。

许可文件保存在 `LICENSE` 与 `skill/LICENSE`。
