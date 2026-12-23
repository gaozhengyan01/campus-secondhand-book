# -*- coding: utf-8 -*-
"""模型调用与输出解析。

- 超时 15 秒（第 3.3 节），失败由上层降级为规则抽取；
- parse_json 容忍 ```json 代码块与前后解释文字，解析失败抛 ValueError。
"""

import json
import os
import re

try:                       # 未装 python-dotenv 也能跑
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

API_KEY = os.getenv("API_KEY", "").strip()
BASE_URL = os.getenv("BASE_URL", "").strip() or None
MODEL = os.getenv("MODEL", "deepseek-chat").strip()
TIMEOUT = 15

def has_model():
    """是否配置了模型密钥；没有就全程走规则兜底。"""
    return bool(API_KEY)

def call_llm(system, user, temperature=0.2):
    """一次模型调用；未配置密钥或调用失败时抛异常，由调用方降级。"""
    if not has_model():
        raise RuntimeError("未配置 API_KEY")
    from openai import OpenAI

    client = OpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=TIMEOUT)
    resp = client.chat.completions.create(
        model=MODEL,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return (resp.choices[0].message.content or "").strip()

def parse_json(text):
    """从模型输出里抠出 JSON。"""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("输出中没有 JSON")
    return json.loads(text[start:end + 1])
