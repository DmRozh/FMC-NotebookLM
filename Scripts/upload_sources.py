import asyncio
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout


# ---------------------------------------------------------------------------
# Конфігурація
# ---------------------------------------------------------------------------

NOTEBOOKS = {
    "pnumber1": "https://notebooklm.google.com/notebook/",
}

SCRIPT_DIR = Path(__file__).resolve().parent
PROFILE_DIR = SCRIPT_DIR / "browser_profile"
BASE_DIR = SCRIPT_DIR / "Operators"

AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".ogg")

PAGE_LOAD_WAIT = 5000
TAB_WAIT = 2000
BEFORE_ADD_CLICK_WAIT = 1000
AFTER_ADD_CLICK_WAIT = 1500
AFTER_FILE_CHOOSE_WAIT = 2000
AFTER_CONFIRM_WAIT = 2000
BETWEEN_FILES_WAIT = 2000
INDEX_WAIT = 3000
DIALOG_WAIT = 2000
FILE_CHOOSER_WAIT = 3000
ACTION_RETRIES = 3


# ---------------------------------------------------------------------------
# Допоміжні функції
# ---------------------------------------------------------------------------

async def pause(page, ms: int) -> None:
    await page.wait_for_timeout(ms)


async def safe_click(locator, *, timeout: int = 5000, retries: int = 3, after_ms: int = 500) -> bool:
    for attempt in range(1, retries + 1):
        try:
            await locator.scroll_into_view_if_needed(timeout=timeout)
            await locator.wait_for(state="visible", timeout=timeout)
            await locator.click(timeout=timeout)
            await pause(locator.page, after_ms)
            return True
        except Exception:
            if attempt == retries:
                return False
            await pause(locator.page, 1000)
    return False


async def open_sources_tab(page) -> None:
    for text in ("Джерела", "Sources", "Source"):
        try:
            tab = page.get_by_text(text, exact=False).first
            if await safe_click(tab, timeout=3000, retries=2, after_ms=TAB_WAIT):
                return
        except Exception:
            pass

    await pause(page, 2000)

    for text in ("Джерела", "Sources", "Source"):
        try:
            tab = page.get_by_text(text, exact=False).first
            if await safe_click(tab, timeout=3000, retries=2, after_ms=TAB_WAIT):
                return
        except Exception:
            pass


def get_audio_files(operator: str) -> list[Path]:
    recordings_dir = BASE_DIR / operator / "Recordings"

    if not recordings_dir.exists():
        print(f"  [!] Папку не знайдено: {recordings_dir}")
        return []

    files = sorted(
        f for f in recordings_dir.iterdir()
        if f.is_file() and f.suffix.lower() in set(AUDIO_EXTS)
    )

    print(f"  Знайдено файлів: {len(files)}")
    return files


async def wait_for_dialog(page):
    dialog = page.locator("add-sources-dialog")
    await dialog.wait_for(state="visible", timeout=DIALOG_WAIT)
    await pause(page, 1000)
    return dialog


async def upload_single_file(page, file_path: Path) -> bool:
    print(f"     → {file_path.name}")

    try:
        await pause(page, BEFORE_ADD_CLICK_WAIT)

        add_btn = page.locator("button.add-source-button")
        if not await safe_click(add_btn, timeout=6000, retries=ACTION_RETRIES, after_ms=AFTER_ADD_CLICK_WAIT):
            print(f"     [!] Не вдалося натиснути 'Додати джерела' для {file_path.name}")
            return False

        dialog = await wait_for_dialog(page)
        await pause(page, 1000)

        try:
            async with page.expect_file_chooser(timeout=FILE_CHOOSER_WAIT) as fc_info:
                zone_btn = dialog.locator("button.drop-zone-icon-button").first
                if not await safe_click(zone_btn, timeout=6000, retries=ACTION_RETRIES, after_ms=500):
                    print(f"     [!] Не вдалося відкрити file chooser для {file_path.name}")
                    return False

            file_chooser = await fc_info.value
            await file_chooser.set_files(str(file_path))
            await pause(page, AFTER_FILE_CHOOSE_WAIT)

        except PlaywrightTimeout:
            print(f"     [!] File chooser не з'явився для {file_path.name}")
            return False

        await pause(page, INDEX_WAIT // 5)

        confirmed = False
        for label in ("Вставить", "Insert", "Вставити", "Добавить", "Add"):
            btn = dialog.get_by_role("button", name=label)
            try:
                if await btn.count() > 0:
                    if await safe_click(btn.first, timeout=5000, retries=2, after_ms=AFTER_CONFIRM_WAIT):
                        confirmed = True
                        break
            except Exception:
                pass

        if not confirmed:
            print(f"     [!] Кнопка підтвердження не знайдена для {file_path.name}")

        print("     Індексація...")
        await pause(page, INDEX_WAIT)
        await pause(page, 2000)

        try:
            await page.keyboard.press("Escape")
            await pause(page, 1000)
        except Exception:
            pass

        return True

    except Exception as e:
        print(f"     [!] Помилка завантаження {file_path.name}: {e}")
        try:
            await page.keyboard.press("Escape")
            await pause(page, 1000)
        except Exception:
            pass
        return False


async def check_login(page) -> bool:
    await page.goto("https://notebooklm.google.com", wait_until="domcontentloaded", timeout=60000)
    await pause(page, 4000)

    if "accounts.google.com" in page.url.lower():
        return False

    try:
        if await page.get_by_text("Увійти", exact=False).count() > 0:
            return False
        if await page.get_by_text("Sign in", exact=False).count() > 0:
            return False
    except Exception:
        pass

    return True


# ---------------------------------------------------------------------------
# Основна логіка для одного ноутбука
# ---------------------------------------------------------------------------

async def upload_to_notebook(page, operator: str, url: str) -> None:
    print(f"\n{'=' * 55}")
    print(f"  Оператор : {operator}")
    print(f"  URL      : {url}")
    print(f"{'=' * 55}")

    audio_files = get_audio_files(operator)
    if not audio_files:
        print("  Немає файлів для завантаження — пропускаємо.")
        return

    await page.goto(url, wait_until="load", timeout=60000)
    await pause(page, PAGE_LOAD_WAIT)

    await open_sources_tab(page)
    await pause(page, 2000)

    success_count = 0
    fail_count = 0

    for i, file_path in enumerate(audio_files, start=1):
        print(f"  [{i}/{len(audio_files)}] Завантаження...")
        ok = await upload_single_file(page, file_path)
        if ok:
            success_count += 1
        else:
            fail_count += 1

        await pause(page, BETWEEN_FILES_WAIT)

    print(f"  Завантажено: {success_count}  |  Помилок: {fail_count}")


# ---------------------------------------------------------------------------
# Точка входу
# ---------------------------------------------------------------------------

async def main():
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    print("=== UPLOAD SOURCES — старт ===")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
        )

        page = context.pages[0] if context.pages else await context.new_page()

        ok = await check_login(page)
        if not ok:
            print("[ПОМИЛКА] Сесія не підхопилась або акаунт не авторизований.")
            print("Запусти Scripts\\login.py один раз, увійди вручну і повтори запуск.")
            await context.close()
            return

        print("Сесія підтягнулась успішно.")

        for operator, url in NOTEBOOKS.items():
            await upload_to_notebook(page, operator, url)

        print("\n=== UPLOAD SOURCES — завершено ===")
        await context.close()


if __name__ == "__main__":
    asyncio.run(main())


