"""python make_hashes.py <thu_muc_LNM> <out.txt> [--zip <out.zip>] : SHA256 tung tep (+ zip, ghi SHA256 zip cuoi tep). Khong ghi de."""
import hashlib, os, sys, zipfile
d, out = sys.argv[1], sys.argv[2]
zp = sys.argv[sys.argv.index("--zip") + 1] if "--zip" in sys.argv else None
for p in (out, zp):
    if p and os.path.exists(p):
        raise SystemExit("Tu choi ghi de " + p)
lines = []
for r, _, fs in sorted(os.walk(d)):
    for n in sorted(fs):
        p = os.path.join(r, n)
        lines.append("%s  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest(), os.path.relpath(p, d).replace(os.sep, "/")))
if zp:
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for r, _, fs in sorted(os.walk(d)):
            for n in sorted(fs):
                p = os.path.join(r, n)
                z.write(p, "LNM/" + os.path.relpath(p, d).replace(os.sep, "/"))
    lines.append("")
    lines.append("ZIP SHA256: %s  %s" % (hashlib.sha256(open(zp, "rb").read()).hexdigest(), os.path.basename(zp)))
open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("Da ghi", out)
