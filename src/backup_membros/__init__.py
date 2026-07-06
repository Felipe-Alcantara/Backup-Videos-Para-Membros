"""Backup local de vídeos exclusivos para membros de um canal do YouTube.

Pacote com a lógica do programa, separada do menu de entrada (start_app.py):

- config.py     -> leitura/escrita da configuração em JSON
- status.py     -> checagens reais do ambiente (dependências, cookies, pastas)
- downloader.py -> orquestração do yt-dlp para baixar os vídeos de membros
"""

__version__ = "1.0.0"
