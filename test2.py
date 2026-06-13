"""
自定义正则匹配函数 reg_search
==============================
从文本中按给定正则表达式列表提取结构化字段，支持日期自动格式化。

核心设计
--------
调用者通过 regex_list 告诉函数「从文本中提取哪些字段、怎么提取」。
regex_list 是一个列表，每一项是一个 dict，dict 中的每个 key 是一个字段名，
value 是这个字段的正则配置。配置有两种写法：

    ┌────────────────────────────────────────────────────────────────┐
    │ ① 普通字段：value 直接写正则字符串                              │
    │    如  "订单号": r"订单号[：:]([A-Za-z0-9-]+)"                  │
    │    正则匹配到几次就返回几个原始捕获值，不做额外处理              │
    │                                                                │
    │ ② 日期字段：value 是一个 dict，包含 "regex" 和 "date_format"    │
    │    如  "日期": {                                               │
    │            "regex": r"(\\d{4})年(\\d{1,2})月(\\d{1,2})日",      │
    │            "date_format": True   ← 【日期格式化开关】            │
    │        }                                                       │
    └────────────────────────────────────────────────────────────────┘

日期格式化开关 date_format
--------------------------
这是本函数最关键的参数，调用者必须明确设置：

    date_format 取值       效果                       输出示例
    ───────────────       ──────                     ──────────────
    不设置（key 不存在）   普通字段，返回原始捕获值     "2024", "3", "15"
    True                  日期字段，输出 ISO 格式      "2024-03-15"
    False                 日期字段，输出中文格式       "2024 年 3 月 15 日"

    开关的作用：
    - 告诉函数「这个字段的捕获组按 年/月/日 顺序排列」
    - 函数会按每 3 个捕获组为一组，拼装成日期
    - 拼装前会校验：年必须是 4 位数字、月 1~12、日 1~31、datetime 合法
    - 校验不通过则自动回退为普通字段，返回原始捕获值，不会报错

返回值约定
----------
- 外层 list 与 regex_list 一一对应：传入 N 个 dict，返回 N 个 dict
- 每个 dict 的 key 与字段名一一对应
- 普通字段：匹配到 1 次返回字符串，多次返回 list，0 次返回 None
- 日期字段：匹配到 1 个日期返回字符串，多个返回 list
"""

import re
from datetime import datetime


# ---------------------------------------------------------------------------
# 内部工具函数
# ---------------------------------------------------------------------------

def _normal_match(matches: list):
    """
    处理普通（非日期）字段的匹配结果。

    规则：
    - 只匹配到 1 次 → 返回标量（字符串 或 list）
    - 匹配到多次   → 返回 list
    - 多捕获组的 tuple → 展开为 list
    """
    if len(matches) == 1:
        m = matches[0]
        if isinstance(m, tuple):
            # 多捕获组（如 r'(x),(y)'）→ 转 list
            return list(m) if len(m) > 1 else m[0]
        else:
            # 单捕获组或无捕获组 → 直接返回字符串
            return m
    else:
        out: list = []
        for m in matches:
            if isinstance(m, tuple) and len(m) == 1:
                out.append(m[0])
            elif isinstance(m, tuple):
                out.append(list(m))
            else:
                out.append(m)
        return out


# ---------------------------------------------------------------------------
# 主函数
# ---------------------------------------------------------------------------

