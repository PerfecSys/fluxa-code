"""The notice of a newer release: a fake "latest release" served by this test, the status
bar's item and Settings → General → Updates."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from conftest import free_port

_port = free_port()
SERVER_CONFIG = {"checkUpdates": True}
SERVER_ENV = {"CE_RELEASES_API": f"http://127.0.0.1:{_port}/releases/latest"}


class Latest(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"tag_name": "v99.1.0", "html_url": "https://example.com/releases/v99.1.0"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


_fake = HTTPServer(("127.0.0.1", _port), Latest)
threading.Thread(target=_fake.serve_forever, daemon=True).start()


def test_a_newer_release_shows_in_the_status_bar_and_in_settings(page, server):
    page.wait_for_selector(".ce-statusbar-update")
    assert "99.1.0" in page.inner_text(".ce-statusbar-update")
    page.keyboard.press("Control+,")
    page.wait_for_selector(".ce-settings")
    assert "Versão instalada" in page.inner_text(".ce-settings-body")
    page.click('button:has-text("Verificar agora")')
    page.wait_for_selector("text=Versão 99.1.0 disponível.")
    assert page.is_visible('button:has-text("Abrir a página da versão")')
