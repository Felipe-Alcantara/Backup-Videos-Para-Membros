"""Porta de entrada do Backup de Vídeos para Membros.

Rode ``python start_app.py`` e navegue pelo menu interativo:
Iniciar backup, Instalar/Setup, Configurar, Status e Sair.

O script faz um bootstrap mínimo das bibliotecas do menu (questionary e
rich) caso ainda não estejam instaladas, para que o primeiro contato seja
sempre o menu — nunca um stack trace.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

MENU_DEPS = ["questionary", "rich"]


def _bootstrap_menu_deps() -> None:
    """Garante questionary/rich antes de desenhar o menu."""
    missing = []
    for dep in MENU_DEPS:
        try:
            __import__(dep)
        except ImportError:
            missing.append(dep)
    if not missing:
        return
    print(f"Preparando o menu (instalando {', '.join(missing)})...")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", *missing],
        check=False,
    )
    if result.returncode != 0:
        print(
            "Não consegui instalar as dependências do menu automaticamente.\n"
            f"Rode manualmente:  {sys.executable} -m pip install {' '.join(missing)}"
        )
        sys.exit(1)


_bootstrap_menu_deps()

import questionary  # noqa: E402
from questionary import Choice  # noqa: E402
from rich.console import Console  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.table import Table  # noqa: E402

from backup_membros import __version__  # noqa: E402
from backup_membros.config import (  # noqa: E402
    CHROMIUM_BROWSERS,
    Config,
    SUPPORTED_BROWSERS,
    load_config,
    save_config,
    validate_config,
)
from backup_membros.downloader import build_command, run_backup  # noqa: E402
from backup_membros.status import check_environment  # noqa: E402

console = Console()

STYLE = questionary.Style(
    [
        ("qmark", "fg:#00d7af bold"),
        ("question", "bold"),
        ("pointer", "fg:#00d7af bold"),
        ("highlighted", "fg:#00d7af bold"),
        ("answer", "fg:#5fafff bold"),
    ]
)


def _header() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]Backup de Vídeos para Membros[/bold cyan]  "
            f"[dim]v{__version__}[/dim]\n"
            "[dim]Preserva localmente, via yt-dlp, os vídeos exclusivos de "
            "membros de um canal do YouTube ao qual você tem acesso.[/dim]",
            border_style="cyan",
        )
    )


def _load_config_safe() -> Config:
    try:
        return load_config()
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        console.print("[yellow]Usando configuração padrão nesta sessão.[/yellow]")
        return Config()


def action_setup() -> None:
    """Instala yt-dlp e confere o ffmpeg."""
    console.print("\n[bold]Instalando/atualizando o yt-dlp...[/bold]")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"],
        check=False,
    )
    if result.returncode == 0:
        console.print("[green]yt-dlp pronto.[/green]")
    else:
        console.print(
            "[red]Falha ao instalar o yt-dlp.[/red] Verifique sua conexão e "
            f"tente manualmente: {sys.executable} -m pip install --upgrade yt-dlp"
        )

    import shutil

    if shutil.which("ffmpeg"):
        console.print("[green]ffmpeg encontrado.[/green]")
    else:
        console.print(
            Panel(
                "O [bold]ffmpeg[/bold] não foi encontrado no PATH. Ele é necessário "
                "para juntar vídeo e áudio em alta qualidade.\n\n"
                "Como instalar:\n"
                "  • Windows:  winget install Gyan.FFmpeg   (ou choco install ffmpeg)\n"
                "  • macOS:    brew install ffmpeg\n"
                "  • Linux:    sudo apt install ffmpeg  (ou o gerenciador da sua distro)",
                title="ffmpeg ausente",
                border_style="yellow",
            )
        )


def action_configure(config: Config) -> Config:
    """Ajusta a configuração pelo menu, sem editar arquivo na mão."""
    url = questionary.text(
        "URL da aba de membros do canal (ex: https://www.youtube.com/@canal/membership):",
        default=config.channel_membership_url,
        style=STYLE,
    ).ask()
    if url is None:
        return config
    config.channel_membership_url = url.strip()

    source = questionary.select(
        "De onde ler os cookies da sua conta (precisa estar logada e ser membro)?",
        choices=[
            *[
                Choice(f"Navegador: {b}", value=b)
                for b in SUPPORTED_BROWSERS
            ],
            Choice("Arquivo cookies.txt exportado", value="file"),
        ],
        default=config.cookies_source,
        style=STYLE,
    ).ask()
    if source is None:
        return config
    config.cookies_source = source

    if source in CHROMIUM_BROWSERS:
        console.print(
            f"[yellow]Atenção:[/yellow] no Windows, o {source} precisa estar "
            "[bold]totalmente fechado[/bold] (inclusive em segundo plano) na "
            "hora do backup, senão o yt-dlp não consegue ler os cookies."
        )

    if source == "file":
        cookies_file = questionary.text(
            "Caminho do cookies.txt:",
            default=config.cookies_file,
            style=STYLE,
        ).ask()
        if cookies_file:
            config.cookies_file = cookies_file.strip()

    out_dir = questionary.text(
        "Pasta de destino dos vídeos:",
        default=config.output_dir,
        style=STYLE,
    ).ask()
    if out_dir:
        config.output_dir = out_dir.strip()

    quality_choices = [
        Choice("Melhor disponível (recomendado para backup)", value=0),
        Choice("Até 1080p", value=1080),
        Choice("Até 720p", value=720),
    ]
    current = next(
        (c for c in quality_choices if c.value == config.max_height), None
    )
    quality = questionary.select(
        "Qualidade máxima de vídeo:",
        choices=quality_choices,
        default=current,
        style=STYLE,
    ).ask()
    if quality is not None:
        config.max_height = quality

    save_config(config)
    console.print("[green]Configuração salva em config.json.[/green]")
    return config


def action_status(config: Config) -> None:
    table = Table(title="Status do ambiente", border_style="cyan")
    table.add_column("Item", style="bold")
    table.add_column("Estado")
    table.add_column("Detalhe")
    for check in check_environment(config):
        table.add_row(
            check.label,
            "[green]OK[/green]" if check.ok else "[red]Pendente[/red]",
            check.detail,
        )
    console.print(table)


def action_run(config: Config) -> None:
    problems = validate_config(config)
    if problems:
        console.print(
            Panel(
                "\n".join(f"• {p}" for p in problems)
                + "\n\nResolva pelo menu ([bold]Configurar[/bold] / "
                "[bold]Instalar/Setup[/bold]) e tente de novo.",
                title="Ainda falta preparar",
                border_style="yellow",
            )
        )
        return

    console.print("\n[dim]Comando que será executado:[/dim]")
    console.print("[dim]" + " ".join(build_command(config)) + "[/dim]\n")
    if not questionary.confirm(
        "Iniciar o backup agora?", default=True, style=STYLE
    ).ask():
        return

    code = run_backup(config)
    if code == 0:
        console.print("\n[bold green]Backup concluído sem erros.[/bold green]")
        return
    console.print(
        f"\n[yellow]O yt-dlp terminou com código {code} — alguns itens podem "
        "ter falhado. Rode o backup de novo: ele continua de onde parou e "
        "só tenta o que faltou.[/yellow]"
    )
    if config.cookies_source in CHROMIUM_BROWSERS:
        console.print(
            Panel(
                "Se o erro acima foi [bold]'Could not copy Chrome cookie "
                "database'[/bold]: no Windows, navegadores baseados em Chromium "
                f"(como o {config.cookies_source}) bloqueiam o banco de cookies "
                "enquanto estão abertos.\n\n"
                "Opções, na ordem mais simples:\n"
                "  1. [bold]Feche o navegador completamente[/bold] (inclusive os "
                "processos em segundo plano, na bandeja do sistema) e rode o "
                "backup de novo.\n"
                "  2. Se você também usa o [bold]Firefox[/bold] logado no YouTube, "
                "troque a origem dos cookies em Configurar — o Firefox não tem "
                "esse bloqueio.\n"
                "  3. Exporte um [bold]cookies.txt[/bold] com uma extensão como "
                "'Get cookies.txt LOCALLY' e escolha 'Arquivo cookies.txt' em "
                "Configurar.",
                title="Cookies do navegador bloqueados",
                border_style="yellow",
            )
        )


def main() -> None:
    config = _load_config_safe()
    while True:
        console.clear()
        _header()
        action = questionary.select(
            "O que você quer fazer?",
            choices=[
                Choice(
                    "Iniciar backup — baixa os vídeos de membros que ainda faltam",
                    value="run",
                ),
                Choice(
                    "Instalar/Setup — instala o yt-dlp e confere o ffmpeg",
                    value="setup",
                ),
                Choice(
                    "Configurar — canal, cookies, pasta de destino e qualidade",
                    value="config",
                ),
                Choice(
                    "Status — mostra o estado real do ambiente e do progresso",
                    value="status",
                ),
                Choice("Sair", value="quit"),
            ],
            style=STYLE,
        ).ask()

        if action in (None, "quit"):
            console.print("[dim]Até mais![/dim]")
            return
        try:
            if action == "run":
                action_run(config)
            elif action == "setup":
                action_setup()
            elif action == "config":
                config = action_configure(config)
            elif action == "status":
                action_status(config)
        except KeyboardInterrupt:
            console.print("\n[yellow]Ação interrompida.[/yellow]")
        except Exception as exc:  # mantém o menu vivo em erro inesperado
            console.print(f"[red]Erro inesperado: {exc}[/red]")
        questionary.press_any_key_to_continue(
            "Pressione qualquer tecla para voltar ao menu..."
        ).ask()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nEncerrado.")
