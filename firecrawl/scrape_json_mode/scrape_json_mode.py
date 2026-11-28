# With JSON mode, you can easily extract structured data from any URL. We support pydantic schemas to make it easier for you too. Here is how you to use it:

import os
from pathlib import Path

from dotenv import load_dotenv
from firecrawl import Firecrawl
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
app = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])

class JsonSchema(BaseModel):
    company_mission: str
    supports_sso: bool
    is_open_source: bool
    is_in_yc: bool

result = app.scrape(
    'https://firecrawl.dev',
    formats=[{
      "type": "json",
      "schema": JsonSchema
    }],
    only_main_content=False,
    timeout=120000
)

print(result)
