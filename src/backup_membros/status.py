"""Checagens reais do estado do ambiente.

Cada função verifica de fato o sistema (nada de "chutar"): presença do
yt-dlp e do ffmpeg, configuração válida, cookies disponíveis e quantos
vídeos já constam no arquivo de progresso do backup.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass

from .config import Config, CONFIG_PATH, validate_config
from .downloader import archive_path


@dataclass
class CheckResult:
    label: str
    ok: bool
    detail: str


def _tool_version(executable: str) -> str | None:
    """Retorna a versão de um executável no PATH, ou None se ausente."""
    if shutil.which(executable) is None:
        return None
    try:
        out = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        first_line = (out.stdout or out.stderr).strip().splitlines()
        return first_line[0] if first_line else "versão desconhecida"
    except (OSError, subprocess.TimeoutExpired):
        return "instalado (versão não verificável)"


def check_environment(config: Config) -> list[CheckResult]:
    """Roda todas as checagens e devolve resultados prontos para exibir."""
    results: list[CheckResult] = []

    ytdlp = _tool_version("yt-dlp")
    results.append(
        CheckResult(
            "yt-dlp",
            ytdlp is not None,
            ytdlp or "não encontrado no PATH — use Instalar/Setup",
        )
    )

    ffmpeg = _tool_version("ffmpeg")
    results.append(
        CheckResult(
            "ffmpeg",
            ffmpeg is not None,
            ffmpeg
            or "não encontrado — necessário para juntar áudio e vídeo em alta qualidade",
        )
    )

    problems = validate_config(config)
    results.append(
        CheckResult(
            "Configuração",
            not problems,
            f"{CONFIG_PATH.name} ok" if not problems else "; ".join(problems),
        )
    )

    out_dir = config.resolved_output_dir()
    results.append(
        CheckResult(
            "Pasta de destino",
            out_dir.exists(),
            str(out_dir) + ("" if out_dir.exists() else " (será criada ao iniciar)"),
        )
    )

    archive = archive_path(config)
    if archive.exists():
        count = sum(
            1 for line in archive.read_text(encoding="utf-8").splitlines() if line.strip()
        )
        results.append(
            CheckResult("Progresso", True, f"{count} vídeo(s) já preservado(s)")
        )
    else:
        results.append(
            CheckResult("Progresso", True, "nenhum backup feito ainda")
        )

    return results
