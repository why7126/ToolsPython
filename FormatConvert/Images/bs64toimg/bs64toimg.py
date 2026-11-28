import base64
import os

def base64_to_image(base64_str, output_path):
    """将base64字符串转换为图片文件
    
    Args:
        base64_str (str): base64编码的字符串
        output_path (str): 输出图片的路径
    """
    try:
        # 如果base64字符串包含前缀（如'data:image/jpeg;base64,'），需要去除
        if ';base64,' in base64_str:
            base64_str = base64_str.split(';base64,')[1]
        
        # 解码base64字符串
        image_data = base64.b64decode(base64_str)
        
        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        # 写入图片文件
        with open(output_path, 'wb') as f:
            f.write(image_data)
            
        print(f'图片已保存到: {output_path}')
        
    except Exception as e:
        print(f'转换失败: {str(e)}')

# 使用示例
if __name__ == '__main__':
    # 这里放入你的base64字符串
    base64_str = 'iVBORw0KGgoAAAANSUhEUgAABAAAAAQACAIAAADwf7zUAAAz52NhQlgAADPnanVtYgAAAB5qdW1kYzJwYQARABCAAACqADibcQNjMnBhAAAAM8FqdW1iAAAAR2p1bWRjMm1hABEAEIAAAKoAOJtxA3Vybjp1dWlkOjBiNTY5ODEwLTMyMjgtNGUyMC1hZGQ2LWNkZmUyZmFhNDMwZQAAAAe3anVtYgAAAClqdW1kYzJhcwARABCAAACqADibcQNjMnBhLmFzc2VydGlvbnMAAAAGgWp1bWIAAABBanVtZGNib3IAEQAQgAAAqgA4m3ETYzJwYS5oYXNoLmJveGVzAAAAABhjMnNoue2'
    output_path = 'output.jpg'  # 可以根据实际图片格式修改扩展名
    
    base64_to_image(base64_str, output_path)