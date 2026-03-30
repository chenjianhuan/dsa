import json
import re

import requests

try:
    import psutil
except ImportError:  # Optional when using manual code input on macOS/Linux.
    psutil = None


APP_ID = "wx7878e855bec324c1"


def get_all_processes():
    if psutil is None:
        return []

    processes = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            process_info = proc.info
            if process_info["name"] == "WeChat.exe":
                processes.append(process_info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass
    return processes


def _fetch_code_from_helper(pid, appid=APP_ID):
    url = f"http://127.0.0.1:{pid + 1}/mili"
    payload = {"事件类型": "小程序取参数", "appid": appid}
    json_data = json.dumps(payload, ensure_ascii=False).encode("utf-16")
    response = requests.post(url, data=json_data, timeout=5)
    response.encoding = "utf-16"
    code = re.search(r'(?<="code\\":\\")(.+?)(?=\\",\\"err_msg\\")', response.text)
    name = re.search(r"(?<=来源昵称\[)(.+?)(?=\])", response.text)
    if not code or not name:
        raise ValueError(f"failed to parse code payload from pid {pid}")
    return [name.group(), code.group()]


def get_code(appid=APP_ID):
    code_list = []
    for pid in get_all_processes():
        try:
            code_list.append(_fetch_code_from_helper(pid, appid=appid))
        except Exception as exc:
            print(exc)
    return code_list


def build_manual_code_list(code, name="manual"):
    code = (code or "").strip()
    if not code:
        return []
    return [[name, code]]
