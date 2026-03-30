# -*- coding: utf-8 -*-

import argparse
import ast
import copy
import json
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL 1.1.1+.*")

import execjs
import requests
from bs4 import BeautifulSoup
from loguru import logger

import config
import getCode

BASE_DIR = Path(__file__).resolve().parent
JS_CODE = (BASE_DIR / "vnfudivnis.js").read_text(encoding="utf-8")
DEFAULT_TASK_FILE = BASE_DIR / "data.txt"
DEFAULT_TIMEOUT = 10

headers = {
    "Content-Type": "application/json",
    "Referer": "https://servicewechat.com/wx7878e855bec324c1/9/page-frame.html",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/107.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) XWEB/8555",
    "xweb_xhr": "1",
}


def parse_args():
    parser = argparse.ArgumentParser(description="PUMCH registration lock script")
    parser.add_argument(
        "--task-file",
        default=str(DEFAULT_TASK_FILE),
        help="Path to task file. Each non-empty line must be ['doctor_name', 'YYYY-MM-DD', 'clinic_name'].",
    )
    parser.add_argument("--code", help="Manual mini-program login code. Required on macOS/Linux unless Windows helper works.")
    parser.add_argument("--name", default="manual", help="Display name used with --code.")
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=1.0,
        help="Seconds to wait between schedule polls when no matching slot is found.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=5,
        help="Maximum concurrent tasks.",
    )
    return parser.parse_args()


def load_tasks(task_file):
    path = Path(task_file).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"task file not found: {path}")

    tasks = []
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            task = ast.literal_eval(line)
        except Exception as exc:
            raise ValueError(f"invalid task line {line_no}: {line}") from exc
        if not isinstance(task, (list, tuple)) or len(task) != 3:
            raise ValueError(
                f"invalid task line {line_no}: expected [doctor_name, date, clinic_name], got {task!r}"
            )
        doctor_name, date, clinic_name = [str(item).strip() for item in task]
        if not doctor_name or not date or not clinic_name:
            raise ValueError(f"invalid task line {line_no}: empty value found in {task!r}")
        tasks.append([doctor_name, date, clinic_name])

    if not tasks:
        raise ValueError(f"task file is empty: {path}")
    return tasks


def load_accounts(args):
    manual_accounts = getCode.build_manual_code_list(args.code, name=args.name)
    if manual_accounts:
        return manual_accounts

    auto_accounts = getCode.get_code()
    if auto_accounts:
        return auto_accounts

    raise RuntimeError(
        "no mini-program code available. On macOS/Linux, pass --code manually. "
        "On Windows, ensure the WeChat helper is available."
    )


def merge_lists(code_list, info_list):
    if len(code_list) == len(info_list):
        return [account + task for account, task in zip(code_list, info_list)]

    if len(info_list) == 1:
        task = info_list[0]
        return [account + task for account in code_list]

    raise ValueError(
        f"account/task count mismatch: accounts={len(code_list)}, tasks={len(info_list)}. "
        "Use one task for all accounts, or keep both counts equal."
    )


def parse_schedules(xml_content):
    soup = BeautifulSoup(xml_content, "xml")
    schedules = soup.find_all("Schedule")
    result_list = []
    for schedule in schedules:
        schedule_code = schedule.find("scheduleCode").text.strip()
        schedule_date = schedule.find("scheduleDate").text.strip()
        department_name = schedule.find("departmentName").text.strip()
        session_name = schedule.find("sessionName").text.strip()
        available_num = schedule.find("availableNum").text.strip()
        fee_sum = schedule.find("feeSum").text.strip()
        clinic_group_name = schedule.find("clinicGroupName").text.strip()
        schedule_token = schedule.find("scheduleToken").text.strip()
        doctor_name = schedule.find("doctorName").text.strip()
        schedule_dict = {
            "scheduleCode": schedule_code,
            "scheduleDate": schedule_date,
            "departmentName": department_name,
            "sessionName": session_name,
            "availableNum": available_num,
            "feeSum": fee_sum,
            "clinicGroupName": clinic_group_name,
            "scheduleToken": schedule_token,
            "doctorName": doctor_name,
        }
        result_list.append(schedule_dict)
    return result_list


