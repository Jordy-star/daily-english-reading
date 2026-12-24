#!/usr/bin/env python3
"""Daily lesson generation: pick a real news/science item from RSS, ask the LLM
to rewrite it as a Grade-7 reading lesson (strict JSON), validate, save, and
synthesize audio. Idempotent per date; safe to run from cron."""
import asyncio
import datetime
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_audio  # noqa: E402

DATA_DIR = generate_audio.DATA_DIR
TZ = ZoneInfo("Asia/Shanghai")
START_DATE = datetime.date(2026, 12, 8)  # week 1 of the 12-week plan
CATEGORIES = [
    ("科技探索", ["https://feeds.bbci.co.uk/news/technology/rss.xml",
                  "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"]),
    ("自然动物", ["https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"]),
    ("校园教育", ["https://feeds.bbci.co.uk/news/education/rss.xml",
                  "https://feeds.bbci.co.uk/news/uk/rss.xml"]),
    ("文化历史", ["https://feeds.bbci.co.uk/news/world/rss.xml",
                  "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"]),
    ("体育健康", ["https://feeds.bbci.co.uk/sport/rss.xml",
                  "https://feeds.bbci.co.uk/news/health/rss.xml"]),
    ("社会生活", ["https://feeds.bbci.co.uk/news/world/rss.xml",
                  "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"]),
]
WEEKDAYS = "一二三四五六日"


def stage_params(week):
    if week <= 2:
        return dict(words="180-200", vocab="6-8", focus="阅读习惯、基础词汇、准确朗读",
                    quiz="以细节理解和词义猜测为主", starters="给出完整的句式开头（5条）")
    if week <= 4:
        return dict(words="190-215", vocab="8-10", focus="长句理解、上下文猜词、减少中文依赖",
                    quiz="增加词义猜测和简单推理", starters="句式开头只给3条，其余靠自己")
    if week <= 8:
        return dict(words="205-230", vocab="8-10", focus="逻辑推理、主旨归纳",
                    quiz="推理题和主旨题占一半", starters="只给关键词框架，不给完整句式")
    return dict(words="225-255", vocab="10", focus="综合阅读、脱稿60秒复述",
                quiz="综合考查推理、主旨与作者态度", starters="只给思维导图关键词")


def fetch_candidates(feeds, limit=8):
    items = []
    for url in feeds:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=20).read()
            root = ET.fromstring(raw)
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                desc = re.sub(r"<[^>]+>", "", it.findtext("description") or "").strip()
                link = (it.findtext("link") or "").strip()
                pub = (it.findtext("pubDate") or "").strip()
                thumb = it.find("{http://search.yahoo.com/mrss/}thumbnail")
                image = thumb.get("url") if thumb is not None else ""
                if title and desc:
                    items.append({"title": title, "desc": desc[:400],
                                  "link": link, "pub": pub, "feed": url,
                                  "image": image})
                if len(items) >= limit:
                    break
        except Exception as e:  # noqa: BLE001
            print(f"feed failed {url}: {e}")
        if len(items) >= limit:
            break
    return items


def load_existing():
    lessons = []
    for name in sorted(os.listdir(DATA_DIR)):
        if name.startswith("lesson-") and name.endswith(".json"):
            with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
                lessons.append(json.load(f))
    return lessons


