from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR / "Operators"


def clean_reports() -> None:
    if not BASE_DIR.exists():
        print(f"[ПОМИЛКА] Папку не знайдено: {BASE_DIR}")
        return

    total_files = 0
    total_changed = 0

    for subscriber_dir in BASE_DIR.iterdir():
        if not subscriber_dir.is_dir():
            continue

        reports_dir = subscriber_dir / "Reports"
        if not reports_dir.exists() or not reports_dir.is_dir():
            continue

        for report_file in reports_dir.glob("*.txt"):
            try:
                content = report_file.read_text(encoding="utf-8")
                new_content = content.replace("*", "")
                new_content = content.replace("#", "")
                total_files += 1
                if new_content != content:
                    report_file.write_text(new_content, encoding="utf-8")
                    total_changed += 1
                    print(f"[OK] Очищено: {subscriber_dir.name}\\Reports\\{report_file.name}")
                else:
                    print(f"[SKIP] Без змін: {subscriber_dir.name}\\Reports\\{report_file.name}")

            except Exception as e:
                print(f"[!] Не вдалося обробити файл: {report_file} | {e}")

    print(f"\n=== CLEAN REPORTS ===")
    print(f"Усього .txt файлів: {total_files}")
    print(f"Очищено файлів: {total_changed}")


if __name__ == "__main__":
    clean_reports()

