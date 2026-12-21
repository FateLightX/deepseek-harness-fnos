#!/usr/bin/env python3
"""DSH 管理面板网关代理.

双向监听:
  1. fnOS 统一网关 Unix domain socket (${TRIM_APPDEST}/target/app.sock)
  2. 本地 TCP 端口 (默认 28003)

将请求转发至目标 DSH 管理面板 (默认 127.0.0.1:28001).
对于经过统一网关 /app/dsh-dashboard 的请求:
  1. 剥除请求路径中的 GATEWAY_PREFIX 前缀 (/app/dsh-dashboard)
  2. 重写 Host 头为目标地址 (127.0.0.1:28001), 顺利通过管理面板的本地信任围栏
  3. 当响应为 HTML 时, 重写内部的绝对 API 与资源引用, 补齐网关前缀
"""
import gzip
import http.client
import os
import queue
import re
import selectors
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


LISTEN_PORT = int(os.environ.get("LISTEN_PORT", "28003"))
GATEWAY_PREFIX = os.environ.get("GATEWAY_PREFIX", "/app/dsh-dashboard")
# 管理面板含 fpk 下载与最长 5 分钟插件安装, 后端超时放宽到 360s
BACKEND_TIMEOUT = int(os.environ.get("PROXY_TIMEOUT", "360"))
_COMPRESSIBLE_PASSTHROUGH_RE = re.compile(
    r"\.(?:m?js|css|map|wasm|svg|json|png|jpe?g|webp|gif|ico|woff2?|ttf|otf)(?:\?.*)?$",
    re.I,
)


def _resolve_conf_dir():
    candidates = []
    env_dir = os.environ.get("CONF_DIR", "").strip()
    if env_dir:
        candidates.append(env_dir)
    pkgvar = os.environ.get("TRIM_PKGVAR", "").strip()
    if pkgvar:
        candidates.append(pkgvar)
    app_name = os.environ.get("TRIM_APPNAME", "dsh-dashboard")
    if app_name:
        import glob
        for vol in glob.glob("/vol*/@appdata/" + app_name):
            candidates.append(vol)
        candidates.append(f"/vol1/@appdata/{app_name}")
        candidates.append(f"/vol4/@appdata/{app_name}")
    candidates.append(os.getcwd())
    candidates.append("/tmp/dsh-dashboard")

    for cand in candidates:
        conf = os.path.join(cand, "dashboard.conf")
        if os.path.isfile(conf):
            return cand
    for cand in candidates:
        if cand and os.path.isdir(cand):
            return cand
    return "/tmp/dsh-dashboard"


CONF_DIR = _resolve_conf_dir()
_CONF_FILE = os.path.join(CONF_DIR, "dashboard.conf")
_TARGET_CACHE = {"mtime": -1, "val": ("127.0.0.1", 28001)}
_TARGET_LOCK = threading.Lock()


