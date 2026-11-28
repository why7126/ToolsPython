import os
from openai import OpenAI
from dotenv import load_dotenv
from typing import List, Dict

# 加载环境变量文件
from pathlib import Path
env_path = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(env_path, override=False)
# print(env_path)
load_dotenv(env_path)
# print(os.getenv("LLM_MODEL_ID"))
# print(os.getenv("LLM_API_KEY"))
# print(os.getenv("LLM_BASE_URL"))
# print(os.getenv("LLM_TIMEOUT"))

class BasicLLM:
    """
    封装的基础LLM客户端
    用于调用任何兼容OpenAI API的模型，并默认使用流式响应
    """

    def __init__(self, model: str = None, apiKey: str = None, baseUrl: str = None, timeout: int = None):
        """
        初始化基础LLM客户端

        Args:
            model: 模型ID，未提供时从环境变量读取
            apiKey: API密钥，未提供时从环境变量读取
            baseUrl: API基础URL，未提供时从环境变量读取
            timeout: 请求超时时间（秒）
        """
        self.model = model or os.getenv("LLM_MODEL_ID")
        apiKey = apiKey or os.getenv("LLM_API_KEY")
        baseUrl = baseUrl or os.getenv("LLM_BASE_URL")
        timeout = timeout or int(os.getenv("LLM_TIMEOUT", 60))

        if not all([self.model, apiKey, baseUrl]):
            raise ValueError("模型ID、API密钥和API基础URL不能为空, 请检查环境变量或传入参数")

        self.client = OpenAI(
            api_key=apiKey,
            base_url=baseUrl,
            timeout=timeout,
        )

    def think(self, messages: List[Dict[str, str]], temperature: float = 0) -> str:
        """
        调用LLM模型进行推理

        Args:
            messages: 对话消息列表
            temperature: 采样温度

        Returns:
            模型推理结果
        """
        print(f"调用模型 {self.model} 进行推理，温度设置为 {temperature}")
        print("-" * 50)
        print(f"对话消息: {messages}")
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                stream=True,
            )

            # 收集流式响应中的内容
            # print("开始接收流式响应...")
            reasoning, answer = [], []
            for chunk in response:
                # ChatCompletionChunk(id='chatcmpl-feb1c789-a5ea-9183-97e4-9fe43dedaf9b', choices=[Choice(delta=ChoiceDelta(content='', function_call=None, refusal=None, role='assistant', tool_calls=None, reasoning_content=''), finish_reason=None, index=0, logprobs=None)], created=1794270523, model='deepseek-v4-flash', object='chat.completion.chunk', service_tier=None, system_fingerprint=None, usage=None)
                # print(chunk)
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta

                # 获取当前块的思考过程内容, 如果为空则使用空字符串
                reasoning_content = ""
                if getattr(delta, "reasoning_content", None):
                    reasoning_content = delta.reasoning_content
                answer_content = ""
                if getattr(delta, "content", None):
                    answer_content = delta.content
                if chunk.choices[0].finish_reason:
                    print(f"流式响应结束，原因：{chunk.choices[0].finish_reason}")
                    break

                # print("-" * 20, "流式响应块", "-" * 20)
                # print()
                # print("思考内容：", end="", flush=True)
                # print(reasoning_content, end="", flush=True)
                # print()
                # print("回答内容：", end="", flush=True)
                # print(answer_content, end="", flush=True)
                # print()
                reasoning.append(reasoning_content)
                answer.append(answer_content)
            # print("-" * 50, "流式响应结束", "-" * 50)
            print("思考内容汇总：", "".join(reasoning))
            print("回答内容汇总：", "".join(answer))
            print()
            return "".join(answer)
        except Exception as e:
            print(f"调用模型失败: {e}")
            return None

# 示例用法
if __name__ == "__main__":
    try:
        llmClient = BasicLLM()

        exampleMessage = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Hello, how are you?"},
        ]

        print("开始调用模型进行推理...")
        responseText = llmClient.think(exampleMessage)
        if responseText:
            print("\n\n推理完成")
            print(responseText)
    except ValueError as e:
        print(f"初始化LLM客户端失败: {e}")
