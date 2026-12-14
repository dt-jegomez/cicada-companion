# Cicada 本地伴侣（Cicada local companion）

[English](README.md) · **中文** · [Español](README.es.md)

一个在 Windows 上为 [知了 Cicada](https://github.com/wquguru/cicada) 提供服务的本地服务器：**听、翻译，并用你自己的声音说话，全部在本机完成，不用任何云服务**。知了通过 **Other (OpenAI-compatible)**（自定义 OpenAI 兼容服务）连接它，不需要修改知了。

> **独立的非官方项目。** 它由知了的一位贡献者开发，但不属于知了，也不属于其官方版本；只是使用了知了本来就有的 *Other (OpenAI-compatible)* 设置。

本文是精简版。完整说明（延迟测量、`llama-server`、实时纪要等）见 [英文 README](README.md)。

## 下载

**[下载 `Cicada-Companion-Setup.exe`](https://github.com/dt-jegomez/cicada-companion/releases/latest/download/Cicada-Companion-Setup.exe)**（Windows 10/11 + NVIDIA 显卡）· [所有版本和 `SHA256SUMS.txt`](https://github.com/dt-jegomez/cicada-companion/releases) · [项目主页](https://dt-jegomez.github.io/cicada-companion/zh/)

安装程序还没有代码签名，Windows 可能会提示 *“Windows 已保护你的电脑”*。请先确认它的 SHA-256 与 `SHA256SUMS.txt` 中的一致（`Get-FileHash .\Cicada-Companion-Setup.exe`），再选择 **更多信息 › 仍要运行**。

安装程序（2 MB）只为当前用户安装，不需要管理员权限（安装界面目前是西班牙语），之后会下载其余组件：Python 3.11、PyTorch、Whisper、你的声音（Chatterbox Turbo）、OPUS-MT、带 CUDA 的 llama.cpp 和纪要模型 Qwen3.5 4B。总共约 10 GB，视网速需要 15 到 40 分钟。

## 它解决了什么

只用 Ollama 或 LM Studio 搭配知了时会遇到这些问题：

| 知了里的问题 | 本地伴侣的做法 |
|---|---|
| 听写：*"this service can't hear audio"*（这个服务听不了音频） | 接收音频，在你的显卡上用 Whisper 转写，再翻译 |
| *"Thinks first"*：模型先推理，每句话都更慢 | 以 `think: false` 调用 Ollama |
| LM Studio：*"doesn't support JSON, so notes can't be written"*（不支持 JSON，写不了纪要） | 使用 Ollama 原生 JSON 模式 |
| Windows 自带语音听起来像机器人 | 用 10–20 秒录音克隆你的声音来说英文 |

## 系统要求

- Windows 10/11，NVIDIA 显卡，驱动支持 CUDA 12.4 或更高（已在 8 GB 的 RTX 4060 笔记本上测试）。
- 知了 Windows 版；同传需要 VB-Cable（安装程序可以帮你装）。
- 没有 NVIDIA 显卡时，安装程序会改为纯 CPU 模式（6 核、16 GB 内存）：Whisper `small`、OPUS-MT 翻译、Qwen3.5 2B 写纪要，不能用克隆声音（知了改用 Windows 语音）。也可以在 `.env` 里写 `HARDWARE=cpu`。

## 在知了里设置

知了首次启动向导只提供 Ling、OpenRouter 或 ZenMux。关掉或完成向导后，到 **Settings › AI Service › Other (OpenAI-compatible)** 填写：

| 区域 | 字段 | 值 |
|---|---|---|
| Translation and notes | URL | `http://127.0.0.1:8765/v1` |
| | key | *（留空）* |
| | Model | `qwen3.5:4b` |
| | Notes | Same service |
| Listening | Model | `local-hearing` |
| | URL | *（留空 = 同上）* |
| Interpreting voice | Model | `chatterbox` |
| | Voice | `my-voice`（`voices/` 里你的文件名） |
| | URL | *（留空 = 同上）* |

每个区域都按一次 **Save and check**。出错时，详情在 `%TEMP%\cicada-debug.log` 中 `ai custom: check -> …` 那一行。然后在 **Settings › Interpreting** 里把目标语言设为 **English**，并在会议软件中把麦克风设为 **CABLE Output**。

> 如果知了说连不上 `127.0.0.1`，在 `.env` 里设置 `COMPANION_HOST=0.0.0.0`，然后在知了里填 `ipconfig` 显示的 IP（例如 `http://172.24.128.1:8765/v1`）。

时钟旁的图标：**黄色** 表示正在加载模型，**绿色** 表示就绪，**红色** 表示知了无法使用它（把鼠标移上去可以看到原因）。双击图标打开面板 `http://127.0.0.1:8765/`：状态、声音、术语表和设置、日志。

## 你的声音

1. 录 10–20 秒自然说话的声音，不要有噪音或音乐。用中文、西班牙语录都可以：模型会用你的声音说英文。
2. 保存为 `voices\my-voice.wav`（`.flac`、`.mp3` 也行），或者在面板的 **Voices** 标签里直接录。
3. 在知了里，**Interpreting voice › Voice** 填 `my-voice`。

只克隆你有权使用的声音，通常就是你自己的。

## 8 GB 显存

显存满了以后，Windows 会悄悄把一部分显存挪到内存里，一切都会慢好几倍。在 8 GB 显卡上开启声音时，推荐在 `.env` 中使用：

```
NOTES_MODE=final
TRANSLATE_ENGINE=opus-mt
VOICE_ENABLED=true
VOICE_ENGINE=turbo
VOICE_DTYPE=bfloat16
WHISPER_COMPUTE_TYPE=int8_float16
```

在 8 GB 的 RTX 4060 笔记本上实测：显存共 4.2 GB；别人说 8 秒 → 翻译字幕 0.71–0.73 秒；你说 7 秒 → 会议里听到你的声音 1.51–1.68 秒。`NOTES_MODE=final` 让纪要在会议结束时才生成，会议期间显卡只用于对话。

## 术语表

把 `glossary.example.txt` 复制为 `glossary.txt` 并编辑，例如：

```
[es-en]
tercer trimestre = third quarter
```

每个 `[源-目标]` 区块是一个方向，每行一条 `短语 = 译文`。保存后立即生效，无需重启。

## 故障排除

| 症状 | 可能原因和解决办法 |
|---|---|
| `Whisper could not start on cuda… Falling back to CPU` | 缺少 cuBLAS/cuDNN。运行开始菜单里的 **Reparar o reinstalar componentes**（修复或重新安装组件）；仍不行就安装 [CUDA Toolkit 12](https://developer.nvidia.com/cuda-downloads) |
| 知了：*can't hear audio* | Listening › Model 必须正好是 `local-hearing`，并且本地伴侣正在运行 |
| 知了：第一句超时或 503 | 等图标变绿（或面板显示 *Ready*）再用知了 |
| 图标是红色 | 把鼠标移上去看原因；**View log** 有详细信息 |
| 没有声音 | 没有 `VOICE_ENABLED=true` 时本地伴侣返回 404，知了会改用 Windows 语音 |

还是不行？[提交 issue](https://github.com/dt-jegomez/cicada-companion/issues/new/choose)，附上面板里 **Copy report** 的内容（不含密钥、用户目录和会议内容）。中文、英文、西班牙语都可以。

## 参与贡献

欢迎报告问题、分享其他显卡上的测量结果、翻译和提交 PR：见 [CONTRIBUTING.md](CONTRIBUTING.md)。知了本身的问题请提交到 [知了的仓库](https://github.com/wquguru/cicada/issues)。

## 许可证

本项目：MIT。组件：faster-whisper（MIT）、OpenAI Whisper 模型（MIT）、Chatterbox（MIT）、Ollama（MIT）。你选择的模型有它自己的许可证。

知了属于 [@wquguru](https://github.com/wquguru)（Apache-2.0）；本项目与其没有关联。
