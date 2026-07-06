"""Consolidação dos vídeos antigos para o formato de arquivo único.

Versões anteriores do backup salvavam metadados como arquivos soltos ao lado
de cada vídeo (``.info.json``, thumbnail, ``.description``, legendas). O
formato atual embute tudo dentro do próprio MKV. Este módulo converte o que
ficou no formato antigo, com as seguintes garantias de segurança:

- **Nada é rebaixado**: só remux local via ffmpeg (``-c copy``), rápido e sem
  perda de qualidade; o arquivo de progresso do yt-dlp não é tocado.
- **Idempotente**: vídeos sem arquivos soltos (formato novo) são ignorados;
  rodar de novo não faz nada.
- **À prova de interrupção**: o resultado é escrito em um arquivo temporário
  e só substitui o original depois que o ffmpeg termina com sucesso e o
  tamanho confere; os arquivos soltos só são apagados depois da troca.
- **Não disputa com o download**: vídeos com ``.part``/``.ytdl`` no mesmo
  prefixo (download em andamento) são pulados.

Notas de formato descobertas na prática:

- Os MKVs antigos já contêm o ``info.json`` como anexo (o ``--embed-metadata``
  sempre fez isso), então o sidecar ``.info.json`` e o ``.description`` (cujo
  conteúdo está dentro do info.json) são redundantes — basta apagá-los.
- Ao remuxar, o ffmpeg NÃO propaga a tag ``mimetype`` dos anexos copiados e
  falha no cabeçalho; é preciso redeclarar filename/mimetype de cada anexo
  existente (lidos via ffprobe) além dos novos.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config

TEMP_SUFFIX = ".embed-tmp.mkv"

_THUMBNAIL_MIMETYPES = {
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
_SUBTITLE_SUFFIXES = (".vtt", ".srt")


@dataclass
class Sidecars:
    """Arquivos soltos que pertencem a um vídeo (mesmo prefixo de nome)."""

    info_json: Path | None = None
    description: Path | None = None
    thumbnail: Path | None = None
    subtitles: list[Path] = field(default_factory=list)
    in_progress: bool = False

    def any(self) -> bool:
        return bool(
            self.info_json or self.description or self.thumbnail or self.subtitles
        )

    def all_files(self) -> list[Path]:
        files = [self.info_json, self.description, self.thumbnail]
        return [f for f in files if f is not None] + list(self.subtitles)


@dataclass
class ConsolidationResult:
    converted: int = 0
    already_ok: int = 0
    skipped_in_progress: int = 0
    failures: list[str] = field(default_factory=list)


def find_sidecars(mkv: Path) -> Sidecars:
    """Localiza os arquivos soltos do vídeo sem usar glob.

    Os nomes contêm ``[`` e ``]`` (id do vídeo), que são metacaracteres de
    glob; a comparação é feita por prefixo literal.
    """
    prefix = mkv.stem + "."
    sidecars = Sidecars()
    for entry in mkv.parent.iterdir():
        name = entry.name
        if entry == mkv or not name.startswith(prefix):
            continue
        if name.endswith(TEMP_SUFFIX):
            continue
        if ".part" in name or name.endswith(".ytdl"):
            sidecars.in_progress = True
        elif name.endswith(".info.json"):
            sidecars.info_json = entry
        elif name.endswith(".description"):
            sidecars.description = entry
        elif entry.suffix.lower() in _THUMBNAIL_MIMETYPES:
            sidecars.thumbnail = entry
        elif entry.suffix.lower() in _SUBTITLE_SUFFIXES:
            sidecars.subtitles.append(entry)
    return sidecars


def probe_attachments(mkv: Path) -> list[dict[str, str]]:
    """Lista os anexos já embutidos no MKV (filename/mimetype), via ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type:stream_tags=filename,mimetype",
            "-of", "json",
            str(mkv),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            (result.stderr or "").strip().splitlines()[-1:]
            and (result.stderr or "ffprobe falhou").strip().splitlines()[-1]
        )
    streams = json.loads(result.stdout).get("streams", [])
    return [
        stream.get("tags", {})
        for stream in streams
        if stream.get("codec_type") == "attachment"
    ]


def _subtitle_language(subtitle: Path, mkv: Path) -> str | None:
    """Extrai o código de idioma de nomes como ``<video>.pt-BR.vtt``."""
    middle = subtitle.name[len(mkv.stem) + 1 : -len(subtitle.suffix)]
    lang = middle.split("-")[0].strip().lower()
    return lang if 2 <= len(lang) <= 3 and lang.isalpha() else None


def _new_attachments(
    sidecars: Sidecars, existing: list[dict[str, str]]
) -> list[tuple[Path, str, str]]:
    """Anexos que ainda faltam no MKV: (arquivo, filename, mimetype)."""
    existing_names = {tags.get("filename", "") for tags in existing}
    new: list[tuple[Path, str, str]] = []
    if sidecars.info_json and "info.json" not in existing_names:
        new.append((sidecars.info_json, "info.json", "application/json"))
    has_cover = any(name.startswith("cover.") for name in existing_names)
    if sidecars.thumbnail and not has_cover:
        suffix = sidecars.thumbnail.suffix.lower()
        new.append((sidecars.thumbnail, f"cover{suffix}", _THUMBNAIL_MIMETYPES[suffix]))
    # O .description nunca é anexado: seu conteúdo já está dentro do info.json.
    return new


