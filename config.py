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

# 后台上传目录
UPLOAD_URL = "http://192.168.10.113:8086/sys/web/task/uploadVideo"
# UPLOAD_URL = "http://192.168.10.46:8086/sys/upload/uploadFile"