import requests

url = "http://192.168.10.46:8086/sys/upload/uploadFile"
file_path = "r.py"
with open(file_path) as f:
    files = {"file": f}
    response = requests.post(url=url, files=files)
    print(response.text)