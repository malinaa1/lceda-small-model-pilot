"""标准版 150 条迁移流水线的本机小服务（仅 127.0.0.1:8765）。

- GET  /std_pending            返回尚未 fork 成功的标准版工程列表
- POST /std_save               写入/合并 {src_uuid: {...}} 到 std_pipeline.json
- POST /log                    追加一行到 std_pipeline.log
"""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = r"D:\MOD\LCEDA-PILOT"
STATE = os.path.join(ROOT, "data", "oshwhub", "std_pipeline.json")
PENDING = os.path.join(ROOT, "data", "oshwhub", "pending_v4_types.json")
LOG = os.path.join(ROOT, "scratch", "std_pipeline.log")

# 已人工迁移过的 4 个测试工程（不再重复 fork）
DONE_SRC = {
    "91206ca73e96455f946bfcdd73e814fd": "RT300",
    "f974b06d9c01470bb319e7df6d4512c9": "ZVS",
    "51d8c6efcb95428f9e0f496d69559255": "AT32",
    "13f634be49f647319760111c0f7474fa": "MPPT",
}


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE, encoding="utf-8"))
    return {}


def save_state(st):
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        self._send(204, {})

    def do_GET(self):
        if self.path.startswith("/std_todo"):
            st = load_state()
            out = []
            for src, v in st.items():
                if v.get("clone_uuid") and not v.get("pro_uuid") and not v.get("std_blocked"):
                    out.append({"src": src, "title": v.get("clone_title") or (v.get("name", "") + " copy"), "name": v.get("name", "")})
            return self._send(200, {"items": out, "n_state": len(st)})
        if self.path.startswith("/std_pending"):
            st = load_state()
            items = json.load(open(PENDING, encoding="utf-8"))
            out = []
            for x in items:
                if x.get("kind") != "标准版":
                    continue
                s = st.get(x["uuid"], {})
                if s.get("clone_uuid") or s.get("pro_uuid") or s.get("fork_err") or x["uuid"] in DONE_SRC:
                    continue
                out.append({"uuid": x["uuid"], "name": x["name"]})
            return self._send(200, {"items": out, "n_state": len(st)})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        ln = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(ln).decode("utf-8") or "{}")
        if self.path == "/std_save":
            st = load_state()
            for k, v in body.items():
                cur = st.get(k, {})
                cur.update(v)
                st[k] = cur
            save_state(st)
            return self._send(200, {"ok": True, "n": len(st)})
        if self.path == "/log":
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(body.get("line", "") + "\n")
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
