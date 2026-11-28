import os
from serpapi import SerpApiClient
from dotenv import load_dotenv
from typing import Dict, Any

# 加载环境变量文件
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
print(env_path)
load_dotenv(env_path)

def search(query: str) -> str:
    """
    一个基于SerpApi的实战网页搜索引擎工具。
    它会智能地解析搜索结果，优先返回直接答案或知识图谱信息。
    """
    print(f"🔍 正在执行 [SerpApi] 网页搜索: {query}")
    try:
        api_key = os.getenv("SERPAPI_API_KEY")
        if not api_key:
            return "错误:SERPAPI_API_KEY 未在 .env 文件中配置。"

        params = {
            "engine": "google",
            "q": query,
            "api_key": api_key,
            "gl": "cn", # 国家代码
            "hl": "zh-CN", # 语言代码
        }

        client = SerpApiClient(params)
        results = client.get_dict()
        print(results)

        # 智能解析：优先寻找最直接的答案
        if "answer_box_list" in results:
            return "\n".join(results["answer_box_list"])
        if "answer_box" in results and "answer" in results["answer_box"]:
            return results["answer_box"]["answer"]

        if "knowledge_graph" in results and "description" in results["knowledge_graph"]:
            return results["knowledge_graph"]["description"]

        if "organic_results" in results and results["organic_results"]:
            # 提取自然搜索结果中的摘要信息
            snippets = [
                f"[{i+1}]{res.get('title', '')}\n{res.get('snippet', '')}"
                for i, res in enumerate(results["organic_results"])
            ]
            if snippets:
                return "\n".join(snippets)

        return f"对不起，没有找到关于 '{query}' 的信息。"
    except Exception as e:
        return f"搜索失败: {e}"
        
class ToolExecutor:
    """
    工具执行器类，负责执行各种工具操作。
    """
    def __init__(self):
        self.tools: Dict[str, Dict[str, Any]] = {}

    def registerTool(self, name: str, description: str, func: callable):
        """
        注册一个工具。
        """
        if name in self.tools:
            print(f"工具 '{name}' 已存在，将被覆盖。")
        self.tools[name] = {
            "description": description,
            "func": func,
        }
        print(f"工具 '{name}' 注册成功。")

    def getTool(self, name: str) -> callable:
        """
        根据名称获取已注册的工具函数。
        """
        tool = self.tools.get(name)
        if not tool:
            raise ValueError(f"工具 '{name}' 未注册。")
        return tool["func"]

    def getAvailableTools(self) -> str:
        """
        获取所有已注册工具的可用列表。
        """
        if not self.tools:
            return "当前没有可用工具。"
        return "\n".join(
            f"{name}: {tool['description']}"
            for name, tool in self.tools.items()
        )

if __name__ == "__main__":
    # 1. 创建工具执行器实例
    toolExecutor = ToolExecutor()

    # 2. 注册搜索工具
    search_description = "一个网页搜索引擎。当你需要回答关于时事、事实以及在你的知识库中找不到的信息时，应使用此工具。"
    toolExecutor.registerTool(
        name="search",
        description=search_description,
        func=search,
    )

    # 3. 获取可用工具列表
    available_tools = toolExecutor.getAvailableTools()
    print(available_tools)

    # 4. 智能体的Action调用，这次我们问一个实时性的问题
    print("\n--- 执行 Action: Search['英伟达最新的GPU型号是什么'] ---")
    tool_name = "search"
    tool_input = "英伟达最新的GPU型号是什么"

    tool_func = toolExecutor.getTool(tool_name)
    if tool_func:
        observation = tool_func(tool_input)
        print("--- Observation ---")
        print(observation)
    else:
        print(f"工具 '{tool_name}' 未找到。")

