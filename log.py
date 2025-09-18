"""
    @project: DAS (数据采集平台)
    @author: pengjie
    @file: log.py
    @desc: 数据采集平台数据传输服务 Python SDK 日志模块,含控制台打印和文件写入
    @date: 2025:08:22 14:23:05
"""
import logging
import datetime
import os

def create_logger(module_name, logfile_name):
    """
    创建日志记录器，支持文件和控制台输出
    
    Args:
        module_name: 模块名称
        logfile_name: 日志文件名前缀
        
    Returns:
        logger: 配置好的日志记录器
    """
    # 获取当前脚本所在目录，确保logs目录在项目根目录下
    script_dir = os.path.dirname(os.path.abspath(__file__))
    log_dir = os.path.join(script_dir, 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    # 获取当前日期
    current_date_time = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file_path = os.path.join(log_dir, f'{logfile_name}_{current_date_time}.log')
    # 创建日志记录器
    logger = logging.getLogger(module_name)
    logger.setLevel(logging.DEBUG)
    # 创建文件处理器并设置日志级别
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    # 创建控制台处理器并设置日志级别
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    # 配置日志格式，包括文件名和行号
    formatter = logging.Formatter('%(asctime)s - [%(levelname)s] - %(filename)s:%(lineno)d - %(message)s',
                                  datefmt='%Y-%m-%d %H:%M:%S')
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)
    # 将处理器添加到日志记录器
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger
