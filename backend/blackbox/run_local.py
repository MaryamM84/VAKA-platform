"""Start two temporary local backend processes and run the HTTP consumer suite."""

import os
import subprocess
import sys
from contextlib import ExitStack, contextmanager
from multiprocessing import Pipe, Process
from pathlib import Path
from uuid import uuid4
from wsgiref.simple_server import WSGIRequestHandler, make_server


HERE = Path(__file__).resolve().parent


class QuietRequestHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        # Pytest reports each request with its expected and actual outcome.
        pass


def serve(pipe, outage):
    sys.path.insert(0, str(HERE.parent))
    os.environ.update(DEBUG="False", SENTRY_DSN="", ALLOWED_HOSTS="127.0.0.1")
    if outage:
        # PostgreSQL rejects this database immediately, without any shared outage.
        os.environ.update(DB_NAME=f"vaka_missing_{uuid4().hex}", PGCONNECT_TIMEOUT="2")
    from config.wsgi import application

    with make_server("127.0.0.1", 0, application, handler_class=QuietRequestHandler) as server:
        pipe.send(f"http://127.0.0.1:{server.server_port}")
        pipe.close()
        server.serve_forever()


@contextmanager
def local_backend(outage=False):
    reader, writer = Pipe(duplex=False)
    process = Process(target=serve, args=(writer, outage))
    process.start()
    writer.close()
    try:
        if not reader.poll(30):
            raise RuntimeError("Local backend did not start within 30 seconds")
        yield reader.recv()
    finally:
        reader.close()
        process.terminate()
        process.join()


def main():
    with ExitStack() as stack:
        env = os.environ.copy()
        env["VAKA_BASE_URL"] = stack.enter_context(local_backend())
        env["VAKA_FAULT_BASE_URL"] = stack.enter_context(local_backend(outage=True))
        command = [sys.executable, "-m", "pytest", "--disable-plugin-autoload", "-c",
                   str(HERE / "pytest.ini"), str(HERE), "-rP",
                   f"--junitxml={HERE / 'results.xml'}"]
        return subprocess.run(command, env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
