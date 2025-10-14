"""
@project: DAS (数据采集平台) - 相机系统集成版
@author: pengjie, yurun
@file: dap_client.py
@desc: 数据采集平台数据传输服务 Python SDK 数据采集客户端 - 集成相机控制系统
@date: 2025:09:14
"""

import threading
from trans import Trans, TransType, Pose
import time
from utils import get_current_timestamp_ms
from config import DEFAULT_TOPIC


# 数据采集客户端
class DAPClient:
    """
    DAS数据采集客户端
    功能: MQTT通信、数据发布订阅
    """
    def __init__(
        self, client_id, client_secret, sub_topic_list=None, callback_func=None
    ):
        self.trans_client = None
        self.client_thread = threading.Thread(
            target=self.create_trans_client,
            args=(client_id, client_secret, sub_topic_list, callback_func),
        )
        self.client_thread.daemon = True
        self.client_thread.start()

    def create_trans_client(
        self, client_id, client_secret, sub_topic_list, callback_func
    ):
        """创建数据传输客户端"""
        self.trans_client = Trans(
            client_id, client_secret, sub_topic_list, callback_func
        )

    def publish(self, topic, data, type=TransType.DATA):
        """发送数据"""
        if self.trans_client:
            self.trans_client.publish(topic, data, type)

    def wait_for_connection(self, timeout=10):
        """等待连接建立"""
        start_time = time.time()
        while not (self.trans_client and self.trans_client.connected):
            if time.time() - start_time > timeout:
                return False
            time.sleep(0.1)
        return True


# 使用示例 - 控制端
class CameraControlExample:
    """相机控制示例 - 发送 MQTT 控制命令"""
    def __init__(self):
        self.dap_client = DAPClient("camera_control_example", None, [], None)
    
    def start_recording(self, duration_seconds=10):
        """开始录制"""
        if not self.dap_client.wait_for_connection():
            print("❌ MQTT连接失败，无法发送录制命令")
            return
            
        current_time = get_current_timestamp_ms()
        start_time = current_time + 2000  # 2秒后开始
        end_time = start_time + (duration_seconds * 1000)  # 结束时间
        
        prepare_data = {
            "startTimestampMs": start_time,
            "endTimestampMs": end_time,
            "dataChannelId": "test_channel",
            "dataBatchId": "test_batch"
        }
        
        self.dap_client.publish("/sys/camera/command", prepare_data, TransType.PREPARE)
        print(f"📤 发送录制命令 - 时长: {duration_seconds}秒")
    
    def start_continuous_recording(self):
        """开始持续录制"""
        if not self.dap_client.wait_for_connection():
            print("❌ MQTT连接失败，无法发送录制命令")
            return
            
        current_time = get_current_timestamp_ms()
        start_time = current_time + 2000
        
        prepare_data = {
            "startTimestampMs": start_time,
            "dataChannelId": "continuous_channel",
            "dataBatchId": "continuous_batch"
        }
        
        self.dap_client.publish("/sys/camera/command", prepare_data, TransType.PREPARE)
        print("📤 发送持续录制命令")
    
    def stop_recording(self):
        """停止录制"""
        if not self.dap_client.wait_for_connection():
            print("❌ MQTT连接失败，无法发送停止命令")
            return
            
        end_time = get_current_timestamp_ms() + 1000
        end_data = {"endTimestampMs": end_time}
        
        self.dap_client.publish("/sys/camera/command", end_data, TransType.END)
        print("📤 发送停止录制命令")
