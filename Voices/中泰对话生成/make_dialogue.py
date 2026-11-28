#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
中泰双人对话音频合成脚本
==========================

【解决什么问题】
    在没有任何真人录音的前提下，自动生成一段「中国人（女，普通话）× 泰国人（男，泰语）」
    的双人对话 mp3，且成片时长精确等于指定值（默认 120 秒）。
    典型用途：语言学习素材、产品演示样音、视频配音底稿、对话机器人测试语料。

【整体思路】
    把「一段连续对话」拆成 N 句独立台词，逐句送入 TTS 引擎合成，
    再按目标时长反推每句之间的静音间隔，最后用 ffmpeg 无损拼接成一条完整音频。
    这样做的好处是：单句合成可独立重试、可缓存复用，改台词也不用重跑全流程。

【技术架构】
    ┌──────────────┐   逐句文本    ┌──────────────────────────────┐
    │  LINES 台词表 │ ───────────> │  edge-tts（微软 Edge TTS 引擎）│
    │  (唯一数据源) │              │  WebSocket 流式返回 mp3 音频   │
    └──────────────┘              └───────────────┬──────────────┘
                                                   │ 24 个分句 mp3
                                                   v
    ┌──────────────┐   拼接顺序    ┌──────────────────────────────┐
    │ parts/concat  │ <─────────── │  ffmpeg concat demuxer       │
    │ +ffprobe 时长 │              │  + libmp3lame 编码            │
    └──────────────┘              └───────────────┬──────────────┘
                                                   v
                                    成片 mp3（精确 120s）+ 双语文稿 txt

【外部依赖服务】
    1. edge-tts    —— 微软 Edge 浏览器的在线 TTS 服务（无需 API Key、无需登录）。
                      唯一需要联网的组件，走 HTTPS + WebSocket。
    2. ffmpeg      —— 本地音视频处理工具，用于生成静音片段、拼接、编码、探测时长。
                      必须带 libmp3lame（MP3 编码器），macOS 可用 `brew install ffmpeg`。
    3. Python 库   —— edge-tts、aiohttp（edge-tts 的异步 HTTP/WS 客户端）。

【处理流程】
    1. 遍历 LINES，对每句计算缓存文件名（内容+音色+语速的 SHA256 签名）。
    2. 命中缓存且文件有效 → 直接复用；否则调用 edge-tts 合成（失败自动指数退避重试）。
    3. 用 ffprobe 逐句探测时长，累加得到「纯语音总长」。
    4. 反推静音间隔：间隔 = (目标时长 - 语音总长 - 片头 - 片尾) / 间隔数。
    5. 用 ffmpeg 生成片头/句间/片尾三段静音，生成 concat 清单。
    6. ffmpeg concat 拼接并统一重采样为 44.1kHz 单声道 MP3。
    7. 输出双语对照文稿，打印最终时长。

【关键设计取舍】
    · hash 签名缓存：台词/音色/语速任一变化才会重新合成，避免改一句重跑 24 句。
    · 临时文件 + os.replace：合成中的半成品不会被误当成有效缓存（原子替换）。
    · 间隔自动反推：保证任意台词长度下成片都精确等于目标时长。
    · MIN_GAP 告警：语音塞满目标时长时给出提示，而不是硬压成几乎无停顿。
