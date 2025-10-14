# DAS 数据采集平台 - 相机控制系统集成版

## 项目概述

本项目是 DAS (数据采集平台) 相机控制系统的集成版本，结合了 `dap-python-client-sdk` 和 `dap-camera` 的最佳实践，支持：

- **双控制模式**：Web界面(HTTP) + MQTT远程控制
- **多相机管理**：自动检测并管理多台 Intel RealSense D435i 相机
- **精确时间同步**：毫秒级录制时间同步
- **实时视频流**：彩色和深度流的实时传输
- **完整日志系统**：文件和控制台双输出

## 系统要求

- Python 3.10+
- Intel RealSense SDK 2.0
- MQTT Broker (mosquitto 推荐)

## 安装依赖

### 1. 安装Intel RealSense SDK 2.0
从官方下载：https://github.com/IntelRealSense/librealsense/releases
Windows版本已下载至仓库内，可直接运行 `Intel.RealSense.SDK-WIN10-2.56.5.9235.exe` 进行安装

### 2. 安装Python依赖
```bash
pip install -r requirents.txt
```

### 3. 安装MQTT Broker (可选，仅MQTT功能需要)
```bash
# Windows
choco install mosquitto

# Ubuntu/Debian
sudo apt-get install mosquitto mosquitto-clients

# macOS
brew install mosquitto
```

## 核心文件说明

### 主要模块
- `camera_api.py` - 集成相机控制器，支持HTTP和MQTT双模式
- `camera_instance.py` - 集成相机实例类，结合两项目最佳实践
- `dap_client.py` - MQTT客户端封装
- `trans.py` - MQTT数据传输服务
- `config.py` - 系统配置参数
- `log.py` - 日志管理系统
- `utils.py` - 工具函数集合

### 测试脚本
- `test_mqtt_recording.py` - MQTT录制功能测试
- `diagnose_sync.py` - 时间同步性能诊断

### 遗留文件 (待清理)
- `d435i.py` - 原相机类实现 (已被 camera_instance.py 替代)
- `app.py` - 原基础Flask应用 (已被 camera_api.py 替代)

## 使用方法

### 启动相机控制系统
```bash
python camera_api.py
```

系统将自动：
1. 检测连接的 RealSense 相机
2. 启动HTTP服务器 (默认端口 5000)
3. 初始化MQTT客户端 (如果启用)
4. 开始视频流捕获

### Web界面控制

访问 http://127.0.0.1:5000 进入Web管理界面

![相机控制界面](image.png)

功能：
- 实时查看所有相机的彩色/深度视频流
- 一键开始/停止所有相机录制
- 查看相机状态和录制信息

### MQTT远程控制

#### 测试MQTT录制功能
```bash
python test_mqtt_recording.py
```

#### 诊断时间同步性能
```bash
python diagnose_sync.py
```

#### MQTT消息格式
**开始录制**:
```json
{
    "action": "control",
    "type": "prepare", 
    "data": {
        "startTimestampMs": 1694678400000,
        "endTimestampMs": 1694678405000  // 可选，不提供则持续录制
    }
}
```

**停止录制**:
```json
{
    "action": "control",
    "type": "end",
    "data": {
        "endTimestampMs": 1694678405000
    }
}
```

## API 接口

### HTTP API
- `GET /` - Web管理界面
- `GET /cameras` - 获取相机列表和状态
- `GET /video_feed_color/<sn>` - 获取指定相机彩色流
- `GET /video_feed_depth/<sn>` - 获取指定相机深度流
- `POST /api/start_all_record` - 开始所有相机录制
- `POST /api/stop_all_record` - 停止所有相机录制

### MQTT Topics
- 订阅: `/sys/camera/command` - 接收控制命令
- 发布: `/sys/camera` - 发送状态反馈

## 录制文件

录制的视频文件保存在 `dap-camera/static/videoStreams/` 目录下：
- 格式：`RGB_{相机序列号}_{时间戳}.mp4`
- 格式：`Depth_{相机序列号}_{时间戳}.mp4`

## 日志系统

日志文件保存在 `./logs/` 目录下：
- `CameraAPI_*.log` - 主控制器日志
- `CameraInstance_*.log` - 相机实例日志  
- `DAPClient_*.log` - MQTT客户端日志

## 配置说明

在 `config.py` 中可修改：
```python
BROKER = "localhost"        # MQTT Broker地址
BROKER_PORT = 1883         # MQTT Broker端口
DEFAULT_TOPIC = "/sys/camera"   # 系统主题
```

## 故障排除

### 1. 相机连接问题
- 检查相机USB连接
- 确认Intel RealSense SDK已正确安装
- 查看相机权限设置

### 2. MQTT连接失败
- 确认mosquitto服务已启动
- 检查防火墙设置
- 验证MQTT配置参数

### 3. 录制文件问题
- 检查 `dap-camera/static/videoStreams/` 目录权限
- 确认有足够的磁盘空间
- 查看相机实例日志

## 性能优化建议

1. **多相机场景**：建议使用USB 3.0以上接口
2. **网络传输**：调整视频流的JPEG质量参数
3. **存储性能**：使用SSD存储录制文件
4. **系统资源**：监控CPU和内存使用情况