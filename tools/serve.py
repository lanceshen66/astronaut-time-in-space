# -*- coding: utf-8 -*-
"""
SPACETIME 本地服务（可选增强）

启动：  python tools/serve.py
访问：  http://localhost:8765

作用：
  - 以 http:// 提供 dashboard/ 静态文件（此时页面内「更新数据」按钮激活）
  - POST /api/refresh → 调用 update_data.run() 重新下载并重建 data.js
    由服务端发起请求，绕过浏览器 CORS 限制（源站 S3 未开放 CORS）

不启动本服务时，直接双击 dashboard/index.html 仍可完整使用（纯离线）。
"""
import sys
import threading
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH = ROOT / "dashboard"
sys.path.insert(0, str(Path(__file__).resolve().parent))

PORT = 8765
_refresh_lock = threading.Lock()
_refresh_state = {"running": False, "ok": None, "message": ""}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DASH), **kw)

    def log_message(self, fmt, *args):
        if "/api/" in (self.path or ""):
            super().log_message(fmt, *args)

    def do_POST(self):
        if self.path.split("?")[0] != "/api/refresh":
            self.send_error(404); return
        with _refresh_lock:
            if _refresh_state["running"]:
                self._json(200, {"ok": False, "message": "已有一次更新正在进行，请稍候。"}); return
            _refresh_state["running"] = True
        try:
            from update_data import run
            payload = run(force=True)
            m = payload["meta"]
            msg = (f"快照 {m['snapshotDate']} · 人类 {m['humanTotal']} 位 / "
                   f"全部 {m['rawTotal']} 条 · 任务 {m['missionTotal']} 个")
            _refresh_state.update(ok=True, message=msg)
            self._json(200, {"ok": True, "message": msg})
        except Exception as e:
            traceback.print_exc()
            _refresh_state.update(ok=False, message=str(e))
            self._json(200, {"ok": False, "message": f"刷新失败：{e}"})
        finally:
            _refresh_state["running"] = False

    def _json(self, code, obj):
        import json
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main():
    print("=" * 56)
    print("  SPACETIME 本地服务")
    print("=" * 56)
    print(f"  看板地址 : http://localhost:{PORT}/")
    print("  页面内「更新数据」按钮已可用（服务端代理刷新）")
    print("  直接双击 dashboard/index.html 也可离线使用")
    print("  Ctrl+C 停止服务")
    print("=" * 56)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        srv.shutdown()


if __name__ == "__main__":
    main()
