"""
中国货币网 (www.chinamoney.com.cn) 债券信息爬取工具
=================================================
功能：从中国货币网英文版获取债券公开数据
筛选条件：Bond Type = Treasury Bond, Issue Year = 2023
输出列：ISIN, Bond Code, Issuer, Bond Type, Issue Date, Latest Rating
输出文件：treasury_bonds_2023.csv

API 分析：
- 筛选条件接口: /ags/ms/cm-u-bond-md/BondBaseInfoSearchConditionEN (POST)
- 债券数据接口: /ags/ms/cm-u-bond-md/BondMarketInfoListEN (POST)
- 两个接口均返回 JSON，无需登录，无 token 校验
"""

import csv
import os
import requests
import time
from typing import Optional

# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
BASE_URL = "https://www.chinamoney.com.cn"
CONDITION_URL = f"{BASE_URL}/ags/ms/cm-u-bond-md/BondBaseInfoSearchConditionEN"
DATA_URL = f"{BASE_URL}/ags/ms/cm-u-bond-md/BondMarketInfoListEN"

HEADERS = {
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": f"{BASE_URL}/english/bdInfo/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
}

# 筛选条件
BOND_TYPE_NAME = "Treasury Bond"  # 按债券类型名称匹配
ISSUE_YEAR = "2023"
PAGE_SIZE = 15  # 与网页一致，每页最多 15 条

