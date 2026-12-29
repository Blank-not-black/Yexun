"""A persistent local PaddleOCR-json pipe per worker. Only the main thread uses MuPDF."""
import base64
import json
import queue
import subprocess
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf as pdf


def raster(page, side=1720):
    scale = side / max(page.rect.width, page.rect.height, 1)
    return page.get_pixmap(matrix=pdf.Matrix(scale, scale), alpha=False, annots=True)


class Paddle:
    def __init__(self, executable):
        exe = Path(executable).absolute()
        self.native = exe.name.lower() == 'nativeocr.exe'
        args = [] if self.native else ["--cpu_threads", "2", "--limit_side_len", "1280",
             "--enable_mkldnn", "false", "--config_path", "models/config_chinese.txt"]
        self.p = subprocess.Popen([str(exe), *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            cwd=exe.parent, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        self.out = queue.Queue()
        threading.Thread(target=self._listen, daemon=True).start()
        try:
            for _ in range(128):
                if b"OCR init completed" in self.readline():
                    break
            else:
                raise RuntimeError("OCR init failed")
        except Exception:
            self.close()
            raise

    def _listen(self):
        for line in self.p.stdout:
            self.out.put(line)
        self.out.put(None)

    def readline(self):
        line = self.out.get(timeout=75)
        if not line:
            raise RuntimeError("OCR process unavailable")
        return line

    def read(self, image, w, h):
        msg = base64.b64encode(image).decode("ascii")
        if not self.native:
            msg = json.dumps({"image_base64": msg})
        self.p.stdin.write(msg.encode("ascii") + b"\n")
        self.p.stdin.flush()
        reply = json.loads(self.readline())
        if reply["code"] == 101:
            return "", None
        if reply["code"] != 100:
            raise RuntimeError("OCR error %s" % reply["code"])
        lines, boxes, start = [], [], 0
        for line in reply["data"]:
            s = line["text"].strip()
            if not s:
                continue
            xs, ys = zip(*line["box"])
            rect = [round(k, 5) for k in
                    (min(xs)/w, min(ys)/h, max(xs)/w, max(ys)/h)]
            boxes.append([start, start + len(s), *rect])
            lines.append(s)
            start += len(s) + 1
        return "\n".join(lines), zlib.compress(json.dumps(boxes).encode())

    def close(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.wait()
        self.p.stdin.close()
        self.p.stdout.close()


class Pool:
    def __init__(self, exe, workers):
        self.exe = exe
        self.local = threading.local()
        self.instances = []
        self.executor = ThreadPoolExecutor(workers)

    def read(self, *args):
        if not getattr(self.local, "engine", None):
            self.local.engine = Paddle(self.exe)
            self.instances.append(self.local.engine)
        try:
            return self.local.engine.read(*args)
        except Exception:
            self.local.engine.close()
            self.local.engine = None
            raise

    def submit(self, pix):
        return self.executor.submit(self.read, pix.tobytes("jpeg", jpg_quality=92),
                                    pix.width, pix.height)

    def close(self):
        self.executor.shutdown()
        for engine in self.instances:
            engine.close()
