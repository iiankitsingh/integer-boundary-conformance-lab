"""Fetch only the official public workbook; check downloaded source identities."""
import argparse,hashlib,zipfile
from pathlib import Path
from urllib.request import urlopen
URL="https://archive.ics.uci.edu/static/public/352/online%2Bretail.zip"
ZIP_SHA="f5385cbb54bbebf7196389109c6b0621faab0c304e3702548165e71c84aede8b"
XLSX_SHA="43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d"
def main(path):
    path.mkdir(parents=True,exist_ok=True)
    with urlopen(URL,timeout=180) as resp:raw=resp.read()
    assert hashlib.sha256(raw).hexdigest()==ZIP_SHA
    z=path/"retail.zip";z.write_bytes(raw)
    with zipfile.ZipFile(z) as f:
        workbook=f.read("Online Retail.xlsx")
    assert hashlib.sha256(workbook).hexdigest()==XLSX_SHA
    (path/"Online Retail.xlsx").write_bytes(workbook)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("data",type=Path);a=p.parse_args();main(a.data)
