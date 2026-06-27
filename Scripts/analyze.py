import asyncio
from datetime import date
from pathlib import Path

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeout


# ---------------------------------------------------------------------------
# Конфігурація
# ---------------------------------------------------------------------------

NOTEBOOKS = {
    "pnumber1": "https://notebooklm.google.com/notebook/",
}

PROMPT = (
    "Проаналізуй помилки оператора при спілкуванні з клієнтом, вкажи на ті, що повторюються. "
    "Ти експерт з якості який контролює роботу оператора кол-центру. "
    "Проведи аналіз розмови, надай порівняльний результат на основі шаблонів та загальний висновок "
    "за десятибальною шкалою. Після укажи назви розмов де та які були зафіксовані помилки"
)

# Очікування
OPEN_PAGE_WAIT = 6000
TAB_SWITCH_WAIT = 2500
TYPE_WAIT = 800
AFTER_ENTER_WAIT = 2000

RESPONSE_WAIT = 90_000  # 1.5 хвилини
COPY_BTN_TIMEOUT = 15_000
POST_RESPONSE_WAIT = 3000

SCRIPT_DIR = Path(__file__).resolve().parent
PROFILE_DIR = SCRIPT_DIR / "browser_profile"
BASE_DIR = SCRIPT_DIR / "Operators"


# ---------------------------------------------------------------------------
# Допоміжні функції
# ---------------------------------------------------------------------------

async def pause(page, ms: int) -> None:
    await page.wait_for_timeout(ms)


async def safe_click(locator, *, timeout: int = 5000, retries: int = 3, after_ms: int = 400) -> bool:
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
            await pause(locator.page, 700)
    return False


async def open_chat_tab(page) -> None:
    """Перемикає на вкладку Чат."""
    for text in ("Чат", "Chat"):
        try:
            tab = page.get_by_text(text, exact=False).first
            ok = await safe_click(tab, timeout=3000, retries=2, after_ms=TAB_SWITCH_WAIT)
            if ok:
                return
        except Exception:
            pass

    await pause(page, 2000)

    for text in ("Чат", "Chat"):
        try:
            tab = page.get_by_text(text, exact=False).first
            ok = await safe_click(tab, timeout=3000, retries=2, after_ms=TAB_SWITCH_WAIT)
            if ok:
                return
        except Exception:
            pass


async def wait_until_chat_ready(page) -> None:
    """Чекає, доки поле введення стане доступним."""
    chat_input = page.locator("textarea.query-box-input")
    await chat_input.wait_for(state="visible", timeout=30000)
    await pause(page, 1000)


async def get_copy_buttons_count(page) -> int:
    """Повертає кількість кнопок 'Копіювати / Copy' на сторінці."""
    copy_btn = page.locator(
        "button[aria-label*='Копировать'], button[aria-label*='Copy'], button[aria-label*='Копіювати']"
    )
    try:
        return await copy_btn.count()
    except Exception:
        return 0


async def send_prompt(page) -> None:
    """Вводить промпт у поле чату та відправляє."""
    chat_input = page.locator("textarea.query-box-input")
    await chat_input.wait_for(state="visible", timeout=30000)

    await chat_input.scroll_into_view_if_needed()
    await chat_input.click(timeout=10000)
    await pause(page, 500)

    await chat_input.fill("")
    await pause(page, 300)

    await chat_input.fill(PROMPT)
    await pause(page, TYPE_WAIT)

    await page.keyboard.press("Enter")
    await pause(page, AFTER_ENTER_WAIT)

    print("  Промпт надіслано.")


async def wait_for_new_response(page, baseline_count: int) -> None:
    """
    Чекає 90 секунд після відправки промпту,
    а потім додатково перевіряє, що з'явилась нова відповідь.
    """
    print("  Очікування відповіді 90 секунд...")
    await pause(page, RESPONSE_WAIT)

    copy_btn = page.locator(
        "button[aria-label*='Копировать'], button[aria-label*='Copy'], button[aria-label*='Копіювати']"
    )

    waited = 0
    while waited < 30_000:
        try:
            current_count = await copy_btn.count()
            if current_count > baseline_count:
                print("  Нова відповідь з'явилась.")
                await pause(page, 1500)
                return
        except Exception:
            pass

        waited += 3000
        await pause(page, 3000)

    print("  [!] Після 90 секунд нову відповідь не підтверджено, продовжуємо обережно.")


