"""Man 'Mang that': doc bang ARP cua may nay (arp -a) va hoi ten tung IP khi nguoi dung bam nut.
Khong quet dai IP, khong SNMP, khong credential. Luu theo MAC vao <data>/lan_inventory.json."""
import ipaddress
import json
import os
import re
import socket
import subprocess
import threading
import time
from datetime import datetime

LINE = re.compile(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+((?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2})\s", re.M)
_lock = threading.Lock()


def parse_arp(text):
    out = {}
    for ip, mac in LINE.findall(text):
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        mac = mac.upper()
        if a.is_multicast or not a.is_private or int(mac[:2], 16) & 1 or ip.endswith(".255"):
            continue
        out.setdefault(mac, set()).add(ip)
    return {m: sorted(v, key=ipaddress.ip_address) for m, v in out.items()}


def read_arp():
    try:
        r = subprocess.run(["arp", "-a"], capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        raise OSError("arp -a qua thoi gian")
    return r.stdout.decode("utf-8", "replace")


def resolve(ips, timeout=25.0):
    names = {}

    def one(ip):
        try:
            names[ip] = socket.gethostbyaddr(ip)[0]
        except OSError:
            pass

    ts = [threading.Thread(target=one, args=(ip,), daemon=True) for ip in ips]
    for t in ts:
        t.start()
    end = time.monotonic() + timeout
    for t in ts:
        t.join(max(0.0, end - time.monotonic()))
    return dict(names)


def _path(data_dir):
    return os.path.join(data_dir, "lan_inventory.json")


def load(data_dir):
    try:
        with open(_path(data_dir), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"last_scan": None, "scans": 0, "devices": {}}


def _save(data_dir, db):
    tmp = _path(data_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path(data_dir))


def refresh(data_dir, reader=read_arp, resolver=resolve):
    found = parse_arp(reader())
    names = resolver([ips[0] for ips in found.values()])
    with _lock:
        db = load(data_dir)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        first = db["scans"] == 0
        for mac, ips in found.items():
            d = db["devices"].get(mac)
            if d is None:
                d = db["devices"][mac] = {"first_seen": now, "name": "", "label": "", "new": not first, "old_ip": ""}
            else:
                d["new"] = False
                d["old_ip"] = d["ip"] if d["ip"] != ", ".join(ips) else ""
            d["ip"], d["last_seen"] = ", ".join(ips), now
            d["name"] = names.get(ips[0]) or d["name"]
        db["last_scan"], db["scans"] = now, db["scans"] + 1
        _save(data_dir, db)
    return db


def set_label(data_dir, mac, label):
    with _lock:
        db = load(data_dir)
        if mac not in db["devices"]:
            raise KeyError(mac)
        db["devices"][mac]["label"] = str(label or "").strip()[:80]
        _save(data_dir, db)
    return db
