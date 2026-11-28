---
id: "stock-monitor"
name: "页面库存监控"
description: "轮询示例商品页面的库存状态，变化时触发桌面、声音或可选邮件通知。"
tags: ["监控", "库存", "通知"]
entry: "monitor_chatgpt_plus.py"
command: "python3 monitor_chatgpt_plus.py"
---

> [工具总览](../../TOOLS.md) · [HTML 导航](../../tools.html) · [脚本入口](monitor_chatgpt_plus.py)

# 页面库存监控

轮询示例商品页面的库存状态，变化时触发桌面、声音或可选邮件通知。

## 环境与依赖

Python 3（AgentModes 建议 Python 3.10+）。python3 -m pip install requests beautifulsoup4；Windows 桌面通知可选 win10toast。

## 配置、输入与输出

运行前检查源码中的 TARGET_URL、CHECK_INTERVAL 和 EMAIL_* 配置。持续运行，Ctrl+C 停止；会访问网页并可能发出通知，开启邮件选项后会发送邮件。仅为页面状态监控示例，网页结构变化可能影响判断。本次整理不启动监控。

## 从项目根目录运行

```bash
cd "monitor/monitor_chatgpt_plus"
python3 monitor_chatgpt_plus.py
```

