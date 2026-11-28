import os
from pathlib import Path

from dotenv import load_dotenv
import requests
 
# 步骤 1: 获取飞书开发者权限
'''
你需要在飞书开发者平台注册应用并获取相应的App ID和App Secret。
1. 访问 飞书开发者平台。
2. 注册并创建你的应用。
3. 获取App ID和App Secret。
'''

# 步骤 2: 获取访问令牌
'''
使用App ID和App Secret获取访问令牌（access token）。
'''
def get_access_token(app_id, app_secret):
    url = "https://open.feishu.cn/open-apis/auth/v3/app_access_token/internal/"
    payload = {
        "app_id": app_id,
        "app_secret": app_secret
    }
    response = requests.post(url, data=payload)
    data = response.json()
    if data.get('code') == 0:
        return data['app_access_token']
    else:
        raise Exception("Failed to get access token")
    

# 步骤 3: 使用访问令牌访问云文档
'''
一旦你有了访问令牌，就可以使用它来访问云文档了。例如，获取一个文档的详情：
'''
def get_doc_info(access_token, doc_token):
    # url = f"https://open.feishu.cn/open-apis/doc/v1/tokens/{doc_token}"
    url = f"https://open.feishu.cn/open-apis/docs/v1/content?content_type=markdown&doc_token={doc_token}&doc_type=docx&lang=zh"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": f"application/json; charset=utf-8"
    }
    response = requests.get(url, headers=headers)
    return response.json()

# 使用示例
load_dotenv(Path(__file__).resolve().with_name(".env"))
app_id = os.environ["FEISHU_APP_ID"]
app_secret = os.environ["FEISHU_APP_SECRET"]
doc_token = os.environ["FEISHU_DOC_TOKEN"]

try:
    access_token = get_access_token(app_id, app_secret)
    doc_info = get_doc_info(access_token, doc_token)
    print('success')
    print('-'*20)
    print(doc_info)
except Exception as e:
    print('error')
    print('-'*20)
    print(e)
