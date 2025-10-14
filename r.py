class ResponseUtil:
    """
    一个简单的响应工具类，用于生成统一格式的 JSON 响应。
    """
    def __init__(self):
        pass # Constructor no longer initializes attributes, relies on method calls

    def Success(self, data=None, message="Success", code=200):
        """生成成功响应。"""
        return {"code": code, "message": message, "data": data}

    def Error(self, message="Error", code=500, data=None):
        """生成错误响应，支持返回错误时的附加数据（如失败详情）"""
        return {"code": code, "message": message, "data": data}