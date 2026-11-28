# Agent任务目标：回答关于“华为最新手机”的问题
# - Agent模式：ReAct
# - 需要工具：搜索(选用SerpApi，需要前往https://serpapi.com/注册账号，获取API Key)，并将其添加到我们项目根目录下的 .env 文件中

import re
import sys
from pathlib import Path

# 当前文件所在目录 → 再取 parent 得到"同级目录"的父级
PARENT_DIR = Path(__file__).resolve().parent.parent
if str(PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(PARENT_DIR))

from LLM.BasicLLM import BasicLLM
from tools import ToolExecutor, search

# ReAct Agent 提示词模板
REACT_PROMPT_TEMPLATE = """
请注意，你是一个有能力调用外部工具的智能助手。

可用工具如下:
{tools}

请严格按照以下格式进行回应:

Thought: 你的思考过程，用于分析问题、拆解任务和规划下一步行动。
Action: 你决定采取的行动，必须是以下格式之一:
- `{{tool_name}}[{{tool_input}}]`:调用一个可用工具。
- `Finish[最终答案]`:当你认为已经获得最终答案时。
- 当你收集到足够的信息，能够回答用户的最终问题时，你必须在Action:字段后使用 Finish[最终答案] 来输出最终答案。

现在，请开始解决以下问题:
Question: {question}
History: {history}
"""

class ReActAgent:
    """
    ReAct Agent 类，负责根据用户问题调用工具并生成最终答案。
    """

    def __init__(self, llm_client: BasicLLM, tool_executor: ToolExecutor, max_steps: int = 5):
        """
        初始化 ReAct Agent。

        Args:
            llm_client: 大语言模型客户端。
            tool_executor: 工具执行器。
            max_steps: 最大推理步骤数。
        """
        self.llm_client = llm_client
        self.tool_executor = tool_executor
        self.max_steps = max_steps
        self.history = []

    def run(self, question: str) -> str:
        """
        运行 ReAct Agent，根据用户问题调用工具并生成最终答案。

        Args:
            question: 用户的问题。

        Returns:
            最终答案。
        """
        print(f"开始处理问题: {question}")
        print("*" * 50)
        self.history = []
        current_step = 0
        while current_step < self.max_steps:
            current_step += 1
            print(f"当前步骤: {current_step}")

            # 1. 格式化提示词
            tools_desc = self.tool_executor.getAvailableTools()
            history_str = "\n".join(self.history)
            prompt = REACT_PROMPT_TEMPLATE.format(
                tools=tools_desc,
                question=question,
                history=history_str
            )

            # 2. 调用大语言模型
            messages = [{"role": "user", "content": prompt}]
            response_text = self.llm_client.think(messages=messages)

            if not response_text:
                print("大语言模型未返回有效响应。")
                break

            thought, action = self._parse_output(response_text)
            if thought:
                print(f"思考过程: {thought}")

            if not action:
                print("未解析到有效动作。")
                break

            if action.startswith("Finish"):
                # 解析最终答案
                final_answer = self._parse_action_input(action)
                print(f"最终答案: {final_answer}")
                return final_answer

            tool_name, tool_input = self._parse_action(action)
            if not tool_name or not tool_input:
                self.history.append("Observation: 未解析到有效工具。")
                continue

            print(f"执行工具: {tool_name}, 输入: {tool_input}")
            tool_function = self.tool_executor.getTool(tool_name)
            observation = tool_function(tool_input) if tool_function else "工具未找到。"

            print(f"工具执行结果: {observation}")
            self.history.append(f"Action: {action}")
            self.history.append(f"Observation: {observation}")

        print("已达到最大步骤数。")
        return None

    def _parse_output(self, text: str):
        """
        解析大语言模型输出中的 Thought 和 Action。

        Args:
            text: 大语言模型的原始输出。

        Returns:
            包含 thought 和 action 的字典。
        """
        # Thought: 匹配 Thought 部分，直到遇到 Action 或文本结束
        thought_match = re.search(r"Thought:\s*(.*?)(?=\nAction:|$)", text, re.DOTALL)
        # Action: 匹配 Action 部分，直到文本结束
        action_match = re.search(r"Action:\s*(.*?)\s*$", text, re.DOTALL)
        # 提取匹配内容，未匹配时返回 None
        thought = thought_match.group(1).strip() if thought_match else None
        # 提取 Action 内容，未匹配时返回 None 
        action = action_match.group(1).strip() if action_match else None
        # 返回解析结果, 包含 thought 和 action, 未匹配时返回 None, 返回格式为元组 (thought, action)
        return thought, action

    def _parse_action(self, action_text: str):
        """
        解析 Action 文本中的工具名称和输入。

        Args:
            action_text: Action 文本。

        Returns:
            包含 tool_name 和 tool_input 的字典。
        """
        # 匹配规则: 工具名称由字母、数字或下划线组成，输入内容位于方括号中
        match = re.match(r"(\w+)\[(.*)\]$", action_text, re.DOTALL)
        # 返回解析结果, 包含 tool_name 和 tool_input, 未匹配时返回 (None, None)
        return (match.group(1), match.group(2)) if match else (None, None)
        
    def _parse_action_input(self, action_text: str):
        """
        解析 Action 文本中的输入内容。

        Args:
            action_text: Action 文本。

        Returns:
            输入内容字符串，未匹配时返回 None。
        """
        # 匹配规则: 工具名称由字母、数字或下划线组成，输入内容位于方括号中
        match = re.match(r"(\w+)\[(.*)\]$", action_text, re.DOTALL)
        # 返回解析结果, 包含输入内容, 未匹配时返回空字符串
        return match.group(1) if match else ""

if __name__ == "__main__":
    # 初始化大语言模型和工具执行器
    llm = BasicLLM()
    # 注册搜索工具
    tool_executor = ToolExecutor()
    # 定义搜索工具的描述
    search_desc = "一个网页搜索引擎。当你需要回答关于时事、事实以及在你的知识库中找不到的信息时，应使用此工具。"
    # 注册搜索工具到工具执行器
    tool_executor.registerTool("search", search_desc, search)
    # 初始化 ReAct 代理
    agent = ReActAgent(llm_client=llm, tool_executor=tool_executor)
    # 定义问题
    question = "华为最新的手机是哪一款？它的主要卖点是什么？"
    # 运行 ReAct 代理
    agent.run(question)