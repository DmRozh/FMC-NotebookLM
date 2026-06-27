import re
import smtplib
import ssl
from datetime import date
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders
from pathlib import Path

SENDER_EMAIL    = "SENDER_EMAIL"       # з якої пошти надсилати
SENDER_PASSWORD = "SENDER_PASSWORD"          # пароль додатку Gmail (не основний!)
RECIPIENT_EMAIL = "RECIPIENT_EMAIL"      # кому надсилати

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465   # SSL

OPERATORS = {
    "pnumber1": "Name Surname",
}
NOTEBOOKS = {
    "pnumber1": "https://notebooklm.google.com/notebook/",
}

SCRIPT_DIR = Path(__file__).parent
BASE_DIR = SCRIPT_DIR / "Operators"

_STARS = re.compile(r'\*+')
_SCORE = re.compile(r'(\d{1,2})\s*/\s*10')
_CONCLUSION_HEADER = re.compile(r'загальний висновок', re.IGNORECASE)
_SCORE_LINE = re.compile(r'^\s*\**\s*оцінка\s*:', re.IGNORECASE)
_SEPARATOR = re.compile(r'^\s*(---|===|___)\s*$')


def clean(line: str) -> str:
    """Прибирає markdown зірочки та зайві пробіли."""
    return _STARS.sub('', line).strip()


# ---------------------------------------------------------------------------
# Читання звіту
# ---------------------------------------------------------------------------

def get_report_path(operator: str, target_date: date) -> Path:
    return BASE_DIR / operator / "Reports" / f"{target_date.isoformat()}.txt"


def read_report(operator: str, target_date: date) -> str | None:
    path = get_report_path(operator, target_date)
    if not path.exists():
        print(f"  [!] Звіт не знайдено: {path}")
        return None
    text = path.read_text(encoding="utf-8").strip()
    return text if text else None


# ---------------------------------------------------------------------------
# Парсинг оцінки та висновку
# ---------------------------------------------------------------------------

def parse_report(text: str) -> tuple[str, str]:
    """
    Повертає (score, conclusion_text).

    Підтримує три формати:

    Формат 1:
        **Загальний висновок:**
        [текст висновку]
        **Оцінка: 7/10** (пояснення)

    Формат 2:
        Загальний висновок та оцінка
        **Оцінка: 4/10**
        [текст висновку]

    Формат 3:
        **Загальний висновок та оцінка: 4/10**
        [текст висновку]

    Логіка:
    1. Знаходимо індекс рядка-заголовка "Загальний висновок...".
    2. Збираємо текстові абзаци після нього, пропускаючи:
       - порожні рядки одразу після заголовка
       - рядок "Оцінка: X/10" (він іде в score окремо)
       - роздільники (---, ===)
    3. Оцінку беремо з першого рядка що містить X/10 у всьому тексті.
    """
    lines = text.splitlines()

    # --- Крок 1: знаходимо рядок із заголовком ---
    header_idx = None
    for i, line in enumerate(lines):
        if _CONCLUSION_HEADER.search(line):
            header_idx = i
            break

    # --- Крок 2: оцінка — скануємо весь текст, беремо першу X/10 ---
    score = "—"
    for line in lines:
        m = _SCORE.search(line)
        if m:
            score = f"{m.group(1)}/10"
            break

    # --- Крок 3: текст висновку ---
    conclusion = "—"

    if header_idx is not None:
        text_lines = []

        for line in lines[header_idx + 1:]:
            stripped = clean(line)

            # Зупиняємось на роздільнику
            if _SEPARATOR.match(line):
                break

            # Пропускаємо порожні рядки поки текст ще не почався
            if not stripped:
                # Якщо вже є текст — порожній рядок може бути між абзацами,
                # але два порожніх підряд означають кінець блоку
                if text_lines and text_lines[-1] == "":
                    break
                if text_lines:
                    text_lines.append("")
                continue

            # Пропускаємо рядок "Оцінка: X/10" — він вже в score
            if _SCORE_LINE.match(line):
                continue

            text_lines.append(stripped)

        # Прибираємо порожні рядки з кінця
        while text_lines and text_lines[-1] == "":
            text_lines.pop()

        if text_lines:
            conclusion = " ".join(
                line for line in text_lines if line
            )

    return score, conclusion


