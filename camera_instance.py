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
from config import HEIGHT, FPS, WIDTH, load_wvp_config
import h5py 
import json
import time
from dataclasses import dataclass
from wvp_push import build_push_url_for_serial
from ffmpeg_publisher import FFmpegPublisher


# 创建相机实例专用日志器
logger = create_logger(__name__, "CameraInstance")

@dataclass
class FrameData:
    #rgb: np.ndarray | None
    #depth: np.ndarray
    #depth_vis: np.ndarray
    system_time: float
    depth_ts: float #| None
    depth_domain: str #| None
    depth_frame_number: int #| None
    color_ts: float #| None
    color_domain: str #| None
    color_frame_number: int #| None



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
        self.imu_recording = False
        
        # RealSense 配置
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.imu_pipeline = rs.pipeline()
        self.imu_config = rs.config()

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

        self.frame_metadata_file = None
        self.frame_metadata_path = None
        self.frame_metadata_lock = threading.Lock()

        self.full_imu_path = None
        self.imu_file_lock = threading.Lock()
        self.imu_has_written_record = False

        self.imu_current_file = None
        
        self.wvp_config = load_wvp_config()
        self.wvp_enabled = bool(self.wvp_config.enabled)
        logger.info(f"WVP streaming enabled: {self.wvp_enabled} (host={self.wvp_config.stream_host}, protocol={self.wvp_config.default_protocol})")

        self.wvp_app = None
        self.wvp_stream = None
        self.wvp_url = None
        self._wvp_publisher = None
        if self.wvp_enabled:
            self.wvp_app, self.wvp_stream, self.wvp_url = build_push_url_for_serial(self.sn, config=self.wvp_config)
            logger.info(f"WVP push URL prepared: {self.wvp_url}")


        # 统计信息
        self.frame_counts = {"rgb": 0, "depth": 0}
        
        # 线程
        self.capture_thread = None
        self.imu_thread_running = False
        logger.info(f"相机实例创建成功，SN: {self.sn}")

    def start_flow(self):
        """启动相机流"""
        try:
            logger.info(f"尝试启动相机 {self.sn} 流...")
            self.config.enable_device(self.sn)
            self.imu_config.enable_device(self.sn)
            # 启动流：彩色流 深度流 加速度计 陀螺仪
            self.config.enable_stream(rs.stream.color, WIDTH, HEIGHT, rs.format.bgr8, FPS)
            self.config.enable_stream(rs.stream.depth, WIDTH, HEIGHT, rs.format.z16, FPS)    
            self.imu_config.enable_stream(rs.stream.accel)   # 加速度计@63Hz
            self.imu_config.enable_stream(rs.stream.gyro)   # 陀螺仪@200Hz

            self.pipeline.start(self.config)
            self.imu_pipeline.start(self.imu_config)
            self.running = True
            self.imu_thread_running = True
            
            self.capture_thread = threading.Thread(target=self._capture_loop, daemon=True)
            self.imu_thread = threading.Thread(target=self.imu_capture_loop, daemon=True)
            self.capture_thread.start()
            self.imu_thread.start()
            
            logger.info(f"相机 {self.sn} initialized with color, depth, ({WIDTH} x {HEIGHT} at {FPS} fps) imu initialized at Accel: 63Hz, Gyro: 200Hz")
            return True
            
        except Exception as e:
            logger.error(f"相机 {self.sn} 启动失败: {e}")
            self.running = False
            return False

    def _stop_wvp_stream(self):
        if self._wvp_publisher:
            self._wvp_publisher.stop()
            self._wvp_publisher = None


    def stop_flow(self):
        """停止相机流"""
        if not self.running:
            logger.info(f"相机 {self.sn} 未运行，无需停止")
            return

        logger.info(f"尝试停止相机 {self.sn} 流...")
        self._stop_wvp_stream()
        self.running = False
        self.imu_thread_running = False
        
        if self.capture_thread:
            self.capture_thread.join(timeout=5)
            if self.capture_thread.is_alive():
                logger.warning(f"相机 {self.sn} 的捕获线程未能在规定时间内停止")

        if self.imu_thread:
            self.imu_thread.join(timeout=5)
            if self.imu_thread.is_alive():
                logger.warning(f"相机 {self.sn} 的IMU线程未能在规定时间内停止")

        # todo: 可能有点儿问题
        if self.pipeline or self.imu_pipeline:
            try:
                self.pipeline.stop()
                self.imu_pipeline.stop()
            except:
                pass
            logger.info(f"相机 {self.sn} 流已停止")

        self._stop_recording_internal()

        if self.show_window:
            cv2.destroyAllWindows()

        logger.info(f"相机 {self.sn} 所有资源已清理")

    # def _append_frame(self, record):
    #     if not self.frame_metadata_file:
    #         # if not open, try to open lazily
    #         if not self.frame_metadata_path:
    #             logger.warning("frame_metadata_path not set, skipping metadata write")
    #             return
    #         try:
    #             # append mode to not truncate existing
    #             self.frame_metadata_file = open(self.frame_metadata_path, 'a', encoding='utf-8')
    #         except Exception as e:
    #             logger.error(f"Failed to open frame metadata file: {e}")
    #             self.frame_metadata_file = None
    #             return

    #     record_dict = {
    #         "system_time": record.system_time,
    #         "depth_ts": record.depth_ts,
    #         "depth_domain": record.depth_domain,
    #         "depth_frame_number": record.depth_frame_number,
    #         "color_ts": record.color_ts,
    #         "color_domain": record.color_domain,
    #         "color_frame_number": record.color_frame_number,
    #         "frame_index": self.h5_frame_index
    #     }
    #     try:
    #         with self.frame_metadata_lock:
    #             #logger.warning(f"record {record}")
    #             self.frame_metadata_file.write(json.dumps(record_dict, ensure_ascii=False) + '\n')
    #             # optionally flush periodically; keep inexpensive per-write flush off for performance:
    #             self.frame_metadata_file.flush()
    #     except Exception as e:
    #         logger.error(f"failed to write to the frame json {self.frame_metadata_path}: {e}")

    def imu_capture_loop(self):
        """
        IMU 采集线程主循环
        与 _capture_loop 保持完全一致的状态机逻辑
        """
        logger.info(f"[IMU Thread] IMU capturing thread started, tid={threading.current_thread().ident}")
        try:
            while self.imu_thread_running:
                frames = self.imu_pipeline.wait_for_frames()
                accel_frame = frames.first_or_default(rs.stream.accel)
                gyro_frame  = frames.first_or_default(rs.stream.gyro)

                # -------------------- 状态机：是否应该录制 --------------------
                # 1. MQTT 模式（精确时间同步）
                if self.start_timestamp is not None:
                    should_record_now = self._should_record()   # 与 RGB 完全同一份逻辑
                    # 上升沿：开始录制
                    if should_record_now and not self.imu_recording:
                        self.imu_recording = True
                        actual_start = get_current_timestamp_ms()
                        logger.info(f"🎬 IMU {self.sn} 开始录制 - 计划:{self.start_timestamp}, 实际:{actual_start}, 差异:{actual_start-self.start_timestamp}ms")
                        self._start_imu_recording_internal()    # 新建文件、写头部
                    # 下降沿：停止录制
                    elif not should_record_now and self.imu_recording:
                        actual_stop = get_current_timestamp_ms()
                        logger.info(f"🛑 IMU {self.sn} 停止录制 - 计划:{self.end_timestamp}, 实际:{actual_stop}, 差异:{actual_stop-self.end_timestamp}ms")
                        self._stop_imu_recording_internal()
                        self.imu_recording = False
                        
                # -------------------- 采集 + 录制 --------------------
                if accel_frame:
                    accel_frame = accel_frame.as_motion_frame()
                    a_data = accel_frame.get_motion_data()
                    ts = time.time()
                    imu_accel = {
                        "system_time": ts,
                        "type": "accel",
                        "accel": {
                            "x": float(a_data.x),
                            "y": float(a_data.y),
                            "z": float(a_data.z),
                            "timestamp": float(accel_frame.get_timestamp())
                        }
                    }
                    if self.imu_recording:
                        self._write_imu_record(imu_accel)

                if gyro_frame:
                    gyro_frame = gyro_frame.as_motion_frame()
                    g_data = gyro_frame.get_motion_data()
                    imu_gyro = {
                        "system_time": time.time(),
                        "type": "gyro",
                        "gyro": {
                            "x": float(g_data.x),
                            "y": float(g_data.y),
                            "z": float(g_data.z),
                            "timestamp": float(gyro_frame.get_timestamp())
                        }
                    }
                    if self.imu_recording:
                        self._write_imu_record(imu_gyro)

                # 少量休眠防止空转占满 CPU
                time.sleep(0.002)

        except Exception as e:
            logger.exception(f"[IMU Thread] capture error: {e}")
        finally:
            # 线程退出时确保关闭文件
            self._stop_imu_recording_internal()
            logger.info("[IMU Thread] exited")


    # -------------------- 内部辅助：与 RGB/Depth 对称 --------------------
    def _start_imu_recording_internal(self):
        """新建 IMU json 文件并写开头"""
        with self.imu_file_lock:
            if self.imu_current_file is not None:
                return   # 已经打开
            fname = self.full_imu_path
            self.imu_current_file = open(self.full_imu_path, 'w', encoding='utf-8')
            self.imu_current_file.write('[\n')
            self.imu_has_written_record = False
            logger.info(f"[IMU] 新建录制文件: {fname}")

    def _write_imu_record(self, record: dict):
        """线程安全地写一条 IMU 记录"""
        with self.imu_file_lock:
            if self.imu_current_file is None:
                return
            if self.imu_has_written_record:
                self.imu_current_file.write(',\n')
            json.dump(record, self.imu_current_file, ensure_ascii=False)
            self.imu_has_written_record = True

    def _stop_imu_recording_internal(self):
        """关闭 IMU 文件并写尾部"""
        with self.imu_file_lock:
            if self.imu_current_file is None:
                return
            try:
                self.imu_current_file.write('\n]\n')
                self.imu_current_file.close()
            except Exception as e:
                logger.exception(f"[IMU] 关闭文件失败: {e}")
            finally:
                self.imu_current_file = None
                self.imu_has_written_record = False

    def _publish_to_wvp(self, color_image):
        if not self.wvp_enabled or color_image is None:
            return
        if not self.wvp_url:
            return
        if self._wvp_publisher is None:
            height, width = color_image.shape[:2]
            self._wvp_publisher = FFmpegPublisher(
                url=self.wvp_url,
                config=self.wvp_config,
                width=width,
                height=height,
                fps=FPS,
            )
            self._wvp_publisher.start()
        elif not self._wvp_publisher.active:
            self._wvp_publisher.start()
        try:
            self._wvp_publisher.write_frame(color_image)
        except Exception as exc:
            logger.warning(f"Failed to push frame to WVP: {exc}")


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
                depth_image = np.asanyarray(depth_frame.get_data()) # !!!!!!! depth=depth_image,  # 移除.copy()

                color_timestamp = color_frame.get_timestamp() # !!!!!
                color_timestamp_domain = str(color_frame.get_frame_timestamp_domain()) #!!!!!!
                color_frame_number = color_frame.get_frame_number() # !!!!!
                #color_image_bgr = cv2.cvtColor(color_image, cv2.COLOR_RGB2BGR)

                depth_colormap = cv2.normalize(depth_image, None, 0, 255, cv2.NORM_MINMAX)
                depth_colormap = np.uint8(depth_colormap)
                depth_colormap = cv2.applyColorMap(depth_colormap, cv2.COLORMAP_JET) # !!!!depth_vis=depth_colormap,  # 移除.copy()

                depth_timestamp = depth_frame.get_timestamp() # !!!!!!
                depth_timestamp_domain = str(depth_frame.get_frame_timestamp_domain()) if depth_frame else None # !!!!!!!
                depth_frame_number = depth_frame.get_frame_number()
                
                self._publish_to_wvp(color_image)
                # 更新Flask视频流队列
                self._update_stream_queues(color_image, depth_colormap)
                
                # 处理录制 - MQTT模式的精确时间同步
                if self.start_timestamp is not None:
                    should_record_now = self._should_record()
                    
                    # 状态转换逻辑
                    if should_record_now and not self.recording:
                    # if should_record_now:

                        # logger.info(f"# 状态转换逻辑if should_record_now and not self.recording:")
                        # 应该开始录制但当前未录制
                        self.recording = True
                        actual_start_time = get_current_timestamp_ms()
                        planned_start_time = self.start_timestamp
                        time_diff = actual_start_time - planned_start_time
                        logger.info(f"🎬 相机 {self.sn} 开始录制 - 计划:{planned_start_time}, 实际:{actual_start_time}, 差异:{time_diff}ms")
                        self._start_frame_metadata_internal()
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
                
                
                # 录制帧数据
                if self.recording:
                    frame_payload = FrameData(
                        #rgb=color_image_bgr, # if color_frame else None,  移除.copy()
                        #depth=depth_image,  # 移除.copy()
                        #depth_vis=depth_colormap,  # 移除.copy()
                        system_time=time.time(),
                        depth_ts=depth_timestamp,
                        depth_domain=depth_timestamp_domain,
                        depth_frame_number=depth_frame_number,
                        color_ts=color_timestamp,
                        color_domain=color_timestamp_domain,
                        color_frame_number=color_frame_number
                    )

                    self._append_frame(frame_payload)
                    self._record_frames(color_image, depth_colormap)
                    if self.depth_h5_dataset is not None and self.depth_h5_file is not None:
                        try:
                            self.depth_h5_dataset.resize((self.h5_frame_index + 1, 480, 640))
                            self.depth_h5_dataset[self.h5_frame_index] = depth_image.astype(np.uint16)
                            

                            ts = int(time.time()*1000)
                            self.depth_h5_timestamps.resize((self.h5_frame_index + 1,))
                            self.depth_h5_timestamps[self.h5_frame_index] = ts
                            
                            self.h5_frame_index += 1
                            
                            if self.h5_frame_index % 1000 == 0:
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


    # 1. 生命周期 ------------------------------------------------
    def _start_frame_metadata_internal(self):
        with self.frame_metadata_lock:
            if self.frame_metadata_file is not None:
                return
            self.frame_metadata_file = open(self.frame_metadata_path, 'w', encoding='utf-8')
            logger.info(f"[Meta] 新建 frame jsonl: {self.frame_metadata_path}")

    def _stop_frame_metadata_internal(self):
        with self.frame_metadata_lock:
            if self.frame_metadata_file is None:
                return
            self.frame_metadata_file.close()
            self.frame_metadata_file = None

    # 2. 写数据 ------------------------------------------------
    def _append_frame(self, record: FrameData):
        """线程安全写一行 JSONL"""
        if self.frame_metadata_file is None:          # 生命周期已保证打开，这里只做防御
            return

        record_dict = {
            "system_time": record.system_time,
            "depth_ts": record.depth_ts,
            "depth_domain": record.depth_domain,
            "depth_frame_number": record.depth_frame_number,
            "color_ts": record.color_ts,
            "color_domain": record.color_domain,
            "color_frame_number": record.color_frame_number,
            "frame_index": self.h5_frame_index
        }
        with self.frame_metadata_lock:
            self.frame_metadata_file.write(json.dumps(record_dict, ensure_ascii=False) + '\n')
            # 每 100 帧 flush 一次，平衡性能与安全性
            if self.h5_frame_index % 100 == 0:
                self.frame_metadata_file.flush()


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

        #self._init_h5_writer(timestamp)
        
        if not self.outVedio_RGB.isOpened() or not self.outVedio_Depth.isOpened():
            return {"success": False, "message": "无法打开视频文件进行写入"}

        h5_path = os.path.join(video_dir, f"Depth_{self.sn}_{timestamp}.h5")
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
        
        # if self.imu_enabled and not self.imu_thread_running:
        #     imu_path = os.path.join(os.path.dirname(video_dir), f"imu_{self.sn}_{timestamp}.json")
        #     self.imu_thread_running = True
        #     self.imu_thread = threading.Thread(target=self.imu_capture_loop, daemon=True)
        #     self.imu_thread.start()
        #     logger.info(f"IMU thread starting to output file: {imu_path}")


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

    """
    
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
    """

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
            
            self.frame_metadata_path = os.path.join(video_dir, f'frames_{self.sn}_{timestamp_str}.json')
            self.full_imu_path = os.path.join(video_dir, f'imu_{self.sn}_{timestamp_str}.json')
            # self.imu_current_file = open(self.full_imu_path, 'w', encoding='utf-8')
            # self.imu_current_file.write("[")
            # self.imu_current_file.flush()


            self.outVedio_RGB = cv2.VideoWriter(self.full_color_path, fourcc, FPS, (WIDTH, HEIGHT))
            self.outVedio_Depth = cv2.VideoWriter(self.full_depth_path, fourcc, FPS, (WIDTH, HEIGHT))
            
            if not self.outVedio_RGB.isOpened() or not self.outVedio_Depth.isOpened():
                logger.error(f"VideoWriter 创建失败")
                return False
            
            h5_path = os.path.join(video_dir, f"Depth_{self.sn}_{timestamp_str}.h5")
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
        self.imu_recording = False
        self._record_flag = False
        
        if self.outVedio_RGB:
            self.outVedio_RGB.release()
            self.outVedio_RGB = None
        if self.outVedio_Depth:
            self.outVedio_Depth.release()
            self.outVedio_Depth = None

        self._stop_frame_metadata_internal()
            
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
        # if self.imu_thread_running:
        #     self.imu_thread_running = False
        #     if self.imu_thread:
        #         self.imu_thread.join(timeout=2.0)
        #         if self.imu_thread.is_alive():
        #             logger.warning("IMU thread failed to exit")
        #     self.imu_thread = None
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
