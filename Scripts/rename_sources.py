import re
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
BASE_DIR   = SCRIPT_DIR / "Operators"
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg"}

# Шаблон: YYYY-MM-DDTЧЧ-ХХ-СС+ГГ-ХХ_решта.розширення
PATTERN = re.compile(
    r"^(\d{4}-\d{2}-\d{2})"   # дата: 2026-04-14
    r"T[\d+\-:]+?"             # час + зсув: T16-33-48+03-00
    r"_(.+)$"                  # решта: 38000000000-..._339s
)


def rename_recordings() -> None:
    if not BASE_DIR.exists():
        print(f"[!] Папку не знайдено: {BASE_DIR}")
        return

    total_renamed = 0
    total_skipped = 0
    total_conflict = 0

    for recordings_dir in sorted(BASE_DIR.glob("*/Recordings")):
        operator = recordings_dir.parent.name
        files = sorted(
            f for f in recordings_dir.iterdir()
            if f.is_file() and f.suffix.lower() in AUDIO_EXTS
        )

        if not files:
            continue

        print(f"\n  {operator}  ({len(files)} файлів)")

        for file in files:
            match = PATTERN.match(file.stem)
            if not match:
                print(f"    [skip] {file.name}  ← не відповідає шаблону")
                total_skipped += 1
                continue

            date_part, rest = match.groups()
            new_name = f"{date_part}_{rest}{file.suffix}"
            new_path = file.parent / new_name

            if new_path == file:
                print(f"    [ok]   {file.name}  ← вже перейменовано")
                total_skipped += 1
                continue

            if new_path.exists():
                print(f"    [!]    {new_name}  ← конфлікт, пропускаємо")
                total_conflict += 1
                continue

            file.rename(new_path)
            print(f"    [+]    {file.name}")
            print(f"           → {new_name}")
            total_renamed += 1

    print(f"\n{'='*50}")
    print(f"  Перейменовано : {total_renamed}")
    print(f"  Пропущено     : {total_skipped}")
    print(f"  Конфліктів    : {total_conflict}")
    print(f"{'='*50}")


if __name__ == "__main__":
    rename_recordings()
