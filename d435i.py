import pyrealsense2 as rs
import numpy as np
import cv2
from threading import Thread, Timer
import time
import queue
import os

class Camera_D435i():
    """
    RealSense D435i 相机控制类，负责视频流捕获、队列管理和视频录制。
    支持彩色流和深度流，可选实时显示。
    """
    def __init__(self, sn: str, show_window: bool = False):
        # attribute
        self.sn = sn
        self.show_window = show_window  # 是否实时显示窗口
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.align = rs.align(rs.stream.color)

        # 队列
        self.color_frame_queue = queue.Queue(maxsize=10)
        self.depth_frame_queue = queue.Queue(maxsize=10)

        # 录制属性
        self._record_flag = False
        self.color_filename = None
        self.depth_filename = None
        self.fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        self.outVedio_RGB = None
        self.outVedio_Depth = None

        # 线程属性
        self.running = False
        self.capture_thread_obj = None

        print(f"Camera_D435i 实例创建成功，SN: {self.sn}")

    def start_flow(self):
        """启动 RealSense 相机流。"""
        print(f"尝试启动 RealSense 相机 {self.sn} 流...")
        self.config.enable_device(self.sn)
        self.config.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 15)
        self.config.enable_stream(rs.stream.depth, 1280, 720, rs.format.z16, 15)
        try:
            self.pipeline.start(self.config)
            self.running = True
            self.capture_thread_obj = Thread(target=self.capture_thread, daemon=True)
            self.capture_thread_obj.start()
            print(f"RealSense 相机 {self.sn} 流已启动。")
            return True
        except Exception as e:
            print(f"启动相机 {self.sn} 流时发生错误: {e}")
            self.running = False
            return False

    def stop_flow(self):
        """停止 RealSense 相机流。"""
        if not self.running:
            print(f"相机 {self.sn} 未运行，无需停止。")
            return

        print(f"尝试停止 RealSense 相机 {self.sn} 流...")
        self.running = False
        if self.capture_thread_obj:
            self.capture_thread_obj.join(timeout=5)
            if self.capture_thread_obj.is_alive():
                print(f"警告: 相机 {self.sn} 的捕获线程未能在规定时间内停止。")

        if self.pipeline:
            self.pipeline.stop()
            print(f"相机 {self.sn} 流已停止。")

        self._stop_recording_internal()

        if self.show_window:
            cv2.destroyAllWindows()

        print(f"相机 {self.sn} 所有资源已清理。")

    @property
    def record_flag(self):
        return self._record_flag

    @record_flag.setter
    def record_flag(self, value):
        self._record_flag = value

    def _stop_recording_internal(self):
        if self.outVedio_RGB:
            self.outVedio_RGB.release()
            self.outVedio_RGB = None
        if self.outVedio_Depth:
            self.outVedio_Depth.release()
            self.outVedio_Depth = None
        self._record_flag = False

    def capture_thread(self):
        """捕获线程。"""
        print(f"捕获线程 (SN: {self.sn}) 已启动。")
        try:
            while self.running:
                frames = self.pipeline.wait_for_frames()
                processed_frames = self.align.process(frames)

                color_frame = processed_frames.get_color_frame()
                depth_frame = processed_frames.get_depth_frame()
                if not color_frame or not depth_frame:
                    continue

                color_image = np.asanyarray(color_frame.get_data())
                depth_image = np.asanyarray(depth_frame.get_data())

                depth_colormap = cv2.normalize(depth_image, None, 0, 255, cv2.NORM_MINMAX)
                depth_colormap = np.uint8(depth_colormap)
                depth_colormap = cv2.applyColorMap(depth_colormap, cv2.COLORMAP_JET)

                # --- Flask 推流 ---
                _, buffer_color = cv2.imencode('.jpg', color_image, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                stream_frame_color = (b'--frame\r\n'
                                      b'Content-Type: image/jpeg\r\n\r\n' + buffer_color.tobytes() + b'\r\n')
                _, buffer_depth = cv2.imencode('.jpg', depth_colormap, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
                stream_frame_depth = (b'--frame\r\n'
                                      b'Content-Type: image/jpeg\r\n\r\n' + buffer_depth.tobytes() + b'\r\n')

                for q, frame in [(self.color_frame_queue, stream_frame_color),
                                 (self.depth_frame_queue, stream_frame_depth)]:
                    try:
                        q.put(frame, block=False)
                    except queue.Full:
                        q.get(block=False)
                        q.put(frame, block=False)

                # --- 视频录制 ---
                if self.record_flag:
                    if self.outVedio_RGB and self.outVedio_RGB.isOpened():
                        self.outVedio_RGB.write(color_image)
                    if self.outVedio_Depth and self.outVedio_Depth.isOpened():
                        self.outVedio_Depth.write(depth_colormap)

                # --- 实时显示 ---
                if self.show_window:
                    cv2.imshow(f"Color {self.sn}", color_image)
                    cv2.imshow(f"Depth {self.sn}", depth_colormap)
                    if cv2.waitKey(1) & 0xFF == ord('q'):  # 按 q 退出
                        self.stop_flow()
                        break

        finally:
            print(f"捕获线程 (SN: {self.sn}) 即将退出。")
            self._stop_recording_internal()

    def start_record(self, start_at: float = None):
        if self.record_flag:
            return {"success": False, "message": f"相机 {self.sn} 已在录制"}

        fps, width, height = 15, 1280, 720
        os.makedirs('./static/videoStreams', exist_ok=True)

        timestamp = int(time.time())
        self.color_filename = f'videoStreams/RGB_{self.sn}_{timestamp}.mp4'
        self.depth_filename = f'videoStreams/Depth_{self.sn}_{timestamp}.mp4'

        full_color_path = f'./static/{self.color_filename}'
        full_depth_path = f'./static/{self.depth_filename}'

        self.outVedio_RGB = cv2.VideoWriter(full_color_path, self.fourcc, fps, (width, height))
        self.outVedio_Depth = cv2.VideoWriter(full_depth_path, self.fourcc, fps, (width, height))

        if not self.outVedio_RGB.isOpened() or not self.outVedio_Depth.isOpened():
            return {"success": False, "message": "无法打开视频文件进行写入"}

        # 设置启动时间
        if start_at is None:
            # 立即开始
            self.record_time = time.time()
            self._record_flag = True
        else:
            # 等待到 start_at 时刻再开始
            self.record_time = start_at
            def delayed_start():
                self._record_flag = True
            print(f"相机 {self.sn} 按计划在 {time.strftime('%H:%M:%S', time.localtime(start_at))} 开始录制")

            delay = max(0, start_at - time.time())
            Timer(delay, delayed_start).start()

        print(f"相机 {self.sn} 已准备录制到 {full_color_path}, {full_depth_path}")
        return {"success": True, "record_time": self.record_time}


    def stop_record(self, stop_time=None):
        if not self.record_flag:
            return {"success": False, "message": f"相机 {self.sn} 未在录制"}

        if stop_time is None:
            # 立即停止
            self._record_flag = False
            self._stop_recording_internal()
            return {"success": True, "message": f"相机 {self.sn} 已立即停止录制"}

        # 异步等待，到达目标时间时再停止
        Thread(target=self._delayed_stop, args=(stop_time,), daemon=True).start()
        return {"success": True, "message": f"相机 {self.sn} 将在 {stop_time:.3f} 停止录制"}
        

    def _delayed_stop(self, stop_time):
        while time.time() < stop_time:
            time.sleep(0.001)   # 毫秒级轮询
        self._record_flag = False
        self._stop_recording_internal()



if __name__ == '__main__':
    cam = Camera_D435i("241222077151", show_window=True)
    cam.start_flow()
    time.sleep(5)
    # cam.start_record()
    # time.sleep(5)
    # cam.stop_record()
    # cam.stop_flow()