def _load_target():
    """按 dashboard.conf 的 mtime 缓存目标地址, 避免每次请求重读磁盘."""
    try:
        mtime = os.stat(_CONF_FILE).st_mtime_ns
    except OSError:
        mtime = 0
    if _TARGET_CACHE["mtime"] == mtime:
        return _TARGET_CACHE["val"]
    with _TARGET_LOCK:
        if _TARGET_CACHE["mtime"] == mtime:
            return _TARGET_CACHE["val"]
        ip, port = "127.0.0.1", 28001
        if mtime:
            try:
                with open(_CONF_FILE, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("TARGET_IP="):
                            v = line.split("=", 1)[1].strip()
                            if v:
                                ip = v
                        elif line.startswith("TARGET_PORT="):
                            v = line.split("=", 1)[1].strip()
                            if v.isdigit():
                                port = int(v)
            except OSError:
                pass
        val = (ip, port)
        _TARGET_CACHE["mtime"] = mtime
        _TARGET_CACHE["val"] = val
        return val


class _ConnPool:
    """轻量级后端 HTTP/1.1 Keep-Alive 连接池."""

    def __init__(self, maxsize=24, idle_ttl=30.0):
        self._pool = queue.LifoQueue(maxsize=maxsize)
        self._idle_ttl = idle_ttl

    def acquire(self, host, port, timeout):
        now = time.monotonic()
        while True:
            try:
                conn, ts, target = self._pool.get_nowait()
            except queue.Empty:
                return http.client.HTTPConnection(host, port, timeout=timeout), False
            if target == (host, port) and (now - ts) < self._idle_ttl and conn.sock is not None:
                conn.timeout = timeout
                try:
                    conn.sock.settimeout(timeout)
                except OSError:
                    try:
                        conn.close()
                    except Exception:
                        pass
                    continue
                return conn, True
            try:
                conn.close()
            except Exception:
                pass

    def release(self, conn, host, port):
        if conn is None or conn.sock is None:
            return
        try:
            self._pool.put_nowait((conn, time.monotonic(), (host, port)))
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass


_POOL = _ConnPool()


def _resolve_sock_path():
    env_sock = os.environ.get("SOCK_PATH", "").strip()
    if env_sock:
        return env_sock
    app_dest = os.environ.get("TRIM_APPDEST", "").strip()
    if app_dest:
        return os.path.join(app_dest, "target", "app.sock")
    app_name = os.environ.get("TRIM_APPNAME", "dsh-dashboard")
    cand = f"/var/apps/{app_name}/target/app.sock"
    if os.path.isdir(os.path.dirname(cand)):
        return cand
    return os.path.join(CONF_DIR, "app.sock")


def _rebase_origin(url: str, loopback: str) -> str:
    m = re.match(r"^(https?://[^/]+)(/.*)?$", url, re.I)
    if not m:
        return url
    return loopback + (m.group(2) or "")


def _rewrite_html(data: bytes, prefix: str) -> bytes:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data

    # 替换绝对 API 路径与资源路径
    text = text.replace('"/api/', f'"{prefix}/api/')
    text = text.replace("'/api/", f"'{prefix}/api/")
    text = text.replace('src="/logo.png"', f'src="{prefix}/logo.png"')
    text = text.replace('href="/favicon', f'href="{prefix}/favicon')

    # 注入 <base> 标签以防万一
    if "<base" not in text.lower():
        text = re.sub(
            r"<head>",
            lambda m: f'{m.group(0)}<base href="{prefix}/">',
            text,
            count=1,
            flags=re.I,
        )

    return text.encode("utf-8")


def _relay(sock_a, sock_b):
    """基于 selectors 的单线程非阻塞双向透传 (每条 WebSocket 仅占 1 个线程, 带 256KB 背压上限)."""
    MAX_BUF = 256 * 1024
    sel = selectors.DefaultSelector()
    peers = {sock_a: sock_b, sock_b: sock_a}
    pending = {sock_a: bytearray(), sock_b: bytearray()}
    eof_from = set()
    shutdown_sent = set()

    try:
        sock_a.setblocking(False)
        sock_b.setblocking(False)
        sel.register(sock_a, selectors.EVENT_READ)
        sel.register(sock_b, selectors.EVENT_READ)

        while True:
            active = False
            for s in (sock_a, sock_b):
                dst = peers[s]
                events = 0
                if s not in eof_from and len(pending[dst]) < MAX_BUF:
                    events |= selectors.EVENT_READ
                if pending[s]:
                    events |= selectors.EVENT_WRITE
                if events:
                    active = True
                    try:
                        sel.modify(s, events)
                    except KeyError:
                        sel.register(s, events)
                else:
                    try:
                        sel.unregister(s)
                    except KeyError:
                        pass
            if not active:
                break

            ready = sel.select(timeout=60.0)
            if not ready:
                continue
            for key, mask in ready:
                s = key.fileobj
                dst = peers[s]
                if mask & selectors.EVENT_READ:
                    try:
                        chunk = s.recv(65536)
                    except BlockingIOError:
                        chunk = None
                    except OSError:
                        return
                    if chunk == b"":
                        eof_from.add(s)
                        if not pending[dst] and dst not in shutdown_sent:
                            shutdown_sent.add(dst)
                            try:
                                dst.shutdown(socket.SHUT_WR)
                            except OSError:
                                pass
                    elif chunk:
                        pending[dst].extend(chunk)
                if mask & selectors.EVENT_WRITE and pending[s]:
                    try:
                        sent = s.send(pending[s])
                    except BlockingIOError:
                        sent = 0
                    except OSError:
                        return
                    if sent > 0:
                        del pending[s][:sent]
                    if not pending[s] and dst in eof_from and s not in shutdown_sent:
                        shutdown_sent.add(s)
                        try:
                            s.shutdown(socket.SHUT_WR)
                        except OSError:
                            pass
    except Exception:
        pass
    finally:
        try:
            sel.close()
        except Exception:
            pass
        for s in (sock_a, sock_b):
            try:
                s.setblocking(True)
            except Exception:
                pass


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _read_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.rfile.read(n - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)

    def _iter_chunked_body(self):
        """流式解码 HTTP/1.1 chunked 请求体 (含 trailer)."""
        while True:
            line = self.rfile.readline(65537)
            if not line:
                break
            size_token = line.split(b";", 1)[0].strip()
            try:
                size = int(size_token, 16)
            except ValueError:
                break
            if size == 0:
                while True:
                    trailer = self.rfile.readline(65537)
                    if trailer in (b"\r\n", b"\n", b""):
                        break
                break
            remaining = size
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    return
                yield chunk
                remaining -= len(chunk)
            self.rfile.readline(65537)

    def _send_backend_request(self, conn, path, headers, body, is_chunked_req, content_length, stream_from_client):
        conn.putrequest(self.command, path, skip_host=True, skip_accept_encoding=True)
        for k, v in headers:
            conn.putheader(k, v)
        if is_chunked_req:
            conn.putheader("Transfer-Encoding", "chunked")
            conn.endheaders()
            for chunk in self._iter_chunked_body():
                conn.send(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
            conn.send(b"0\r\n\r\n")
        elif body is not None:
            conn.putheader("Content-Length", str(len(body)))
            conn.endheaders()
            if body:
                conn.send(body)
        elif stream_from_client and content_length is not None:
            conn.putheader("Content-Length", str(content_length))
            conn.endheaders()
            remaining = content_length
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                conn.send(chunk)
                remaining -= len(chunk)
        else:
            conn.endheaders()
        return conn.getresponse()

    def _proxy(self):
        backend = _load_target()
        path = self.path
        is_gateway = False
        # 只有经 fnOS 统一网关的 Unix Socket 连接才是可信入口; TCP :28003 直连不是.
        # 仅凭 URL 前缀判断会被「直连 :28003 + /app/dsh-dashboard/...」绕过围栏.
        trusted_entry = getattr(self.server, "address_family", None) == socket.AF_UNIX

        if path == GATEWAY_PREFIX:
            path = "/"
            is_gateway = True
        elif path.startswith(GATEWAY_PREFIX + "/"):
            path = path[len(GATEWAY_PREFIX):]
            is_gateway = True
        elif path.startswith(GATEWAY_PREFIX + "?"):
            path = "/" + path[len(GATEWAY_PREFIX):]
            is_gateway = True

        if not path.startswith("/"):
            path = "/" + path

        if (self.headers.get("Upgrade") or "").lower() == "websocket":
            return self._ws_proxy(path, backend, trusted_entry)

        conn = None
        reusable = False
        try:
            passthrough_encoding = (not is_gateway) or bool(_COMPRESSIBLE_PASSTHROUGH_RE.search(path))
            te = (self.headers.get("Transfer-Encoding") or "").lower()
            is_chunked_req = "chunked" in te
            length = self.headers.get("Content-Length")
            content_length = int(length) if (not is_chunked_req and length and length.isdigit()) else None

            body = None
            stream_from_client = False
            if not is_chunked_req and content_length is not None:
                if content_length <= 65536:
                    body = self._read_exact(content_length)
                else:
                    stream_from_client = True

            loopback = f"http://{backend[0]}:{backend[1]}"
            host_hdr = f"{backend[0]}:{backend[1]}" if trusted_entry else (self.headers.get("Host") or f"{backend[0]}:{backend[1]}")
            fwd_headers = [("Host", host_hdr), ("Connection", "keep-alive")]
            for k, v in self.headers.items():
                lk = k.lower()
                if lk in ("host", "connection", "transfer-encoding", "content-length"):
                    continue
                if lk == "accept-encoding" and not passthrough_encoding:
                    continue
                if trusted_entry and lk in ("origin", "referer"):
                    v = _rebase_origin(v, loopback)
                fwd_headers.append((k, v))

            if is_chunked_req or stream_from_client:
                # 大文件上传 (200~600MB fpk) / chunked 直接用新连接流式透传, 零内存堆积
                conn = http.client.HTTPConnection(backend[0], backend[1], timeout=BACKEND_TIMEOUT)
                resp = self._send_backend_request(conn, path, fwd_headers, None, is_chunked_req, content_length, stream_from_client)
            else:
                conn, from_pool = _POOL.acquire(backend[0], backend[1], BACKEND_TIMEOUT)
                try:
                    resp = self._send_backend_request(conn, path, fwd_headers, body, False, None, False)
                except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError, http.client.BadStatusLine):
                    if not from_pool:
                        raise
                    try:
                        conn.close()
                    except Exception:
                        pass
                    conn = http.client.HTTPConnection(backend[0], backend[1], timeout=BACKEND_TIMEOUT)
                    resp = self._send_backend_request(conn, path, fwd_headers, body, False, None, False)

            ctype = resp.getheader("Content-Type", "").lower()
            cenc = resp.getheader("Content-Encoding", "").lower()
            resp_cl = resp.getheader("Content-Length")
            is_html = "text/html" in ctype and is_gateway and self.command != "HEAD"
            strip_cenc = is_html and cenc == "gzip"

            self.send_response(resp.status)
            for k, v in resp.getheaders():
                lk = k.lower()
                if lk in ("transfer-encoding", "connection", "content-length"):
                    continue
                if strip_cenc and lk == "content-encoding":
                    continue
                self.send_header(k, v)

            if self.command == "HEAD" or resp.status in (204, 304):
                if resp_cl is not None:
                    self.send_header("Content-Length", resp_cl)
                self.end_headers()
                resp.read()
                reusable = not resp.will_close
            elif is_html:
                raw_html = resp.read()
                if strip_cenc:
                    try:
                        raw_html = gzip.decompress(raw_html)
                    except Exception:
                        pass
                data = _rewrite_html(raw_html, GATEWAY_PREFIX)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                reusable = not resp.will_close
            elif resp_cl is None:
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
                reusable = not resp.will_close
            else:
                self.send_header("Content-Length", resp_cl)
                self.end_headers()
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                self.wfile.flush()
                reusable = not resp.will_close
        except Exception as e:
            reusable = False
            try:
                self.send_response(502)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                msg = f"Bad Gateway: {e}".encode("utf-8", errors="replace")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
            except Exception:
                pass
        finally:
            if conn:
                if reusable:
                    _POOL.release(conn, backend[0], backend[1])
                else:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def _ws_proxy(self, path, backend, trusted_entry):
        backend_sock = None
        try:
            backend_sock = socket.create_connection(backend, timeout=30)
            lines = [f"{self.command} {path} HTTP/1.1"]
            loopback = f"http://{backend[0]}:{backend[1]}"
            for k, v in self.headers.items():
                if k.lower() in ("host", "connection", "upgrade", "content-length"):
                    continue
                if trusted_entry and k.lower() in ("origin", "referer"):
                    v = _rebase_origin(v, loopback)
                lines.append(f"{k}: {v}")
            if trusted_entry:
                lines.append(f"Host: {backend[0]}:{backend[1]}")
            else:
                # 直连 TCP: 透传原始 Host, 由面板围栏判定来源
                lines.append(f"Host: {self.headers.get('Host') or (backend[0] + ':' + str(backend[1]))}")
            lines.append("Connection: Upgrade")
            lines.append(f"Upgrade: {self.headers.get('Upgrade')}")
            backend_sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin1"))

            buf = b""
            while b"\r\n\r\n" not in buf:
                chunk = backend_sock.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 65536:
                    raise RuntimeError("websocket handshake headers too large (>64KB)")
            head, _, rest = buf.partition(b"\r\n\r\n")
            head_lines = head.split(b"\r\n")
            status_line = head_lines[0].decode("latin1")
            parts = status_line.split(" ", 2)
            code = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 502
            resp_headers = []
            content_length = None
            for h in head_lines[1:]:
                k, _, v = h.partition(b":")
                name = k.decode("latin1").strip()
                value = v.decode("latin1").strip()
                if not name:
                    continue
                lname = name.lower()
                if lname in ("server", "date"):
                    continue
                if code != 101 and lname in ("connection", "keep-alive", "transfer-encoding"):
                    continue
                if lname == "content-length":
                    try:
                        content_length = int(value)
                    except ValueError:
                        content_length = None
                    continue
                resp_headers.append((name, value))
            self.send_response(code, parts[2] if len(parts) > 2 else "")
            for name, value in resp_headers:
                self.send_header(name, value)

            if code == 101:
                self.end_headers()
                if rest:
                    self.wfile.write(rest)
                    self.wfile.flush()
                # 清除握手阶段的 30s 超时, 避免 WebSocket 空闲 30s 被 recv 超时踢断
                backend_sock.settimeout(None)
                self.close_connection = True
                _relay(self.connection, backend_sock)
            else:
                body = rest
                if content_length is not None:
                    remaining = content_length - len(body)
                    while remaining > 0:
                        chunk = backend_sock.recv(min(65536, remaining))
                        if not chunk:
                            break
                        body += chunk
                        remaining -= len(chunk)
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)
                    self.wfile.flush()
        except Exception as e:
            try:
                self.send_response(502)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                msg = f"WebSocket Proxy Error: {e}".encode("utf-8", errors="replace")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
            except Exception:
                pass
        finally:
            if backend_sock:
                try:
                    backend_sock.close()
                except Exception:
                    pass

    def do_GET(self):  # noqa: N802
        self._proxy()

    def do_POST(self):  # noqa: N802
        self._proxy()

    def do_PUT(self):  # noqa: N802
        self._proxy()

    def do_PATCH(self):  # noqa: N802
        self._proxy()

    def do_DELETE(self):  # noqa: N802
        self._proxy()

    def do_OPTIONS(self):  # noqa: N802
        self._proxy()

    def do_HEAD(self):  # noqa: N802
        self._proxy()

    def log_message(self, *args):
        pass


