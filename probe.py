"""Osmo Pocket (初代) 偵察スクリプト。何も送信しない（BLEは読み取り可能な特性を読むだけ）。

使い方:  py -3.14 probe.py [ラベル]
  例:    py -3.14 probe.py body_usb
結果は probe_<ラベル>.txt に保存される。
"""
import asyncio, subprocess, sys, datetime, pathlib

LABEL = sys.argv[1] if len(sys.argv) > 1 else "run"
OUT = pathlib.Path(__file__).with_name(f"probe_{LABEL}.txt")
lines = []

def log(s=""):
    print(s); lines.append(str(s))

def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout + r.stderr

def usb():
    log("=== USB / PnP (DJI VID_2CA3 と COM/ネットワーク/ストレージ) ===")
    log(ps("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_2CA3' -or "
           "$_.FriendlyName -match 'DJI|Osmo|Pocket|COM\\d|RNDIS|Mass Storage|USB 大容量' } | "
           "Format-Table Status,Class,FriendlyName,InstanceId -AutoSize | Out-String -Width 250"))

def wifi():
    log("=== Wi-Fi networks ===")
    out = subprocess.run(["netsh", "wlan", "show", "networks", "mode=bssid"],
                         capture_output=True, text=True, encoding="cp932", errors="replace").stdout
    log(out)

async def ble():
    from bleak import BleakScanner, BleakClient
    log("=== BLE scan (10s) ===")
    found = await BleakScanner.discover(timeout=10.0, return_adv=True)
    cands = []
    for addr, (dev, adv) in sorted(found.items(), key=lambda kv: -kv[1][1].rssi):
        name = adv.local_name or dev.name or ""
        mfr = {hex(k): v.hex() for k, v in adv.manufacturer_data.items()}
        log(f"{addr} rssi={adv.rssi:4} name={name!r} uuids={adv.service_uuids} mfr={mfr}")
        # DJI の Bluetooth SIG Company ID は 0x08AA
        if any(k in name.lower() for k in ("osmo", "pocket", "dji")) or 0x08AA in adv.manufacturer_data:
            cands.append(dev)
    for dev in cands:
        log(f"\n=== GATT dump: {dev.address} {dev.name} ===")
        try:
            async with BleakClient(dev, timeout=15) as c:
                for s in c.services:
                    log(f"[service] {s.uuid} {s.description}")
                    for ch in s.characteristics:
                        val = ""
                        if "read" in ch.properties:
                            try: val = (await c.read_gatt_char(ch)).hex()
                            except Exception as e: val = f"<read err {e}>"
                        log(f"   [char] {ch.uuid} {ch.properties} {val}")
        except Exception as e:
            log(f"  connect failed: {e}")

if __name__ == "__main__":
    log(f"probe {LABEL} {datetime.datetime.now().isoformat()}")
    usb(); wifi()
    try: asyncio.run(ble())
    except Exception as e: log(f"BLE error: {e}")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nsaved -> {OUT}")
