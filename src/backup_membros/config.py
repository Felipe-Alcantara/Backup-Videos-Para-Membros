"""Configuração do backup em arquivo JSON.

A configuração fica em ``config.json`` na raiz do projeto (ignorado pelo git,
pois cada pessoa tem seu próprio navegador/pastas). O arquivo
``config.example.json`` versionado serve de modelo.

Nenhum segredo é guardado aqui: a autenticação usa os cookies do navegador
(lidos em tempo de execução pelo yt-dlp) ou um ``cookies.txt`` local que
também é ignorado pelo git.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config.json"
CONFIG_EXAMPLE_PATH = PROJECT_ROOT / "config.example.json"

# Navegadores baseados em Chromium: no Windows, versões recentes usam
# criptografia de cookies vinculada ao aplicativo (erro "Failed to decrypt
# with DPAPI" no yt-dlp) e bloqueiam o banco enquanto abertos. Na prática,
# a extração direta costuma falhar — o caminho confiável é cookies.txt
# exportado de dentro do navegador, ou usar o Firefox.
CHROMIUM_BROWSERS = {"chrome", "edge", "brave", "opera", "vivaldi", "chromium"}

# Navegadores suportados pelo --cookies-from-browser do yt-dlp
SUPPORTED_BROWSERS = [
    "chrome",
    "firefox",
    "edge",
    "brave",
    "opera",
    "vivaldi",
    "chromium",
    "safari",
]


@dataclass
class Config:
    """Parâmetros do backup, com padrões seguros e sem valores sensíveis."""

    # URL da aba do canal a varrer. Em vários canais, a aba /membership não
    # expõe a lista de vídeos ao yt-dlp; usar /videos com o filtro de
    # availability=subscriber_only costuma ser mais confiável.
    channel_membership_url: str = ""
    # Origem dos cookies de autenticação: nome de um navegador suportado
    # (ex: "firefox") ou "file" para usar um cookies.txt exportado.
    cookies_source: str = "firefox"
    # Caminho do cookies.txt quando cookies_source == "file".
    cookies_file: str = "cookies.txt"
    # Pasta onde os vídeos são salvos (relativa à raiz do projeto ou absoluta).
    output_dir: str = "downloads"
    # Qualidade máxima de vídeo (altura em pixels); 0 = melhor disponível.
    max_height: int = 0
    # Embutir metadados dentro do próprio arquivo de vídeo (descrição,
    # capítulos, thumbnail como capa, legendas e info.json como anexo do MKV).
    save_metadata: bool = True
    # Limite de velocidade em MB/s; 0 = sem limite.
    rate_limit_mbps: float = 0.0
    # Argumentos extras repassados ao yt-dlp, para casos avançados.
    extra_args: list[str] = field(default_factory=list)

    def resolved_output_dir(self) -> Path:
        path = Path(self.output_dir)
        return path if path.is_absolute() else PROJECT_ROOT / path

    def resolved_cookies_file(self) -> Path:
        path = Path(self.cookies_file)
        return path if path.is_absolute() else PROJECT_ROOT / path


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Carrega a configuração; retorna padrões se o arquivo não existir.

    Chaves desconhecidas no JSON são ignoradas para tolerar versões antigas.
    """
    if not path.exists():
        return Config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ValueError(
            f"Não foi possível ler {path.name}: {exc}. "
            "Corrija o JSON ou apague o arquivo para recomeçar do modelo."
        ) from exc
    known = {f: raw[f] for f in Config.__dataclass_fields__ if f in raw}
    return Config(**known)


def save_config(config: Config, path: Path = CONFIG_PATH) -> None:
    """Grava a configuração em JSON legível (UTF-8, indentado)."""
    path.write_text(
        json.dumps(asdict(config), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def channel_url_hint(url: str) -> str | None:
    """Retorna um aviso não bloqueante sobre URLs conhecidas do YouTube."""
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower()
    if "youtube.com" not in host:
        return None

    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if not parts:
        return None

    if parts[-1].lower() != "membership":
        return None

    parts[-1] = "videos"
    suggested = parsed._replace(path="/" + "/".join(parts), query="", fragment="")
    return (
        "Em alguns canais, a URL /membership abre a página de assinatura, mas "
        "o yt-dlp retorna 0 vídeos. Se isso acontecer, use a aba /videos; o "
        "app mantém o filtro availability=subscriber_only e ignora os vídeos "
        f"públicos. URL provável: {suggested.geturl()}"
    )


def validate_config(config: Config) -> list[str]:
    """Retorna uma lista de problemas legíveis; vazia se a config está pronta."""
    problems: list[str] = []
    if not config.channel_membership_url.strip():
        problems.append(
            "URL do canal não definida (use a opção Configurar do menu)."
        )
    elif "youtube.com" not in config.channel_membership_url:
        problems.append(
            "A URL do canal não parece ser do YouTube: "
            f"{config.channel_membership_url}"
        )
    if config.cookies_source == "file":
        if not config.resolved_cookies_file().exists():
            problems.append(
                f"Arquivo de cookies não encontrado: {config.resolved_cookies_file()}"
            )
    elif config.cookies_source not in SUPPORTED_BROWSERS:
        problems.append(
            f"Navegador de cookies desconhecido: '{config.cookies_source}'. "
            f"Suportados: {', '.join(SUPPORTED_BROWSERS)} ou 'file'."
        )
    return problems
