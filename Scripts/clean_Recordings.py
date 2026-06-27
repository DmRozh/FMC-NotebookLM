from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR / "Operators"


def clean_recordings() -> None:
    if not BASE_DIR.exists():
        print(f"[ПОМИЛКА] Папку не знайдено: {BASE_DIR}")
        return

    total_deleted = 0
    total_folders = 0

    for subscriber_dir in BASE_DIR.iterdir():
        if not subscriber_dir.is_dir():
            continue

        recordings_dir = subscriber_dir / "Recordings"
        if not recordings_dir.exists() or not recordings_dir.is_dir():
            continue

        total_folders += 1
        deleted_here = 0

        for item in recordings_dir.iterdir():
            if item.is_file():
                try:
                    item.unlink()
                    deleted_here += 1
                except Exception as e:
                    print(f"[!] Не вдалося видалити файл: {item} | {e}")

        total_deleted += deleted_here
        print(f"[OK] {subscriber_dir.name} -> видалено файлів: {deleted_here}")

    print(f"\n=== CLEAN RECORDINGS ===")
    print(f"Папок Recordings оброблено: {total_folders}")
    print(f"Всього видалено файлів: {total_deleted}")


if __name__ == "__main__":
    clean_recordings()

