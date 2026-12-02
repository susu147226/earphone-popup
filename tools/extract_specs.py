# -*- coding: utf-8 -*-
"""Extract Huawei audio-popup spec docs from _raw JSON into Markdown + local images."""
import json
import os
import re
import sys
import urllib3
import requests
import markdownify
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "specs", "_raw")
OUT = os.path.join(ROOT, "specs")
ASSETS = os.path.join(OUT, "assets")
os.makedirs(ASSETS, exist_ok=True)

DOCS = [
    ("01", "introduction", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-introduction-0000002396466992"),
    ("02", "bg", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-bg-0000002429946741"),
    ("03", "type", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-type-0000002396307100"),
    ("04", "producticon", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-producticon-0000002396467004"),
    ("05", "powercon", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-powercon-0000002429826785"),
    ("06", "powerchargeicon", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-powerchargeicon-0000002429946753"),
    ("07", "powernumber", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-powernumber-0000002396307116"),
    ("08", "producttext", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-producttext-0000002396467016"),
    ("09", "operationtext", "https://developer.huawei.com/consumer/cn/doc/content/themes-audio-spec-guide-operationtext-0000002429826797"),
]

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"


def localize_images(soup, prefix):
    for idx, img in enumerate(soup.find_all("img"), 1):
        src = img.get("src")
        if not src:
            continue
        ext = os.path.splitext(src.split("?")[0])[1] or ".png"
        name = f"{prefix}_{idx:02d}{ext}"
        path = os.path.join(ASSETS, name)
        if not os.path.exists(path):
            try:
                r = session.get(src, timeout=60, verify=False)
                r.raise_for_status()
                with open(path, "wb") as f:
                    f.write(r.content)
            except Exception as e:
                print(f"  image failed: {name}: {e}")
                continue
        img["src"] = f"assets/{name}"
        if img.parent and img.parent.name == "p" and not img.parent.get_text(strip=True):
            pass


def to_markdown(html):
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a"):
        a.unwrap()
    md = markdownify.markdownify(
        str(soup.body or soup), heading_style="ATX", bullets="-"
    )
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    return md


summary = []
for order, name, url in DOCS:
    with open(os.path.join(RAW, f"doc_{name}.json"), encoding="utf-8") as f:
        data = json.load(f)
    value = data["value"]
    title = value["title"].strip()
    html = value["content"]["content"]
    soup = BeautifulSoup(html, "html.parser")
    for h1 in soup.find_all("h1")[:1]:
        h1.decompose()
    localize_images(soup, f"{order}_{name}")
    body = to_markdown(str(soup))
    doc = f"# {title}\n\n> 来源：{url}\n\n{body}\n"
    out_path = os.path.join(OUT, f"{order}_{name}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)
    summary.append(doc)
    print(f"wrote {out_path} ({len(body)} chars)")

with open(os.path.join(OUT, "00_耳机弹窗规范-汇总.md"), "w", encoding="utf-8") as f:
    f.write("# 华为主题耳机弹窗规范汇总\n\n")
    f.write("\n\n---\n\n".join(summary))
print("wrote combined summary")
