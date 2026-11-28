import os
from pathlib import Path

from dotenv import load_dotenv
from firecrawl import Firecrawl


load_dotenv(Path(__file__).resolve().parents[1] / ".env")
firecrawl = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])

results = firecrawl.search(
    query="firecrawl",
    limit=3,
)
print(results)
