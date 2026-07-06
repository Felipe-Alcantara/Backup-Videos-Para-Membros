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

import importlib.metadata
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .config import Config

ARCHIVE_FILENAME = "download_archive.txt"
OUTPUT_TEMPLATE = "%(upload_date)s - %(title)s [%(id)s].%(ext)s"
PREVIEW_BATCH_FILE = "<lista-temporaria-de-videos-de-membros.txt>"
DISCOVERY_FAILED = 10
ACCESS_CHECK_FAILED = 20


@dataclass(frozen=True)
class MemberVideo:
    id: str
    title: str
    url: str


class DiscoveryError(RuntimeError):
    pass


def archive_path(config: Config) -> Path:
    return config.resolved_output_dir() / ARCHIVE_FILENAME


def ytdlp_invocation() -> list[str]:
    """Invoca o yt-dlp como módulo do Python atual.

    Usar ``python -m yt_dlp`` (e não o executável ``yt-dlp`` do PATH) garante
    que a versão executada é exatamente a que o Instalar/Setup instalou —
    evita pegar uma cópia antiga que esteja no PATH do sistema.
    """
    return [sys.executable, "-m", "yt_dlp"]


def build_discovery_command(config: Config) -> list[str]:
    """Monta o comando leve que lista os vídeos de membros da aba do canal."""
    return [
        *ytdlp_invocation(),
        config.channel_membership_url,
        *_cookie_args(config),
        "--flat-playlist",
        "--dump-single-json",
        "--ignore-errors",
        "--no-warnings",
    ]


def build_command(config: Config) -> list[str]:
    """Monta uma prévia do comando de download dos vídeos selecionados."""
    return build_download_command(config, PREVIEW_BATCH_FILE)


