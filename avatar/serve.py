"""本地静态服务器：给 avatar 网页播放器用。

    python avatar/serve.py
    set LIVE2D_PORT=8792 && python avatar/serve.py   （换端口）

比 python -m http.server 多三件事：
1. 多线程：模型 moc3 不大，但 4096 贴图、动作、表情是并发请求，串行会卡住；
2. state.json（AI 驱动的口型/表情/字幕）走 no-store，浏览器每次都能读到最新状态；
3. 默认不打印每次请求：这个进程经常被 start.cmd / 控制台用管道拉起来，父进程一关，
   往 stderr 写日志会抛错，把正常响应也带崩（表现是浏览器刷新一片空白、连接被重置）。
   要调试访问日志就设 LIVE2D_LOG=1。

服务根目录是「本文件所在目录（avatar）的上一级」= 仓库根。
所以页面 URL 是 /avatar/index.html，模型 URL 是 /avatar/model/...。
"""

from __future__ import annotations

import http.server
import os
import socketserver
import sys

HERE = os.path.dirname(os.path.abspath(__file__))   # <仓库根>/avatar
ROOT = os.path.dirname(HERE)                        # <仓库根>
PORT = int(os.environ.get("LIVE2D_PORT", "8791"))
VERBOSE = os.environ.get("LIVE2D_LOG", "") not in ("", "0", "false", "no")


def say(msg: str) -> None:
    """往 stdout 写一行；父进程的管道断了也不能把服务带崩。"""
    try:
        print(msg, flush=True)
    except Exception:  # noqa: BLE001
        pass


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, fmt, *args):  # noqa: A003
        # 访问日志默认全关：写 stderr 在管道环境下可能抛错，而这里一抛，
        # 状态行就来不及发出去，客户端只会看到「连接被关闭」。
        if not VERBOSE:
            return
        try:
            super().log_message(fmt, *args)
        except Exception:  # noqa: BLE001
            pass

    def end_headers(self):
        if "state.json" in self.path:
            self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    url = f"http://127.0.0.1:{PORT}/avatar/index.html"
    say(f"[avatar] 服务目录: {ROOT}")
    say(f"[avatar] 打开: {url}")
    say(f"[avatar] OBS 浏览器源: {url}?obs=1&bridge=1")
    say("[avatar] Ctrl+C 退出")
    try:
        with Server(("127.0.0.1", PORT), Handler) as httpd:
            httpd.serve_forever()
    except OSError as e:
        say(f"[avatar] 端口 {PORT} 起不来：{e}（可能已经开着一个，可设 LIVE2D_PORT 换端口）")
        sys.exit(1)


if __name__ == "__main__":
    main()