def build_embed_command(
    mkv: Path,
    sidecars: Sidecars,
    existing: list[dict[str, str]],
    new: list[tuple[Path, str, str]],
    output: Path,
) -> list[str]:
    """Monta o comando ffmpeg que completa os anexos do MKV."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mkv)]
    for subtitle in sidecars.subtitles:
        cmd += ["-i", str(subtitle)]

    cmd += ["-map", "0"]
    for index in range(len(sidecars.subtitles)):
        cmd += ["-map", str(index + 1)]
    cmd += ["-c", "copy"]
    if sidecars.subtitles:
        # MKV não aceita WebVTT; SRT é o formato de legenda universal do MKV.
        cmd += ["-c:s", "srt"]
        for index, subtitle in enumerate(sidecars.subtitles):
            lang = _subtitle_language(subtitle, mkv)
            if lang:
                cmd += [f"-metadata:s:s:{index}", f"language={lang}"]

    # O ffmpeg não propaga o mimetype dos anexos copiados (falha no header);
    # redeclara os existentes e em seguida numera os novos.
    attachment_tags = [
        (tags.get("filename", f"anexo{i}"), tags.get("mimetype", "application/octet-stream"))
        for i, tags in enumerate(existing)
    ] + [(filename, mimetype) for _, filename, mimetype in new]
    for path, _, _ in new:
        cmd += ["-attach", str(path)]
    for index, (filename, mimetype) in enumerate(attachment_tags):
        cmd += [
            f"-metadata:s:t:{index}", f"filename={filename}",
            f"-metadata:s:t:{index}", f"mimetype={mimetype}",
        ]

    cmd.append(str(output))
    return cmd


def consolidate_video(mkv: Path, sidecars: Sidecars) -> str | None:
    """Deixa um vídeo no formato de arquivo único; retorna erro legível ou None."""
    try:
        existing = probe_attachments(mkv)
    except (RuntimeError, json.JSONDecodeError, OSError) as exc:
        return f"não consegui inspecionar os anexos ({exc})"

    new = _new_attachments(sidecars, existing)
    if not new and not sidecars.subtitles:
        # Tudo que os sidecars têm já está dentro do MKV: só limpar.
        _remove_sidecars(sidecars)
        return None

    output = mkv.with_name(mkv.stem + TEMP_SUFFIX)
    try:
        result = subprocess.run(
            build_embed_command(mkv, sidecars, existing, new, output),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            return detail[-1] if detail else f"ffmpeg saiu com código {result.returncode}"
        if not output.exists() or output.stat().st_size < mkv.stat().st_size * 0.9:
            return "o arquivo remuxado ficou menor que o original; mantive tudo como estava"

        os.replace(output, mkv)
        _remove_sidecars(sidecars)
        return None
    finally:
        if output.exists():
            try:
                output.unlink()
            except OSError:
                pass


def _remove_sidecars(sidecars: Sidecars) -> None:
    for sidecar in sidecars.all_files():
        try:
            sidecar.unlink()
        except OSError:
            pass  # sobra inofensiva; a próxima rodada tenta de novo


def pending_consolidation(config: Config) -> list[Path]:
    """Vídeos ainda no formato antigo (com arquivos soltos e sem download ativo)."""
    out_dir = config.resolved_output_dir()
    if not out_dir.exists():
        return []
    pending = []
    for mkv in sorted(out_dir.iterdir()):
        if mkv.suffix.lower() != ".mkv" or mkv.name.endswith(TEMP_SUFFIX):
            continue
        sidecars = find_sidecars(mkv)
        if sidecars.any() and not sidecars.in_progress:
            pending.append(mkv)
    return pending


def run_consolidation(config: Config, log=print) -> ConsolidationResult:
    """Converte todos os vídeos antigos da pasta para o formato de arquivo único."""
    result = ConsolidationResult()
    out_dir = config.resolved_output_dir()
    if not out_dir.exists():
        return result
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        result.failures.append(
            "ffmpeg/ffprobe não encontrados — instale-os (Instalar/Setup mostra "
            "como) para consolidar os vídeos antigos."
        )
        return result

    for mkv in sorted(out_dir.iterdir()):
        if mkv.suffix.lower() != ".mkv" or mkv.name.endswith(TEMP_SUFFIX):
            continue
        sidecars = find_sidecars(mkv)
        if sidecars.in_progress:
            result.skipped_in_progress += 1
            continue
        if not sidecars.any():
            result.already_ok += 1
            continue
        log(f"Embutindo metadados: {mkv.name}")
        error = consolidate_video(mkv, sidecars)
        if error is None:
            result.converted += 1
        else:
            result.failures.append(f"{mkv.name}: {error}")
    return result
