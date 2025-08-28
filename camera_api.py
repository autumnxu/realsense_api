import pyrealsense2 as rs
import time
import queue
import os
from flask import Flask, render_template, Response, jsonify
import atexit
from r import ResponseUtil    # todo r是做什么的
from d435i import Camera_D435i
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


if __name__ == '__main__':

    app = Flask(__name__)

    @app.route('/')
    def index():
        """渲染主页，动态插入相机序列号列表。"""
        # 将 Python 列表转换为 JavaScript 数组字符串
        camera_serials_js = str(serial_numbers).replace("'", '"')
        return render_template('index.html', camera_serials=camera_serials_js)

    @app.route("/api/start_all_record", methods=["POST"])
    def api_start_all_record():
        """Flask API 端点，用于开始所有相机的视频录制。"""
        results = {}
        all_success = True
        for sn, cam in cameras.items():
            result = cam.start_record()
            results[sn] = result
            if not result["success"]:
                all_success = False
        
        if all_success:
            return jsonify(r.Success(message="所有相机录制已开始。", data=results))
        else:
            return jsonify(r.Error(message="部分相机录制启动失败。", data=results))

    @app.route("/api/stop_all_record", methods=["POST"])
    def api_stop_all_record():
        """Flask API 端点，用于停止所有相机的视频录制。"""
        results = {}
        all_success = True
        for sn, cam in cameras.items():
            result = cam.stop_record()
            results[sn] = result
            if not result["success"]:
                all_success = False

        if all_success:
            return jsonify(r.Success(message="所有相机录制已停止。", data=results))
        else:
            return jsonify(r.Error(message="部分相机录制停止失败。", data=results))

    def generate_frames_from_queue(camera_instance, stream_type):
        """
        生成器函数，用于从指定相机的队列中获取帧以供 Flask 视频流传输。
        """
        print(f"视频流生成器已启动 (SN: {camera_instance.sn}, Type: {stream_type}).")
        target_queue = camera_instance.color_frame_queue if stream_type == "color" else camera_instance.depth_frame_queue
        
        while camera_instance.running: # 只要相机在运行就持续生成帧
            try:
                # 从队列中获取帧，设置超时以避免无限期阻塞
                frame = target_queue.get(timeout=1) 
                yield frame
            except queue.Empty:
                # 队列为空时，继续尝试获取
                continue 
            except Exception as e:
                print(f"相机 {camera_instance.sn} 生成 {stream_type} 帧时发生错误: {e}")
                break # 发生错误时退出生成器
        print(f"视频流生成器已退出 (SN: {camera_instance.sn}, Type: {stream_type}).")

    @app.route('/video_feed_color/<sn>')
    def video_feed_color(sn):
        """提供指定序列号相机的彩色视频流。"""
        cam = cameras.get(sn)
        if cam and cam.running:
            return Response(generate_frames_from_queue(cam, "color"), 
                            mimetype='multipart/x-mixed-replace; boundary=frame')
        return "Camera not found or not running", 404

    @app.route('/video_feed_depth/<sn>')
    def video_feed_depth(sn):
        """提供指定序列号相机的深度视频流。"""
        cam = cameras.get(sn)
        if cam and cam.running:
            return Response(generate_frames_from_queue(cam, "depth"), 
                            mimetype='multipart/x-mixed-replace; boundary=frame')
        return "Camera not found or not running", 404
    
    serial_numbers = find_camera_devices()
    cameras = {} # 存储所有 Camera_D435i 实例的字典

    if not serial_numbers:
        print("未检测到任何 RealSense 设备。应用程序将以无视频流模式启动。")
    else:
        for sn in serial_numbers:
            cam_instance = Camera_D435i(sn=sn)
            if cam_instance.start_flow(): # 尝试启动流，如果失败则跳过此相机
                cameras[sn] = cam_instance
            else:
                print(f"相机 {sn} 启动失败，将跳过。")

        if not cameras: # 如果所有相机都启动失败
            print("所有检测到的 RealSense 设备启动失败。应用程序将以无视频流模式启动。")

    # 使用 atexit 注册清理函数，确保在 Flask 应用退出时停止所有相机流并清理资源
    def cleanup_all_cameras():
        print("应用程序退出中，停止所有相机流...")
        for sn, cam in cameras.items():
            cam.stop_flow()
        print("所有相机流已停止。")
    atexit.register(cleanup_all_cameras)

    # 启动 Flask 应用
    print("Flask 应用已启动。访问 http://127.0.0.1:5000")
    # host='0.0.0.0' 使应用可以在外部访问，debug=False 适用于生产环境
    app.run(debug=False, host='0.0.0.0', port=5000)