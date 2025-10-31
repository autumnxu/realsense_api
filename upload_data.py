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

def upload(videoparam :UploadVideoParam, url):

    file_name = os.path.basename(videoparam.file_path)          # 获取文件名（不含路径）
    file_size = os.path.getsize(videoparam.file_path)           # 获取文件大小（字节）

    with open(videoparam.file_path, 'rb') as f:
        files = {"file": f}
        data = {"thId": videoparam.thId, "videoType": videoparam.videoType, "perspective": videoparam.perspective}
        print("-----------!!!!!!!!------------")
        print(file_name)
        print(file_size)
        print("-----------!!!!!!!!------------")
        response = requests.post(url=url, files=files, data=data)
        print(response.text)
        



if __name__ == '__main__':
    # 示例用法 
    #Depth_243222071212_1761875834475
    #Depth_243222074447_1761875834475
    #Depth_317422075656_1761875834475
    #RGB_243222071212_1761875834475
    #RGB_243222074447_1761875834475
    #RGB_317422075656_1761875834475
    iteration = ["Depth_243222071212_1761875834475.mp4","Depth_243222074447_1761875834475.mp4","Depth_317422075656_1761875834475.mp4","RGB_243222071212_1761875834475.mp4","RGB_243222074447_1761875834475.mp4","RGB_317422075656_1761875834475.mp4"]
    for i in iteration:
        upp = UploadVideoParam('static/videoStreams/'+i, 77, 'RGB', 1)

        try:
            response = upload(
                upp,
                # url="http://192.168.10.46:8086/sys/upload/uploadFile",
                url="http://192.168.10.9:8086/sys/web/task/uploadVideo",
                # headers={'Authorization': 'Bearer your-token'}  # 可选
            )
            
        except Exception as e:
            print(f"上传视频文件失败: {e}")
            # 修改: 使用 traceback.print_exc() 显示完整堆栈跟踪
            traceback.print_exc()
    #else:
    #    print("没有视频文件需要上传")