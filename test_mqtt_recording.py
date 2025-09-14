#!/usr/bin/env python3
"""
MQTT 录制命令测试脚本
用于测试 DAS Python SDK 的 MQTT 录制功能
"""

import paho.mqtt.client as mqtt
import json
import time
from utils import get_current_timestamp_ms

# MQTT 配置
BROKER = "localhost"
BROKER_PORT = 1883
COMMAND_TOPIC = "/sys/camera/command"

# 命令类型
class TransType:
    PREPARE = "prepare"
    END = "end"

class TransAction:
    CONTROL = "control"

def on_connect(client, userdata, flags, rc, properties=None):
    """MQTT 连接回调"""
    if rc == 0:
        print("✅ MQTT 连接成功")
    else:
        print(f"❌ MQTT 连接失败，错误码: {rc}")

def send_recording_command():
    """发送录制命令"""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, "recording_tester")
    client.on_connect = on_connect
    
    try:
        print(f"📡 尝试连接到 MQTT Broker: {BROKER}:{BROKER_PORT}")
        client.connect(BROKER, BROKER_PORT, 60)
        client.loop_start()
        
        # 等待连接建立
        time.sleep(2)
        
        # 测试1: 固定时长录制 (5秒)
        print("\n🎬 测试1: 固定时长录制 (5秒)")
        start_time = get_current_timestamp_ms() + 2000  # 2秒后开始
        end_time = start_time + 5000  # 录制5秒
        
        prepare_cmd = {
            "action": TransAction.CONTROL,
            "type": TransType.PREPARE,
            "data": {
                "startTimestampMs": start_time,
                "endTimestampMs": end_time
            }
        }
        
        client.publish(COMMAND_TOPIC, json.dumps(prepare_cmd))
        print(f"📤 发送准备命令: 开始={start_time}, 结束={end_time}")
        
        # 等待录制完成
        time.sleep(8)
        
        # 测试2: 持续录制 (手动停止)
        print("\n🎬 测试2: 持续录制")
        start_time = get_current_timestamp_ms() + 2000  # 2秒后开始
        
        prepare_cmd = {
            "action": TransAction.CONTROL,
            "type": TransType.PREPARE,
            "data": {
                "startTimestampMs": start_time
            }
        }
        
        client.publish(COMMAND_TOPIC, json.dumps(prepare_cmd))
        print(f"📤 发送准备命令: 开始={start_time} (无结束时间)")
        
        # 录制3秒后手动停止
        time.sleep(5)
        
        end_cmd = {
            "action": TransAction.CONTROL,
            "type": TransType.END,
            "data": {
                "endTimestampMs": get_current_timestamp_ms()
            }
        }
        
        client.publish(COMMAND_TOPIC, json.dumps(end_cmd))
        print("📤 发送结束命令")
        
        time.sleep(2)
        
        client.loop_stop()
        client.disconnect()
        
        print("\n✅ MQTT 录制命令测试完成")
        print("📁 请检查 dap-camera/static/videoStreams/ 目录下的录制文件")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == "__main__":
    print("🚀 MQTT 录制命令测试")
    print("=" * 50)
    print("⚠️  请确保:")
    print("   1. MQTT Broker (mosquitto) 正在运行")
    print("   2. camera_api.py 已启动并启用MQTT功能")
    print("   3. 相机设备已连接")
    print("=" * 50)
    
    input("按回车键开始测试...")
    send_recording_command()
