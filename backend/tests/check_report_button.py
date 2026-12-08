"""켜져 있는 데스크톱 앱에서 "문제 보고 파일 만들기"를 눌러 다운로드 폴더에 zip이 바로 저장되는지 확인한다.

앱은 --remote-debugging-port=<CDP 포트>로 켠다. Playwright로 붙으면 다운로드 설정을 바꿔 버리므로
CDP로 클릭만 보낸다. K-apt에는 접속하지 않는다.
사용법: python tests/check_report_button.py <CDP 포트> <앱 서버 포트>
"""

import asyncio
import json
import os
import sys
import time
import urllib.request
import zipfile

import websockets

REPORT_PREFIX = "K-apt 수집기 문제 보고"


def reports(folder: str) -> set[str]:
    return {f for f in os.listdir(folder) if f.startswith(REPORT_PREFIX) and f.endswith(".zip")}


async def check(cdp_port: str, app_port: str):
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(downloads, exist_ok=True)
    before = reports(downloads)
    targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json"))
    page = next(t for t in targets if t["type"] == "page" and f":{app_port}/" in t["url"])
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as ws:
        click = "document.querySelector('a[href$=\"/api/report\"]').click()"
        await ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": click}}))
        await ws.recv()
    deadline = time.monotonic() + 60
    while not (new := reports(downloads) - before):
        assert time.monotonic() < deadline, "60초 안에 다운로드 폴더에 문제 보고 파일이 생기지 않음"
        await asyncio.sleep(1)
    path = os.path.join(downloads, new.pop())
    with zipfile.ZipFile(path) as z:
        info = z.read("정보.txt").decode("utf-8")
        assert any(n.startswith("기록/") for n in z.namelist()), z.namelist()
    os.remove(path)
    print("문제 보고 파일 확인:", os.path.basename(path), "|", info.splitlines()[1])


if __name__ == "__main__":
    asyncio.run(check(sys.argv[1], sys.argv[2]))