def call_llm(prompt):
    base = os.environ.get("LLM_BASE_URL", "https://api.llm-token.cn/v1").rstrip("/")
    key = os.environ["LLM_API_KEY"]
    model = os.environ.get("LLM_MODEL", "deepseek-v4-flash")
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": "You output only valid JSON, no markdown fences."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 14000,
    }).encode()
    req = urllib.request.Request(
        base + "/chat/completions", data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.load(resp)
    text = data["choices"][0]["message"]["content"].strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    return json.loads(text)


def build_prompt(category, candidates, recent, params, week):
    cand = "\n".join(
        f"{i+1}. [{c['pub']}] {c['title']} — {c['desc']} (source: {c['link']})"
        for i, c in enumerate(candidates)) or "（无候选新闻，请选一个有趣的科普知识主题，并在 source_note 中明说这是科普改写）"
    recent_txt = "；".join(f"{l['title_en']}({l['theme']})" for l in recent[-10:]) or "无"
    used_vocab = ", ".join(sorted({v['word'] for l in recent[-6:] for v in l.get('vocab', [])})) or "无"
    return f"""你是一名中国初中英语教师，为七年级上学期学生（初一，译林版教材）编写每日英语时文阅读。
今天的选题方向：{category}。这是12周计划的第{week}周，训练重点：{params['focus']}。

下面是近期真实新闻候选（来自BBC RSS）。请从中挑一条最适合初一学生、内容积极有趣的，基于其事实改写；不要编造候选之外的具体数据与引语。如果都不合适，改写为科普知识并在 source_note 中明说。
{cand}

近期已用主题（避免重复）：{recent_txt}
近期已用重点词（尽量避开）：{used_vocab}

硬性要求：
- 正文 {params['words']} 个英文单词，初一课内水平为主、适当拓展，3-5个自然段
- 每句英文配一句中文翻译，逐句成对
- 重点词汇 {params['vocab']} 个：美式音标、词性+中文释义、常用搭配；正文中出现的重点词/短语列入 marks（text 必须与正文原样一致，含词形变化，gloss 为中文释义）
- 阅读理解：4道四选一选择题（answer 为正确选项下标0-3）+1道主旨简答，{params['quiz']}；每题附中文解析和考查能力
- 口语复述：1题，思维导图4个分支，按讲故事/写作文的逻辑顺序排列（开头引入→展开细节→核心要点→结尾展望），每个分支含 role（中文逻辑标签）、title（英文小标题）、points（2-3个英文关键词短语），{params['starters']}，参考范文约55词，另附拓展思考题及参考
- 易混词辨析1组、重点句型3个（原句+中文+仿写句）、自我评价5项、今日知识积累1个语法点（表格+例句）
- source_note 用中文写明真实来源（媒体名+新闻日期+链接）或说明为科普改写
- 不要求背诵原文，口语部分鼓励用已掌握的英语表达

只输出一个 JSON 对象，字段结构如下（不要增删字段）：
{{"theme":"{category}","title_en":"...","title_zh":"...","difficulty":3,"genre":"...","word_count":160,
"source_index":1,"image_keyword":"English keywords for a matching photo, e.g. Perseverance Mars rover",
"paragraphs":[[{{"en":"...","zh":"..."}}]],
"marks":[{{"text":"...","gloss":"..."}}],
"vocab":[{{"word":"...","ipa":"/.../","pos":"v. ...","collocation":"..."}}],
"extra_vocab":"...","confusion":{{"title":"易混词辨析：A 与 B","items":[{{"word":"A — ...","desc":"..."}},{{"word":"B — ...","desc":"..."}}]}},
"patterns":[{{"title":"...","en":"...","zh":"...","example":"..."}}],
"quiz":[{{"q":"...","options":["...","...","...","..."],"answer":0,"explain":"...","skill":"细节理解"}}],
"open_question":{{"q":"...","reference":"...","skill":"主旨归纳"}},
"speaking":{{"prompt":"...","prompt_zh":"...","mindmap":[{{"title":"...","items":"..."}}],"starters":["..."],"reference":"...","extension_q":"...","extension_zh":"...","extension_reference":"..."}},
"self_assessment":["..."],
"knowledge":{{"title":"今日知识积累 · ...","intro":"...","table":[["...","...","..."]],"usage":"...","examples":["..."]}},
"source_note":"..."}}"""


def download_image(url, dest):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            ctype = resp.headers.get_content_type()
            data = resp.read()
        if not ctype.startswith("image/") or len(data) < 8000:
            return False
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"image download failed {url}: {e}")
        return False


def wikimedia_image(keyword):
    import urllib.parse
    q = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": keyword,
        "gsrnamespace": 6, "gsrlimit": 8, "prop": "imageinfo",
        "iiprop": "url|mime", "iiurlwidth": 900, "format": "json"})
    try:
        req = urllib.request.Request(
            "https://commons.wikimedia.org/w/api.php?" + q,
            headers={"User-Agent": "DailyEnglishReading/1.0"})
        data = json.load(urllib.request.urlopen(req, timeout=30))
        pages = sorted(data.get("query", {}).get("pages", {}).values(),
                       key=lambda p: p.get("index", 99))
        for p in pages:
            info = (p.get("imageinfo") or [{}])[0]
            if info.get("mime") in ("image/jpeg", "image/png") and info.get("thumburl"):
                return info["thumburl"]
    except Exception as e:  # noqa: BLE001
        print(f"wikimedia search failed: {e}")
    return ""


def attach_image(lesson, candidates=None):
    """Hero image: the source article's own photo first, Wikimedia fallback."""
    if lesson.get("image"):
        return
    dest = os.path.join(DATA_DIR, "images", lesson["id"] + ".jpg")
    rel = f"images/{lesson['id']}.jpg"
    idx = lesson.get("source_index") or 0
    if candidates and 1 <= idx <= len(candidates) and candidates[idx - 1].get("image"):
        url = candidates[idx - 1]["image"].replace("/standard/240/", "/standard/800/")
        if download_image(url, dest):
            lesson["image"] = rel
            lesson["image_credit"] = "图片来源：BBC News"
            print(f"image from source article: {url}")
            return
    keyword = lesson.get("image_keyword") or lesson.get("title_en", "")
    url = wikimedia_image(keyword)
    if url and download_image(url, dest):
        lesson["image"] = rel
        lesson["image_credit"] = "图片来源：Wikimedia Commons"
        print(f"image from wikimedia ({keyword}): {url}")
    else:
        print("no image found, lesson will show without hero image")


