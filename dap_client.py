"""
@project: DAS (数据采集平台)
@author: pengjie
@file: dap_client.py
@desc: 数据采集平台数据传输服务 Python SDK 数据采集客户端
@date: 2025:08:24 14:23:05
@version: 1.0.1
"""

import threading
from trans import Trans, TransType, Pose
import time
from utils import get_current_timestamp_ms
from config import DEFAULT_TOPIC


# 数据采集客户端
class DAPClient:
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

    # 创建数据传输客户端
    def create_trans_client(
        self, client_id, client_secret, sub_topic_list, callback_func
    ):
        self.trans_client = Trans(
            client_id, client_secret, sub_topic_list, callback_func
        )

    # 发送数据
    def publish(self, topic, data, type=TransType.DATA):
        self.trans_client.publish(topic, data, type)


# 使用示例
# 测试数据通道数据传输
class SysTestDataTrans:
    def __init__(self):
        self.dap_client = DAPClient("test", None, [], self.callback)
        self.startTimestampMs = None
        self.endTimestampMs = None
        self.i = 0
        self.taskHistoryId = None
        self.send_data_thread = threading.Thread(target=self.send_data)
        self.send_data_thread.daemon = True
        self.send_data_thread.start()

    def callback(self, data):
        data_type = data["type"]
        if data_type == TransType.PREPARE:
            self.startTimestampMs = data["data"]["startTimestampMs"]
            if "endTimestampMs" in data["data"]:
                self.endTimestampMs = data["data"]["endTimestampMs"]
        elif data_type == TransType.END:
            self.endTimestampMs = data["data"]["endTimestampMs"]

    def send_data_flag(self):
        if self.startTimestampMs is None:
            return False
        current_timestamp_ms = get_current_timestamp_ms()
        if (
            self.startTimestampMs is not None
            and current_timestamp_ms > self.startTimestampMs
            and self.endTimestampMs is None
        ):
            return True
        if (
            self.startTimestampMs is not None
            and current_timestamp_ms > self.startTimestampMs
            and self.endTimestampMs is not None
            and current_timestamp_ms < self.endTimestampMs
        ):
            return True
        if self.startTimestampMs is not None and self.endTimestampMs is not None and get_current_timestamp_ms() >= self.endTimestampMs:
            self.dap_client.publish(DEFAULT_TOPIC, self.create_data(), type=TransType.END)
            self.startTimestampMs = None
            self.endTimestampMs = None
            self.i = 0
            self.taskHistoryId = None
            return False
        return False

    # 生产数据
    def create_data(self):
        self.i = self.i + 1
        test_decimal = self.i + 0.000001
        return {
            "i": self.i,
            "timestampMs": get_current_timestamp_ms(),
            "testStr": "testStr" + str(self.i),
            "testNumber": self.i,
            "testDecimal": test_decimal,
            "testPose": Pose(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7).__dict__,
            "taskHistoryId": self.taskHistoryId
        }

    def send_data(self):
        while True:
            if self.send_data_flag():
                self.dap_client.publish(DEFAULT_TOPIC, self.create_data())
            time.sleep(0.03)

# 相机控制示例
class CameraControlExample:
    """相机控制示例 - 发送 MQTT 控制命令"""
    def __init__(self):
        self.dap_client = DAPClient("camera_control_example", None, [], None)
        self.startTimestampMs = None
        self.endTimestampMs = None
        self.i = 0
        self.taskHistoryId = None
        self.send_data_thread = threading.Thread(target=self.send_data)
        self.send_data_thread.daemon = True
        self.send_data_thread.start()
    
    def start_recording(self, duration_seconds=10):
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
            
        end_time = get_current_timestamp_ms() + 1000
        end_data = {"endTimestampMs": end_time}
        
        self.dap_client.publish("/sys/camera/command", end_data, TransType.END)
        print("📤 发送停止录制命令")

if __name__ == "__main__":
    SysTestDataTrans()
    while True:
        pass
