# The crawl feature allows you to automatically discover and extract content from a URL and all of its accessible subpages. With our SDKs, simply call the crawl method—this will submit a crawl job, wait for it to finish, and return the complete results for the entire site.

import os
from pathlib import Path

from dotenv import load_dotenv
from firecrawl import Firecrawl


load_dotenv(Path(__file__).resolve().parents[1] / ".env")
firecrawl = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])

# docs = firecrawl.crawl(url="https://docs.firecrawl.dev", limit=10)
docs = firecrawl.crawl(url="https://ai-bot.cn/daily-ai-news", limit=10)
print(docs.__dict__)