# ---------------------------------------------------------------------------
# Формування тіла листа
# ---------------------------------------------------------------------------

def build_email_body(reports: dict[str, str], target_date: date) -> str:
    today_str = target_date.strftime("%d.%m.%Y")
    lines = []

    lines.append(f"Аналіз якості дзвінків за {today_str}")
    lines.append(f"Операторів у звіті: {len(reports)}")
    lines.append("")

    for operator, text in reports.items():
        name = OPERATORS.get(operator, operator)
        nb_url = NOTEBOOKS.get(operator, "—")
        score, concl = parse_report(text)

        lines.append("=" * 60)
        lines.append(f"  Оператор          : {name} ({operator})")
        lines.append(f"  Дата              : {today_str}")
        lines.append(f"  Оцінка            : {score}")
        lines.append(f"  Загальний висновок:")
        lines.append(f"  {concl}")
        lines.append("")
        lines.append(f"  NotebookLM        : {nb_url}")
        lines.append("")

    lines.append("=" * 60)
    lines.append("Повні звіти — у вкладеннях листа.")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Вкладення
# ---------------------------------------------------------------------------

def attach_report(msg: MIMEMultipart, operator: str, target_date: date) -> bool:
    path = get_report_path(operator, target_date)
    if not path.exists():
        return False

    with path.open("rb") as fh:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(fh.read())

    encoders.encode_base64(part)
    name = OPERATORS.get(operator, operator).replace(" ", "_")
    filename = f"report_{name}_{target_date.isoformat()}.txt"
    part.add_header("Content-Disposition", "attachment", filename=filename)
    msg.attach(part)
    print(f"  [+] Вкладення: {filename}")
    return True


# ---------------------------------------------------------------------------
# Надсилання
# ---------------------------------------------------------------------------

def send_email(subject: str, body: str, operators: list[str], target_date: date) -> None:
    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECIPIENT_EMAIL

    msg.attach(MIMEText(body, "plain", "utf-8"))

    for operator in operators:
        attach_report(msg, operator, target_date)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.sendmail(SENDER_EMAIL, RECIPIENT_EMAIL, msg.as_string())

    print(f"  Лист надіслано на {RECIPIENT_EMAIL}")


# ---------------------------------------------------------------------------
# Точка входу
# ---------------------------------------------------------------------------

def main() -> None:
    today = date.today()

    print("=== SEND REPORT — старт ===")
    print(f"  Дата: {today.isoformat()}")
    print()

    reports: dict[str, str] = {}
    for operator in OPERATORS:
        text = read_report(operator, today)
        if text:
            reports[operator] = text
            score, _ = parse_report(text)
            print(f"  [+] {operator}  оцінка: {score}  ({len(text)} символів)")

    if not reports:
        print("\n  Немає звітів для надсилання. Завершення.")
        return

    body = build_email_body(reports, today)
    subject = (
        f"Аналіз дзвінків — {today.strftime('%d.%m.%Y')} "
        f"({len(reports)} оператори)"
    )

    try:
        print("\n  Надсилаємо...")
        send_email(subject, body, list(reports.keys()), today)
    except smtplib.SMTPAuthenticationError:
        print("\n  [ПОМИЛКА] Невірний логін або пароль.")
        print("  Gmail: використовуйте 'Пароль додатку'.")
        print("  https://myaccount.google.com/apppasswords")
    except smtplib.SMTPException as e:
        print(f"\n  [ПОМИЛКА SMTP] {e}")
    except Exception as e:
        print(f"\n  [ПОМИЛКА] {e}")

    print("\n=== SEND REPORT — завершено ===")


if __name__ == "__main__":
    main()


