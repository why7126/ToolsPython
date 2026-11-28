# Used to check the status of a crawl job and get its result.

import os
from firecrawl import Firecrawl

firecrawl = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])

# status = firecrawl.get_crawl_status("<crawl-id>")
status = firecrawl.get_crawl_status("709c9194-913b-4447-979d-849d947631c1")
print(status)