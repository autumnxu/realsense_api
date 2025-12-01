"""
@project: DAS (数据采集平台) - 相机控制系统集成版
@author: pengjie, yurun
@file: camera_api.py
@desc: 集成相机控制系统 - 支持HTTP API和MQTT双控制模式
@date: 2025:09:14
"""

import pyrealsense2 as rs
import time
import queue
import os
import threading
from flask import Flask, render_template, Response, jsonify, request
import atexit
from r import ResponseUtil
from camera_instance import CameraInstance
from dap_client import DAPClient
from trans import TransType
from config import DEFAULT_TOPIC, COMMAND_TOPIC, UPLOAD_URL, MQTT_CLIENT_ID
from log import create_logger
from utils import get_current_timestamp_ms
from upload_data import upload, UploadVideoParam, file_confirm_nas

'''
import pyrealsense2 as rs

context = rs.context()
devices = context.query_devices()
'''
# 创建日志器
logger = create_logger(__name__, "CameraAPI")
# 全局响应工具实例
r = ResponseUtil()

def find_camera_devices():
    """
    查找本机所连接的所有realsense设备
    请记录相机序列号作为区分不同相机的标识
    """
    context = rs.context()
    devices = context.query_devices()
    if len(devices) == 0:
        print("没有检测到 RealSense 设备，请检查连接")
        return
    
    serial_numbers = []
    print("检测到 RealSense 设备:")
    for i, dev in enumerate(devices):
        name = dev.get_info(rs.camera_info.name)           # 设备名称
        sn = dev.get_info(rs.camera_info.serial_number)    # 序列号
        product_line = dev.get_info(rs.camera_info.product_line)
        print(f"设备 {i}: {name}, SN: {sn}, 产品线: {product_line}")
        serial_numbers.append(sn)
    return serial_numbers


