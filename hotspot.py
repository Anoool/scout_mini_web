"""Windows-only HTTP reader for a trusted personal hotspot. No generic forwarding."""
import argparse
import http.client
import ipaddress
import json
import os
import re
import socket
from pathlib import Path
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from settings import ROOT, DESKTOP, MOBILE, URL, NETWORK, DISPLAY

ALLOW = re.compile(
    r'/(?:index\.html|ui\.(?:js|css)|api/v1/(?:status|map(?:/archive)?|camera/snapshot'
    r'|history(?:/\d{8}_\d{6}_\d{6})?|images/\d{8}_\d{6}_\d{6}/live_\d+\.jpg'
    r'|memory/survey\d+|evidence/survey\d+/\d+))?'
)


class Viewer(BaseHTTPRequestHandler):
    server_version = 'ScoutViewer'
    sys_version = ''

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def reply(self, code, data=b'', mime='text/plain; charset=utf-8'):
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header('Connection','close')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def do_GET(self):
        try:
            self.read_page()
        except (ConnectionError, TimeoutError):
            pass

    do_HEAD = do_GET

    def deny(self):
        self.reply(405, b'View only')

    do_PATCH = do_PUT = do_POST = do_DELETE = do_OPTIONS = deny

    def read_page(self):
        if ipaddress.IPv4Address(self.client_address[0]) not in NETWORK or self.headers.get('Host') != URL.split('/')[2]:
            return self.reply(403)
        path = self.path.partition('?')[0]
        if path == '/api/v1/view':
            return self.reply(200, json.dumps(dict(readonly=True, **DISPLAY)).encode(), 'application/json')
        if not ALLOW.fullmatch(path):
            return self.reply(404)
        conn = http.client.HTTPConnection(DESKTOP['host'], DESKTOP['port'], timeout=MOBILE['upstream_timeout_s'])
        try:
            # Never trust a client-provided destination, verb, body, query, cookie or headers.
            conn.request('GET', path)
            response = conn.getresponse()
            blob = response.read()
            mime = response.getheader('Content-Type', 'application/octet-stream')
        except (OSError, http.client.HTTPException):
            return self.reply(502, b'Local simulation console unavailable')
        finally:
            conn.close()
        if path == '/' and response.status == 200:
            print(time.strftime('%F %T'), 'Hotspot viewer opened', self.client_address[0], flush=True)
        self.reply(response.status, blob, mime)


def qr():
    import cv2
    import numpy as np
    from PIL import Image
    pixels = cv2.QRCodeEncoder_create().encode(URL)
    code = Image.fromarray(np.pad(pixels, 4, constant_values=255))
    code = code.resize((code.width*10,code.height*10), Image.Resampling.NEAREST)
    if cv2.QRCodeDetector().detectAndDecode(np.asarray(code))[0] != URL:
        raise ValueError('QR check failed')
    code.save(ROOT / 'output' / 'hotspot.png')


class Server(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


PID_FILE = ROOT / 'output' / 'viewer.pid'


def stop_viewer():
    import psutil
    if not PID_FILE.exists():
        print('Viewer is not running')
        return
    try:
        process = psutil.Process(int(PID_FILE.read_text(encoding='ascii')))
        args = process.cmdline()[1:]
        if args[:1] == ['-u']:
            args = args[1:]
        if (len(args) != 1 or not Path(process.exe()).samefile(sys.executable)
                or not Path(args[0]).is_absolute() or not Path(args[0]).samefile(__file__)):
            raise SystemExit('PID does not match this viewer. No process was stopped.')
        process.terminate()
        process.wait(5)
    except psutil.NoSuchProcess:
        pass
    print('Viewer stopped')


def run():
    with Server((MOBILE['host'], MOBILE['port']), Viewer) as server:
        PID_FILE.write_text(str(os.getpid()), encoding='ascii')
        print('Read-only', URL, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--config', action='store_true')
    actions.add_argument('--qr', action='store_true')
    actions.add_argument('--stop', action='store_true')
    args = parser.parse_args()
    (ROOT / 'output').mkdir(exist_ok=True)
    if args.config:
        print(json.dumps(dict(MOBILE, url=URL)))
    elif args.qr:
        qr()
        print(URL)
    elif args.stop:
        stop_viewer()
    else:
        run()
