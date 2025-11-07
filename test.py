from datetime import datetime, timedelta

def get_next_minute():
    # 获取当前时间
    now = datetime.now()

    # 舍去秒数和微秒数，然后加1分钟，得到下一个整分时间
    next_minute = now.replace(second=0, microsecond=0) + timedelta(minutes=1)

    # 将下一个整分时间转换为毫秒时间戳
    milliseconds_timestamp = int(next_minute.timestamp() * 1000)

    # 将毫秒时间戳转换回容易查看的时间格式
    readable_time = datetime.fromtimestamp(milliseconds_timestamp / 1000).strftime("%Y-%m-%d %H:%M:%S")

    print(f"毫秒时间戳: {milliseconds_timestamp}")
    print(f"易读时间: {readable_time}")
    return milliseconds_timestamp

get_next_minute()