def backfill_images():
    keywords = {"2026-12-07": "Perseverance rover Mars NASA",
                "2026-12-08": "artificial intelligence chatbot"}
    all_feeds = [f for _, feeds in CATEGORIES for f in feeds]
    candidates = fetch_candidates(list(dict.fromkeys(all_feeds)), limit=200)
    for lesson in load_existing():
        if lesson.get("image"):
            continue
        # Match the original article in today's feeds by URL fragment
        note = lesson.get("source_note", "")
        match = [c for c in candidates
                 if c.get("image") and c["link"].split("?")[0] in note]
        if match:
            lesson["source_index"] = 1
            attach_image(lesson, match)
        else:
            lesson["image_keyword"] = keywords.get(lesson["id"], lesson["title_en"])
            attach_image(lesson)
        path = os.path.join(DATA_DIR, f"lesson-{lesson['id']}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(lesson, f, ensure_ascii=False, indent=1)
        print(f"{lesson['id']} image: {lesson.get('image')}")


def validate(lesson):
    errs = []
    paras = lesson.get("paragraphs") or []
    sents = [s for p in paras for s in p]
    words = sum(len(s.get("en", "").split()) for s in sents)
    if not (160 <= words <= 290):
        errs.append(f"word count {words} out of range")
    if len(sents) < 6:
        errs.append("too few sentences")
    if any(not s.get("zh") for s in sents):
        errs.append("missing zh translation")
    if not (5 <= len(lesson.get("vocab", [])) <= 12):
        errs.append("vocab count")
    quiz = lesson.get("quiz", [])
    if len(quiz) != 4 or any(len(q.get("options", [])) != 4 or
                              not (0 <= q.get("answer", -1) <= 3) for q in quiz):
        errs.append("quiz shape")
    for key in ("title_en", "title_zh", "speaking", "open_question",
                "self_assessment", "knowledge", "source_note", "patterns"):
        if not lesson.get(key):
            errs.append(f"missing {key}")
    # Normalize mindmap points: model sometimes returns a comma string
    for m in lesson.get("speaking", {}).get("mindmap", []):
        pts = m.get("points") or m.get("items") or []
        if isinstance(pts, str):
            pts = [x.strip() for x in re.split(r"[·,，]", pts) if x.strip()]
        m["points"] = pts
    lesson["word_count"] = words
    return errs


async def main():
    target = None
    if "--date" in sys.argv:
        target = datetime.date.fromisoformat(sys.argv[sys.argv.index("--date") + 1])
    else:
        target = datetime.datetime.now(TZ).date()
    existing = load_existing()
    if any(l["id"] == target.isoformat() for l in existing) and "--force" not in sys.argv:
        print(f"{target} lesson already exists, skip")
        return
    issue = max([l.get("issue", 0) for l in existing], default=0) + 1
    week = max(1, (target - START_DATE).days // 7 + 1)
    params = stage_params(week)
    category, feeds = CATEGORIES[(issue - 1) % len(CATEGORIES)]
    candidates = fetch_candidates(feeds)
    print(f"target={target} issue={issue} week={week} category={category} candidates={len(candidates)}")

    prompt = build_prompt(category, candidates, existing, params, week)
    lesson = None
    for attempt in range(1, 4):
        try:
            lesson = call_llm(prompt)
        except Exception as e:  # noqa: BLE001
            print(f"attempt {attempt} LLM/parse error: {e}")
            continue
        errs = validate(lesson)
        if not errs:
            break
        print(f"attempt {attempt} validation: {errs}")
        prompt += f"\n\n上一次输出的问题：{errs}。请修正后重新输出完整 JSON。"
        lesson = None
    if lesson is None:
        print("FAILED to generate a valid lesson")
        sys.exit(1)

    lesson.update({
        "id": target.isoformat(),
        "issue": issue,
        "date_label": f"{target.year}年{target.month}月{target.day}日 星期{WEEKDAYS[target.weekday()]}",
        "level_label": "七年级上学期",
        "minutes": "15～20分钟",
        "theme": category,
    })
    attach_image(lesson, candidates)
    path = os.path.join(DATA_DIR, f"lesson-{target.isoformat()}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(lesson, f, ensure_ascii=False, indent=1)
    print(f"saved {path}: {lesson['title_en']} ({lesson['word_count']} words)")
    await generate_audio.process_lesson(path)
    print("audio done")


if __name__ == "__main__":
    if "--backfill-images" in sys.argv:
        backfill_images()
    else:
        asyncio.run(main())
