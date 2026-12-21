#!/usr/bin/env python3
"""注入 crypto.randomUUID polyfill 到 dsh index.html"""
import re
import sys

target = sys.argv[1]
with open(target, "r", encoding="utf-8") as f:
    html = f.read()

if "crypto.randomUUID" in html:
    print("already injected")
    sys.exit(0)

polyfill = (
    "<script>"
    "(function(){"
    "if(!window.crypto){window.crypto={};}"
    "if(!crypto.randomUUID){"
    "var uu=function(){"
    "return'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,function(ch){"
    "var r=Math.random()*16|0,v=ch==='x'?r:(r&0x3|0x8);return v.toString(16);});};"
    "crypto.randomUUID=uu;"
    "}"
    "})();"
    "</script>"
)

new_html, count = re.subn(
    r'<meta\s+charset=["\']?utf-8["\']?\s*/?>',
    lambda m: m.group(0) + "\n    " + polyfill,
    html,
    count=1,
    flags=re.I,
)
if count == 0:
    new_html, count = re.subn(
        r"<head>",
        lambda m: m.group(0) + "\n    " + polyfill,
        html,
        count=1,
        flags=re.I,
    )
if count == 0 or "crypto.randomUUID" not in new_html:
    print(f"ERROR: failed to inject crypto.randomUUID polyfill into {target} (no <meta charset=utf-8> or <head> anchor)", file=sys.stderr)
    sys.exit(1)

with open(target, "w", encoding="utf-8") as f:
    f.write(new_html)
print("polyfill injected to", target)
