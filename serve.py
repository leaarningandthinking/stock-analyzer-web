#!/usr/bin/env python3
"""
股票分析网站本地启动脚本

功能：
1. 启动本地 HTTP 服务器（端口 8080）
2. 提供静态文件服务（index.html 等）
3. 把 /api/* 请求反向代理到 Hermes Gateway（127.0.0.1:8642）
4. 自动打开浏览器

使用：python3 serve.py
"""

import http.client
import os
import socketserver
import sys
import urllib.parse
import webbrowser
from http.server import SimpleHTTPRequestHandler

PORT = 8080
API_BASE = "http://127.0.0.1:8642"


class ProxyHandler(SimpleHTTPRequestHandler):
    """同源代理处理器：静态文件 + API 转发"""

    def log_message(self, fmt, *args):
        """屏蔽日志，只显示重要信息"""
        msg = fmt % args
        if msg.startswith(('GET /api/', 'POST /api/')):
            print(f"  [API] {msg}")
        elif '404' not in msg and '/favicon.ico' not in msg:
            print(f"  {msg}")

    def do_OPTIONS(self):
        """处理 CORS 预检请求"""
        if self.path.startswith('/api/'):
            self.send_response(200)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, Idempotency-Key')
            self.end_headers()
        else:
            super().do_OPTIONS()

    def do_GET(self):
        if self.path.startswith('/api/'):
            self._proxy_request('GET')
        else:
            super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/'):
            self._proxy_request('POST')
        else:
            super().do_POST()

    def do_DELETE(self):
        if self.path.startswith('/api/'):
            self._proxy_request('DELETE')
        else:
            super().do_DELETE()

    def _proxy_request(self, method):
        """将 /api/* 请求转发到 Hermes Gateway"""
        try:
            target_path = self.path[4:]  # /api/v1/models -> /v1/models
            parsed = urllib.parse.urlparse(API_BASE)

            conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=300)

            # 转发 headers（排除 Host 和 Origin，避免 CORS 问题）
            headers = {}
            for key, value in self.headers.items():
                if key.lower() not in ('host', 'origin'):
                    headers[key] = value

            # 读取请求 body
            body = None
            if method in ('POST', 'PUT', 'PATCH'):
                content_length = int(self.headers.get('Content-Length', 0))
                if content_length > 0:
                    body = self.rfile.read(content_length)

            conn.request(method, target_path, body=body, headers=headers)
            resp = conn.getresponse()

            # 返回响应状态
            self.send_response(resp.status)

            # 转发响应 headers（过滤掉会影响流式传输的 header）
            skip_headers = {'transfer-encoding', 'connection'}
            for header, value in resp.getheaders():
                if header.lower() not in skip_headers:
                    self.send_header(header, value)
            self.end_headers()

            # 流式转发响应 body（支持 SSE 流式输出）
            while True:
                chunk = resp.read(4096)
                if not chunk:
                    break
                self.wfile.write(chunk)

            conn.close()

        except ConnectionRefusedError:
            self.send_response(502)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write('{"error": "Hermes Gateway 未启动，请先运行 hermes gateway"}'.encode('utf-8'))
        except Exception as e:
            self.send_response(502)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(f'{"error": "{str(e)}"}'.encode('utf-8'))


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    print("=" * 50)
    print("股票分析网站 - 本地服务器")
    print("=" * 50)
    print(f"本地地址: http://localhost:{PORT}")
    print(f"API 代理: /api/* -> {API_BASE}/*")
    print("")
    print("按 Ctrl+C 停止服务器")
    print("")

    # 检测 Hermes Gateway 是否运行
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 8642, timeout=2)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        if resp.status == 200:
            print("✅ Hermes Gateway 已运行")
        else:
            print("⚠️ Hermes Gateway 响应异常，可能需要重启")
        conn.close()
    except:
        print("❌ Hermes Gateway 未运行，请先运行: hermes gateway")
        print("")
        response = input("是否继续启动本地服务器？(y/N): ").strip().lower()
        if response not in ('y', 'yes'):
            print("已取消")
            sys.exit(0)

    print("")

    # 启动服务器
    try:
        with socketserver.TCPServer(("", PORT), ProxyHandler) as httpd:
            print(f"🚀 服务器已启动: http://localhost:{PORT}")
            # 自动打开浏览器
            webbrowser.open(f"http://localhost:{PORT}")
            httpd.serve_forever()
    except OSError as e:
        if "Address already in use" in str(e):
            print(f"⚠️ 端口 {PORT} 已被占用，请检查是否有其他实例在运行")
            webbrowser.open(f"http://localhost:{PORT}")
        else:
            raise


if __name__ == "__main__":
    main()
