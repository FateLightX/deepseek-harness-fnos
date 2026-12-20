#!/usr/bin/env python3
"""Regression: gateway HTML must pin <base> to GATEWAY_PREFIX and rebase root API calls."""
import importlib.util
from pathlib import Path


def load_proxy():
    path = Path(__file__).resolve().parents[1] / "cmd" / "proxy.py"
    spec = importlib.util.spec_from_file_location("dsh_proxy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    proxy = load_proxy()
    html = b'<!doctype html><html><head><base href="./"><title>x</title></head><body></body></html>'
    out = proxy._rewrite_html(html).decode("utf-8")
    assert out.count("<base") == 1, out
    assert '<base href="/app/dsh/">' in out, out
    assert '<base href="./">' not in out, out
    assert 'u.indexOf("/plugins/")===0||u.indexOf("/api/")===0' in out, out
    print("gateway base regression: OK")


if __name__ == "__main__":
    main()