def reg_search(text: str, regex_list: list[dict]) -> list[dict]:
    """
    在 text 中依次应用 regex_list 中的正则配置，返回结构化匹配结果。

    Args:
        text: 待匹配的原始文本（可含换行、空格等）。

        regex_list: 正则配置列表。
            列表的每一项是一个 dict，dict 中每个 key 是字段名，value 是配置。

            【普通字段】value 为 str —— 纯正则表达式：
                { "字段名": r"正则" }
                示例：{ "订单号": r"订单号[：:]([A-Z0-9-]+)" }

            【日期字段】value 为 dict —— 必须包含 "regex" 和 "date_format"：
                {
                    "字段名": {
                        "regex": r"正则（捕获组须按 年/月/日 顺序排列）",
                        "date_format": True  或  False   ← ★ 日期格式化开关
                    }
                }
                - regex 中的括号捕获组必须按 【年, 月, 日】 顺序排列
                  例如 r"(\\d{4})\\s*年\\s*(\\d{1,2})\\s*月\\s*(\\d{1,2})\\s*日"
                - date_format = True  → 输出 "2024-03-15"（ISO 格式）
                - date_format = False → 输出 "2024 年 3 月 15 日"（中文格式）
                - 校验不通过（如 2月30日）→ 自动回退为普通字段，返回原始捕获值

    Returns:
        list[dict]: 与 regex_list 一一对应的结果列表，长度相同。
        每个 dict 中：
        - 无匹配       → 值为 None
        - 匹配到 1 次  → 值为字符串
        - 匹配到多次   → 值为 list

    Examples:
        >>> text = '''
        ... 标的证券：……股票代码：600900.SH……
        ... 换股期限：……2023 年 6 月 2 日至 2027 年 6 月 1 日止
        ... '''
        >>> regex_list = [{
        ...     # 普通字段：纯字符串
        ...     '标的证券': r'股票代码[：:](\\\\S+)',
        ...     # 日期字段：dict 含 date_format 开关
        ...     '换股期限': {
        ...         'regex': (
        ...             r'(\\\\d{4})\\\\s*年\\\\s*(\\\\d{1,2})\\\\s*月\\\\s*(\\\\d{1,2})\\\\s*日'
        ...             r'.*?'
        ...             r'(\\\\d{4})\\\\s*年\\\\s*(\\\\d{1,2})\\\\s*月\\\\s*(\\\\d{1,2})\\\\s*日'
        ...         ),
        ...         'date_format': True,   # ← 开关：True=ISO格式
        ...     },
        ... }]
        >>> reg_search(text, regex_list)
        [{'标的证券': '600900.SH', '换股期限': ['2023-06-02', '2027-06-01']}]
    """
    results: list[dict] = []

    # 遍历外层列表 —— 每个 regex_dict 独立匹配，产出 1 个 result dict
    for regex_dict in regex_list:
        result: dict = {}

        # 遍历每个字段 —— 独立应用正则、独立处理结果
        for field_name, config in regex_dict.items():

            # ================================================================
            # 第 1 步：解析配置 —— 判断是普通字段还是日期字段
            # ================================================================
            if isinstance(config, str):
                # 普通字段：config 是纯正则字符串，开关不存在
                pattern = config
                is_date_field = False          # ★ 不是日期字段
                date_format = False            # 无意义，占位
            elif isinstance(config, dict):
                # 日期字段或带 regex 的 dict
                pattern = config["regex"]
                # ★ 关键判断：dict 中有没有 "date_format" 这个 key
                #    有 → 日期字段，进入日期处理分支
                #    无 → 普通字段（dict 形式只是为了写 regex 键）
                is_date_field = "date_format" in config
                date_format = config.get("date_format", False)
            else:
                raise TypeError(
                    f"字段 '{field_name}' 的配置类型错误，"
                    f"期望 str 或 dict，实际 {type(config).__name__}"
                )

            # ================================================================
            # 第 2 步：执行正则匹配
            # ================================================================
            matches: list = re.findall(pattern, text)

            if not matches:
                # 无匹配 → 返回 None
                result[field_name] = None
                continue

            # ================================================================
            # 第 3 步：展开所有捕获组为扁平列表
            # ================================================================
            # re.findall 返回值：
            #   无括号    → ["全串1", "全串2", ...]           # 每个元素是 str
            #   1 个括号 → ["组1", "组2", ...]               # 每个元素是 str
            #   多括号   → [("a1","b1"), ("a2","b2"), ...]   # 每个元素是 tuple
            # 这里统一展开：全部扁平化为 list[str]
            all_groups: list[str] = []
            for m in matches:
                if isinstance(m, tuple):
                    all_groups.extend(m)   # 多捕获组：拆开 tuple
                else:
                    all_groups.append(m)   # 单捕获组或无组：直接加入

            # ================================================================
            # 第 4 步：尝试日期格式化（仅当开关存在时）
            # ================================================================
            # ★ 进入条件：
            #    ① is_date_field = True（dict 中设置了 date_format 键）
            #    ② 捕获组数量是 3 的倍数（否则不可能按 年/月/日 分组）
            date_ok = False  # 标记日期处理是否成功
            if is_date_field and len(all_groups) % 3 == 0:
                assembled: list[str] = []
                valid = True

                # 每 3 个捕获组为一轮（年, 月, 日），逐轮校验
                for i in range(0, len(all_groups), 3):
                    y, m, d = all_groups[i], all_groups[i + 1], all_groups[i + 2]

                    # ---- 日期合法性校验（三层防线） ----
                    # 第 1 层：格式检查 —— 年 4 位数字、月日纯数字且在范围内
                    if not (len(y) == 4 and y.isdigit()
                            and m.isdigit() and 1 <= int(m) <= 12
                            and d.isdigit() and 1 <= int(d) <= 31):
                        valid = False
                        break
                    # 第 2 层：datetime 校验 —— 排除 2月30日 等非法日期
                    try:
                        dt = datetime(int(y), int(m), int(d))
                    except ValueError:
                        valid = False
                        break

                    # ---- 校验通过，按开关输出 ----
                    if date_format:
                        # ★ 开关=True  → ISO 格式："2024-03-15"
                        assembled.append(dt.strftime("%Y-%m-%d"))
                    else:
                        # ★ 开关=False → 中文格式："2024 年 3 月 15 日"
                        assembled.append(f"{y} 年 {m} 月 {d} 日")

                if valid:
                    # 单日期 → 字符串  多日期 → 列表
                    result[field_name] = (
                        assembled if len(assembled) > 1 else assembled[0]
                    )
                    date_ok = True
                # 如果 valid=False，date_ok 保持 False，走下面的普通字段回退

            # ================================================================
            # 第 5 步：普通字段处理（或日期校验失败的回退）
            # ================================================================
            if not date_ok:
                # 走普通字段逻辑：单匹配→字符串，多匹配→列表
                result[field_name] = _normal_match(matches)

        results.append(result)

    return results


