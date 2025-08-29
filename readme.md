# 安装Intel RealSense SDK 2.0
https://github.com/IntelRealSense/librealsense/releases
Windows版本已下载至仓库内，可直接运行Intel.RealSense.SDK-WIN10-2.56.5.9235.exe进行安装
<<<<<<< HEAD
<<<<<<< HEAD
# 使用方法
## 0 依赖安装
```bash
# python==3.10
pip install pyrealsense2
pip install opencv-python
pip install numpy
pip install flask
```
或运行`pip install -r requirements.txt`

## 文件说明
d435i.py 文件说明了整个相机类的方法与属性
camera_api.py 设置了网页前端进行展示
通过调用find_camera_devices函数，为每一个相机创建实例，实现全体的录制
```
    serial_numbers = find_camera_devices()
    cameras = {} # 存储所有 Camera_D435i 实例的字典

    if not serial_numbers:
        print("未检测到任何 RealSense 设备。应用程序将以无视频流模式启动。")
    else:
        for sn in serial_numbers:
            cam_instance = Camera_D435i(sn=sn)
            if cam_instance.start_flow(): # 尝试启动流，如果失败则跳过此相机
                cameras[sn] = cam_instance
```
## 使用说明
运行camera_api.py
 * Running on http://127.0.0.1:5000

在浏览器运行上面的网址
## 特别关注
![Alt text](image.png)
网页前端可以直接点击开始全部录制与停止全部录制
控制录制时长的代码位于：
d435i.py中
```
def start_record(self):
# ...
    # 启动时间可以加在这里
    self.record_time = time.time()
    self._record_flag = True
# ...
```
```
def stop_record(self):
# ...
    # 结束时间设置可以加在这里
    while time.time() < self.record_time + 15:
        time.sleep(0.001)
    self._record_flag = False
# ...
```
所以只需要保证按开始全部录制与停止全部录制的按钮在15s之内按下即可