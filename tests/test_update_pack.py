"""update-pack against a local pack host: python3 -B -m unittest discover -s tests

Runs the engine in-process with HOME set to a throwaway folder, and points its two pack URLs at a
server on 127.0.0.1. Nothing reaches GitHub."""
import json, os, shutil, signal, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix='omaicon-test-')
os.environ['HOME'] = HOME
for key in ('http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY'):
    os.environ.pop(key, None)
sys.path.insert(0, os.path.join(REPO, 'engine'))
import omaicon  # noqa: E402

SHA = 'f' * 40
DATE = '2099-01-01T00:00:00Z'
DATA = os.path.join(REPO, 'pack', 'data')


class Host(BaseHTTPRequestHandler):
    mode = 'fast'

    def log_message(self, *args):
        pass

    def send_body(self, body):
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/api':
            return self.send_body(json.dumps([{'sha': SHA, 'commit': {'committer': {'date': DATE}}}]).encode())
        name = os.path.basename(self.path)
        try:
            if self.mode == 'silent':
                # Accepts the request and never answers.
                time.sleep(30)
            elif self.mode == 'trickle' and name == 'icons.json':
                # One byte every 0.1 s: each read returns long before the socket timeout.
                self.send_response(200)
                self.send_header('Content-Length', str(8 << 20))
                self.end_headers()
                for _ in range(300):
                    self.wfile.write(b' ')
                    self.wfile.flush()
                    time.sleep(0.1)
            else:
                self.send_body(open(os.path.join(DATA, name), 'rb').read())
        except (BrokenPipeError, ConnectionResetError):
            pass


class UpdatePackDeadline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Host)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{cls.server.server_address[1]}'
        omaicon.PACK_API = f'{base}/api'
        omaicon.PACK_RAW = f'{base}/raw'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        shutil.rmtree(HOME, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(omaicon.FETCHED, ignore_errors=True)
        omaicon.ROOT = omaicon.render.ROOT = omaicon.active_pack()
        omaicon.NET_DEADLINE = 1

    def tearDown(self):
        # The engine must leave no timer and no handler of its own behind.
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0.0, 0.0))
        self.assertIs(signal.getsignal(signal.SIGALRM), signal.SIG_DFL)

    def stops(self, mode):
        Host.mode = mode
        start = time.monotonic()
        with self.assertRaises(SystemExit) as caught:
            omaicon.update_pack()
        elapsed = time.monotonic() - start
        self.assertIn('took over 1 s', str(caught.exception))
        self.assertLess(elapsed, 2.5)
        self.assertFalse(os.path.exists(omaicon.FETCHED))
        self.assertFalse(os.path.exists(omaicon.FETCHED + '.new'))
        self.assertEqual(omaicon.ROOT, omaicon.BUNDLED)

    def test_trickling_host_is_stopped_at_the_deadline(self):
        self.stops('trickle')

    def test_silent_host_is_stopped_at_the_deadline(self):
        self.stops('silent')

    def test_prompt_host_still_updates(self):
        Host.mode = 'fast'
        omaicon.NET_DEADLINE = 60
        omaicon.update_pack()
        self.assertEqual(omaicon.pack_source(omaicon.FETCHED)[0], SHA)
        self.assertEqual(omaicon.ROOT, omaicon.FETCHED)


if __name__ == '__main__':
    unittest.main()
