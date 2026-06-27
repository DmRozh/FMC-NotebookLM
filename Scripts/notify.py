import smtplib
import ssl
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

SENDER_EMAIL    = "SENDER_EMAIL"       # з якої пошти надсилати
SENDER_PASSWORD = "SENDER_PASSWORD"          # пароль додатку Gmail (не основний!)
RECIPIENT_EMAIL = "RECIPIENT_EMAIL"      # кому надсилати

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

SCRIPT_DIR = Path(__file__).parent


# ---------------------------------------------------------------------------
# Шаблони повідомлень
# ---------------------------------------------------------------------------

MESSAGES = {
    "auth": {
        "subject": "НЕОБХІДНА ПОВТОРНА АВТОРИЗАЦІЯ",
        "body": (
            "Cесія Google застаріла або недійсна.\n\n"
            "Що зробити:\n"
            "  1. Відкрийте папку Kyivstar\\Scripts\\\\n"
            "  2. Запустіть файл login.py\n"
            "  3. Увійдіть у Google акаунт у вікні браузера\n"
            "  4. Натисніть Enter у консолі щоб зберегти сесію\n"
            "  5. Запустіть starter.bat знову\n\n"
            "Час помилки: {timestamp}"
        ),
    },
    "error": {
        "subject": "❌ Kyivstar FMC — помилка пайплайну",
        "body": (
            "Пайплайн аналізу дзвінків зупинено через помилку.\n\n"
            "Деталі:\n{details}\n\n"
            "Час помилки: {timestamp}"
        ),
    },
}


# ---------------------------------------------------------------------------
# Надсилання
# ---------------------------------------------------------------------------

def send_notification(message_type: str, details: str = "") -> bool:
    """
    Надсилає сповіщення.
    message_type: 'auth' або 'error'
    details: додатковий текст (для типу 'error')
    Повертає True якщо лист надіслано успішно.
    """
    template = MESSAGES.get(message_type, MESSAGES["error"])
    timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")

    subject = template["subject"]
    body    = template["body"].format(
        timestamp=timestamp,
        details=details or "немає деталей"
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = SENDER_EMAIL
    msg["To"]      = RECIPIENT_EMAIL
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, RECIPIENT_EMAIL, msg.as_string())
        print(f"  [notify] Сповіщення надіслано на {RECIPIENT_EMAIL}")
        return True
    except smtplib.SMTPAuthenticationError:
        print("  [notify] Помилка авторизації SMTP — перевірте SENDER_EMAIL та SENDER_PASSWORD")
        return False
    except Exception as e:
        print(f"  [notify] Не вдалось надіслати сповіщення: {e}")
        return False


# ---------------------------------------------------------------------------
# Виклик з командного рядка (з bat-файлу)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Використання: python notify.py auth")
        print("              python notify.py error \"Текст помилки\"")
        sys.exit(1)

    msg_type = sys.argv[1].lower()
    details  = sys.argv[2] if len(sys.argv) > 2 else ""

    success = send_notification(msg_type, details)
    sys.exit(0 if success else 1)