class CameraController:
    """
    集成相机控制器 - 支持HTTP API和MQTT双控制模式
    功能: 多相机管理、MQTT录制控制、HTTP视频流、Web界面
    """
    def __init__(self, enable_mqtt=True):
        self.cameras = {}
        self.recording_cameras = {}
        self.record_time = None
        self.enable_mqtt = enable_mqtt
        
        # 初始化MQTT客户端（如果启用）
        self.dap_client = None
        if self.enable_mqtt:
            try:
                self.dap_client = DAPClient(MQTT_CLIENT_ID, None, [COMMAND_TOPIC], self.mqtt_callback)
                self.thId = -1   
                logger.info("MQTT客户端初始化成功")
            except Exception as e:
                logger.error(f"MQTT客户端初始化失败: {e}")
                self.enable_mqtt = False
        
        # Flask应用
        self.app = Flask(__name__)
        self._setup_flask_routes()
        
        # 初始化相机
        self._initialize_cameras()
        
        logger.info(f"相机控制器初始化完成 - 检测到 {len(self.cameras)} 台相机")

    # 上传视频文件到后端 每次录制结束的时候调用
    def _upload_video_file(self):        
        # 获取所有本地本次录制视频路径
        success = True
        for sn, cam in self.cameras.items():  # 修改这里，直接遍历实际的相机实例
            # 添加：首先判断录制资源是否释放，然后再上传
            while cam.outVedio_RGB is not None or cam.outVedio_Depth is not None:
                time.sleep(0.05)
            
            if cam.full_color_path and os.path.exists(cam.full_color_path):
                sucess = upload(UploadVideoParam(
                        file_path=cam.full_color_path,
                        thId=self.thId,
                        videoType="rgb",
                        serial = sn
                        #perspective=cam.perspective
                        )
                )

                #logger.info(f"color _upload_video_file {sn} at file path {cam.full_color_path} with file size: {os.path.getsize(cam.full_color_path)} bytes ")
            if cam.full_depth_path and os.path.exists(cam.full_depth_path):
                sucess = upload(UploadVideoParam(
                        file_path=cam.full_depth_path,
                        thId=self.thId,
                        videoType="depth",
                        serial = sn
                        #perspective=cam.perspective
                    )
                )
                #logger.info(f"depth _upload_video_file {sn} at file path {cam.full_depth_path} with file size: {os.path.getsize(cam.full_depth_path)} bytes ")
            if cam.full_h5_path and os.path.exists(cam.full_h5_path):
                success = upload(UploadVideoParam(
                        file_path=cam.full_h5_path,
                        thId=self.thId,
                        videoType="depth", # this would be the prefix of the eventual file
                        serial = sn
                        #perspective=cam.perspective
                    )
                )
                #logger.info(f"depth _upload_video_file {sn} at file path {cam.full_h5_path} with file size: {os.path.getsize(cam.full_h5_path)} bytes ")
            if cam.frame_metadata_path and os.path.exists(cam.frame_metadata_path):
                success = upload(UploadVideoParam(
                        file_path=cam.frame_metadata_path,
                        thId=self.thId,
                        videoType="frames", # this would be the prefix of the eventual file
                        serial = sn
                        #perspective=cam.perspective
                    )
                )
            
            if  cam.full_imu_path and os.path.exists(cam.full_imu_path):
                success = upload(UploadVideoParam(
                        file_path=cam.full_imu_path,
                        thId=self.thId,
                        videoType="imu", # this would be the prefix of the eventual file
                        serial = sn
                        #perspective=cam.perspective
                    )
                )
            if success: 
                file_confirm_nas(self.thId)

    def _initialize_cameras(self):
        """检测并初始化所有相机"""
        serial_numbers = find_camera_devices()
        
        if not serial_numbers:
            logger.warning("未检测到任何 RealSense 设备")
            return
        
        for sn in serial_numbers:
            cam_instance = CameraInstance(sn)
            if cam_instance.start_flow():
                self.cameras[sn] = cam_instance
                logger.info(f"相机 {sn} 启动成功")
            else:
                logger.error(f"相机 {sn} 启动失败")

    def mqtt_callback(self, data):
        """处理MQTT控制消息"""
        #try:
        data_type = data.get("type")
        message_data = data.get("data", {})
        
        logger.info(f"收到MQTT命令: {data_type}")
        
        if data_type == TransType.PREPARE:
            # 开始录制
            
            start_time = message_data.get("startTimestampMs")
            end_time = message_data.get("endTimestampMs")
            self.thId = message_data.get("thId")
            
            for sn, camera in self.cameras.items():
                result = camera.start_recording(start_time, end_time)
                self.recording_cameras[sn] = {
                    "start_time": start_time,
                    "end_time": end_time,
                    "status": "recording" if result else "failed"
                }
            logger.info(f"recording at {start_time}")
            # 发送反馈
            if self.dap_client:
                self.dap_client.publish(DEFAULT_TOPIC, {"cameras": list(self.cameras.keys())}, TransType.PREPARE)
                logger.info(f"prepare's response sent")
            
        elif data_type == TransType.END:
            # 停止录制
            end_time = message_data.get("endTimestampMs")
            
            for sn, camera in self.cameras.items():
                camera.stop_recording(end_time)
                if sn in self.recording_cameras:
                    self.recording_cameras[sn]["end_time"] = end_time
                    self.recording_cameras[sn]["status"] = "stopped"
            logger.info(f"recording stop {end_time}")
            # 发送反馈
            if self.dap_client:
                self.dap_client.publish(DEFAULT_TOPIC, {"end_time": end_time}, TransType.END)
                #time.sleep(5)
                # 这里需要添加等待视频完全写入后的代码
                self._upload_video_file()
                #logger.info(f"uploaded already")
                    
        #except Exception as e:
        #    logger.error(f"处理MQTT消息失败: {e}")

    def _setup_flask_routes(self):
        """设置Flask路由"""
        
        @self.app.route('/')
        def index():
            """主页"""
            camera_serials_js = str(list(self.cameras.keys())).replace("'", '"')
            return render_template('index.html', camera_serials=camera_serials_js)

        @self.app.route("/api/start_all_record", methods=["POST"])
        def api_start_all_record():
            """HTTP API: 开始所有相机的视频录制"""
            results = {}
            all_success = True
            self.record_time = time.time()

            for sn, cam in self.cameras.items():
                result = cam.start_record(self.record_time + 1)
                results[sn] = result
                if not result["success"]:
                    all_success = False
            
            if all_success:
                logger.info("所有相机HTTP录制已开始")
                return jsonify(r.Success(message="所有相机录制已开始。", data=results))
            else:
                logger.warning("部分相机HTTP录制启动失败")
                return jsonify(r.Error(message="部分相机录制启动失败。", data=results))

        @self.app.route("/api/stop_all_record", methods=["POST"])
        def api_stop_all_record():
            """HTTP API: 停止所有相机的视频录制"""
            stop_time = self.record_time + 16 if self.record_time else time.time() + 1
            results = {}

            for sn, cam in self.cameras.items():
                result = cam.stop_record(stop_time)
                results[sn] = result

            logger.info(f"已安排所有相机在 {stop_time:.3f} 停止录制")
            return jsonify(r.Success(message=f"已安排所有相机在 {stop_time:.3f} 停止录制", data=results))


        @self.app.route('/video_feed_rgb/<sn>')
        def video_feed_rgb(sn):
            """提供指定序列号相机的彩色视频流"""
            cam = self.cameras.get(sn)
            if cam and cam.running:
                return Response(cam.get_stream("color"), 
                                mimetype='multipart/x-mixed-replace; boundary=frame')
            return "Camera not found or not running", 404

        @self.app.route('/video_feed_depth/<sn>')
        def video_feed_depth(sn):
            """提供指定序列号相机的深度视频流"""
            cam = self.cameras.get(sn)
            if cam and cam.running:
                return Response(cam.get_stream("depth"), 
                                mimetype='multipart/x-mixed-replace; boundary=frame')
            return "Camera not found or not running", 404

        @self.app.route('/cameras')
        def list_cameras():
            """获取相机列表"""
            camera_list = []
            for sn, camera in self.cameras.items():
                camera_list.append({
                    "sn": sn,
                    "running": camera.running,
                    "recording": sn in self.recording_cameras or camera.recording,
                    "mqtt_enabled": self.enable_mqtt
                })
            return jsonify({"cameras": camera_list})
        
        # this method fails to continuously push stream to the api endpoint
        @self.app.route('/video_stream')
        def video_stream():
            """通用视频流接口: /video_stream?sn=相机序列号&type=color|depth&perspective=1|2|3"""
            sn = request.args.get('sn')
            stream_type = request.args.get('type').lower()
            #perspective = request.args.get('perspective')
            
            if not sn or sn not in self.cameras:
                return jsonify({"error": "相机未找到"}), 404
            
            if stream_type not in ['color', 'depth']:
                return jsonify({"error": "type 参数必须是 color 或 depth"}), 400

            #if perspective not in [1, 2, 3]:
            #    return jsonify({"error": "perspective 参数必须是 1、2 或 3"}), 400
            
            camera = self.cameras[sn]
            #self.cameras[sn].perspective = perspective
            return Response(camera.get_stream(stream_type),
                          mimetype='multipart/x-mixed-replace; boundary=frame')

    def cleanup_all_cameras(self):
        """清理所有相机资源"""
        logger.info("应用程序退出中，停止所有相机流...")
        for sn, cam in self.cameras.items():
            cam.stop_flow()
        logger.info("所有相机流已停止")

    def run_server(self, host='0.0.0.0', port=5000, debug=False):
        """启动Flask服务器"""
        # 注册清理函数
        atexit.register(self.cleanup_all_cameras)
        
        logger.info(f"启动HTTP服务器 - http://{host}:{port}")
        logger.info(f"MQTT功能: {'启用' if self.enable_mqtt else '禁用'}")
        self.app.run(host=host, port=port, debug=debug, threaded=True)


if __name__ == '__main__':
    # 启动集成相机控制器
    controller = CameraController(enable_mqtt=True)
    controller.run_server()