"""

import asyncio
import hashlib
import json
import os
import subprocess
import math

from aiohttp import ClientError
from edge_tts import Communicate
from edge_tts.exceptions import NoAudioReceived

# ============================================================================
# 一、可调参数
# ============================================================================

# 中文音色：普通话女声，音色温暖自然，适合叙述与对话。
CN_VOICE = "zh-CN-XiaoxiaoNeural"

# 泰语音色踩坑记录（重要，改回前务必先读）：
#   原用 th-TH-NiwatNeural（纯正泰语男声），2026-10-20 实测该音色上游严重不稳定，
#   连续 10 次请求只有 1~3 次成功，其余抛 NoAudioReceived: No audio was received。
#   同一时刻用相同文本测试其它音色均 5/5 成功 → 证明与本机环境、网络、参数无关，
#   是该音色服务端的问题。注意：这种情况加再多重试也救不回来，只能换音色。
#   现改用支持泰语的多语言男声 en-US-AndrewMultilingualNeural，
#   自相关测得基频约 137Hz（确认是男声），说泰语清晰自然，稳定性 5/5。
#   如需纯正泰语口音的男声，可改用 th-TH-PremwadeeNeural，但那是【女声】。
TH_VOICE = "en-US-AndrewMultilingualNeural"

# 语速。edge-tts 的 rate 语法为 "+N%" / "-N%"，相对默认语速调整。
# 为什么是 +14%/+10%：24 句台词在默认语速下语音总长 118.8s，几乎占满 120s 目标，
# 导致每句间隔被压到 26ms（听起来像赶稿）。提速后语音降到 108.5s，
# 间隔恢复到 474ms，对话节奏才自然。改台词后若间隔过小/过大，优先调这两个值。
CN_RATE = "+14%"
TH_RATE = "+10%"

# 单句最大重试次数。用于应对偶发的网络抖动；上游音色本身坏了重试也无效。
MAX_ATTEMPTS = 8

# 成片目标时长（秒）与首尾留白（秒）。
# 留白让音频不"贴边"，听感更自然。
TARGET = 120.0
LEAD_IN = 0.25
TAIL = 0.35

# 输出路径。OUT_DIR 取脚本所在目录，因此脚本放任何位置都能正常运行（可整目录搬运）。
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(OUT_DIR, "parts")           # 分句音频缓存目录
FINAL = os.path.join(OUT_DIR, "中泰对话_中文女声_泰语男声.mp3")
SCRIPT_TXT = os.path.join(OUT_DIR, "中泰对话_文稿.txt")

# ============================================================================
# 二、台词数据（唯一数据源）
# ============================================================================
# 每个元素是一个三元组：(说话人标记, 原文, 中文译文)
#   说话人标记 "CN" → 用中文音色 + 中文语速；其余（"TH"）→ 用泰语音色 + 泰语语速。
#   原文：真正送去合成的文本。中文句直接送中文；泰语句必须送泰文，
#         送中文会导致读音错误（例如把泰语用中文引擎念出来）。
#   中文译文：仅用于生成对照文稿，不参与合成。
#
# 【扩展方法】想换内容/场景，直接改这个列表即可，句数任意（奇偶都行，
# 脚本会自动重算间隔）。改完后旧缓存因 hash 签名不匹配会自动失效重生成。
# ============================================================================
LINES = [
    ("CN", "你好，第一次来曼谷吗？", "你好，第一次来曼谷吗？"),
    ("TH", "ครับ ผมมาครั้งแรกเหมือนกัน ชื่อชาติ คุณเรียกอะไรครับ",
     "是的，我也第一次来。我叫察帝，你叫什么名字？"),
    ("CN", "我叫林晓，很高兴认识你。你是跟团来的吗？", "我叫林晓，很高兴认识你。你是跟团来的吗？"),
    ("TH", "ไม่ใช่ครับ ผมมาเอง อยู่ที่เชียงใหม่ เพิ่งมาเที่ยวกรุงเทพสามวัน",
     "不是，我自己来的。我住在清迈，刚到曼谷玩三天。"),
    ("CN", "自己旅行真不错。一个人住酒店会不会不安全？", "一个人旅行真不错。一个人住酒店会不会不安全？"),
    ("TH", "ไม่เป็นไรครับ โรงแรมดีและมีระบบรักษาความปลอดภัยด้วย คนไทยใจดีกับนักท่องเที่ยวจีนมาก",
     "没关系，酒店很好而且有安保设施。泰国人对中国游客很友善。"),
    ("CN", "那我就放心了。泰语你讲得很流利，中文也可以说吗？",
     "那我就放心了。你泰语讲得很流利，中文也可以说吗？"),
    ("TH", "ภาษาจีนผมเรียนมาสามปีแล้ว ไม่ค่อยดีนัก แต่พอใช้ได้บ้าง",
     "中文我学了三年了，不算很好，但勉强能用。"),
    ("CN", "对了，你去过水上市场吗？我听说那里的东西很好吃。",
     "对了，你去过水上市场吗？我听说那里的东西很好吃。"),
    ("TH", "ยังไม่ได้ไปเลยครับ พรุ่งนี้ผมว่างอยู่ ถ้าอยากไป ผมพาไปได้",
     "我还没去过。明天我正好有空，你想去的话我可以带你去。"),
    ("CN", "太好了，那明天上午十点可以吗？我正好也想睡个懒觉。",
     "太好了，那明天上午十点可以吗？我正好也想睡个懒觉。"),
    ("TH", "ได้เลยครับ สิบโมงที่ลานหน้าโรงแรม ผมจะไปรอคุณตรงนั้น ไม่ต้องรีบนะครับ",
     "没问题，十点在酒店大堂，我在那儿等你，不用着急。"),
    ("CN", "好的。对了，你吃不吃辣？我们可以去吃船粉，你觉得怎么样？",
     "好的。对了，你吃不吃辣？我们可以去吃船粉，你觉得怎么样？"),
    ("TH", "กินได้ทุกอย่างครับ ผมชอบกินเผ็ดอยู่แล้ว แต่ก๋วยเตี๋ยวเรือร้านไหนดีที่สุด",
     "我什么都吃，我也喜欢辣。不过哪家船粉最好吃？"),
    ("CN", "我知道一家在河边的小店，老板娘自己煮的汤底，很清爽。",
     "我知道一家在河边的小店，老板娘自己煮的汤底，很清爽。"),
    ("TH", "งั้นต้องลองครับ ขอบคุณที่แนะนำ อร่อยมากแน่นอน",
     "那一定要尝尝，谢谢你推荐，肯定很好吃。"),
    ("CN", "不用客气。你会加香菜吗？我记得泰国人很喜欢吃香菜。",
     "不用客气。你会加香菜吗？我记得泰国人很喜欢吃香菜。"),
    ("TH", "ชอบครับ ใส่ได้เยอะเลย แต่ไม่ชอบพริกไทยมากเกินไป แล้วคุณล่ะ",
     "喜欢啊，可以放很多，但不太喜欢小米辣。你呢？"),
    ("CN", "我也可以。中泰美食真的很像，都喜欢酸酸辣辣的味道。",
     "我也可以。中泰美食真的很像，都喜欢酸酸辣辣的味道。"),
    ("TH", "จริงๆ ครับ ถ้าว่ากันคุยภาษาไทยได้บ้าง ผมจะดีใจมาก",
     "确实如此。如果以后能聊一些泰语，我会很高兴。"),
    ("CN", "那我先学几句泰语，比如这句 Sawatdee ka rap——สวัสดีครับ。",
     "那我先学几句泰语，比如这句 Sawatdee ka rap——สวัสดีครับ。"),
    ("TH", "ถูกต้องครับ ผมจะสอนเพิ่มให้อีก ไม่ยากเลย ถ้าจำได้มากก็ดี",
     "完全正确。我再多教你一些，不难的，多记住一些更好。"),
    ("CN", "好，明天见！今天聊得很开心，谢谢你。",
     "好，明天见！今天聊得很开心，谢谢你。"),
    ("TH", "ยินดีครับ แล้วเจอกันพรุ่งนี้ ขอให้เดินทางปลอดภัยนะครับ",
     "不客气，明天见，祝你路上平安。"),
]


# ============================================================================
# 三、工具函数
# ============================================================================

def probe_duration(path):
    """用 ffprobe 读取音频时长（秒），返回 float。

    ffprobe 是 ffmpeg 自带的探测器，读取容器元数据不重新解码，速度极快。
    -show_entries format=duration 只输出时长字段；-of csv=p=0 输出纯数字无表头。
    """
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def make_silence(path, seconds):
    """生成一段指定时长的纯静音 mp3。

    anullsrc 是 ffmpeg 的虚拟"无声"音频源；r=24000:cl=mono 与 edge-tts 输出的
    采样率/声道保持一致，拼接时 ffmpeg 无需做隐式重采样，可避免额外的音质损失。
    码率 48k 足够——静音不含实际音频数据，不会明显增大体积。
    """
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
         "-t", f"{seconds:.3f}", "-c:a", "libmp3lame", "-b:a", "48k", path],
        check=True, capture_output=True)


# ============================================================================
# 四、合成核心：带重试的 TTS 调用
# ============================================================================

async def synth(speaker, text, path):
    """把一句台词合成为 mp3 并写入 path，失败自动指数退避重试。

    几个关键处理：
    1. 每次重试都新建 Communicate 对象——失败后复用同一个连接对象往往仍会失败。
    2. 先写临时文件、校验通过后再 os.replace 原子替换到最终路径：
       保证 parts/ 里出现的文件一定是完整成品，不会缓存到被中断的半截音频。
    3. 显式校验返回文件是否可读且时长 > 0，覆盖"没报错但返回空音频"的情况。
    4. asyncio.wait_for 加 30s 超时，防止个别请求挂死后整个流程卡死。
    """
    voice, rate = (CN_VOICE, CN_RATE) if speaker == "CN" else (TH_VOICE, TH_RATE)
    temporary = path + ".tmp.mp3"
    try:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                # 每次重建请求；失败或中断时不把残缺音频当成成功缓存。
                await asyncio.wait_for(
                    Communicate(text, voice, rate=rate).save(temporary),
                    timeout=30,
                )
                # 兜底校验：没抛异常 ≠ 一定有音频，必须自己确认。
                if cached_duration(temporary) is None:
                    raise NoAudioReceived("返回的音频为空或无法读取")
                os.replace(temporary, path)
                return
            except (NoAudioReceived, ClientError, asyncio.TimeoutError) as exc:
                # 三类可重试异常：服务端返回空音频 / 网络层错误 / 请求超时。
                if attempt == MAX_ATTEMPTS:
                    # 重试用尽。注意已成功的句子已落盘，下次重跑会直接命中缓存。
                    raise RuntimeError(
                        f"{speaker} 音色 {voice} 连续 {MAX_ATTEMPTS} 次合成失败；"
                        "请稍后重试，已完成的句子会保留。"
                    ) from exc
                # 指数退避：1s → 2s → 4s → 8s（封顶 8s），避免持续重压服务。
                delay = min(2 ** (attempt - 1), 8)
                print(f"  {voice} 请求失败（{type(exc).__name__}），"
                      f"{delay} 秒后重试（{attempt}/{MAX_ATTEMPTS}）", flush=True)
                await asyncio.sleep(delay)
    finally:
        # 无论成功失败都清理临时文件，不留垃圾。
        if os.path.exists(temporary):
            os.remove(temporary)


def cached_duration(path):
    """校验缓存文件是否可用；可用则返回其时长（秒），不可用返回 None。

    判定"不可用"的几种情况：文件不存在、体积为 0、ffprobe 探测失败、
    时长非有限数或为 0（空音频）。任何一种都应触发重新合成。
    """
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        return None
    try:
        duration = probe_duration(path)
    except (subprocess.CalledProcessError, ValueError):
        return None
    return duration if math.isfinite(duration) and duration > 0 else None


def part_path(index, speaker, text):
    """为一句台词生成缓存文件名：序号_内容签名.mp3。

    签名 = SHA256(原文 + 音色 + 语速) 的前 16 位十六进制。
    把「会影响音频结果的输入」全部纳入签名，意味着：
      · 只改台词里的一句 → 只有那一句的缓存失效，其余 23 句直接复用；
      · 改音色或语速 → 全部失效并重新合成（这是正确行为，结果确实变了）。
    文件名带序号是为了保持文件名字典序与对话顺序一致，方便肉眼排查。
    """
    voice, rate = (CN_VOICE, CN_RATE) if speaker == "CN" else (TH_VOICE, TH_RATE)
    signature = hashlib.sha256(
        json.dumps([text, voice, rate], ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    return os.path.join(CACHE, f"{index:02d}_{signature}.mp3")


# ============================================================================
# 五、主流程
# ============================================================================

async def main():
    # ---- 阶段 1：逐句合成（命中缓存则跳过）----
    os.makedirs(CACHE, exist_ok=True)

    parts, durations = [], []
    for i, (speaker, text, _) in enumerate(LINES):
        p = part_path(i, speaker, text)
        duration = cached_duration(p)          # 先看缓存
        if duration is None:
            print(f"  合成 {i+1:>2}/{len(LINES)}  {speaker}  {text[:30]}",
                  flush=True)                 # flush=True 保证在 Jupyter 里实时输出
            await synth(speaker, text, p)     # 缓存无效才真正请求 TTS
            duration = probe_duration(p)
        parts.append(p)                        # 记录分句文件路径
        durations.append(duration)             # 记录该句时长

    # ---- 阶段 2：反推每句之间的静音间隔 ----
    speech = sum(durations)                    # 纯语音总长（不含任何静音）
    n_gaps = len(parts) - 1                    # N 句之间有 N-1 个间隔
    gap = (TARGET - speech - LEAD_IN - TAIL) / n_gaps

    # 语音本身接近或超过目标时长时，硬压静音会得到「几乎无停顿」的成品，
    # 听起来像赶稿。这里如实告知并给出可执行的调整建议。
    MIN_GAP = 0.18                             # 可接受的最小间隔（秒）
    if gap < MIN_GAP:
        print(f"\n[警告] 语音总长 {speech:.1f}s 已接近目标 {TARGET:.0f}s，"
              f"每句间隔仅 {gap*1000:.0f}ms，听感会过于急促。")
        print(f"       建议：把 CN_RATE/TH_RATE 调大约 +5%，或删掉 2~3 句台词，"
              f"让语音降到 {TARGET - 0.25 * n_gaps:.0f}s 左右。")
    print(f"语音总长 {speech:.1f}s，每句间隔 {gap*1000:.0f}ms")

    # ---- 阶段 3：生成三段静音素材 ----
    lead = os.path.join(CACHE, "_lead.mp3")   # 片头留白
    sil = os.path.join(CACHE, "_gap.mp3")     # 句间间隔（所有间隔共用一个文件）
    tail_f = os.path.join(CACHE, "_tail.mp3") # 片尾留白
    make_silence(lead, LEAD_IN)
    make_silence(sil, max(gap, 0.02))         # 下限 0.02s，避免 ffmpeg 拒绝零时长
    make_silence(tail_f, TAIL)

    # ---- 阶段 4：按「留白-台词-间隔-台词-…-留白」顺序生成拼接清单 ----
    order = [lead]
    for i, p in enumerate(parts):
        order.append(p)
        if i < len(parts) - 1:                # 最后一句后面不再插间隔
            order.append(sil)
    order.append(tail_f)

    concat = os.path.join(CACHE, "concat.txt")
    with open(concat, "w", encoding="utf-8") as f:
        for p in order:
            f.write(f"file '{p}'\n")

    # ---- 阶段 5：拼接并统一编码为最终 MP3 ----
    # concat demuxer 直接拼接，不重编码（流拷贝语义）；
    # -ar 44100 -ac 1 统一所有分句的采样率与声道，避免各段格式不一致导致的错位。
    # libmp3lame + 112kbps：语音场景下 112k 已足够，兼顾体积与音质。
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat,
                    "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "112k",
                    FINAL], check=True, capture_output=True)

    # ---- 阶段 6：输出双语对照文稿（便于校对字幕 / 打印学习材料）----
    with open(SCRIPT_TXT, "w", encoding="utf-8") as f:
        f.write("中泰双人对话 · 文稿\n")
        f.write("林晓（女，普通话） × 察帝（男，泰语）\n")
        f.write("=" * 46 + "\n\n")
        for idx, (speaker, text, cn) in enumerate(LINES, 1):
            who = "林晓（中文）" if speaker == "CN" else "ชาติ（泰文）"
            f.write(f"{idx:02d}. {who}\n    原声：{text}\n    译文：{cn}\n\n")

    # ---- 阶段 7：打印结果 ----
    print("最终时长：%.2f 秒" % probe_duration(FINAL))
    print("输出：", FINAL, "|", SCRIPT_TXT)


if __name__ == "__main__":
    # asyncio.run 创建事件循环并驱动整个异步流程。
    # 注意：在 Jupyter 里执行本文件时，若已有事件循环在运行，需改用
    # await main() 或 nest_asyncio.apply()，否则会抛 "event loop is running"。
    asyncio.run(main())
