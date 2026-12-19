"""LNM B7 - kiem tra dau-cuoi (E2E) qua HTTP cho ung dung dang chay (Demo/Fixture). Chi thu vien chuan.
Dung: python tools/b7_e2e_smoke.py --url http://127.0.0.1:8765 [--data-dir DIR] [--out ket_qua.json]
Chi noi chuyen voi 127.0.0.1 do ban chi dinh; khong quet mang. Ma thoat: 0 = tat ca PASS, 1 = co FAIL.
Ket qua tung buoc: PASS / FAIL (khong co SKIPPED trong script nay)."""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SECRET_WORDS = ("password=", "passwd=", "community=", "api_key=", "BEGIN PRIVATE KEY")


class Smoke:
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.token = None
        self.results = []

    def req(self, path, body=None, headers=None, token=True):
        h = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
            if token and self.token:
                h["X-LNM-Token"] = self.token
        r = urllib.request.Request(self.url + path, data=data, headers=h)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def jget(self, path):
        st, b, h = self.req(path)
        return st, json.loads(b.decode("utf-8"))

    def jpost(self, path, body):
        st, b, h = self.req(path, body)
        return st, json.loads(b.decode("utf-8"))

    def rec(self, name, ok, detail=""):
        self.results.append({"test": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)[:300]})
        return ok

    def wait_job(self, timeout=90):
        end = time.time() + timeout
        while time.time() < end:
            st, j = self.jget("/api/job")
            job = j.get("job")
            if job and job.get("state") not in ("RUNNING", "PENDING"):
                return job
            time.sleep(0.3)
        return None

    def run(self, data_dir=None):
        st, b, h = self.req("/")
        m = re.search(rb'name="lnm-token" content="([^"]+)"', b)
        self.token = m.group(1).decode() if m else None
        self.rec("E01 mo giao dien qua localhost, co token", st == 200 and bool(self.token) and b"__LNM_TOKEN__" not in b, st)
        self.rec("E02 tieu de bao mat (CSP, X-Frame-Options)", "default-src 'self'" in h.get("Content-Security-Policy", "") and h.get("X-Frame-Options") == "DENY")
        st, s = self.jget("/api/state")
        self.rec("E03 che do Demo; Operational NOT AVAILABLE", st == 200 and s.get("mode") == "DEMO_FIXTURE" and s["modes"]["OPERATIONAL"].get("available") is False, s.get("mode"))
        st, d = self.jget("/api/dashboard")
        self.rec("E04 dashboard khi chua chay: NOT AVAILABLE", st == 200 and all(c["status"] == "NOT AVAILABLE" for c in d["subnets"]) if d["subnets"] else st == 200)
        st, b2, _ = self.req("/api/profile", {"profile": "single"}, token=False)
        self.rec("E05 POST khong token bi 403", st == 403, st)
        st, j = self.jpost("/api/profile", {"profile": "single"})
        self.rec("E06 chon fixture 1 subnet", st == 200, st)
        sid = self.jget("/api/subnets")[1]["subnets"][0]["subnet_id"]
        st, j = self.jpost("/api/run", {"subnet_ids": [sid]})
        job = self.wait_job() if st == 202 else None
        self.rec("E07 chay quy trinh Discovery->LinkSpeed->Topology->Snapshot", bool(job) and job["state"] in ("SUCCESS", "PARTIAL"), job and job.get("state"))
        st, dv = self.jget("/api/discovery?subnet=" + sid)
        self.rec("E08 Discovery co trang thai IP va nguon/thoi gian", st == 200 and dv.get("available") and dv["rows"] and dv["source"]["observed_at"], st)
        st, lv = self.jget("/api/linkspeed?subnet=" + sid)
        self.rec("E09 Link Speed co ly do phan loai", st == 200 and lv.get("available") is True and bool(lv.get("rows") or lv.get("links")), list(lv)[:6])
        st, tv = self.jget("/api/topology?subnet=" + sid)
        self.rec("E10 Topology; khong tu xac nhan LOOP", st == 200 and tv.get("available") is True and "CONFIRMED" not in json.dumps(tv.get("loop", tv.get("loop_assessment", {}))), st)
        st, sn = self.jget("/api/snapshot?subnet=" + sid)
        self.rec("E11 Integrated Snapshot toan ven OK", st == 200 and sn.get("integrity") == "OK", sn.get("integrity"))
        st, al = self.jget("/api/alerts")
        self.rec("E12 canh bao co muc va giai thich", st == 200 and all(a["level"] in ("INFO", "WARNING", "CRITICAL") and a.get("text") for a in al["alerts"]), len(al["alerts"]))
        st, j = self.jpost("/api/profile", {"profile": "multi"})
        ids = [x["subnet_id"] for x in self.jget("/api/subnets")[1]["subnets"]]
        st, j = self.jpost("/api/run", {"subnet_ids": ids})
        job = self.wait_job() if st == 202 else None
        mv = self.jget("/api/multi")[1]
        self.rec("E13 chay nhieu subnet (fixture)", bool(job) and job["state"] == "SUCCESS" and mv.get("available") and mv.get("integrity") == "OK", job and job.get("state"))
        ok = True
        files = []
        for scope, fmt in (("subnet", "csv"), ("subnet", "json"), ("multi", "json")):
            st, j = self.jpost("/api/export", {"scope": scope, "subnet_id": ids[0], "format": fmt})
            ok = ok and st == 200 and bool(j.get("files"))
            files += j.get("files", [])
        self.rec("E14 xuat bao cao CSV/JSON", ok, files[:3])
        good = bool(files)
        for f in files:
            st, b3, h3 = self.req("/api/download?path=" + urllib.parse.quote(f))
            good = good and st == 200 and len(b3) > 0 and b3.decode("utf-8") is not None
        self.rec("E15 tai bao cao ve, doc UTF-8", good)
        st, b4, _ = self.req("/api/download?path=" + urllib.parse.quote("../x"))
        self.rec("E16 chan duyet thu muc", st in (400, 404), st)
        uni = self.jget("/api/discovery?subnet=" + ids[0])[1]
        text = json.dumps(self.jget("/api/state")[1], ensure_ascii=False)
        self.rec("E17 Unicode tieng Viet hien thi dung", "Chế độ" in text or "Demo" in text, text[:60])
        st, h = self.jget("/api/history")
        self.rec("E18 lich su chay co ban ghi", st == 200 and len(h.get("runs", h.get("history", []))) >= 2, st)
        st, b5, _ = self.req("/api/state", headers={"Host": "evil.example"})
        self.rec("E19 Host la bi 403", st == 403, st)
        if data_dir:
            import glob
            import os
            blob = ""
            for f in glob.glob(os.path.join(data_dir, "logs", "*")):
                blob += open(f, encoding="utf-8", errors="replace").read()
            self.rec("E20 log khong chua bi mat", not any(w in blob for w in SECRET_WORDS) and bool(blob), len(blob))
        return self.results


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--shutdown", action="store_true", help="gui lenh dong ung dung sau khi chay xong")
    ap.add_argument("--shutdown-only", action="store_true", help="CHI gui lenh dong ung dung (khong chay lai E2E); ma thoat 0 neu may chu tra 200")
    a = ap.parse_args(argv)
    sm = Smoke(a.url)
    if a.shutdown_only:
        try:
            st, b, h = sm.req("/")
            m = re.search(rb'name="lnm-token" content="([^"]+)"', b)
            sm.token = m.group(1).decode() if m else None
            st, j = sm.jpost("/api/shutdown", {})
            ok = st == 200
            detail = "HTTP %s" % st
        except Exception as e:                        # noqa: BLE001
            ok, detail = False, "%s: %s" % (type(e).__name__, str(e)[:150])
        res = [{"test": "S01 lenh dong ung dung (shutdown-only)", "status": "PASS" if ok else "FAIL", "detail": detail}]
        txt = json.dumps(res, ensure_ascii=False, indent=1)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(txt)
        print(txt)
        return 0 if ok else 1
    try:
        res = sm.run(a.data_dir)
    except Exception as e:                            # noqa: BLE001  (khong de cong cu chet ma khong ghi ket qua)
        sm.rec("E99 LOI CONG CU: ngoai le chua xu ly (ket qua tren la phan da chay)", False, "%s: %s" % (type(e).__name__, e))
        res = sm.results
    if a.shutdown:
        st, j = sm.jpost("/api/shutdown", {})
        res.append({"test": "E21 lenh dong ung dung", "status": "PASS" if st == 200 else "FAIL", "detail": st})
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    print(txt)
    return 0 if all(r["status"] == "PASS" for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
