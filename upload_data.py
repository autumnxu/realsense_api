import os
import requests
import traceback
from requests_toolbelt.multipart.encoder import MultipartEncoder
from config import CHUNK_SIZE, JAVA_PORT, JAVA_IP, LOGIN_PASS, LOGIN_USER, CHUNK_UPLOAD, UPLOAD_URL, MAX_SIZE, DEFAULT_TOPIC, COMPATIBLE_UPLOAD, COMPATIBLE_CHECK_CHUNK, MAX_RETRIES, RETRY_BACKOFF, FILE_CONFIRM
from log import create_logger
import json
import time

logger = create_logger(__name__, "upload_data.py")

class UploadVideoParam:
    """
    视频上传参数类
    """
    def __init__(self, file_path, thId, videoType, serial):
        """
        初始化上传参数
        
        Args:
            file_path (str): 本地文件路径
            thId (int): 任务历史ID
            videoType (str): 视频类型 "rgb" "depth" "h5"
        """
        self.file_path = file_path      # 本地文件路径
        self.thId = thId                # int
        self.videoType = videoType      # depth, frames, imu, rgb,
        self.serial = serial
        #self.perspective = perspective  # 1, 2, 3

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


def upload(videoparam :UploadVideoParam):

    token = get_token(f"http://{JAVA_IP}:{JAVA_PORT}/sys/login", LOGIN_USER, LOGIN_PASS)
    file_size = os.path.getsize(videoparam.file_path)
    
    # the prior paths for the ease of frontend 
    
    '''
    if file_size <= MAX_SIZE:
        logger.info(f"Uploading compatible small file {videoparam.file_path} ({file_size} bytes)")
        upload_single(videoparam, COMPATIBLE_UPLOAD, token)
    else:
        logger.info(f"Uploading compatible large file {videoparam.file_path} ({file_size} bytes) in chunks")
        upload_chunked_compatible(videoparam, CHUNK_UPLOAD, COMPATIBLE_CHECK_CHUNK, token) #upload_chunked_nas_pipeline
    '''
    # formatting the same as beijing
    if file_size <= CHUNK_SIZE:
        logger.info(f"Uploading nas pipeline small file {videoparam.file_path} ({file_size} bytes)")
        return upload_single(videoparam, UPLOAD_URL, token)
        
    else:
        logger.info(f"Uploading nas pipeline large file {videoparam.file_path} ({file_size} bytes) in chunks")
        return upload_chunked_nas_pipeline(videoparam, UPLOAD_URL, COMPATIBLE_CHECK_CHUNK, token)


def upload_single(videoparam, url, token):
    file_name = os.path.basename(videoparam.file_path)
    headers={"token": token}  
    #file_size = os.path.getsize(videoparam.file_path)
    success = True
    with open(videoparam.file_path, 'rb') as f:
        files = {"file": f}
        if (url == UPLOAD_URL):
            data = {
                #"file" : f,
                "uploadType" : "single",
                "thId": videoparam.thId,
                "topic" : DEFAULT_TOPIC,
                "sn" : videoparam.serial,
                "fileType" : os.path.splitext(videoparam.file_path)[1][1:],
                "filePrefix":  videoparam.videoType,
                "totalSize" : os.path.getsize(videoparam.file_path)
                #"perspective": videoparam.perspective
            }
            
            #logger.info(f"Uploading {file_name} ({file_size} bytes) in one shot")
            response = requests.post(url, files=files, data=data, headers=headers) 
            #print(response.request.body)
            if response.ok and response.json().get("code") == 0: 
                logger.info(f"nas pipeline single upload successful: {response.text}")
            else:
                logger.error(f"nas pipeline single upload failed with status {response.json().get('code')}: {response.text}")
                success = False
        elif (url == COMPATIBLE_UPLOAD):
            data = {
                "topic" : DEFAULT_TOPIC,
                "thId": videoparam.thId,
                "videoType": videoparam.videoType,
                #"perspective": videoparam.perspective
            }
            
            #logger.info(f"Uploading {file_name} ({file_size} bytes) in one shot")
            response = requests.post(url, files=files, data=data, headers=headers) 
            if response.ok and response.json().get("code") == 0: 
                logger.info(f"compatible single upload successful: {response.text}")
            else:
                logger.error(f"compatible single upload failed with status {response.json().get('code')}: {response.text}")
                success = False
    
    return success
