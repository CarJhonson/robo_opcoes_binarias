import os
import shutil
from pathlib import Path

import imageio_ffmpeg
import whisper


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    output_file = base_dir / "transcricao_extraida.txt"
    ffmpeg_src = Path(imageio_ffmpeg.get_ffmpeg_exe()).resolve()
    ffmpeg_link = base_dir / "ffmpeg.exe"
    if not ffmpeg_link.exists():
        shutil.copyfile(ffmpeg_src, ffmpeg_link)
    ffmpeg_dir = str(ffmpeg_link.parent)
    os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
    model = whisper.load_model("tiny")

    parts: list[str] = []
    for audio_file in sorted(base_dir.glob("*.ogg")):
        result = model.transcribe(
            str(audio_file),
            language="pt",
            beam_size=5,
            fp16=False,
        )
        text = str(result.get("text") or "").strip()
        lang = str(result.get("language") or "pt").strip()
        parts.append(
            "\n".join(
                [
                    f"ARQUIVO: {audio_file.name}",
                    f"IDIOMA: {lang}",
                    "TEXTO:",
                    text,
                    "",
                ]
            )
        )

    output_file.write_text(("\n" + ("-" * 80) + "\n").join(parts), encoding="utf-8")
    print(output_file)


if __name__ == "__main__":
    main()
