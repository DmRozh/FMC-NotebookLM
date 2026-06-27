import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout


# ---------------------------------------------------------------------------
# Конфігурація
# ---------------------------------------------------------------------------

NOTEBOOKS = {
    "pnumber1": "https://notebooklm.google.com/notebook/1fc99838-6b20-421b-998e-09b9cafd3c86",
}

SCRIPT_DIR = Path(__file__).resolve().parent
PROFILE_DIR = SCRIPT_DIR / "browser_profile"

AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".ogg")

PAGE_LOAD_WAIT = 5000
TAB_WAIT = 2000


# ---------------------------------------------------------------------------
# Допоміжні функції
# ---------------------------------------------------------------------------

async def pause(page, ms: int) -> None:
    await page.wait_for_timeout(ms)


async def open_sources_tab(page) -> None:
    for text in ("Джерела", "Sources", "Source"):
        try:
            tab = page.get_by_text(text, exact=False).first
            await tab.click(timeout=1000)
            await pause(page, TAB_WAIT)
            return
        except Exception:
            pass


async def get_all_sources(page) -> list[dict]:
    return await page.evaluate(
        """
        () => {
            const buttons = document.querySelectorAll('button.source-item-more-button');
            return Array.from(buttons).map(btn => ({
                id:   btn.id || '',
                desc: (btn.getAttribute('aria-description') || '').trim()
            }));
        }
        """
    )


def is_audio(desc: str) -> bool:
    d = desc.lower()
    return d.endswith(AUDIO_EXTS) or ".mp3" in d


async def click_more_button(page, button_id: str) -> bool:
    try:
        await page.locator(f"#{button_id}").click(timeout=3000)
        return True
    except Exception:
        pass

    try:
        return await page.evaluate(
            "(id) => { const el=document.getElementById(id); if(el){el.click();return true;} return false; }",
            button_id,
        )
    except Exception:
        return False


async def click_delete_in_menu(page) -> bool:
    pattern = re.compile(r"(Удалить|Delete|Remove)", re.I)

    try:
        item = page.get_by_role("menuitem", name=pattern).first
        await item.click(timeout=1000, force=True)
        return True
    except Exception:
        pass

    try:
        item = page.get_by_text(pattern, exact=False).first
        await item.click(timeout=1000, force=True)
        return True
    except Exception:
        pass

    return False


async def click_confirm_dialog(page) -> bool:
    pattern = re.compile(r"(Удалить|Delete|Remove|Подтвердить)", re.I)

    try:
        btn = page.get_by_role("button", name=pattern).first
        await btn.click(timeout=3000, force=True)
        return True
    except Exception:
        pass

    try:
        btn = page.get_by_text(pattern, exact=False).first
        await btn.click(timeout=3000, force=True)
        return True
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

async def delete_mp3_from_notebook(page, operator: str, url: str) -> None:
    print(f"\n{'='*55}")
    print(f"  Оператор : {operator}")
    print(f"  URL      : {url}")
    print(f"{'='*55}")

    await page.goto(url, wait_until="load", timeout=60000)
    await pause(page, PAGE_LOAD_WAIT)

    await open_sources_tab(page)
    await pause(page, 1500)

    try:
        await page.wait_for_selector("button.source-item-more-button", timeout=8000)
    except PlaywrightTimeout:
        print("  Джерел не знайдено — пропускаємо.")
        return

    deleted_count = 0

    while True:
        sources = await get_all_sources(page)
        mp3_list = [s for s in sources if is_audio(s["desc"])]

        if not mp3_list:
            break

        source = mp3_list[0]
        print(f"  Видаляємо: {source['desc']}")

        if not await click_more_button(page, source["id"]):
            print("  Не вдалось відкрити меню — зупиняємось.")
            break

        await pause(page, 1000)

        if not await click_delete_in_menu(page):
            print("  Пункт 'Видалити' не знайдено — зупиняємось.")
            await page.keyboard.press("Escape")
            await pause(page, 500)
            break

        await pause(page, 1000)
        await click_confirm_dialog(page)
        await pause(page, 2000)

        deleted_count += 1

    sources_left = await get_all_sources(page)
    mp3_remaining = [s for s in sources_left if is_audio(s["desc"])]

    print(f"  Видалено: {deleted_count}  |  MP3 залишилось: {len(mp3_remaining)}")


# ---------------------------------------------------------------------------
# Точка входу
# ---------------------------------------------------------------------------

async def main():
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    print("=== DELETE SOURCES — старт ===")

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
            await delete_mp3_from_notebook(page, operator, url)

        print("\n=== DELETE SOURCES — завершено ===")
        await context.close()


if __name__ == "__main__":
    asyncio.run(main())