# ---------------------------------------------------------------------------
# 1. 获取筛选条件 —— 拿到 Bond Type 对应的 code
# ---------------------------------------------------------------------------
def get_bond_type_code(session: requests.Session) -> Optional[str]:
    """
    调用 BondBaseInfoSearchConditionEN 获取下拉选项，
    从中查找 BOND_TYPE_NAME 对应的 bondTypeCode。
    """
    resp = session.post(CONDITION_URL, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    if data.get("head", {}).get("rep_code") != "200":
        print(f"[ERROR] 条件接口返回异常: {data.get('head', {}).get('rep_message')}")
        return None

    bond_types = data.get("data", {}).get("bondType", [])
    for bt in bond_types:
        if bt.get("bondDisplayType") == BOND_TYPE_NAME:
            code = bt.get("bondTypeCode")
            print(f"[INFO] 找到 Bond Type: {BOND_TYPE_NAME} → code={code}")
            return code

    print(f"[ERROR] 未找到 Bond Type = '{BOND_TYPE_NAME}'，可用的类型：")
    for bt in bond_types:
        print(f"  - {bt.get('bondDisplayType')} (code={bt.get('bondTypeCode')})")
    return None


# ---------------------------------------------------------------------------
# 2. 分页获取全部债券数据
# ---------------------------------------------------------------------------
def fetch_all_bonds(
    session: requests.Session,
    bond_type_code: str,
    issue_year: str,
    page_size: int = PAGE_SIZE,
    delay: float = 0.3,
) -> list[dict]:
    """
    逐页调用 BondMarketInfoListEN，收集全部结果。
    返回 raw item 列表（每个 item 是一条债券的 dict）。
    """
    all_items: list[dict] = []
    page_no = 1  # 网站前端从 1 开始

    while True:
        payload = {
            "pageNo": page_no,
            "pageSize": page_size,
            "isin": "",
            "bondCode": "",
            "issueEnty": "",
            "bondType": bond_type_code,
            "couponType": "",
            "issueYear": issue_year,
            "rtngShrt": "",
            "bondSpclPrjctVrty": "",
        }

        resp = session.post(DATA_URL, data=payload, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        body = resp.json()

        head = body.get("head", {})
        if head.get("rep_code") != "200":
            print(f"[ERROR] 数据接口异常: {head.get('rep_message')}")
            break

        d = body.get("data", {})
        total = d.get("total", 0)
        page_total = d.get("pageTotal", 0)
        items = d.get("resultList", [])

        all_items.extend(items)
        print(
            f"[INFO] 第 {page_no}/{page_total} 页，本页 {len(items)} 条，"
            f"累计 {len(all_items)}/{total} 条"
        )

        if page_no >= page_total:
            break

        page_no += 1
        time.sleep(delay)  # 礼貌性延迟，避免给服务器造成压力

    return all_items


# ---------------------------------------------------------------------------
# 3. 结果清洗 & 表格输出 & CSV 保存
# ---------------------------------------------------------------------------

# CSV 表头（与题目要求一致）
CSV_HEADERS = ["ISIN", "Bond Code", "Issuer", "Bond Type", "Issue Date", "Latest Rating"]


def _extract_row(item: dict) -> dict:
    """从 API 返回的原始 dict 中提取一行目标字段。"""
    return {
        "ISIN": item.get("isin") or "",
        "Bond Code": item.get("bondCode") or "",
        "Issuer": item.get("entyFullName") or "",
        "Bond Type": item.get("bondType") or "",
        "Issue Date": item.get("issueStartDate") or "",
        "Latest Rating": item.get("debtRtng") or "",
    }


def save_csv(items: list[dict], filepath: str) -> None:
    """将债券数据保存为 UTF-8 CSV 文件（Excel 可直接打开）。"""
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writeheader()
        for item in items:
            writer.writerow(_extract_row(item))
    abs_path = os.path.abspath(filepath)
    size_kb = os.path.getsize(filepath) / 1024
    print(f"[INFO] CSV 已保存: {abs_path} ({size_kb:.1f} KB, {len(items)} 行数据)")


def print_table(items: list[dict]) -> None:
    """
    按题目要求输出表格，列：ISIN, Bond Code, Issuer, Bond Type, Issue Date, Latest Rating
    """
    col_widths = {
        "ISIN": 16,
        "Bond Code": 12,
        "Issuer": 52,
        "Bond Type": 20,
        "Issue Date": 12,
        "Latest Rating": 14,
    }

    header = (
        f"{'ISIN':<{col_widths['ISIN']}}"
        f"{'Bond Code':<{col_widths['Bond Code']}}"
        f"{'Issuer':<{col_widths['Issuer']}}"
        f"{'Bond Type':<{col_widths['Bond Type']}}"
        f"{'Issue Date':<{col_widths['Issue Date']}}"
        f"{'Latest Rating':<{col_widths['Latest Rating']}}"
    )

    sep = "-" * len(header)

    print(f"\n{sep}")
    print(header)
    print(sep)

    for item in items:
        row = _extract_row(item)
        print(
            f"{row['ISIN']:<{col_widths['ISIN']}}"
            f"{row['Bond Code']:<{col_widths['Bond Code']}}"
            f"{row['Issuer']:<{col_widths['Issuer']}}"
            f"{row['Bond Type']:<{col_widths['Bond Type']}}"
            f"{row['Issue Date']:<{col_widths['Issue Date']}}"
            f"{row['Latest Rating']:<{col_widths['Latest Rating']}}"
        )

    print(sep)
    print(f"共 {len(items)} 条记录\n")


# ---------------------------------------------------------------------------
# 4. 主流程
# ---------------------------------------------------------------------------
def main() -> None:
    session = requests.Session()

    # 第一步：获取 Bond Type code
    bond_type_code = get_bond_type_code(session)
    if bond_type_code is None:
        return

    # 第二步：分页抓取全部数据
    print(f"[INFO] 开始抓取 … Bond Type={BOND_TYPE_NAME}, Issue Year={ISSUE_YEAR}")
    items = fetch_all_bonds(session, bond_type_code, ISSUE_YEAR)

    # 第三步：输出结果 + 保存 CSV
    if items:
        print_table(items)
        csv_path = os.path.join(os.path.dirname(__file__), "treasury_bonds_2023.csv")
        save_csv(items, csv_path)
    else:
        print("[WARN] 没有获取到任何数据")


if __name__ == "__main__":
    main()