class UnixServer(ThreadingHTTPServer):
    address_family = socket.AF_UNIX
    allow_reuse_address = True


def _bind_unix(sock_path):
    """绑定统一网关 socket; 开机阶段目录/文件系统可能尚未就绪, 带退避重试."""
    last_err = None
    for attempt in range(4):
        try:
            parent_dir = os.path.dirname(sock_path)
            if not os.path.exists(parent_dir):
                os.makedirs(parent_dir, exist_ok=True)
            if os.path.exists(sock_path):
                try:
                    os.unlink(sock_path)
                except OSError as e:
                    # 陈旧 socket 属主是别的账号时 unlink 会 EACCES/EPERM;
                    # 记录后继续尝试绑定
                    last_err = e
            unix_server = UnixServer(sock_path, ProxyHandler)
            try:
                os.chmod(sock_path, 0o660)
            except OSError:
                pass
            return unix_server, last_err
        except Exception as e:
            last_err = e
            time.sleep(1 + attempt)
    raise RuntimeError(f"bind unix socket failed: {last_err}")


def main():
    servers = []

    # 1. 先绑定 fnOS 统一网关 app.sock — 桌面窗口的唯一入口.
    #    网关连不上 app.sock 时由 fnOS 直接回 "Bad Gateway", 因此 sock 绑定
    #    失败必须视为致命 (TCP 端口通着也没用), 非 0 退出让 cmd/main 重启重试.
    sock_path = _resolve_sock_path()
    if sock_path:
        try:
            unix_server, warn = _bind_unix(sock_path)
            if warn:
                print(f"[proxy] NOTE: stale socket cleanup warning: {warn}", flush=True)
            servers.append((unix_server, f"unix:{sock_path}"))
        except Exception as e:
            print(f"[proxy] FATAL: failed to bind unix socket {sock_path}: {e}", flush=True)
            raise SystemExit(1)

    # 2. 监听 TCP 端口 (局域网直连的次要入口, 失败不致命)
    try:
        tcp_server = ThreadingHTTPServer(("0.0.0.0", LISTEN_PORT), ProxyHandler)
        servers.append((tcp_server, f"0.0.0.0:{LISTEN_PORT}"))
    except Exception as e:
        print(f"[proxy] WARN: failed to bind TCP port {LISTEN_PORT}: {e}", flush=True)

    if not servers:
        # 无任何可监听端点: 非 0 退出, 让 cmd/main 的健康检查触发重启重试,
        # 避免"进程活着但哪儿都不通"的僵尸状态骗过 pid 判活
        print("[proxy] FATAL: no listen endpoint available, exiting", flush=True)
        raise SystemExit(1)

    target_ip, target_port = _load_target()
    endpoints = " + ".join([lbl for _, lbl in servers])
    print(
        f"[dsh-dashboard proxy] listening on [{endpoints}] -> {target_ip}:{target_port} (conf={_CONF_FILE})",
        flush=True,
    )

    threads = []
    for srv, lbl in servers:
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        threads.append(t)

    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
