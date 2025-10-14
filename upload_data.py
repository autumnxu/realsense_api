import os
import requests
import traceback
from requests_toolbelt.multipart.encoder import MultipartEncoder

class UploadVideoParam:
    """
    视频上传参数类
    """
    def __init__(self, file_path, thId, videoType, perspective):
        """
        初始化上传参数
        
        Args:
            file_path (str): 本地文件路径
            thId (int): 任务历史ID
            videoType (str): 视频类型 "RGB" 或 "DEPTH"
            perspective (int): 视角 1, 2, 3
        """
        self.file_path = file_path      # 本地文件路径
        self.thId = thId                # int
        self.videoType = videoType      # "RGB" or "DEPTH"
        self.perspective = perspective  # 1, 2, 3

def upload_video_list(video_list, server_url, headers=None):
    """
    批量上传视频文件列表
    
    Args:
        video_list (list[UploadVideoParam]): 视频参数对象列表
        server_url (str): 服务器上传地址
        headers (dict, optional): 请求头
        
    Returns:
        requests.Response: 服务器响应对象
        
    Raises:
        requests.RequestException: 网络请求相关异常
        IOError: 文件读取异常
    """
    if headers is None:
        headers = {}

    # 构建 multipart/form-data 字段
    fields = {}
    opened_files = []  # 用于最后关闭

    try:
        for i, item in enumerate(video_list):
            # 检查文件是否存在
            if not os.path.exists(item.file_path):
                raise FileNotFoundError(f"文件不存在: {item.file_path}")
            
            # 打开文件
            file_handle = open(item.file_path, 'rb')
            opened_files.append(file_handle)

            filename = os.path.basename(item.file_path)
            fields[f'file[{i}]'] = (filename, file_handle, 'video/mp4')  # MIME 类型可调整
            fields[f'thId[{i}]'] = str(item.thId)
            fields[f'videoType[{i}]'] = item.videoType
            fields[f'perspective[{i}]'] = str(item.perspective)

        # 使用 MultipartEncoder 编码
        encoder = MultipartEncoder(fields=fields)
        request_headers = {**headers, 'Content-Type': encoder.content_type}

        response = requests.post(server_url, data=encoder, headers=request_headers, timeout=30)
        response.raise_for_status()  # 抛出HTTP错误
        return response
    except Exception as e:
        # 如果发生异常，确保已打开的文件被关闭
        for f in opened_files:
            try:
                f.close()
            except:
                pass  # 忽略关闭文件时的异常
        raise  # 重新抛出原始异常
    finally:
        # 确保所有文件都被关闭
        for f in opened_files:
            f.close()


if __name__ == '__main__':
    # 示例用法 
    video_list = [
        UploadVideoParam('static/videoStreams/RGB_317422075656_1760426887073.mp4', 123, 'RGB', 1),
        UploadVideoParam('static/videoStreams/Depth_317422075656_1760426887073.mp4', 123, 'Deoth', 1),
    ]
    if video_list:
        try:
            response = upload_video_list(
                video_list=video_list,
                server_url="http://192.168.10.46:8086/sys/web/task/uploadVideo",
                # headers={'Authorization': 'Bearer your-token'}  # 可选
            )
            print(response.status_code)
            print(response.text)
        except Exception as e:
            print(f"上传视频文件失败: {e}")
            # 修改: 使用 traceback.print_exc() 显示完整堆栈跟踪
            traceback.print_exc()
    else:
        print("没有视频文件需要上传")