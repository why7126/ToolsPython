import json

# 读取JSON文件
with open('./data/data5.json', 'r') as file:
    data = json.load(file)

# 解析JSON数据
list = data['data']['data']

for item in list:
    print(item['photoPathUrl'])