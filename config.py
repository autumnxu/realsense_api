"""
    @project: DAS (数据采集平台)
    @author: pengjie, yurun
    @file: config.py
    @desc: 数据采集平台数据传输服务 Python SDK 配置参数
    @date: 2025:08:22 14:23:05
"""
BROKER = "192.168.10.9"
BROKER_PORT = 1883
QOS_1 = 1
QOS_2 = 2
# 系统分配的topic
DEFAULT_TOPIC = "/sys/camera"
# 命令交互的topic
COMMAND_TOPIC = f"{DEFAULT_TOPIC}/command"
READY = "ready"
CHUNK_SIZE = 10*1024*1024 # per discussion on 11/3
MAX_SIZE = 300*1024*1024 # the max at java is 500 MB
JAVA_IP = "192.168.10.9"
JAVA_PORT = "8086"
LOGIN_USER = "admin"
LOGIN_PASS = "admin"

# 后台上传目录
UPLOAD_URL = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/uploadVideo"
CHUNK_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/upload/chunkUpload"
CHECK_CHUNK = f"http://{JAVA_IP}:{JAVA_PORT}/sys/upload/checkChunks"
# UPLOAD_URL = "http://192.168.10.46:8086/sys/upload/uploadFile"C