import os
from dotenv import load_dotenv
from tools import search

# 加载环境变量文件
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
print(env_path)
load_dotenv(env_path)

for q in ["今天北京天气", "Python 是什么", "OpenAI"]:
    print("=" * 60)
    print("Q:", q)
    print(search(q))