async def capture_latest_response(page, baseline_count: int) -> str:
    """
    Бере саме останню відповідь моделі.
    Спершу пробує через clipboard останню кнопку 'Копіювати',
    потім fallback через DOM.
    """
    copy_btn = page.locator(
        "button[aria-label*='Копировать'], button[aria-label*='Copy'], button[aria-label*='Копіювати']"
    )

    try:
        count = await copy_btn.count()
    except Exception:
        count = 0

    if count <= baseline_count:
        print("  [!] Нових кнопок копіювання не знайдено, пробуємо останню на сторінці.")
    else:
        print(f"  Знайдено нову відповідь: кнопок стало {count}, було {baseline_count}.")

    if count > 0:
        try:
            target = copy_btn.nth(count - 1)
            await target.scroll_into_view_if_needed()
            await target.click(timeout=10000)
            await pause(page, 1500)

            text = await page.evaluate("navigator.clipboard.readText()")
            if text and len(text.strip()) > 50:
                print(f"  Відповідь отримано через clipboard ({len(text)} симв.).")
                return text.strip()
        except Exception as e:
            print(f"  [!] Clipboard помилка: {e}")

    print("  Fallback: читаємо текст з DOM...")
    try:
        text = await page.evaluate("""
            () => {
                const selectors = [
                    '.to-user-message-card-content',
                    '[data-testid="assistant-message"]',
                    '.message-content',
                    '.markdown'
                ];

                let found = '';

                for (const selector of selectors) {
                    const nodes = document.querySelectorAll(selector);
                    if (nodes && nodes.length) {
                        const last = nodes[nodes.length - 1];
                        const txt = (last.innerText || '').trim();
                        if (txt.length > found.length) found = txt;
                    }
                }

                return found;
            }
        """)
        if text and len(text.strip()) > 50:
            print(f"  Відповідь отримано через DOM ({len(text)} симв.).")
            return text.strip()
    except Exception as e:
        print(f"  [!] DOM помилка: {e}")

    return "[ПОМИЛКА: відповідь не вдалось отримати]"


def save_report(operator: str, analysis: str) -> None:
    """Зберігає звіт у Reports/YYYY-MM-DD.txt."""
    report_dir = BASE_DIR / operator / "Reports"
    report_dir.mkdir(parents=True, exist_ok=True)

    today = date.today().isoformat()
    report_file = report_dir / f"{today}.txt"

    with report_file.open("a", encoding="utf-8") as fh:
        fh.write(f"{'=' * 60}\n")
        fh.write(f"Оператор : {operator}\n")
        fh.write(f"Дата     : {today}\n")
        fh.write(f"{'=' * 60}\n\n")
        fh.write(analysis.strip())
        fh.write("\n\n")

    print(f"  Звіт збережено: {report_file}")


async def check_login(page) -> bool:
    """Перевіряє, чи сесія реально підхопилась."""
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

async def analyze_notebook(page, operator: str, url: str) -> None:
    print(f"\n{'=' * 55}")
    print(f"  Оператор : {operator}")
    print(f"  URL      : {url}")
    print(f"{'=' * 55}")

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await pause(page, OPEN_PAGE_WAIT)

        await page.wait_for_load_state("load", timeout=30000)
        await pause(page, 3000)

        await open_chat_tab(page)
        await pause(page, 2000)

        await wait_until_chat_ready(page)

        baseline_count = await get_copy_buttons_count(page)

        await send_prompt(page)
        await wait_for_new_response(page, baseline_count)

        analysis = await capture_latest_response(page, baseline_count)
        save_report(operator, analysis)

        await pause(page, POST_RESPONSE_WAIT)

    except Exception as e:
        print(f"  [!] Помилка для {operator}: {e}")
        save_report(operator, f"[ПОМИЛКА: {e}]")
        await pause(page, 3000)


# ---------------------------------------------------------------------------
# Точка входу
# ---------------------------------------------------------------------------

async def main():
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    print("=== ANALYZE — старт ===")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            headless=False,
            permissions=["clipboard-read", "clipboard-write"],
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
            await analyze_notebook(page, operator, url)

        print("\n=== ANALYZE — завершено ===")
        await context.close()


asyncio.run(main())


