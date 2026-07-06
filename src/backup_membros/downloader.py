"""Orquestração do yt-dlp para o backup dos vídeos de membros.

Este módulo apenas monta a linha de comando do yt-dlp a partir da
configuração e executa o processo, transmitindo o progresso ao terminal.
A autenticação vem dos cookies do navegador da pessoa (que precisa ser
membro do canal) — nada de token ou senha no código.

O backup é incremental: um arquivo de progresso (``download_archive.txt``)
dentro da pasta de destino registra cada vídeo concluído, então rodar de
novo só baixa o que ainda falta.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .config import Config

ARCHIVE_FILENAME = "download_archive.txt"
OUTPUT_TEMPLATE = "%(upload_date)s - %(title)s [%(id)s].%(ext)s"


def archive_path(config: Config) -> Path:
    return config.resolved_output_dir() / ARCHIVE_FILENAME


def ytdlp_invocation() -> list[str]:
    """Invoca o yt-dlp como módulo do Python atual.

    Usar ``python -m yt_dlp`` (e não o executável ``yt-dlp`` do PATH) garante
    que a versão executada é exatamente a que o Instalar/Setup instalou —
    evita pegar uma cópia antiga que esteja no PATH do sistema.
    """
    return [sys.executable, "-m", "yt_dlp"]


def build_command(config: Config) -> list[str]:
    """Monta o comando yt-dlp completo a partir da configuração."""
    out_dir = config.resolved_output_dir()

    cmd = [
        *ytdlp_invocation(),
        config.channel_membership_url,
        # Autenticação
        *_cookie_args(config),
        # Só interessa o que é exclusivo de membros (protege contra baixar
        # o canal inteiro caso a URL apontada seja a aba errada).
        "--match-filter", "availability=subscriber_only",
        # Backup incremental e tolerante a falhas pontuais
        "--download-archive", str(archive_path(config)),
        "--ignore-errors",
        # Qualidade: melhor vídeo+áudio, remuxado em MKV para preservar tudo
        "--format", _format_selector(config),
        "--merge-output-format", "mkv",
        # Organização dos arquivos
        "--paths", str(out_dir),
        "--output", OUTPUT_TEMPLATE,
        "--windows-filenames",
        # Educação com o servidor
        "--sleep-requests", "1",
        "--retries", "10",
    ]

    if config.save_metadata:
        cmd += [
            "--write-info-json",
            "--write-thumbnail",
            "--write-description",
            "--write-subs",
            "--sub-langs", "pt.*,en.*",
            "--embed-metadata",
        ]

    if config.rate_limit_mbps > 0:
        cmd += ["--limit-rate", f"{config.rate_limit_mbps}M"]

    cmd += config.extra_args
    return cmd


def _cookie_args(config: Config) -> list[str]:
    if config.cookies_source == "file":
        return ["--cookies", str(config.resolved_cookies_file())]
    return ["--cookies-from-browser", config.cookies_source]


def _format_selector(config: Config) -> str:
    if config.max_height > 0:
        return (
            f"bestvideo[height<={config.max_height}]+bestaudio/"
            f"best[height<={config.max_height}]"
        )
    return "bestvideo+bestaudio/best"


def run_backup(config: Config) -> int:
    """Executa o backup, mostrando o progresso do yt-dlp em tempo real.

    Retorna o código de saída do yt-dlp (0 = tudo baixado com sucesso;
    yt-dlp usa códigos != 0 quando algum item falhou, mesmo com
    --ignore-errors mantendo o restante do backup).
    """
    out_dir = config.resolved_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    process = subprocess.run(build_command(config), check=False)
    return process.returncode