# ---------------------------------------------------------------------------
# 内置验证用例
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    text = """
标的证券：本期发行的证券为可交换为发行人所持中国长江电力股份
有限公司股票（股票代码：600900.SH，股票简称：长江电力）的可交换公司债
券。
换股期限：本期可交换公司债券换股期限自可交换公司债券发行结束
之日满 12 个月后的第一个交易日起至可交换债券到期日止，即 2023 年 6 月 2
日至 2027 年 6 月 1 日止。
"""

    # ---- 用例 1：date_format=False，输出中文日期 ----
    regex_list_1 = [
        {
            "标的证券": r"股票代码[：:]([A-Za-z0-9.]+)",
            "换股期限": {
                "regex": (
                    r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
                    r".*?"
                    r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
                ),
                "date_format": False,  # ← 开关=False，输出中文日期
            },
        }
    ]

    result1 = reg_search(text, regex_list_1)
    print("用例1（date_format=False，中文日期格式）：")
    for r in result1:
        for k, v in r.items():
            print(f"  {k}: {v!r}")

    assert result1 == [
        {"标的证券": "600900.SH", "换股期限": ["2023 年 6 月 2 日", "2027 年 6 月 1 日"]}
    ], f"用例1失败: {result1}"
    print("  通过")

    # ---- 用例 2：date_format=True，输出 ISO 日期 ----
    regex_list_2 = [
        {
            "标的证券": r"股票代码[：:]([A-Za-z0-9.]+)",
            "换股期限": {
                "regex": (
                    r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
                    r".*?"
                    r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
                ),
                "date_format": True,  # ← 开关=True，输出 ISO 日期
            },
        }
    ]

    result2 = reg_search(text, regex_list_2)
    print("\n用例2（date_format=True，ISO 格式）：")
    for r in result2:
        for k, v in r.items():
            print(f"  {k}: {v!r}")

    assert result2 == [
        {"标的证券": "600900.SH", "换股期限": ["2023-06-02", "2027-06-01"]}
    ], f"用例2失败: {result2}"
    print("  通过")

    print("\nAll assertions passed.")
