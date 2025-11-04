import os
import requests
import traceback
from requests_toolbelt.multipart.encoder import MultipartEncoder
from config import CHUNK_SIZE, JAVA_PORT, JAVA_IP, LOGIN_PASS, LOGIN_USER, CHUNK_UPLOAD, CHECK_CHUNK, UPLOAD_URL, MAX_SIZE
from log import create_logger
import json

logger = create_logger(__name__, "upload_data.py")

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

'''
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
        
'''
def get_token(login_url, username, password):

    headers = {'Content-Type': 'application/json'}
    payload = {"username": username, "password": password}

    #logger.info(f"Logging in to {login_url} as {username}")
    try:
        response = requests.post(login_url, data=json.dumps(payload), headers=headers)
       
        if response.status_code == 200:
            resp_json = response.json()
            #logger.info(f"response json: {resp_json}")
            token = resp_json.get("token") #or resp_json.get("data") or None
            if token:
                logger.info(f"logged in, got token: {token}")
                return token
            else:
                logger.error("Login succeeded but no token found in response.")
                return None
        else:
            logger.error(f"Login failed: {resp_json.get('msg')}")
            return None

    except Exception as e:
        logger.error(f"Login error: {e}")
        return None


def upload(videoparam :UploadVideoParam, url):

    token = get_token(f"http://{JAVA_IP}:{JAVA_PORT}/sys/login", LOGIN_USER, LOGIN_PASS)
    file_size = os.path.getsize(videoparam.file_path)
    
    if file_size <= MAX_SIZE:
        logger.info(f"Uploading small file {videoparam.file_path} ({file_size} bytes)")
        upload_single(videoparam, UPLOAD_URL)
    else:
        logger.info(f"Uploading large file {videoparam.file_path} ({file_size} bytes) in chunks")
        upload_chunked(videoparam, CHUNK_UPLOAD, CHECK_CHUNK, token)


def upload_single(videoparam, url):
    file_name = os.path.basename(videoparam.file_path)
    #file_size = os.path.getsize(videoparam.file_path)
    
    with open(videoparam.file_path, 'rb') as f:
        files = {"file": f}
        data = {
            "thId": videoparam.thId,
            "videoType": videoparam.videoType,
            "perspective": videoparam.perspective
        }
        #logger.info(f"Uploading {file_name} ({file_size} bytes) in one shot")
        response = requests.post(url, files=files, data=data)
        if response.ok:
            logger.info(f"Upload successful: {response.text}")
        else:
            logger.error(f"Upload failed with status {response.status_code}: {response.text}")


def upload_chunked(videoparam, url, check_url, token):
    file_path = videoparam.file_path
    file_size = os.path.getsize(file_path)
    file_name = os.path.basename(file_path)
    total_chunks = (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE

    # check already uploaded chunks
    uploaded_chunks = set()
    if check_url:
        resp = requests.post(
            check_url,
            data={'fileName': file_name, 'totalChunks': total_chunks},
            headers={"token": token, "Content-Type": "application/x-www-form-urlencoded"}  
        )
        if resp.ok:
            data = resp.json()
            logger.info(f"response json: {data}")
            # may need to change parameters here!!!!
            if data.get("code") == 0:
                uploaded_chunks = set(data.get("data", []))

    with open(file_path, 'rb') as f:
        for chunk_index in range(total_chunks):
            if chunk_index in uploaded_chunks:
                logger.info(f"Skipping already uploaded chunk {chunk_index}")
                f.seek(CHUNK_SIZE, 1)
                continue

            start = chunk_index * CHUNK_SIZE
            f.seek(start)
            chunk_data = f.read(CHUNK_SIZE)

            files = {'file': (file_name, chunk_data)}
            data = {
                "fileName": file_name,
                "chunkIndex": chunk_index,
                "totalChunks": total_chunks,
                "thId": videoparam.thId,
                "videoType": videoparam.videoType,
                "perspective": videoparam.perspective
            }

            headers = {"token": token} if token else {}
            response = requests.post(url, files=files, data=data, headers=headers)
            # if response.status_code == 200:
            if response.ok:
                resp_json = response.json()
                logger.info(f"response json: {resp_json}")
                #if resp_json.get("code") != 0:
                #logger.error(f"Error uploading chunk {chunk_index}: {resp_json}")
                #break
            else:
                logger.error(f"HTTP error on chunk {chunk_index}: {response.status_code}")
                break

            progress = (chunk_index + 1) / total_chunks * 100
            logger.info(f"Uploaded chunk {chunk_index + 1}/{total_chunks} ({progress:.2f}%)")




if __name__ == '__main__':
    # 示例用法     
    # 3/15 hour large files: "RGB_243222074447_1762136601764.mp4","RGB_334622071348_1761820628458.mp4",
    iteration = ["RGB_243222071212_1761906608657.mp4", "RGB_243222074447_1761906608657.mp4", "RGB_317422075656_1761906608657.mp4", "Depth_243222071212_1761906608657.mp4","Depth_317422075656_1761906608657.mp4","Depth_334622071348_1761880719548.mp4","Depth_243222074447_1756447837.mp4"]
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

    