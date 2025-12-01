"""
    @project: DAS (数据采集平台)
    @author: pengjie, yurun
    @file: config.py
    @desc: 数据采集平台数据传输服务 Python SDK 配置参数
    @date: 2025:08:22 14:23:05
"""
BROKER = "192.168.10.60"
BROKER_PORT = 1883
QOS_1 = 1
QOS_2 = 2
# 系统分配的topic
DEFAULT_TOPIC = "/consumer/camera"
# 命令交互的topic
COMMAND_TOPIC = f"{DEFAULT_TOPIC}/command"
READY = "ready"
CHUNK_SIZE = 10*1024*1024 # 10*1024*1024 per discussion on 11/3
MAX_SIZE = 300*1024*1024 #300*1024*1024 # the max at java is 500 MB
JAVA_IP = "192.168.10.60"
JAVA_PORT = "8086"
LOGIN_USER = "admin"
LOGIN_PASS = "admin"
MQTT_CLIENT_ID = "camera_controller1"
# 后台上传目录
COMPATIBLE_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/uploadVideo"
UPLOAD_URL = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/fileUpload" 
CHUNK_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/upload/chunkUpload"
#CHECK_CHUNK = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/getFileUploadChunkNum"  
COMPATIBLE_CHECK_CHUNK = f"http://{JAVA_IP}:{JAVA_PORT}/sys/upload/checkChunks"
# UPLOAD_URL = "http://192.168.10.46:8086/sys/upload/uploadFile"
FILE_CONFIRM =  f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/fileConfirm"
RESET_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web"

FPS = 30
WIDTH = 640
HEIGHT = 480

MAX_RETRIES = 10
RETRY_BACKOFF = 1.5
# should be camera_controller_1 and /consumer/camera for the one camera one, camera_controller and /sys/camera for the 3 camera one