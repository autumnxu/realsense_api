# 结果封装：正常响应
class Success:
    def __init__(self, data=None, msg="success"):
        self.code = 200
        self.msg = msg
        self.data = data


# 结果封装：异常响应
class Error:
    def __init__(self, msg="error"):
        self.code = 500
        self.msg = msg
