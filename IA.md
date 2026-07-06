# IA.md — Contexto Operacional

Memória operacional do projeto, mantida como **linha do tempo**: registros novos são adicionados com data, sem apagar os anteriores.

## Objetivo

Preservar localmente os vídeos exclusivos para membros de um canal do YouTube, a pedido do dono do canal, usando a conta de um membro legítimo para autenticação (cookies do navegador). Interface única: menu interativo `start_app.py`.

## Stack e convenções

- Python 3 (stdlib) + `questionary`/`rich` para o menu, `yt-dlp` como motor de download (ffmpeg como dependência externa para merge de qualidade).
- Lógica em `src/backup_membros/` separada do menu (`start_app.py`), conforme o Felixo System Design.
- Configuração local em `config.json` (ignorado pelo git; modelo em `config.example.json`).
- Segredos (cookies) nunca versionados; autenticação preferencial via `--cookies-from-browser`.

## Registros

### 2026-07-06 — Criação do programa

- **Decisão:** usar o yt-dlp como subprocesso (CLI) em vez da API Python, para aproveitar saída de progresso nativa, atualizações independentes e manter o código fino.
- **Decisão:** filtro `--match-filter availability=subscriber_only` como trava de escopo — mesmo apontando para uma aba com vídeos públicos, só o conteúdo de membros é baixado.
- **Decisão:** backup incremental via `--download-archive` (arquivo `download_archive.txt` na pasta de destino), permitindo rodadas repetidas baratas.
- **Decisão:** saída em MKV (`bestvideo+bestaudio` + remux) com metadados (`info.json`, thumbnail, descrição, legendas) por ser backup de preservação.
- **Validação:** módulos compilados/importados com sucesso e comando yt-dlp gerado conferido manualmente; o download real depende de cookies de uma conta membro, então a primeira execução completa é a verificação de ponta a ponta.
- **Risco conhecido:** o YouTube pode invalidar cookies de navegador em uso simultâneo; se ocorrer erro de autenticação, exportar `cookies.txt` de uma sessão dedicada e usar `cookies_source: "file"`.
- **Pendência:** nenhum teste automatizado ainda; a lógica pura (montagem de comando, validação de config) é candidata natural a testes unitários.

## Próximos passos possíveis (convite a contribuição)

- Testes unitários de `build_command` e `validate_config`.
- Agendamento periódico e notificação de vídeos novos preservados.