def build_download_command(config: Config, batch_file: Path | str) -> list[str]:
    """Monta o comando yt-dlp que baixa só as URLs do arquivo informado."""
    out_dir = config.resolved_output_dir()

    cmd = [
        *ytdlp_invocation(),
        "--batch-file", str(batch_file),
        # Autenticação
        *_cookie_args(config),
        *_javascript_challenge_args(),
        # Cinto de segurança: a descoberta já seleciona só vídeos de membros,
        # mas o filtro impede baixar público se o YouTube retornar algo errado.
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
        # Tudo embutido no próprio MKV, sem arquivos soltos ao lado:
        # --embed-metadata grava título/descrição/data/capítulos e anexa o
        # info.json completo dentro do MKV; thumbnail e legendas são baixadas
        # temporariamente só para a embutidura e removidas em seguida.
        cmd += [
            "--embed-metadata",
            "--embed-thumbnail",
            "--embed-subs",
            "--sub-langs", "pt.*,en.*",
        ]

    if config.rate_limit_mbps > 0:
        cmd += ["--limit-rate", f"{config.rate_limit_mbps}M"]

    cmd += config.extra_args
    return cmd


def discover_member_videos(config: Config) -> list[MemberVideo]:
    """Lista a aba do canal em modo leve e devolve só os vídeos de membros."""
    result = subprocess.run(
        build_discovery_command(config),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=None,
        check=False,
    )
    if result.returncode != 0:
        message = "Não consegui listar os vídeos do canal."
        if result.stderr:
            message += "\n" + result.stderr.strip()
        raise DiscoveryError(message)

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise DiscoveryError(
            f"Não consegui interpretar a lista retornada pelo yt-dlp: {exc}"
        ) from exc

    videos: list[MemberVideo] = []
    for entry in data.get("entries") or []:
        if entry.get("availability") != "subscriber_only":
            continue
        video_id = entry.get("id")
        if not video_id:
            continue
        videos.append(
            MemberVideo(
                id=video_id,
                title=entry.get("title") or video_id,
                url=entry.get("url") or f"https://www.youtube.com/watch?v={video_id}",
            )
        )
    return videos


def archived_video_ids(config: Config) -> set[str]:
    archive = archive_path(config)
    if not archive.exists():
        return set()
    ids: set[str] = set()
    for line in archive.read_text(encoding="utf-8").splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2 and parts[0] == "youtube":
            ids.add(parts[1])
    return ids


def pending_member_videos(config: Config, videos: list[MemberVideo]) -> list[MemberVideo]:
    archived = archived_video_ids(config)
    return [video for video in videos if video.id not in archived]


def build_access_check_command(config: Config, video: MemberVideo) -> list[str]:
    return [
        *ytdlp_invocation(),
        video.url,
        *_cookie_args(config),
        *_javascript_challenge_args(),
        "--match-filter", "availability=subscriber_only",
        "--simulate",
        "--format", _format_selector(config),
    ]


def check_member_access(config: Config, video: MemberVideo) -> bool:
    result = subprocess.run(
        build_access_check_command(config, video),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=None,
        check=False,
    )
    if result.returncode == 0:
        return True

    print(
        "Não consegui acessar o primeiro vídeo de membro pendente. "
        "O backup foi interrompido antes de tentar a lista inteira."
    )
    print(f"Vídeo testado: {video.title} ({video.url})")
    if result.stderr:
        print(result.stderr.strip())
    print(
        "Abra esse vídeo no navegador. Se ele tocar na conta membro, exporte "
        "um novo cookies.txt com essa conta ativa na página do YouTube. Se ele "
        "mostrar 'Seja membro'/'Join this channel', essa conta não tem acesso."
    )
    return False


def _cookie_args(config: Config) -> list[str]:
    if config.cookies_source == "file":
        return ["--cookies", str(config.resolved_cookies_file())]
    return ["--cookies-from-browser", config.cookies_source]


def available_js_runtime() -> str | None:
    """Runtime JS disponível para resolver challenges recentes do YouTube."""
    if shutil.which("deno"):
        return "deno"
    if shutil.which("node"):
        return "node"
    if shutil.which("qjs"):
        return "quickjs"
    return None


def has_ejs_package() -> bool:
    """O pacote PyPI yt-dlp-ejs fornece os scripts de challenge solver."""
    try:
        importlib.metadata.version("yt-dlp-ejs")
    except importlib.metadata.PackageNotFoundError:
        return False
    return True


def _javascript_challenge_args() -> list[str]:
    runtime = available_js_runtime()
    if runtime is None:
        return []

    args: list[str] = []
    if runtime != "deno":
        args += ["--js-runtimes", runtime]
    if not has_ejs_package():
        args += ["--remote-components", "ejs:github"]
    return args


def _format_selector(config: Config) -> str:
    if config.max_height > 0:
        return (
            f"bestvideo[height<={config.max_height}]+bestaudio/"
            f"best[height<={config.max_height}]"
        )
    return "bestvideo+bestaudio/best"


def run_backup(config: Config) -> int:
    """Executa o backup, mostrando o progresso do yt-dlp em tempo real.

    Retorna 0 quando não há erro. Códigos do yt-dlp são propagados quando o
    download começa; ACCESS_CHECK_FAILED indica que os cookies não abriram o
    primeiro vídeo pendente e o download nem foi iniciado.
    """
    out_dir = config.resolved_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Listando vídeos de membros em modo leve...")
    try:
        videos = discover_member_videos(config)
    except DiscoveryError as exc:
        print(exc)
        print(
            "Se você usou um navegador Chromium (Brave/Chrome/Edge), isso "
            "normalmente é DPAPI/cookies bloqueados. Use um cookies.txt "
            "exportado do perfil correto ou tente Firefox."
        )
        return DISCOVERY_FAILED
    if not videos:
        print("Nenhum vídeo de membros foi encontrado nessa URL.")
        return 0

    pending = pending_member_videos(config, videos)
    print(
        f"Encontrados {len(videos)} vídeo(s) de membros; "
        f"{len(pending)} ainda não estão no arquivo de progresso."
    )
    if not pending:
        print("Nada novo para baixar.")
        return 0

    print("Testando acesso ao primeiro vídeo pendente...")
    if not check_member_access(config, pending[0]):
        print(
            "Reexporte o cookies.txt usando a conta que é membro do canal, "
            "substitua o arquivo atual e rode o backup novamente."
        )
        return ACCESS_CHECK_FAILED

    print("Acesso confirmado. Baixando só os vídeos pendentes.")
    batch_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="\n",
            suffix="-backup-membros.txt",
            delete=False,
        ) as batch:
            batch_path = Path(batch.name)
            for video in pending:
                batch.write(video.url + "\n")

        process = subprocess.run(build_download_command(config, batch_path), check=False)
        return process.returncode
    finally:
        if batch_path is not None:
            try:
                batch_path.unlink()
            except OSError:
                pass
