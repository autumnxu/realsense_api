"""
    @project: DAS (数据采集平台)
    @author: pengjie
    @file: utils.py
    @desc: 数据采集平台数据传输服务 Python SDK 工具类封装
    @date: 2025:08:22 14:23:05 
"""
import time

def is_empty(value):
    """
    判断字符串是否为空
    
    Args:
        value: 要检查的值
        
    Returns:
        bool: 如果为空返回True，否则返回False
    """
    if value is None or value == "":
        return True
    else:
        return False
    
def list_is_empty(value):
    """
    判断数组是否为空
    
    Args:
        value: 要检查的列表
        
    Returns:
        bool: 如果为空返回True，否则返回False
    """
    if value is None or len(value) == 0:
        return True
    else:
        return False
    
def get_current_timestamp_ms():
    """
    获取当前时间的毫秒时间戳
    
    Returns:
        int: 当前时间戳(毫秒)
    """
    return int(time.time() * 1000)
