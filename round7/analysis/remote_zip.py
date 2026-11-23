"""Remote zip over HTTP range requests (Google Drive)."""
import re, io, requests, zipfile, sys, time
class RangeFile(io.RawIOBase):
    def __init__(self, fid, block=1 << 20):
        self.url = f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
        self.s = requests.Session(); self.pos = 0; self.block = block; self.cache = {}
        r = self._get(0, 0); self.size = int(r.headers["Content-Range"].split("/")[1])
    def _get(self, a, b):
        for i in range(6):
            try:
                r = requests.get(self.url, headers={"Range": f"bytes={a}-{b}", "User-Agent": "curl/8.4.0", "Accept": "*/*"}, timeout=120)
                if r.status_code == 206: return r
                err = f"status {r.status_code} {r.headers.get('content-type')} " + re.sub(r"<[^>]+>"," ",r.text)[-300:]
            except Exception as e: err = repr(e)[:100]
            time.sleep(3 * (i + 1))
        raise IOError(err)
    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos
    def read(self, n=-1):
        if n < 0: n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0: return b""
        a, b = self.pos, self.pos + n - 1
        if n > 4 * self.block:
            data = self._get(a, b).content
        else:
            out = []
            for k in range(a // self.block, b // self.block + 1):
                if k not in self.cache:
                    if len(self.cache) > 64: self.cache.pop(next(iter(self.cache)))
                    self.cache[k] = self._get(k * self.block, min(self.size, (k + 1) * self.block) - 1).content
                out.append(self.cache[k])
            buf = b"".join(out); o = a - (a // self.block) * self.block; data = buf[o:o + n]
        self.pos += len(data); return data
    def readinto(self, b):
        d = self.read(len(b)); b[:len(d)] = d; return len(d)
def open_zip(fid): return zipfile.ZipFile(io.BufferedReader(RangeFile(fid), 1 << 20))
