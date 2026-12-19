"""Nguon bo dem. CHI co Fixture. Nguon SNMP that chua duoc trien khai/duyet (SNMPv3 chi doc, can quyet dinh DES/AES, thu vien, Operational)."""
import json
from typing import Any, Dict


class NotAvailable(Exception):
    pass


class FixtureCounterSource:
    def __init__(self, doc: Dict[str, Any]):
        if not isinstance(doc, dict) or not isinstance(doc.get("samples"), list):
            raise ValueError("fixture bang thong khong hop le: thieu 'samples'")
        self.doc = doc

    @classmethod
    def from_file(cls, path: str) -> "FixtureCounterSource":
        with open(path, "r", encoding="utf-8-sig") as f:
            return cls(json.load(f))


class SnmpCounterSource:
    """Cho: doc ifHCInOctets/ifHCOutOctets/ifHighSpeed bang SNMPv3 (authPriv, chi doc). CHUA trien khai: B8 khong co SNMP that."""
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise NotAvailable("Doc bo dem that tu switch (SNMPv3 chi doc) chua duoc duyet va chua trien khai; chi dung Demo/Fixture.")