'''
def upload_chunked_nas_pipeline(videoparam, url, check_url, token):
    file_path = videoparam.file_path
    file_size = os.path.getsize(file_path)
    file_name = os.path.basename(file_path)
    total_chunks = (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE

    # check already uploaded chunks
    uploaded_chunks = set()
    
    if check_url == CHECK_CHUNK:
        resp = requests.post(
            check_url,
            data={'thId': videoparam.thId, 'filePrefix':videoparam.videoType, 'totalChunks': total_chunks},  # ?????? chunk number
            headers={"token": token, "Content-Type": "application/x-www-form-urlencoded"}  
        )
        if resp.ok:
            data = resp.json()
            logger.info(f"nas pipeline check chunk response json: {data}")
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
            # default to the nas pipeline one

            data = {
                "uploadType" : "chunk",
                #"fileName": file_name,
                "fileType":  os.path.splitext(videoparam.file_path)[1][1:],
                "chunkNumber": chunk_index,
                "totalChunks": total_chunks,
                "thId": videoparam.thId,
                "filePrefix": videoparam.videoType,
              #  "topic" : DEFAULT_TOPIC,
              #  "sn" : videoparam.serial,
                "chunkSize":  len(chunk_data),
		        "totalSize": file_size
                #"perspective": videoparam.perspective
            }
            headers={"token": token, "Content-Type": "application/x-www-form-urlencoded"}
            logger.info(f"!!!!!!{url}")  
            response = requests.post(url, files=files, data=data) #headers=headers !!!!!!!!!
            # if response.status_code == 200:
            logger.info(f"!!!!!!{url}")
            if response.ok and response.json().get("code") == 0:
                logger.info(f"response json: { response.json()}")
                #if resp_json.get("code") != 0:
                #logger.error(f"Error uploading chunk {chunk_index}: {resp_json}")
                #break
            else:
                logger.error(f"HTTP error on chunk {chunk_index}: {response.text}")
                break

            progress = (chunk_index + 1) / total_chunks * 100
            logger.info(f"Uploaded chunk {chunk_index + 1}/{total_chunks} ({progress:.2f}%)")
'''

def check_uploaded_chunks(videoparam, check_url, token, total_chunks):
    uploaded_chunks = set()
    resp = requests.post(
            check_url,
            data={'thId': videoparam.thId, 'filePrefix':videoparam.videoType, 'totalChunks': total_chunks},  # ?????? chunk number
            headers={"token": token, "Content-Type": "multipart/form-data"}  
        )
    if resp.ok:
        data = resp.json()
        logger.info(f"nas pipeline check chunk response json: {data}")
        if data.get("code") == 0:
            server_list = data.get("data", [])
            uploaded_chunks = set(int(i) for i in server_list)
            logger.info(f"nas pipeline server already has chunks: {sorted(uploaded_chunks)}")
        else:
            logger.warning(f"nas pipeline {check_url} java returned non-zero code: {data}")
    else:
        logger.error(f"nas pipeline {check_url} HTTP error: {resp.status_code} {resp.text}")


    return uploaded_chunks


