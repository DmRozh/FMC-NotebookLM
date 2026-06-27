import asyncio
from pathlib import Path


from playwright.async_api import async_playwright




SCRIPT_DIR = Path(__file__).resolve().parent
PROFILE_DIR = SCRIPT_DIR / "browser_profile"




async def main():
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)


    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            permissions=["clipboard-read", "clipboard-write"],
        )


        page = context.pages[0] if context.pages else await context.new_page()


        print("Opening NotebookLM...")
        await page.goto("https://notebooklm.google.com", wait_until="domcontentloaded")
        await page.wait_for_timeout(3000)


        print("Увійди вручну в акаунт і дочекайся повного відкриття NotebookLM.")
        print("Після цього натисни ENTER у консолі.")
        input()


        await context.close()
        print(f"Profile saved to: {PROFILE_DIR}")




if __name__ == "__main__":
    asyncio.run(main())



