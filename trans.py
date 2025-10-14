"""
@project: DAS (数据采集平台)
@author: pengjie
@file: trans.py
@desc: 数据采集平台数据传输服务 Python SDK 数据传输服务 客户端接口
@date: 2025:08:22 14:23:05
@note 待完成看门狗功能,由服务端认证client_id和client_secret,否则此处一直处于lock状态,服务认证通过之后通过on_message设置un_lock
"""

from paho.mqtt import client as paho_mq_client
from paho.mqtt.client import CallbackAPIVersion
import config
from log import create_logger
from utils import is_empty, list_is_empty
import traceback
import json


logger = create_logger(__name__, "DAPClient")


class TransAction:
    CONTROL = "control"
    FEEDBACK = "feedback"


# 数据类型
class TransType:
    STATUS = "status"
    DATA = "data"
    PREPARE = "prepare"
    END = "end"
    def get_attrs():
        return [value for key, value in TransType.__dict__.items() if not key.startswith("__") and not callable(value)]


# 坐标与位姿
class Pose:
    def __init__(self, x, y, z, qx, qy, qz, qw):
        self.x = x
        self.y = y
        self.z = z
        self.qx = qx
        self.qy = qy
        self.qz = qz
        self.qw = qw


# 坐标与位姿加置信度和半径
class PoseSr:
    def __init__(self, x, y, z, qx, qy, qz, qw, s, r):
        self.x = x
        self.y = y
        self.z = z
        self.qx = qx
        self.qy = qy
        self.qz = qz
        self.qw = qw
        self.s = s
        self.r = r


# 数据传输结构
class TransParam:
    def __init__(self, type, data, action="feedback"):
        self.action = action
        self.type = type
        self.data = data


# 数据传输客户端
class Trans:
    def __init__(
        self, client_id, client_secret, sub_topic_list=None, callback_func=None
    ):
        if is_empty(client_id):
            raise ValueError("参数错误")
        self.broker = config.BROKER
        self.broker_port = config.BROKER_PORT
        self.client_id = client_id
        self.client_secret = client_secret
        if not list_is_empty(sub_topic_list) and callback_func is None:
            raise ValueError("参数错误")
        self.sub_topic_list = sub_topic_list
        self.callback_func = callback_func
        self.client = None
        self.connected = False
        # 这里睡眠的原因是因为系统服务在自启动的时候emqx的启动时间比这个脚本的启动时间长，虽然该脚本的自启动服务已经设置了after emqx.service
        # time.sleep(8)
        self.connect()

    # 数据传输服务连接事件回调
    def connect(self):
        try:
            logger.info(
                f"{self.client_id}初始化连接数据传输服务:{self.broker}:{self.broker_port}"
            )
            # 编译器误报
            self.client = paho_mq_client.Client(
                client_id=self.client_id,
                clean_session=True,
                callback_api_version=CallbackAPIVersion.VERSION2,
            )
            self.client.connect(self.broker, self.broker_port)
            self.client.on_connect = self.on_connect
            self.client.on_message = self.on_message
            self.client.on_disconnect = self.on_disconnect
            self.client.loop_start()
        except ConnectionRefusedError:
            logger.error("数据传输服务连接失败")
            # 打印错误堆栈
            traceback.print_exc()

    # 服务连接事件回调
    def on_connect(self, client, userdata, flags, rc, properties):
        if rc == 0:
            logger.info("数据传输服务连接成功")
            self.connected = True
            self.subscribe()

    # 接收到消息事件回调
    def on_message(self, client, userdata, message, properties=None):
        topic = message.topic
        # if topic != config.COMMAND_TOPIC:
        #     logger.error(f"未知topic:{topic}")
        #     return
        content = message.payload.decode("utf-8")
        data = json.loads(content)
        # if data["action"] != TransAction.CONTROL:
        #     logger.error("Action is not valid.")
        #     return
        data_type = data["type"]
        if data_type not in TransType.get_attrs():
            logger.error(f"未知数据类型:{data_type}")
            return
        logger.debug(f"{topic}收到消息:{content}")
        if data_type == TransType.STATUS:
            self.publish(
                topic=config.DEFAULT_TOPIC,
                data=config.READY if self.connected else None,
                type=TransType.STATUS
            )
        else:
            data["topic"] = topic
            self.callback_func(data)

    # 数据传输服务断开事件回调
    def on_disconnect(self, client, userdata, disconnect_flags, rc, properties):
        if rc != 0:
            logger.error("与数据传输服务断开连接")
            self.connected = False

    # 订阅
    def subscribe(self):
        if self.connected:
            self.client.subscribe(config.COMMAND_TOPIC)
            if not list_is_empty(self.sub_topic_list):
                for sub_topic in self.sub_topic_list:
                    self.client.subscribe(sub_topic)
        else:
            logger.error(f"{self.client_id}订阅topic失败,客户端服务未连接")

    # 消息发布
    def publish(self, topic, data, type=TransType.DATA):
        message = TransParam(type, data)
        convert_message = json.dumps(message.__dict__)
        if self.connected:
            logger.debug(f"{topic}发布消息:{convert_message}")
            self.client.publish(topic, convert_message, config.QOS_2)
        else:
            logger.error(f"消息发布失败")
