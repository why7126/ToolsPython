# 环境配置

安装依赖：

```bash
python3 -m pip install firecrawl-py python-dotenv pydantic
```

在本目录将 `.env.example` 复制为 `.env` 并填写 `FIRECRAWL_API_KEY`。crawl、scrape、scrape_json_mode、scrape_without_schema 和 search 会自动读取此文件。get_crawl_status 从进程环境读取同名变量。
