import asyncio
from playwright.async_api import async_playwright
from datetime import datetime, timedelta
import os
import aiohttp

LOGIN    = "LOGIN"
PASSWORD = "PASSWORD"
BASE_URL = "https://fmc.kyivstar.ua"

# +380XXXXXXXXX -> folder name 0XXXXXXXXX
TARGET_NUMBERS = {
    "+380000000000": "pnumber1",
}

BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR  = os.path.join(BASE_DIR, "Scripts", "Operators")
TOP_N        = 8
DAYS         = 7
MAX_RETRIES  = 3

DATE_FROM = (datetime.now() - timedelta(days=DAYS)).strftime("%Y-%m-%dT00:00:00")
DATE_TO   = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")


def get_recordings_folder(number_folder: str) -> str:
    return os.path.join(SCRIPTS_DIR, number_folder, "Recordings")


async def fetch_all_records(http: aiohttp.ClientSession, callhistory_url: str) -> list:
    """Fetch all records day by day for the full period."""
    all_records = []
    date_from = datetime.now() - timedelta(days=DAYS)
    date_to   = datetime.now() - timedelta(minutes=5)
    current   = date_from.replace(hour=0, minute=0, second=0)

    print(f"\nFetching history from {DATE_FROM} to {DATE_TO}...")

    while current < date_to:
        chunk_end = min(current + timedelta(days=1), date_to)
        url = (
            f"{BASE_URL}{callhistory_url}"
            f"?from={current.strftime('%Y-%m-%dT%H:%M:%S')}"
            f"&to={chunk_end.strftime('%Y-%m-%dT%H:%M:%S')}"
            f"&t={int(datetime.now().timestamp() * 1000)}"
        )
        try:
            async with http.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    records = data.get("records", [])
                    all_records.extend(records)
                    print(f"  {current.strftime('%Y-%m-%d')}: {len(records)} records")
                else:
                    print(f"  {current.strftime('%Y-%m-%d')}: HTTP {resp.status}")
        except Exception as e:
            print(f"  {current.strftime('%Y-%m-%d')}: Error - {e}")

        current += timedelta(days=1)

    print(f"Total records fetched: {len(all_records)}")
    return all_records


async def download_file(
    http: aiohttp.ClientSession,
    url: str,
    fname: str,
    retries: int = MAX_RETRIES
) -> bool:
    """Download file with retry and chunked reading."""
    for attempt in range(1, retries + 1):
        try:
            async with http.get(url) as resp:
                if resp.status != 200:
                    print(f"    Attempt {attempt}: HTTP {resp.status}")
                    continue
                with open(fname, "wb") as f:
                    async for chunk in resp.content.iter_chunked(8192):
                        f.write(chunk)
                return True
        except (aiohttp.ClientPayloadError, aiohttp.ClientConnectionError) as e:
            print(f"    Attempt {attempt} failed: {e}")
            if os.path.exists(fname):
                os.remove(fname)
            await asyncio.sleep(2)
    return False


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page    = await context.new_page()

        # Step 1: login
        print("Logging in...")
        await page.goto(f"{BASE_URL}/callhistory", wait_until="networkidle")
        await page.wait_for_timeout(1500)

        await page.wait_for_selector("input[name='username']")
        await page.type("input[name='username']", LOGIN, delay=80)
        await page.wait_for_timeout(400)
        await page.type("input[name='password']", PASSWORD, delay=80)
        await page.wait_for_timeout(400)
        await page.click("input[type='submit']")
        await page.wait_for_timeout(3000)
        print("Login successful.")

        # Step 2: get URL variables from page
        print("\nLooking for record download URLs...")
        get_record_url = await page.evaluate(
            "() => typeof get_record_url !== 'undefined' ? get_record_url : null"
        )
        get_callhistory_url = await page.evaluate(
            "() => typeof get_callhistory_url !== 'undefined' ? get_callhistory_url : null"
        )
        print(f"get_record_url:      {get_record_url}")
        print(f"get_callhistory_url: {get_callhistory_url}")

        if not get_record_url or not get_callhistory_url:
            print("ERROR: Could not find required URLs. Exiting.")
            await browser.close()
            return

        # Step 3: extract session cookies and close browser
        cookies = await context.cookies()
        cookie_header = "; ".join([f"{c['name']}={c['value']}" for c in cookies])
        await browser.close()

        # Step 4: wait before fetching
        print("\nWaiting 10 seconds before fetching records...")
        await asyncio.sleep(10)

        # Step 5: fetch all records
        connector = aiohttp.TCPConnector(ssl=False)
        async with aiohttp.ClientSession(
            headers={"Cookie": cookie_header},
            connector=connector
        ) as http:
            all_records = await fetch_all_records(http, get_callhistory_url)

            if not all_records:
                print("No records found. Exiting.")
                return

            # Step 6: top N per number into Recordings folder
            total_downloaded = 0

            for number, folder_name in TARGET_NUMBERS.items():
                recordings_dir = get_recordings_folder(folder_name)
                os.makedirs(recordings_dir, exist_ok=True)

                relevant = [
                    r for r in all_records
                    if (r.get("calling_number") == number or r.get("called_number") == number)
                    and r.get("record_id")
                    and r.get("deleted_by") == "not_deleted"
                ]

                top_n = sorted(
                    relevant,
                    key=lambda x: x.get("call_duration", 0),
                    reverse=True
                )[:TOP_N]

                print(f"\n{number} ({folder_name})")
                print(f"  Recordings found: {len(relevant)}, downloading top {len(top_n)}")

                if not top_n:
                    print("  No recordings available.")
                    continue

                for i, r in enumerate(top_n, 1):
                    params = (
                        f"record_id={r['record_id']}"
                        f"&called_name={r.get('calling_name', '')}"
                        f"&calling_name={r.get('called_name', '')}"
                        f"&from={r['start_datetime']}"
                        f"&to={r['end_datetime']}"
                    )
                    url = f"{BASE_URL}{get_record_url}?{params}"

                    date_str = r['start_datetime'].replace(' ', '_').replace(':', '-')
                    caller   = r.get('calling_number', 'unknown').replace('+', '')
                    called   = r.get('called_number', 'unknown').replace('+', '')
                    duration = r.get('call_duration', 0)
                    fname    = os.path.join(
                        recordings_dir,
                        f"{date_str}_{caller}-{called}_{duration}s.mp3"
                    )

                    print(f"  [{i}/{len(top_n)}] {os.path.basename(fname)}")
                    success = await download_file(http, url, fname)

                    if success:
                        size_kb = os.path.getsize(fname) // 1024
                        print(f"  [{i}/{len(top_n)}] Done ({size_kb} KB)")
                        total_downloaded += 1
                    else:
                        print(f"  [{i}/{len(top_n)}] Failed after {MAX_RETRIES} attempts.")

        print(f"\nDone. Total files downloaded: {total_downloaded}")
        for number, folder_name in TARGET_NUMBERS.items():
            recordings_dir = get_recordings_folder(folder_name)
            if os.path.exists(recordings_dir):
                files = [f for f in os.listdir(recordings_dir) if f.endswith(".mp3")]
                print(f"  {folder_name}/Recordings: {len(files)} file(s)")


asyncio.run(main())


