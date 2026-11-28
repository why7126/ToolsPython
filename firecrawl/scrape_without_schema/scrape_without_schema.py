# You can now extract without a schema by just passing a prompt to the endpoint. The llm chooses the structure of the data.

import os
from pathlib import Path

from dotenv import load_dotenv
from firecrawl import Firecrawl


load_dotenv(Path(__file__).resolve().parents[1] / ".env")
app = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])

result = app.scrape(
    'https://firecrawl.dev',
    formats=[{
      "type": "json",
      "prompt": "Extract the company mission from the page."
    }],
    only_main_content=False,
    timeout=120000
)

print(result)
