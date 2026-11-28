#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
notion_client.py —— Notion 数据库读写
======================================

三件事：
    1. read_schema()   : 读取目标库的真实列结构（列名 → 列类型 → 可选项）。
    2. find_existing() : 查重。先按标题精确查，再按"包含"查，最后拉全量做归一化比对，
                         同时支持用 GitHub 地址二次命中。
    3. create_page()   : 按列类型把 canonical 字段转换成 Notion 属性，创建页面并写入正文块。

容错重点：
    - 库没授权给集成时接口返回 404，这里会翻译成人话提示（去点「连接」）。
    - 库里没有的列直接跳过并记录，不抛异常。
    - select / multi_select 选项名有 100 字符上限，超长自动截断。
    - rich_text 单个 text 对象 2000 字符上限，自动分片。
"""

from __future__ import annotations

import re

import requests

from .config import Settings
from .fields import (
    FIELD_SPECS,
    as_list,
    as_text,
    is_placeholder,
    match_canonical,
    match_option,
)

NOTION_API = "https://api.notion.com/v1"
RICH_TEXT_LIMIT = 2000        # 单个 text 对象字符上限
OPTION_NAME_LIMIT = 100       # select / multi_select 选项名上限
BLOCKS_PER_REQUEST = 100      # 单次请求最多写入的 block 数


class NotionError(RuntimeError):
    pass


def _chunks(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def _split_text(text: str) -> list[str]:
    if not text:
        return [""]
    return [text[i:i + RICH_TEXT_LIMIT] for i in range(0, len(text), RICH_TEXT_LIMIT)]


def _rich_text(text: str) -> list[dict]:
    return [{"type": "text", "text": {"content": c}} for c in _split_text(text)]


class NotionClient:
    def __init__(self, settings: Settings):
        self.s = settings
        self.token = settings.notion_token
        self.database_id = settings.notion_database_id
        self.version = settings.notion_version
        self._schema: dict | None = None
        self._data_source_id: str | None = None

    # ------------------------------------------------------------------
    # HTTP 基础设施
    # ------------------------------------------------------------------

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": self.version,
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs) -> dict:
        url = f"{NOTION_API}{path}"
        try:
            resp = requests.request(
                method, url, headers=self._headers(),
                timeout=self.s.request_timeout, **kwargs
            )
        except requests.RequestException as e:
            raise NotionError(f"网络请求失败：{method} {path} -> {e}") from e

        if resp.status_code >= 400:
            raise NotionError(self._explain(resp, path))
        try:
            return resp.json()
        except ValueError:
            raise NotionError(f"Notion 返回了非 JSON 内容：{resp.text[:300]}")

    @staticmethod
    def _explain(resp: requests.Response, path: str) -> str:
        code = ""
        message = resp.text[:400]
        try:
            body = resp.json()
            code = body.get("code", "")
            message = body.get("message", message)
        except ValueError:
            pass

        hint = ""
        if resp.status_code == 404 or code == "object_not_found":
            hint = (
                "\n\n👉 大概率是「数据库没有授权给这个集成」。请打开该 Notion 数据库页面，"
                "点右上角「···」→「连接 / Connections」→ 添加对应集成（本机现有集成为 zhizunbao），"
                "然后再重跑。"
            )
        elif resp.status_code == 401:
            hint = "\n\n👉 NOTION_TOKEN 无效或已过期，请在 .env 里更换。"
        elif resp.status_code == 400 and "property" in message.lower():
            hint = "\n\n👉 某个列的类型与写入值不匹配，可用 `--show-schema` 查看真实列结构。"
        return f"Notion API 出错（HTTP {resp.status_code}, {code}）\n{path}\n{message}{hint}"

    # ------------------------------------------------------------------
    # 1. 读取库结构
    # ------------------------------------------------------------------

    def read_schema(self, force: bool = False) -> dict:
        """
        读取数据库结构。返回统一形态：
            {"title": 库名, "id": 库ID, "properties": {列名: {"type":..., "options":[...]}}}
        兼容 2022-06-28 的 databases 接口与 2025-09-03 的 data_sources 接口。
        """
        if self._schema and not force:
            return self._schema

        raw = self._request("GET", f"/databases/{self.database_id}")

        # 新版 API：数据库下挂多个 data source，取第一个作为写入目标
        if raw.get("data_sources"):
            ds_id = raw["data_sources"][0]["id"]
            self._data_source_id = ds_id
            raw_ds = self._request("GET", f"/data_sources/{ds_id}")
            title = "".join(t.get("plain_text", "") for t in (raw.get("title") or []))
            props_raw = raw_ds.get("properties", {})
        else:
            title = "".join(t.get("plain_text", "") for t in (raw.get("title") or []))
            props_raw = raw.get("properties", {})

        props: dict[str, dict] = {}
        for name, conf in props_raw.items():
            ptype = conf.get("type")
            options: list[str] = []
            if ptype in ("select", "multi_select", "status"):
                options = [o["name"] for o in conf.get(ptype, {}).get("options", [])]
            props[name] = {"type": ptype, "options": options, "id": conf.get("id")}

        self._schema = {"title": title, "id": self.database_id, "properties": props}
        return self._schema

    def property_map(self) -> dict[str, str]:
        """canonical key -> 实际列名（只包含库里真实存在且能识别的列）。"""
        schema = self.read_schema()
        mapping: dict[str, str] = {}
        for prop_name in schema["properties"]:
            key = match_canonical(prop_name)
            if key and key not in mapping:
                mapping[key] = prop_name
        return mapping

    def title_property(self) -> str:
        schema = self.read_schema()
        for name, conf in schema["properties"].items():
            if conf["type"] == "title":
                return name
        raise NotionError("目标数据库里没有 title 类型的列，无法创建记录。")

    def describe_schema(self) -> str:
        schema = self.read_schema()
        lines = [f"数据库：{schema['title']}  ({schema['id']})", "-" * 66]
        for name, conf in schema["properties"].items():
            key = match_canonical(name)
            mark = f"  ->  {key}" if key else "  ->  (未识别，将忽略)"
            opt = f"  可选项：{conf['options']}" if conf["options"] else ""
            lines.append(f"{name:<16} {conf['type']:<14}{opt}{mark}")
        mapped = set(self.property_map())
        missing = [f["label"] for f in FIELD_SPECS
                   if f["key"] not in mapped and not f.get("optional")]
        if missing:
            lines.append("-" * 66)
            lines.append(f"⚠️ 以下字段在库中没有对应列，将只写入 md/json：{ '、'.join(missing) }")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 2. 查重
    # ------------------------------------------------------------------

    @staticmethod
    def _norm_name(s: str) -> str:
        return re.sub(r"[\s\-_.·]+", "", (s or "").strip().lower())

    @staticmethod
    def _page_title(page: dict, title_prop: str) -> str:
        prop = (page.get("properties") or {}).get(title_prop) or {}
        if prop.get("type") == "title":
            return "".join(t.get("plain_text", "") for t in prop.get("title", []))
        return ""

    def _query(self, payload: dict) -> list[dict]:
        results: list[dict] = []
        cursor = None
        while True:
            body = dict(payload)
            if cursor:
                body["start_cursor"] = cursor
            data = self._request("POST", f"/databases/{self.database_id}/query", json=body)
            results.extend(data.get("results", []))
            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")
        return results

    def find_existing(self, tool_name: str, github_url: str = "", scan_limit: int = 500) -> dict | None:
        """
        查重。命中返回页面对象，否则返回 None。

        先做一次 preflight（读库结构），这样"没有权限/库不存在"会直接抛 NotionError，
        而不是被误判成"库里没有这条记录"——后者会导致后续写入时才炸。

        三级策略（任一命中即返回，并带上命中原因）：
            1) 标题 equals
            2) 标题 contains + 归一化比对（容忍 "Notion" vs "notion" vs "Notion AI"）
            3) GitHub 地址列 equals
        """
        # preflight：无权限时在这里就抛出友好错误
        self.read_schema()

        if not tool_name and not github_url:
            return None

        title_prop = self.title_property()
        target = self._norm_name(tool_name)

        # --- 1) 精确查 ---
        if tool_name:
            try:
                pages = self._query({
                    "filter": {"property": title_prop, "title": {"equals": tool_name}},
                    "page_size": 100,
                })
                for p in pages:
                    if self._norm_name(self._page_title(p, title_prop)) == target:
                        return self._mark(p, "标题精确命中")
            except NotionError:
                pass

            # --- 2) 包含查（应对"库里的名字带了后缀"这类情况）---
            for token in filter(None, [tool_name, tool_name.split()[0]]):
                try:
                    pages = self._query({
                        "filter": {"property": title_prop, "title": {"contains": token[:80]}},
                        "page_size": 50,
                    })
                except NotionError:
                    break
                for p in pages:
                    stored = self._norm_name(self._page_title(p, title_prop))
                    if stored == target:
                        return self._mark(p, "标题归一化命中")
                    # 长度接近且互相包含，视为同一工具（如 "Cursor" / "Cursor IDE"）
                    if stored and target and (
                        (stored in target or target in stored)
                        and abs(len(stored) - len(target)) <= 6
                    ):
                        return self._mark(p, f"标题近似命中（库中为「{self._page_title(p, title_prop)}」）")

        # --- 3) GitHub 地址命中 ---
        if github_url:
            gh_prop = self.property_map().get("github_url")
            if gh_prop:
                try:
                    pages = self._query({
                        "filter": {"property": gh_prop, "url": {"equals": github_url}},
                        "page_size": 10,
                    })
                    if pages:
                        return self._mark(pages[0], "GitHub 地址命中")
                except NotionError:
                    pass

        # --- 4) 兜底：拉一部分页面做归一化比对 ---
        if target:
            try:
                pages = self._query({"page_size": 100})
                pages = pages[:scan_limit]
                for p in pages:
                    if self._norm_name(self._page_title(p, title_prop)) == target:
                        return self._mark(p, "全量扫描命中")
            except NotionError:
                pass

        return None

    @staticmethod
    def _mark(page: dict, reason: str) -> dict:
        page["_match_reason"] = reason
        return page

    # ------------------------------------------------------------------
    # 3. 写入
    # ------------------------------------------------------------------

    @staticmethod
    def _to_option_name(text: str) -> str:
        """select / multi_select 选项名：去换行、去逗号、限长。"""
        s = re.sub(r"[\s,]+", " ", str(text)).strip()
        s = s.replace(",", " ")
        return s[:OPTION_NAME_LIMIT]

    @classmethod
    def _coerce_option(cls, value, options: list[str]) -> str | None:
        """
        select 列的取值对齐。

        库里的 select 列都是封闭枚举（如「是否开源」只有 是/否），
        所以对齐不上时**返回 None（宁可不写）**，而不是硬塞一个新选项进去把库搞脏。
        列本身没定义任何选项时视为开放枚举，直接用原值。
        """
        if not options:
            name = cls._to_option_name(value)
            return name or None
        return match_option(value, options)

    @classmethod
    def _value_for(cls, ptype: str, value, options: list[str] | None = None):
        """按 Notion 列类型把 Python 值转成 API 结构；不支持/无法对齐的类型返回 None。"""
        options = options or []

        if ptype == "title":
            return {"title": _rich_text(as_text(value))}

        if ptype == "rich_text":
            return {"rich_text": _rich_text(as_text(value))}

        if ptype == "select":
            name = cls._coerce_option(value, options)
            return {"select": {"name": name}} if name else None

        if ptype == "status":
            name = cls._coerce_option(value, options)
            return {"status": {"name": name}} if name else None

        if ptype == "multi_select":
            names: list[str] = []
            for v in as_list(value):
                # 优先对齐到库里已有的选项；对不上就按原值写入（Notion 会自动建新选项），
                # 因为分类/标签这类列本来就需要随收录内容不断扩展。
                hit = match_option(v, options) if options else None
                n = hit or cls._to_option_name(v)
                if n and n not in names:
                    names.append(n)
            return {"multi_select": [{"name": n} for n in names]}

        if ptype == "number":
            # 支持 "90402"、"约 9.0 万"、"1.2k"、"3 亿" 这些写法。
            # 取第一个数字 token —— 所以 format_stars 把精确值放在字符串最前面。
            text = as_text(value).replace(",", "").replace("，", "")
            m = re.search(r"(\d+(?:\.\d+)?)\s*([万亿wWkKmM]?)", text)
            if not m:
                return None
            num = float(m.group(1))
            unit = m.group(2).lower()
            if unit in ("万", "w"):
                num *= 10_000
            elif unit == "亿":
                num *= 100_000_000
            elif unit == "k":
                num *= 1_000
            elif unit == "m":
                num *= 1_000_000
            return {"number": num}

        if ptype == "checkbox":
            text = as_text(value).lower()
            return {"checkbox": text in ("是", "true", "1", "yes", "y", "开源", "支持")}

        if ptype == "url":
            url = as_text(value)
            if not re.match(r"^https?://", url):
                return None
            return {"url": url}

        if ptype == "date":
            text = as_text(value)
            m = re.search(r"\d{4}-\d{2}-\d{2}", text)
            return {"date": {"start": m.group(0)}} if m else None

        if ptype == "email":
            return {"email": as_text(value)}

        if ptype == "phone_number":
            return {"phone_number": as_text(value)}

        # people / relation / files / formula / rollup / created_* 等：不自动写
        return None

    def build_properties(self, tool: dict) -> tuple[dict, list[str]]:
        """canonical tool dict -> Notion properties payload。返回 (payload, 跳过说明)。"""
        schema = self.read_schema()
        mapping = self.property_map()
        title_prop = self.title_property()
        skipped: list[str] = []

        # 注意：title 类型的属性值是 {"title": [...]} 而不是裸的 [...]。
        # 写成裸列表时 Notion 会回一个把字段名指错人的 validation_error（它会把
        # 报错推到相邻的 rich_text 列上），排查起来很费劲，别踩这个坑。
        payload: dict = {title_prop: {"title": _rich_text(as_text(tool.get("tool_name")))}}

        for spec in FIELD_SPECS:
            key = spec["key"]
            if key == "tool_name":
                continue
            prop_name = mapping.get(key)
            if not prop_name:
                if not spec.get("optional"):
                    skipped.append(f"{spec['label']}（库中无对应列）")
                continue

            conf = schema["properties"][prop_name]
            ptype, options = conf["type"], conf["options"]
            value = tool.get(key)

            if spec["kind"] == "list":
                cleaned = as_list(value)
                if not cleaned:
                    continue
                # 列若是纯文本，就把列表拼成一行；否则按列类型（multi_select 等）写
                write_value = "、".join(cleaned) if ptype == "rich_text" else cleaned
                converted = self._value_for(ptype, write_value, options)
            else:
                if is_placeholder(value) and spec["kind"] != "checkbox":
                    continue
                converted = self._value_for(ptype, value, options)

            if converted is None:
                if ptype in ("select", "status") and options:
                    skipped.append(
                        f"{spec['label']}（取值「{as_text(value)}」不在该列可选项中，已跳过）"
                    )
                elif ptype not in ("select", "status", "multi_select", "rich_text",
                                   "title", "number", "url", "date", "checkbox"):
                    skipped.append(f"{spec['label']}（列类型 {ptype} 不支持自动写入）")
                else:
                    skipped.append(f"{spec['label']}（值无法转换为 {ptype}：{as_text(value)[:40]}）")
                continue

            payload[prop_name] = converted

        return payload, skipped

    def create_page(self, tool: dict, blocks: list[dict] | None = None) -> dict:
        """创建一条记录，并把正文块分批写入。返回页面对象。"""
        properties, skipped = self.build_properties(tool)
        blocks = blocks or []

        parent = {"database_id": self.database_id}
        if self._data_source_id:
            parent = {"type": "data_source_id", "data_source_id": self._data_source_id}

        page = self._request("POST", "/pages", json={
            "parent": parent,
            "properties": properties,
            "children": blocks[:BLOCKS_PER_REQUEST],
        })
        page_id = page["id"]

        for batch in _chunks(blocks[BLOCKS_PER_REQUEST:], BLOCKS_PER_REQUEST):
            self._request("PATCH", f"/blocks/{page_id}/children", json={"children": batch})

        page["_skipped_fields"] = skipped
        return page

    # ------------------------------------------------------------------
    # 便捷方法
    # ------------------------------------------------------------------

    def ping(self) -> dict:
        """自检：token 是否有效、库是否可读。"""
        me = self._request("GET", "/users/me")
        schema = self.read_schema(force=True)
        return {
            "bot": me.get("name"),
            "workspace": (me.get("bot") or {}).get("workspace_name"),
            "database": schema["title"],
            "database_id": schema["id"],
            "columns": len(schema["properties"]),
        }
