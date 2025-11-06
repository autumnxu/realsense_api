"""
@project: DAS (数据采集平台) - 相机实例集成版
@author: pengjie, yurun
@file: camera_instance.py  
@desc: 集成相机实例类 - 结合两个项目的最佳实践
@date: 2025:09:14
"""

import pyrealsense2 as rs
import cv2
import numpy as np
import queue
import os
import threading
import time
from utils import get_current_timestamp_ms
from log import create_logger
from config import HEIGHT, FPS, WIDTH
import h5py 
import json
import time
from dataclasses import dataclass


# 创建相机实例专用日志器
logger = create_logger(__name__, "CameraInstance")

@dataclass
class FrameData:
    rgb: np.ndarray | None
    depth: np.ndarray
    depth_vis: np.ndarray
    system_time: float
    depth_ts: float | None
    depth_domain: str | None
    depth_frame_number: int | None
    color_ts: float | None
    color_domain: str | None
    color_frame_number: int | None



class CameraInstance:
    """
    集成相机实例类 - 结合两个项目的最佳实践
    功能: 视频流捕获、MQTT录制控制、HTTP视频流、精确时间同步
    """
    def __init__(self, sn, show_window=False):
        self.sn = sn
        #self.perspective = -1
        self.show_window = show_window
        self.running = False
        self.recording = False
        
        # RealSense 配置
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.align = rs.align(rs.stream.color)
        
        # 帧队列 - 用于Flask视频流
        self.color_frame_queue = queue.Queue(maxsize=10)
        self.depth_frame_queue = queue.Queue(maxsize=10)
        
        # 录制相关
        self.start_timestamp = None
        self.end_timestamp = None
        self.record_time = None
        self._record_flag = False
        
        # 视频写入器
        self.fourcc = cv2.VideoWriter_fourcc(*'H264')
        self.outVedio_RGB = None
        self.outVedio_Depth = None
        self.color_filename = None
        self.depth_filename = None

        self.depth_h5_file = None
        self.depth_h5_dataset = None
        self.depth_h5_timestamps = None
        self.h5_frame_index = 0
        self.full_h5_path = None
        # 统计信息
        self.frame_counts = {"rgb": 0, "depth": 0}
        
        # 线程
        self.capture_thread = None
        
        logger.info(f"相机实例创建成功，SN: {self.sn}")

    def start_flow(self):
        """启动相机流"""
        try:
            logger.info(f"尝试启动相机 {self.sn} 流...")
            self.config.enable_device(self.sn)
            self.config.enable_stream(rs.stream.color, WIDTH, HEIGHT, rs.format.bgr8, FPS)
            self.config.enable_stream(rs.stream.depth, WIDTH, HEIGHT, rs.format.z16, FPS)
            
            self.imu_pipeline = rs.pipeline()
            self.imu_config = rs.config()
            # 明确指定IMU采样率
            self.imu_config.enable_stream(rs.stream.accel)   # 加速度计@63Hz
            self.imu_config.enable_stream(rs.stream.gyro)   # 陀螺仪@200Hz
            imu_profile = self.imu_pipeline.start(self.imu_config)
            self.imu_enabled = True
            
            self.pipeline.start(self.config)
            self.running = True
            
            self.capture_thread = threading.Thread(target=self._capture_loop, daemon=True)
            self.capture_thread.start()
            
            logger.info(f"相机 {self.sn} initialized with color, depth, ({WIDTH} x {HEIGHT} at {FPS} fps) imu initialized at Accel: 63Hz, Gyro: 200Hz")
            return True
            
        except Exception as e:
            logger.error(f"相机 {self.sn} 启动失败: {e}")
            self.running = False
            return False

    def stop_flow(self):
        """停止相机流"""
        if not self.running:
            logger.info(f"相机 {self.sn} 未运行，无需停止")
            return

        logger.info(f"尝试停止相机 {self.sn} 流...")
        self.running = False
        
        if self.capture_thread:
            self.capture_thread.join(timeout=5)
            if self.capture_thread.is_alive():
                logger.warning(f"相机 {self.sn} 的捕获线程未能在规定时间内停止")

        if self.pipeline:
            try:
                self.pipeline.stop()
            except:
                pass
            logger.info(f"相机 {self.sn} 流已停止")

        self._stop_recording_internal()

        if self.show_window:
            cv2.destroyAllWindows()

        logger.info(f"相机 {self.sn} 所有资源已清理")

    def _capture_loop(self):
        """捕获循环 - 核心处理逻辑"""
        logger.info(f"捕获线程 (SN: {self.sn}) 已启动")
        try:
            while self.running:
                frames = self.pipeline.wait_for_frames()
                aligned_frames = self.align.process(frames)
                
                color_frame = aligned_frames.get_color_frame()
                depth_frame = aligned_frames.get_depth_frame()
                
                if not color_frame or not depth_frame:
                    continue
                
                # 转换为numpy数组
                color_image = np.asanyarray(color_frame.get_data())
                depth_image = np.asanyarray(depth_frame.get_data())
                depth_colormap = cv2.normalize(depth_image, None, 0, 255, cv2.NORM_MINMAX)
                depth_colormap = np.uint8(depth_colormap)
                depth_colormap = cv2.applyColorMap(depth_colormap, cv2.COLORMAP_JET)
                
                # 更新Flask视频流队列
                self._update_stream_queues(color_image, depth_colormap)
                
                # 处理录制 - MQTT模式的精确时间同步
                if self.start_timestamp is not None:
                    current_time = get_current_timestamp_ms()
                    should_record_now = self._should_record()
                    
                    # 状态转换逻辑
                    if should_record_now and not self.recording:

                        # logger.info(f"# 状态转换逻辑if should_record_now and not self.recording:")
                        # 应该开始录制但当前未录制
                        self.recording = True
                        actual_start_time = get_current_timestamp_ms()
                        planned_start_time = self.start_timestamp
                        time_diff = actual_start_time - planned_start_time
                        logger.info(f"🎬 相机 {self.sn} 开始录制 - 计划:{planned_start_time}, 实际:{actual_start_time}, 差异:{time_diff}ms")
                    elif not should_record_now and self.recording:
                        # 应该停止录制但当前仍在录制
                        actual_stop_time = get_current_timestamp_ms()
                        planned_stop_time = self.end_timestamp if self.end_timestamp else "手动停止"
                        if self.end_timestamp:
                            time_diff = actual_stop_time - self.end_timestamp
                            logger.info(f"🛑 相机 {self.sn} 停止录制 - 计划:{planned_stop_time}, 实际:{actual_stop_time}, 差异:{time_diff}ms")
                        else:
                            logger.info(f"🛑 相机 {self.sn} 手动停止录制 - 时间:{actual_stop_time}")
                        self._stop_recording_internal()
                
                # HTTP API模式的录制（兼容原dap-camera）
                if self._record_flag:
                    self.recording = True
                
                # 录制帧数据
                if self.recording:
                    self._record_frames(color_image, depth_colormap)
                    if self.depth_h5_dataset is not None and self.depth_h5_file is not None:
                        try:
                            self.depth_h5_dataset.resize((self.h5_frame_index + 1, 480, 640))
                            self.depth_h5_dataset[self.h5_frame_index] = depth_image.astype(np.uint16)
                            

                            ts = int(time.time()*1000)
                            self.depth_h5_timestamps.resize((self.h5_frame_index + 1,))
                            self.depth_h5_timestamps[self.h5_frame_index] = ts
                            
                            self.h5_frame_index += 1
                            
                            if self.h5_frame_index % 100 == 0:
                                self.depth_h5_file.flush()
                                logger.info(f"HDF5 depth frame at {self.h5_frame_index}")
                        except Exception as e:
                            logger.error(f"HDF5 write error: {e}")

                                        
                # 实时显示
                if self.show_window:
                    cv2.imshow(f"Color {self.sn}", color_image)
                    cv2.imshow(f"Depth {self.sn}", depth_colormap)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        self.stop_flow()
                        break
                        
        except Exception as e:
            logger.error(f"相机 {self.sn} 捕获错误: {e}")
            import traceback
            traceback.print_exc()
        finally:
            logger.info(f"捕获线程 (SN: {self.sn}) 即将退出")
            self._stop_recording_internal()

    def _update_stream_queues(self, color_image, depth_colormap):
        """更新Flask视频流队列"""
        # 编码为JPEG
        _, color_buffer = cv2.imencode('.jpg', color_image, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        _, depth_buffer = cv2.imencode('.jpg', depth_colormap, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        
        # 生成流数据
        color_frame = (b'--frame\r\n'
                      b'Content-Type: image/jpeg\r\n\r\n' + color_buffer.tobytes() + b'\r\n')
        depth_frame = (b'--frame\r\n'
                      b'Content-Type: image/jpeg\r\n\r\n' + depth_buffer.tobytes() + b'\r\n')
        
        # 更新队列（丢弃旧帧避免堆积）
        for q, frame in [(self.color_frame_queue, color_frame), (self.depth_frame_queue, depth_frame)]:
            try:
                q.put(frame, block=False)
            except queue.Full:
                try:
                    q.get(block=False)
                    q.put(frame, block=False)
                except queue.Empty:
                    pass

    def get_stream(self, stream_type):
        """获取视频流数据 - 用于Flask路由"""
        target_queue = self.color_frame_queue if stream_type == 'color' else self.depth_frame_queue
        
        while self.running:
            try:
                frame = target_queue.get(timeout=1)
                yield frame
            except queue.Empty:
                continue

    def _should_record(self):
        """判断是否应该录制 - MQTT模式"""
        current_time = get_current_timestamp_ms()
        
        if self.start_timestamp is None:
            return False
        
        if current_time < self.start_timestamp:
            return False
        
        if self.end_timestamp and current_time >= self.end_timestamp:
            return False

        return True

    def _record_frames(self, color_image, depth_colormap):
        """录制帧数据"""
        try:
            # 录制RGB帧
            if self.outVedio_RGB and self.outVedio_RGB.isOpened():
                self.outVedio_RGB.write(color_image)
                self.frame_counts["rgb"] += 1
            
            # 录制深度帧
            if self.outVedio_Depth and self.outVedio_Depth.isOpened():
                self.outVedio_Depth.write(depth_colormap)
                self.frame_counts["depth"] += 1
                    
        except Exception as e:
            logger.error(f"录制帧数据错误: {e}")
            self._stop_recording_internal()

    # HTTP API模式的录制方法（兼容原dap-camera）
    def start_record(self, start_at=None):
        """开始录制 - HTTP API模式"""
        if self._record_flag:
            return {"success": False, "message": f"相机 {self.sn} 已在录制"}

       
        # 使用绝对路径，确保录制文件保存在dap-camera目录内
        script_dir = os.path.dirname(os.path.abspath(__file__))
        video_dir = os.path.join(script_dir, 'static', 'videoStreams')
        os.makedirs(video_dir, exist_ok=True)

        timestamp = int(start_at) if start_at else int(time.time() * 1000)
        self.color_filename = f'videoStreams/RGB_{self.sn}_{timestamp}.mp4'
        self.depth_filename = f'videoStreams/Depth_{self.sn}_{timestamp}.mp4'

        self.full_color_path = os.path.join(video_dir, f'RGB_{self.sn}_{timestamp}.mp4')
        self.full_depth_path = os.path.join(video_dir, f'Depth_{self.sn}_{timestamp}.mp4')
        self.outVedio_RGB = cv2.VideoWriter(self.full_color_path, self.fourcc, FPS, (WIDTH, HEIGHT))
        self.outVedio_Depth = cv2.VideoWriter(self.full_depth_path, self.fourcc, FPS, (WIDTH, HEIGHT))

        self._init_h5_writer(timestamp)
        
        if not self.outVedio_RGB.isOpened() or not self.outVedio_Depth.isOpened():
            return {"success": False, "message": "无法打开视频文件进行写入"}

        if start_at is None:
            # 立即开始
            self.record_time = time.time()
            self._record_flag = True
        else:
            # 等待到指定时间开始
            self.record_time = start_at
            def delayed_start():
                self._record_flag = True
            logger.info(f"相机 {self.sn} 按计划在 {time.strftime('%H:%M:%S', time.localtime(start_at))} 开始录制")

            delay = max(0, start_at - time.time())
            threading.Timer(delay, delayed_start).start()

        logger.info(f"相机 {self.sn} 已准备录制到 {self.full_color_path}, {self.full_depth_path}")
        return {"success": True, "record_time": self.record_time}

    def _init_h5_writer(self, timestamp_ms):
        try:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            video_dir = os.path.join(script_dir, 'static', 'videoStreams')
            os.makedirs(video_dir, exist_ok=True)
            
            h5_path = os.path.join(video_dir, f"Depth_{self.sn}_{timestamp_ms}.h5")
            self.full_h5_path = h5_path
            self.depth_h5_file = h5py.File(h5_path, 'w')
            

            self.depth_h5_dataset = self.depth_h5_file.create_dataset(
                'depth_raw', shape=(0, HEIGHT, WIDTH), maxshape=(None, HEIGHT, WIDTH),
                dtype=np.uint16, chunks=(1, HEIGHT, WIDTH), compression='gzip', compression_opts=4
            )
            self.depth_h5_timestamps = self.depth_h5_file.create_dataset(
                'timestamps', shape=(0,), maxshape=(None,), dtype=np.float64,
                chunks=(1024,), compression='gzip', compression_opts=4
            )
            self.h5_frame_index = 0
            
            logger.info(f"HDF5 depth file initialized: {h5_path}")
        except Exception as e:
            logger.error(f"HDF5 depth file failed to initialized: {e}")


    def stop_record(self, stop_time=None):
        """停止录制 - HTTP API模式"""
        if not self._record_flag:
            return {"success": False, "message": f"相机 {self.sn} 未在录制"}

        if stop_time is None:
            # 立即停止
            self._record_flag = False
            self._stop_recording_internal()
            return {"success": True, "message": f"相机 {self.sn} 已立即停止录制"}

        # 异步等待，到达目标时间时再停止
        threading.Thread(target=self._delayed_stop, args=(stop_time,), daemon=True).start()
        return {"success": True, "message": f"相机 {self.sn} 将在 {stop_time:.3f} 停止录制"}

    def _delayed_stop(self, stop_time):
        """延迟停止录制"""
        while time.time() < stop_time:
            time.sleep(0.001)
        self._record_flag = False
        self._stop_recording_internal()

    # MQTT模式的录制方法
    def start_recording(self, start_timestamp, end_timestamp=None):
        """开始录制 - MQTT模式"""
        try:
            self.start_timestamp = start_timestamp
            self.end_timestamp = end_timestamp
            
            # 创建输出目录 - 使用绝对路径确保在dap-camera目录内
            script_dir = os.path.dirname(os.path.abspath(__file__))
            video_dir = os.path.join(script_dir, 'static', 'videoStreams')
            os.makedirs(video_dir, exist_ok=True)
            
            # 准备录制文件
            fourcc = cv2.VideoWriter_fourcc(*'H264')
            timestamp_str = str(start_timestamp)
            
            self.full_color_path = os.path.join(video_dir, f'RGB_{self.sn}_{timestamp_str}.mp4')
            self.full_depth_path = os.path.join(video_dir, f'Depth_{self.sn}_{timestamp_str}.mp4')
            

            self.outVedio_RGB = cv2.VideoWriter(self.full_color_path, fourcc, 30, (WIDTH, HEIGHT))
            self.outVedio_Depth = cv2.VideoWriter(self.full_depth_path, fourcc, 30, (WIDTH, HEIGHT))
            self._init_h5_writer(start_timestamp)
            if not self.outVedio_RGB.isOpened() or not self.outVedio_Depth.isOpened():
                logger.error(f"VideoWriter 创建失败")
                return False
            
            logger.info(f"相机 {self.sn} MQTT录制准备完成")
            return True
            
        except Exception as e:
            logger.error(f"相机 {self.sn} MQTT录制准备失败: {e}")
            return False

    def stop_recording(self, end_timestamp=None):
        """停止录制 - MQTT模式"""
        if end_timestamp:
            self.end_timestamp = end_timestamp
    #!!!!!
    def _stop_recording_internal(self):
        """内部停止录制方法"""
        # 显示统计信息
        rgb_frames = self.frame_counts["rgb"]
        depth_frames = self.frame_counts["depth"]
        expected_frames = 0
        
        if self.start_timestamp and self.end_timestamp:
            duration_ms = self.end_timestamp - self.start_timestamp
            expected_frames = int((duration_ms / 1000.0) * 30)  # 30 FPS
        
        if rgb_frames > 0 or depth_frames > 0:
            logger.info(f"📊 相机 {self.sn} 录制统计:")
            logger.info(f"   RGB帧数: {rgb_frames}, Depth帧数: {depth_frames}")
            if expected_frames > 0:
                logger.info(f"   预期帧数: {expected_frames} (基于30FPS)")
        
        self.recording = False
        self._record_flag = False
        
        if self.outVedio_RGB:
            self.outVedio_RGB.release()
            self.outVedio_RGB = None
        if self.outVedio_Depth:
            self.outVedio_Depth.release()
            self.outVedio_Depth = None
            
        if self.depth_h5_file:
            try:
                self.depth_h5_file.flush()
                self.depth_h5_file.close()
                logger.info(f"HDF5 file closed -- {self.h5_frame_index} frame in total")
            except Exception as e:
                logger.error(f"failed to close HDF5 file: {e}")
            finally:
                self.depth_h5_file = None
                self.depth_h5_dataset = None
                self.depth_h5_timestamps = None
                self.h5_frame_index = 0
        # 重置统计信息
        self.frame_counts = {"rgb": 0, "depth": 0}
        
        logger.info(f"相机 {self.sn} 录制停止")

    @property
    def record_flag(self):
        """录制标志属性"""
        return self._record_flag

    @record_flag.setter
    def record_flag(self, value):
        """设置录制标志"""
        self._record_flag = value
