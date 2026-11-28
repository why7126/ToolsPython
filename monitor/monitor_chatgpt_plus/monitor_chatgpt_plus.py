#!/usr/bin/env python3
"""
监控 codexcn.com ChatGPT Plus 账号库存状态
当状态不是【已售罄】时发送系统通知 + 声音提醒

依赖安装：
    pip install requests beautifulsoup4

可选（邮件通知）：
    无需额外安装，使用 Python 内置 smtplib

运行：
    python monitor_chatgpt_plus.py
"""

import time
import smtplib
import subprocess
import platform
import sys
from email.mime.text import MIMEText
from datetime import datetime

import requests
from bs4 import BeautifulSoup

# ============================================================
# ✏️  配置区（按需修改）
# ============================================================

TARGET_URL = "https://codexcn.com/"

# 检查间隔（秒），建议不低于 60，避免被封 IP
CHECK_INTERVAL = 600

# 售罄关键词（页面显示此文字 = 无货，其他情况 = 有货）
SOLD_OUT_KEYWORD = "已售罄"

# ---------- 邮件通知（可选，不填则只弹桌面通知）----------
EMAIL_ENABLE   = False          # 改为 True 开启
EMAIL_SMTP     = "smtp.gmail.com"
EMAIL_PORT     = 587
EMAIL_USER     = "your_email@gmail.com"
EMAIL_PASS     = "your_app_password"   # Gmail 用"应用专用密码"
EMAIL_TO       = "your_email@gmail.com"

# ============================================================

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def fetch_page() -> str | None:
    """抓取页面 HTML，失败返回 None"""
    try:
        resp = requests.get(TARGET_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        print(f"[{now()}] ⚠️  请求失败: {e}")
        return None


def check_stock(html: str) -> tuple[bool, str]:
    """
    返回 (in_stock, button_text)
    in_stock=True 表示有货
    """
    soup = BeautifulSoup(html, "html.parser")

    # 优先找按钮文字（常见标签：button / a / div）
    for tag in soup.find_all(["button", "a", "div", "span"]):
        text = tag.get_text(strip=True)
        if SOLD_OUT_KEYWORD in text:
            return False, text
        # 有货时按钮通常显示"立即购买"/"购买"/"buy"等
        if any(kw in text for kw in ["立即购买", "购买", "Buy Now", "Add to Cart", "加入购物车"]):
            return True, text

    # 兜底：搜索全文
    if SOLD_OUT_KEYWORD in soup.get_text():
        return False, SOLD_OUT_KEYWORD
    return True, "未找到售罄标志（可能有货）"


def desktop_notify(title: str, message: str):
    """跨平台桌面通知"""
    os_name = platform.system()
    try:
        if os_name == "Darwin":   # macOS
            script = f'display notification "{message}" with title "{title}" sound name "Glass"'
            subprocess.run(["osascript", "-e", script])
        elif os_name == "Linux":
            subprocess.run(["notify-send", title, message])
        elif os_name == "Windows":
            # 需要 win10toast: pip install win10toast
            from win10toast import ToastNotifier
            ToastNotifier().show_toast(title, message, duration=10)
    except Exception as e:
        print(f"桌面通知失败: {e}")


def beep():
    """发出提示音"""
    os_name = platform.system()
    try:
        if os_name == "Darwin":
            subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"])
        elif os_name == "Linux":
            subprocess.run(["paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"])
        elif os_name == "Windows":
            import winsound
            for _ in range(5):
                winsound.Beep(1000, 500)
    except Exception:
        print("\a")   # 终端 bell


def send_email(subject: str, body: str):
    """发送邮件通知"""
    if not EMAIL_ENABLE:
        return
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"]    = EMAIL_USER
        msg["To"]      = EMAIL_TO
        with smtplib.SMTP(EMAIL_SMTP, EMAIL_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(EMAIL_USER, EMAIL_PASS)
            server.sendmail(EMAIL_USER, [EMAIL_TO], msg.as_string())
        print(f"[{now()}] 📧 邮件已发送至 {EMAIL_TO}")
    except Exception as e:
        print(f"[{now()}] 邮件发送失败: {e}")


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def main():
    print(f"🚀 开始监控: {TARGET_URL}")
    print(f"   检查间隔: {CHECK_INTERVAL} 秒")
    print(f"   邮件通知: {'开启' if EMAIL_ENABLE else '关闭'}")
    print("   按 Ctrl+C 停止\n")

    alerted = False   # 避免重复报警

    while True:
        html = fetch_page()
        if html:
            in_stock, btn_text = check_stock(html)
            status = "✅ 有货" if in_stock else "❌ 售罄"
            print(f"[{now()}] {status}")
            # print(f"[{now()}] {status} | 按钮文字: {btn_text}")

            if in_stock and not alerted:
                msg = f"ChatGPT Plus 账号有货了！\n按钮显示: {btn_text}\n链接: {TARGET_URL}"
                print(f"\n{'='*50}")
                print(f"🎉🎉🎉  有货提醒！{msg}")
                print(f"{'='*50}\n")
                desktop_notify("ChatGPT Plus 有货！", msg)
                beep()
                send_email("【有货提醒】ChatGPT Plus 账号", msg)
                alerted = True

            elif not in_stock:
                alerted = False   # 恢复售罄后重置，下次有货再报警

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 监控已停止")
        sys.exit(0)
