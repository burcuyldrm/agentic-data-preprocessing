"""
Ücretsiz, yerel OpenAI-uyumlu sahte sağlayıcı (yalnızca E2E testi).

Strateji isteklerine sırayla geçerli / KNN (büyük veride reddedilir) / geçerli ...
yanıt verir; gerekçede XSS ve tablo formülü yükü taşır.
Kullanım: python tests/e2e/fake_llm.py 8023
"""
import itertools
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = {"imputation_numeric": "median", "imputation_categorical": "most_frequent", "scaling_method": "standard",
        "encoding_method": "onehot", "outlier_handling": "none", "feature_selection": "none"}
STEPS = itertools.cycle([
    BASE,
    {**BASE, "imputation_numeric": "knn"},
    {**BASE, "scaling_method": "minmax"},
    {**BASE, "scaling_method": "robust", "outlier_handling": "clip"},
])
RATIONALE = '=HYPERLINK("http://kotu.example","tikla") <img src=x onerror=alert(9)>'


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        content = json.dumps({**next(STEPS), "rationale": RATIONALE})
        body = json.dumps({
            "id": "sahte", "object": "chat.completion", "created": 0, "model": "sahte-model",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
