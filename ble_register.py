"""Mimo と同じ BLE 登録 (Wi-Fi モジュールへの 0x07/0x45 など) を PC から行う。
BLE: fff5 に書き込み、fff4 の通知で返答 (スマホの HCI ログで確認した手順と同じ)。
  py -3.14 ble_register.py
"""
import asyncio, random, time, struct, os, sys
from bleak import BleakScanner, BleakClient
import duml

# Pocket の BLE アドレス: 引数か環境変数 OSMO_BLE_ADDR で指定
ADDR = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("OSMO_BLE_ADDR", "")
WRITE = "0000fff5-0000-1000-8000-00805f9b34fb"
NOTIFY = "0000fff4-0000-1000-8000-00805f9b34fb"

async def register(verbose=True):
    buf = bytearray(); replies = []
    def on_notify(_, data):
        buf.extend(data)
        frames, rest = duml.parse_stream(bytes(buf)); buf[:] = rest
        for f in frames:
            replies.append(f)
            if verbose:
                print(f"  <- {f['sender']:#04x} t={f['cmd_type']:#04x} {f['cmd_set']:#04x}/{f['cmd_id']:#04x} {f['payload'].hex()} {f['payload'][2:]!r}")
    dev = await BleakScanner.find_device_by_address(ADDR, timeout=15)
    if not dev: raise RuntimeError("Pocket の BLE が見つかりません")
    seq = random.randint(0x1000, 0xF000)
    async with BleakClient(dev, timeout=20) as c:
        await c.start_notify(NOTIFY, on_notify)
        async def send(rcv, cs, ci, pl=b"", flags=0x40, wait=0.4):
            nonlocal seq; seq += 1
            await c.write_gatt_char(WRITE, duml.build(0x02, rcv, seq, cs, ci, pl, flags), response=False)
            await asyncio.sleep(wait)
        app_id = str(int(time.time() * 1000)).zfill(15)[-15:].encode()
        code = str(random.randint(1000, 9999)).encode()
        await send(0xF0, 0x00, 0x2B, b"\x04\x00")
        await send(0x1B, 0x07, 0x45, bytes([len(app_id)]) + app_id + bytes([len(code)]) + code + b"\x01\x01", wait=0.8)
        await send(0x1B, 0x07, 0x39, bytes([random.randint(0, 255)]))
        await send(0x1B, 0x07, 0x48, b"\x00")
        await send(0x1B, 0x07, 0x07, b"\x00")
        await send(0x1B, 0x07, 0x0E, b"\x00")
        await send(0x1B, 0x07, 0x0C, wait=1.0)
    return replies

if __name__ == "__main__":
    r = asyncio.run(register())
    print("replies:", len(r))
