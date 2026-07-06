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
from .downloader import (
    archive_path,
    available_js_runtime,
    has_ejs_package,
    ytdlp_invocation,
)
from .embedder import pending_consolidation


@dataclass
class CheckResult:
    label: str
    ok: bool
    detail: str


def _run_version(command: list[str], version_flag: str = "--version") -> str | None:
    """Roda o comando de versão e retorna a primeira linha, ou None."""
    try:
        out = subprocess.run(
            [*command, version_flag],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if out.returncode != 0:
            return None
        first_line = (out.stdout or out.stderr).strip().splitlines()
        return first_line[0] if first_line else "versão desconhecida"
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_environment(config: Config) -> list[CheckResult]:
    """Roda todas as checagens e devolve resultados prontos para exibir."""
    results: list[CheckResult] = []

    ytdlp = _run_version(ytdlp_invocation())
    results.append(
        CheckResult(
            "yt-dlp",
            ytdlp is not None,
            f"versão {ytdlp}" if ytdlp else "não instalado — use Instalar/Setup",
        )
    )

    ffmpeg = _run_version(["ffmpeg"], "-version") if shutil.which("ffmpeg") else None
    results.append(
        CheckResult(
            "ffmpeg",
            ffmpeg is not None,
            ffmpeg
            or "não encontrado — necessário para juntar áudio e vídeo em alta qualidade",
        )
    )

    js_runtime = available_js_runtime()
    results.append(
        CheckResult(
            "JavaScript YouTube",
            js_runtime is not None,
            f"{js_runtime} encontrado"
            if js_runtime
            else "não encontrado — necessário para resolver challenges do YouTube",
        )
    )

    ejs_ok = has_ejs_package()
    results.append(
        CheckResult(
            "yt-dlp EJS",
            True,
            "pacote yt-dlp-ejs instalado"
            if ejs_ok
            else "não instalado — o comando usará --remote-components ejs:github",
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

    pending = pending_consolidation(config)
    results.append(
        CheckResult(
            "Formato dos arquivos",
            not pending,
            "todos os vídeos com metadados embutidos no MKV"
            if not pending
            else f"{len(pending)} vídeo(s) no formato antigo — o Iniciar backup "
            "consolida automaticamente ao final",
        )
    )

    return results