def extract_department_info(xml_data):
    soup = BeautifulSoup(xml_data, "xml")
    items = soup.find_all("Item")
    result = []
    for item in items:
        data = {
            "departmentId": item.find("departmentId").get_text(strip=True) if item.find("departmentId") else "",
            "departmentName": item.find("departmentName").get_text(strip=True) if item.find("departmentName") else "",
            "clinicGroupName": item.find("clinicGroupName").get_text(strip=True)
            if item.find("clinicGroupName")
            else "",
            "clinicGroupId": item.find("clinicGroupId").get_text(strip=True) if item.find("clinicGroupId") else "",
        }
        result.append(data)
    return result


def get_doctor_codes(xml_content):
    soup = BeautifulSoup(xml_content, "xml")
    return [code.get_text(strip=True) for code in soup.find_all("doctorCode")]


def judge(data):
    if "data" in data["data"] and "data" in data["data"]["data"]:
        if "成功" in data["data"]["data"]["data"]:
            return True
        return "infalse"
    return False


def login(code, proxy):
    url = "https://wxxcx.pumch.cn/hf-hospital/wechatMini/wechatLogin"
    data = {
        "appId": "wx7878e855bec324c1",
        "code": code,
        "terminalId": "wx_mini_client",
        "deviceId": "17433940584045534318",
        "deviceModel": "microsoft",
    }
    response = requests.post(url, headers=headers, data=json.dumps(data), proxies=proxy, timeout=DEFAULT_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") == 20000:
        return payload["data"]
    raise RuntimeError(f"wechat login failed: {payload}")


def send_request(app_id, body, method, token, proxy):
    url = "https://wxxcx.pumch.cn/dhccam-ih/gateway/index"
    params = {"method": method}
    timestamp = int(time.time() * 1000)
    js = execjs.compile(JS_CODE)
    sign = js.call("sign", app_id, body, method, timestamp, token)
    biz_content = js.call("biz_content", body)
    data = {
        "method": method,
        "app_id": app_id,
        "token_type": "api_credentials",
        "nonce_str": int(timestamp),
        "version": "v1.0",
        "token": token,
        "biz_content": biz_content,
        "sign": sign,
    }
    response = requests.post(
        url,
        headers=headers,
        params=params,
        data=json.dumps(data),
        proxies=proxy,
        timeout=DEFAULT_TIMEOUT,
    )
    response.raise_for_status()
    decrypt_data = js.call("Decrypt_Data", response.json()["data"])
    try:
        return json.loads(decrypt_data)
    except Exception:
        return decrypt_data


def search_doctor(doctor_name, dhccam_app_id, access_token, proxy):
    local_config = copy.deepcopy(config.Search_Doctor_RequestXML)
    local_config["requestXML"] = local_config["requestXML"].replace("keyWord*", doctor_name)
    data = send_request(dhccam_app_id, local_config, config.Search_Doctor_Method, access_token, proxy)
    doctor_codes = get_doctor_codes(data)
    if not doctor_codes:
        raise RuntimeError(f"doctor not found: {doctor_name}")
    return doctor_codes[0]


def get_all_department_info(doctor_code, reg_no, dhccam_app_id, access_token, proxy, clinic_name):
    local_config = copy.deepcopy(config.Get_Doctor_Info_requestXML)
    local_config["requestXML"] = (
        local_config["requestXML"].replace("regNo*", reg_no).replace("doctorCode*", doctor_code)
    )
    data = send_request(dhccam_app_id, local_config, config.Get_Doctor_Info_Method, access_token, proxy)
    department_info = extract_department_info(data)
    for item in department_info:
        if item["departmentName"] == clinic_name:
            return item
    return None


def get_schedule_for_date(department_info, doctor_code, dhccam_app_id, access_token, proxy, date):
    local_config = copy.deepcopy(config.Go_Homepage_RequestXML)
    local_config["requestXML"] = (
        local_config["requestXML"]
        .replace("departmentCode*", department_info["departmentId"])
        .replace("doctorCode*", doctor_code)
        .replace("clinicGroupId*", department_info["clinicGroupId"])
    )
    data = send_request(dhccam_app_id, local_config, config.Go_Homepage_Method, access_token, proxy)
    for item in parse_schedules(data):
        if item["scheduleDate"] == date:
            return item
    return None


def lock_number(auth_token, reg_no, reservation, dhccam_app_id, access_token, proxy):
    local_config = copy.deepcopy(config.Lock_Body)
    local_config["body"]["data"]["requestXML"] = (
        local_config["body"]["data"]["requestXML"]
        .replace("authToken#", auth_token)
        .replace("regNo#", reg_no)
        .replace("scheduleCode#", reservation["scheduleCode"])
        .replace("scheduleDate#", reservation["scheduleDate"])
        .replace("scheduleToken#", reservation["scheduleToken"])
    )
    return send_request(dhccam_app_id, local_config, config.Lock_Method, access_token, proxy)


def run_task(doctor_name, code, date, wechat_name, proxy, clinic_name, poll_interval):
    try:
        login_res = login(code, proxy=proxy)
        doctor_code = search_doctor(
            doctor_name,
            login_res["dhccamAppId"],
            login_res["dhccamToken"]["access_token"],
            proxy,
        )
        department_info = get_all_department_info(
            doctor_code,
            login_res["regNo"],
            login_res["dhccamAppId"],
            login_res["dhccamToken"]["access_token"],
            proxy,
            clinic_name,
        )
        if not department_info:
            logger.error(f"[{wechat_name}][{doctor_name}]未找到对应门诊: {clinic_name}")
            return

        while True:
            reservation = get_schedule_for_date(
                department_info,
                doctor_code,
                login_res["dhccamAppId"],
                login_res["dhccamToken"]["access_token"],
                proxy,
                date,
            )
            if not reservation:
                logger.info(f"[{wechat_name}][{doctor_name}]未找到日期 {date}，{poll_interval} 秒后重试")
                time.sleep(poll_interval)
                continue

            logger.info(f"[{wechat_name}][{doctor_name}]检测出号余量：{int(reservation['availableNum'])}张")
            data = lock_number(
                login_res["authToken"],
                login_res["regNo"],
                reservation,
                login_res["dhccamAppId"],
                login_res["dhccamToken"]["access_token"],
                proxy,
            )

            if data["msg"] != "请求成功":
                logger.error(f"[{wechat_name}][{doctor_name}]{data['msg']}")
                time.sleep(poll_interval)
                continue

            result = judge(data)
            if result is True:
                logger.success(
                    f"[{wechat_name}]已抢到→→{reservation['scheduleDate']}→→{reservation['sessionName']}→→"
                    f"{reservation['doctorName']}医生的号，挂号费:{reservation['feeSum']}元,请尽快前往支付......"
                )
                return

            if result == "infalse":
                logger.error(f"[{wechat_name}][{doctor_name}]{data['data']['data']['data']}")
            else:
                logger.error(f"[{wechat_name}][{doctor_name}]锁号状态未知: {data}")
            time.sleep(poll_interval)
    except RuntimeError as exc:
        logger.error(f"[{wechat_name}][{doctor_name}]任务失败: {exc}")
    except Exception as exc:
        logger.exception(f"[{wechat_name}][{doctor_name}]任务失败: {exc}")


def main():
    args = parse_args()
    accounts = load_accounts(args)
    tasks = load_tasks(args.task_file)
    all_info = merge_lists(accounts, tasks)

    logger.info(f"加载账号 {len(accounts)} 个，任务 {len(tasks)} 条，启动 {len(all_info)} 个并发任务")
    with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
        for info in all_info:
            pool.submit(
                run_task,
                doctor_name=info[2],
                code=info[1],
                date=info[3],
                wechat_name=info[0],
                proxy=None,
                clinic_name=info[4],
                poll_interval=args.poll_interval,
            )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.warning("已手动停止")
        sys.exit(130)
    except Exception as exc:
        logger.error(exc)
        sys.exit(1)
