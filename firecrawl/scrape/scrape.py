# URL: https://docs.firecrawl.dev/introduction
# To scrape a single URL, use the scrape method. It takes the URL as a parameter and returns the scraped data as a dictionary.

import os
from pathlib import Path

from dotenv import load_dotenv
from firecrawl import Firecrawl


load_dotenv(Path(__file__).resolve().parents[1] / ".env")
firecrawl = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])

# Scrape a website:
# doc = firecrawl.scrape("https://firecrawl.dev", formats=["markdown", "html"])
doc = firecrawl.scrape("https://ai-bot.cn/daily-ai-news", formats=["markdown", "html"])
print(doc)
