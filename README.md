<p align="center"><img src="static/logo.svg" width="96" alt="Daily English Reading logo"></p>

# Daily English Reading · 每日英语时文阅读

为初中生打造的每日英语时文阅读小站：每天清晨自动从 BBC 真实新闻中选一篇，
用大模型改写成约 200 词的短文，配好朗读音频、词汇、题目和口语复述引导。
孩子放学打开就是新的一期，20 分钟走完「默读 → 词汇 → 跟读 → 理解 → 复述」。

## 界面预览

<p align="center">
  <img src="docs/screenshot-reading.svg" width="260" alt="逐词高亮跟读">
  <img src="docs/screenshot-vocab-quiz.svg" width="260" alt="词汇与阅读理解">
  <img src="docs/screenshot-speaking.svg" width="260" alt="口语复述思维导图">
</p>

<p align="center">逐词高亮跟读 · 词汇与阅读理解 · 口语复述思维导图（示例为第 008 期）</p>

## 功能

- **每日自动生成**：六大方向轮换（科技探索 / 自然动物 / 校园教育 / 文化历史 / 体育健康 / 社会生活），取材真实新闻并标注来源，12 周难度渐进
- **逐词高亮跟读**：edge-tts 神经语音预生成音频与逐词时间戳，播放时逐词高亮、整句标记，支持单句循环与变速
- **点句展开中文**：翻译默认隐藏，先猜后看；生词正文下划线，点击弹出释义
- **词汇与句型**：重点词汇卡（音标 / 释义 / 搭配 / 点读发音）、易混词辨析、重点句型仿写
- **阅读理解**：4 道选择题 + 1 道主旨简答，提交后才显示分数与逐题解析
- **口语复述**：中心主题 + 四分支思维导图（开头引入 → 展开细节 → 核心要点 → 结尾展望）、句式提示、准备/开口计时、自评勾选、参考范文解锁——不要求背诵，鼓励用自己掌握的英语讲出来
- **五步引导计时**、往期回看、打印出口、PWA（可添加到手机主屏幕）
- 无麦克风、无录音、无账号体系，单文件前端 + Python 标准库后端，零框架依赖

## 快速开始

需要 Docker，以及一个 OpenAI 兼容接口的大模型 API Key（用于每日改写生成）。

```bash
git clone https://github.com/Jordy-star/daily-english-reading.git
cd daily-english-reading
cp .env.example .env   # 填入你自己的 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
docker compose up -d --build
```

打开 `http://localhost:38621` 即可。首次使用先手动生成一期：

```bash
docker compose exec english-reading python3 generate_lesson.py
```

之后用 cron 每天定时生成（示例：北京时间 05:30，服务器为 UTC 时用 21:30）：

```cron
30 21 * * * cd ~/daily-english-reading && docker compose exec -T english-reading python3 generate_lesson.py >> generate.log 2>&1
```

## 配置

所有密钥只放在服务器本地的 `.env` 文件中（已被 `.gitignore` 排除，**不要提交到仓库**）：

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `LLM_API_KEY` | 大模型 API Key（必填） | — |
| `LLM_BASE_URL` | OpenAI 兼容接口地址 | `https://api.openai.com/v1` |
| `LLM_MODEL` | 模型名 | `gpt-4o-mini` |
| `TTS_VOICE` | edge-tts 音色 | `en-US-AvaMultilingualNeural` |
| `TTS_RATE` | 朗读语速 | `-8%` |

## 结构

```
app.py               # HTTP 服务（Python 标准库，无框架）
generate_lesson.py   # 每日抓取新闻 + 大模型改写 + 校验 + 配图
generate_audio.py    # edge-tts 逐句合成音频与逐词时间戳
static/index.html    # 单页前端
data/                # 每期 JSON、音频、配图（运行时生成，不入库）
```

## 说明

- 文章由大模型基于真实新闻改写，页面内标注来源；配图优先新闻原文图，无图时用 Wikimedia Commons 兜底
- 做题分数与自评保存在浏览器 localStorage 中，不上传服务器
- 公网部署建议放在反向代理（Caddy/Nginx）之后启用 HTTPS

## License

暂未指定开源许可证，保留所有权利；欢迎学习参考，商用请先联系作者。
