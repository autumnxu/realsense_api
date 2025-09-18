#!/usr/bin/env python3
"""
MQTT 录制命令测试脚本
用于测试 DAS Python SDK 的 MQTT 录制功能
"""

import paho.mqtt.client as mqtt
import json
import time
import os
import shutil
import glob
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

def send_recording_command(duration_seconds: int = 60):
    """发送录制命令，并在录制完成后返回本次录制的 startTimestampMs。

    Args:
        duration_seconds: 录制时长（秒）

    Returns:
        int: 本次录制使用的 startTimestampMs（毫秒）。
    """
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, "recording_tester")
    client.on_connect = on_connect
    
    try:
        print(f"📡 尝试连接到 MQTT Broker: {BROKER}:{BROKER_PORT}")
        client.connect(BROKER, BROKER_PORT, 60)
        client.loop_start()
        
        # 等待连接建立
        time.sleep(2)
        
        # 固定时长录制
        print(f"\n🎬 固定时长录制 ({duration_seconds}秒)")
        start_time = get_current_timestamp_ms() + 2000  # 2秒后开始
        end_time = start_time + duration_seconds * 1000  # 录制时长
        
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
        
        # 等待录制完成（多等几秒，确保写盘完成）
        time.sleep(duration_seconds + 5)
        
        # # 测试2: 持续录制 (手动停止)
        # print("\n🎬 测试2: 持续录制")
        # start_time = get_current_timestamp_ms() + 2000  # 2秒后开始
        
        # prepare_cmd = {
        #     "action": TransAction.CONTROL,
        #     "type": TransType.PREPARE,
        #     "data": {
        #         "startTimestampMs": start_time
        #     }
        # }
        
        # client.publish(COMMAND_TOPIC, json.dumps(prepare_cmd))
        # print(f"📤 发送准备命令: 开始={start_time} (无结束时间)")
        
        # # 录制3秒后手动停止
        # time.sleep(5)
        
        # end_cmd = {
        #     "action": TransAction.CONTROL,
        #     "type": TransType.END,
        #     "data": {
        #         "endTimestampMs": get_current_timestamp_ms()
        #     }
        # }
        
        # client.publish(COMMAND_TOPIC, json.dumps(end_cmd))
        # print("📤 发送结束命令")
        
        # time.sleep(2)
        
        client.loop_stop()
        client.disconnect()
        
        print("\n✅ MQTT 录制命令测试完成")
        print("📁 请检查 dap-camera/static/videoStreams/ 目录下的录制文件")
        return start_time
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        return None


def move_recorded_videos_to_test_folder(start_timestamp_ms: int, test_index: int):
    """将本次录制生成的所有 *_{start_timestamp_ms}.mp4 移动到 Test/test_{i} 目录。

    文件命名规则与摄像头端一致：RGB_<sn>_<startTimestampMs>.mp4 与 Depth_<sn>_<startTimestampMs>.mp4
    """
    if start_timestamp_ms is None:
        print("⚠️ 跳过移动：start_timestamp_ms 无效。")
        return

    script_dir = os.path.dirname(os.path.abspath(__file__))
    video_dir = os.path.join(script_dir, "static", "videoStreams")
    test_root = os.path.join(video_dir, "Test")
    dest_dir = os.path.join(test_root, f"test_{test_index}")

    os.makedirs(dest_dir, exist_ok=True)

    pattern = os.path.join(video_dir, f"*_{start_timestamp_ms}.mp4")
    matched_files = glob.glob(pattern)

    if not matched_files:
        print(f"⚠️ 未找到匹配文件：{pattern}")
        return

    for src_path in matched_files:
        file_name = os.path.basename(src_path)
        dst_path = os.path.join(dest_dir, file_name)
        try:
            shutil.move(src_path, dst_path)
            print(f"➡️ 已移动 {file_name} -> Test/test_{test_index}/")
        except Exception as move_err:
            print(f"❌ 移动失败 {file_name}: {move_err}")

if __name__ == "__main__":
    print("🚀 MQTT 录制命令测试")
    print("=" * 50)
    print("⚠️  请确保:")
    print("   1. MQTT Broker (mosquitto) 正在运行")
    print("   2. camera_api.py 已启动并启用MQTT功能")
    print("   3. 相机设备已连接")
    print("=" * 50)

    input("按回车键开始测试...")

    # 连续执行多轮录制，并在每轮结束后将生成的视频移动到 Test/test_i 目录
    rounds = 20
    duration_seconds = 60
    for i in range(rounds):
        print(f"\n===== 轮次 {i+1}/{rounds} - 时长 {duration_seconds}s =====")
        start_ts = send_recording_command(duration_seconds=duration_seconds)
        move_recorded_videos_to_test_folder(start_ts, i)
        # 两轮之间留出缓冲
        time.sleep(2)
        