def upload_chunked_nas_pipeline(videoparam, url, check_url, token):
    file_path = videoparam.file_path
    file_size = os.path.getsize(file_path)
    file_name = os.path.basename(file_path)
    total_chunks = (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE
    uploaded_chunks = set()

    with open(file_path, 'rb') as f:
        chunk_index = 0
        while chunk_index < total_chunks:
            if chunk_index in uploaded_chunks:
                logger.info(f"nas pipeline skipping already uploaded chunk {chunk_index}")
                f.seek((chunk_index + 1) * CHUNK_SIZE)
                chunk_index += 1
                continue

            f.seek(chunk_index * CHUNK_SIZE)
            chunk_data = f.read(CHUNK_SIZE)
            if not chunk_data:
                break

            files = {'file': (file_name, chunk_data)}
            data = {
                "uploadType" : "chunk",
                #"fileName": file_name,
                "fileType":  os.path.splitext(videoparam.file_path)[1][1:],
                "chunkNumber": chunk_index,
                "totalChunks": total_chunks,
                "thId": videoparam.thId,
                "filePrefix": videoparam.videoType,
                "topic" : DEFAULT_TOPIC,
                "sn" : videoparam.serial,
                "chunkSize":  len(chunk_data),
		        "totalSize": file_size
                #"perspective": videoparam.perspective
            }

            # "Content-Type": "multipart/form-data"
            headers={"token": token} #, "Content-Type": "application/x-www-form-urlencoded"

            attempt = 0
            success = False
            backoff = 1.0

            while attempt < MAX_RETRIES and not success:
                attempt += 1
                try:
                    logger.info(f"nas pipeline uploading chunk {chunk_index} (attempt {attempt}) to {url}")
                    response = requests.post(url, files=files, data=data, headers=headers) # headers=headers
                    if response.ok:
                        resp_json = response.json()
                        if resp_json.get("code") == 0:
                            logger.info(f"nas pipeline uploaded chunk {chunk_index} successfully")
                            success = True
                        else:
                            logger.error(f"nas pipeline server error for chunk {chunk_index}: {resp_json}")
                    else:
                        logger.error(f"nas pipeline HTTP error {response.status_code} on chunk {chunk_index}: {response.text}")
                except Exception as e:
                    logger.exception(f"nas pipeline exception uploading chunk {chunk_index}: {e}")

                if not success:
                    if attempt >= MAX_RETRIES:
                        logger.warning(f"nas pipeline chunk {chunk_index} failed after {attempt} attempts")
                        uploaded_chunks = check_uploaded_chunks(videoparam, check_url, token, total_chunks)

                        if chunk_index in uploaded_chunks:
                            logger.info(f"nas pipeline server already has chunk {chunk_index} -- skip")
                            success = True
                        else:
                            time.sleep(backoff)
                            backoff *= RETRY_BACKOFF
                    else:
                        time.sleep(backoff)
                        backoff *= RETRY_BACKOFF

            if not success:
                logger.error(f"nas pipeline failed to upload chunk {chunk_index} after retries; aborting upload.")
                return False

            chunk_index += 1
            progress = (chunk_index / total_chunks) * 100
            logger.info(f"Uploaded chunk {chunk_index}/{total_chunks} ({progress:.2f}%)")

    return True

def upload_chunked_compatible(videoparam, url, check_url, token):
    file_path = videoparam.file_path
    file_size = os.path.getsize(file_path)
    file_name = os.path.basename(file_path)
    total_chunks = (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE

    # check already uploaded chunks
    uploaded_chunks = set()
    resp = requests.post(
        check_url,
        data={'fileName': file_name, 'totalChunks': total_chunks},
        headers={"token": token, "Content-Type": "multipart/form-data"}
    )
    if resp.ok:
        data = resp.json()
        logger.info(f"compatible check chunk response json: {data}")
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

            files = {'file': chunk_data} #(file_name, chunk_data)

            data = {
                #"fileName": file_name,
                "chunkIndex": chunk_index,
                "totalChunks": total_chunks,
                "thId": videoparam.thId,
                "videoType": videoparam.videoType,
                #"perspective": videoparam.perspective
            }
            headers={"token": token, "Content-Type": "multipart/form-data"} #, "Content-Type": "application/x-www-form-urlencoded"
            response = requests.post(url, data=data, files=files, headers=headers) 
            # if response.status_code == 200:
            logger.info(f"!!!!!!{url}")
            if response.ok and response.json().get("code") == 0:
                logger.info(f"response json: { response.json()}")
                #if resp_json.get("code") != 0:
                #logger.error(f"compatible error uploading chunk {chunk_index}: {resp_json}")
                #break
            else:
                logger.error(f"compatible HTTP error on chunk {chunk_index}: {response.text}")
                return False

            progress = (chunk_index + 1) / total_chunks * 100
            logger.info(f"compatible uploaded chunk {chunk_index + 1}/{total_chunks} ({progress:.2f}%)")

        return True
    
def file_confirm_nas(task_history):
    data = {"thId": task_history}
    #headers={"token": token, "Content-Type": "application/x-www-form-urlencoded"} #, "Content-Type": "application/x-www-form-urlencoded"
    response = requests.post(FILE_CONFIRM, data=data) #headers=headers) 
    if response.ok and response.json().get("code") == 0:
        logger.info(f"files confirmed: { response.json()}")
    else:
        logger.error(f"file_confirm_nas error: {response.text}")


if __name__ == '__main__':
    # 示例用法     
    # 3/15 hour large files: "RGB_243222074447_1762136601764.mp4","RGB_334622071348_1761820628458.mp4",
    iteration = ["RGB_243222071212_1761906608657.mp4", "RGB_243222074447_1761906608657.mp4", "RGB_317422075656_1761906608657.mp4", "Depth_243222071212_1761906608657.mp4","Depth_317422075656_1761906608657.mp4","Depth_334622071348_1761880719548.mp4","Depth_243222074447_1756447837.mp4"]
    iteration = ["Depth_334622071348_1762328604836.h5", "Depth_334622071348_1762328604836.mp4", "RGB_334622071348_1762328604836.mp4"]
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

    