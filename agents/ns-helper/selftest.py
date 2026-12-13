"""Smoke test for ns-helper. Needs no cluster and no model.

It starts a fake OpenAI-compatible server that first asks for the list_pods tool and then
gives a final answer, and runs the real agent loop against it. This proves the framework
versions in the base image work with this code before anything reaches the lab.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

requests_seen = []


class FakeModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests_seen.append({"path": self.path, "body": body})
        has_tool_result = any(m.get("role") == "tool" for m in body.get("messages", []))
        if has_tool_result:
            message = {"role": "assistant", "content": "SELFTEST OK"}
            finish = "stop"
        else:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "list_pods", "arguments": "{}"},
                    }
                ],
            }
            finish = "tool_calls"
        reply = {
            "id": "chatcmpl-selftest",
            "object": "chat.completion",
            "created": 0,
            "model": body.get("model", "fake"),
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start_fake_model() -> str:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/v1"


if __name__ == "__main__":
    os.environ["LLM_BASE_URL"] = start_fake_model()
    os.environ["POD_NAMESPACE"] = "selftest"

    import app  # imported after the environment is set

    out = app.run_agent("What is failing in my namespace?")
    print(json.dumps(out, indent=2))
    print("request paths:", [r["path"] for r in requests_seen])

    assert "SELFTEST OK" in out["answer"], out
    assert out["tools_used"] == ["list_pods"], out
    offered = sorted(t["function"]["name"] for t in requests_seen[0]["body"].get("tools", []))
    assert offered == ["list_pods", "recent_warnings"], offered
    assert app.api.title == "ns-helper"
    print("selftest passed")
