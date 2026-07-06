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

### 2026-07-06 — Correções após o primeiro teste real

- **Bug:** o backup rodava um `yt-dlp` antigo que estava no PATH do sistema, não o instalado pelo Setup (o pip de usuário instala em `Scripts` fora do PATH). **Correção:** invocar via `python -m yt_dlp` (`ytdlp_invocation()` em `downloader.py`), garantindo sempre a versão gerenciada pelo Setup; o Status também passa a checar a versão desse mesmo caminho.
- **Bug/limite de plataforma:** com cookies de navegador Chromium (ex.: Brave) aberto no Windows, o yt-dlp falha com "Could not copy Chrome cookie database" (banco de cookies bloqueado). **Correção:** aviso na configuração ao escolher navegador Chromium e painel de orientação quando o backup falha nesse cenário (fechar o navegador por completo, usar Firefox, ou exportar `cookies.txt`).
- **Ajuste:** `default` do seletor de qualidade passado como `Choice` (tipo esperado pelo questionary) e `pyrightconfig.json` com `extraPaths: ["src"]` para o editor resolver os imports.
- **Validação:** módulos recompilados; `build_command` conferido gerando `python -m yt_dlp ...`; Status reportando a versão 2026.07.04 recém-instalada.

### 2026-07-06 — Cookies Chromium no Windows: DPAPI, não só bloqueio de arquivo

- **Descoberta no segundo teste real:** mesmo com a versão correta do yt-dlp, a extração de cookies do Brave falhou com `Failed to decrypt with DPAPI` (yt-dlp issue 10927). Não é o bloqueio do banco enquanto o navegador está aberto (registro anterior): é a criptografia de cookies vinculada ao aplicativo dos Chromium recentes no Windows — fechar o navegador **não** resolve.
- **Decisão:** tratar extração direta de Chromium no Windows como não confiável. A orientação do programa (aviso no Configurar e painel pós-falha) agora recomenda: (1) exportar `cookies.txt` de dentro do navegador com a extensão "Get cookies.txt LOCALLY" e usar `cookies_source: "file"`, ou (2) usar Firefox, que não tem essa criptografia. README atualizado com a mesma nota.
- **Validação:** mensagens revisadas; o fluxo com `cookies.txt` usa o `--cookies` já existente no downloader (sem mudança de lógica).

### 2026-07-06 — Cookies exportados rotacionam se a sessão do navegador continuar aberta

- **Terceiro teste real (com cookies.txt):** o backup funcionou — 41 vídeos de membros baixados corretamente, nenhum vídeo público (o filtro `availability=subscriber_only` validado na prática) — mas parou no meio: o YouTube invalidou os cookies durante a execução (`cookies are no longer valid... rotated in the browser as a security measure`), e os ~96 vídeos mais antigos falharam com "Join this channel".
- **Causa:** o navegador que gerou o `cookies.txt` permaneceu aberto e renovou os tokens da sessão, matando o arquivo exportado.
- **Decisão:** documentar o procedimento da wiki do yt-dlp como caminho oficial: exportar o `cookies.txt` de uma **janela anônima** logada no YouTube e fechá-la antes de rodar o backup (sessão fechada não rotaciona cookies). Orientação adicionada ao painel pós-falha (quando `cookies_source: "file"`) e ao README.
- **Validação:** comparação da pasta de destino com a lista de vídeos de membros do canal: 41/41 baixados pertencem à lista; incremental via `download_archive.txt` confirmado (41 registros). Pendentes: ~96 vídeos antigos + 1 lacuna no período baixado, a serem completados na próxima rodada com cookies estáveis.

### 2026-07-06 — Metadados embutidos no MKV em vez de arquivos soltos

- **Decisão (pedido do usuário, seguindo o padrão do projeto SoundScraper):** trocar os sidecars (`.info.json`, `.webp`, `.description`, legendas soltas) por embutidura no próprio MKV: `--embed-metadata` (título/descrição/data/capítulos + `info.json` como anexo do contêiner), `--embed-thumbnail` (capa) e `--embed-subs`. Um arquivo por vídeo; nada se perde, pois o MKV guarda tudo como anexos extraíveis (`ffmpeg -dump_attachment`).
- **Efeito colateral positivo:** sem `--write-info-json`/`--write-thumbnail`, os arquivos de metadados do canal (`NA - <canal> - Videos/Membership.*`) deixam de ser gerados.
- **Nota de transição:** vídeos baixados antes desta mudança mantêm seus sidecars (o download não é refeito por causa do `download_archive.txt`); os sidecars antigos podem ser apagados ou mantidos à vontade.
- **Validação:** comando gerado conferido com os novos flags; a rodada em andamento no momento da mudança continua com o comportamento antigo até ser reiniciada.

### 2026-07-06 — Consolidação automática dos vídeos antigos (embedder.py)

- **Pedido:** rodar o `start_app.py` de novo deve verificar o que já foi baixado e deixar tudo no formato novo (arquivo único), incluindo os vídeos baixados nas rodadas antigas com sidecars.
- **Implementação:** novo módulo `src/backup_membros/embedder.py` com `run_consolidation`, chamado automaticamente pelo `Iniciar backup` após a fase de download (inclusive quando não há nada novo). Garantias: só remux local (`-c copy`, sem rebaixar), idempotente (vídeo sem sidecar é ignorado), escreve em temporário e só substitui o original após sucesso + verificação de tamanho, pula vídeos com `.part`/`.ytdl` (download em andamento). O Status ganhou a checagem "Formato dos arquivos".
- **Descobertas de formato:** (1) os MKVs antigos já continham o `info.json` como anexo — o `--embed-metadata` sempre anexou; logo `.info.json` e `.description` soltos são redundantes e só precisam ser apagados; (2) o ffmpeg **não propaga a tag mimetype** de anexos copiados em remux e falha com "Could not write header" — é preciso redeclarar filename/mimetype de cada anexo existente (lidos via ffprobe) além dos novos.
- **Validação:** teste real em cópia de um vídeo do backup (scratchpad): consolidação adicionou `cover.webp`, preservou o anexo `info.json`, removeu os 3 sidecars, decode completo do arquivo final sem erros novos (um aviso de Opus pré-existente confirmado no original) e segunda rodada não fez nada (idempotência). Sem glob nos nomes (títulos contêm `[ ]`, metacaracteres de glob).

### 2026-07-06 — Backup do canal concluído e auditado (137/137)

- **Resultado:** as duas fases do fluxo rodaram de ponta a ponta no caso real: descoberta encontrou 137 vídeos de membros, 0 pendentes, e a consolidação converteu os 137 para arquivo único (14,9 GB).
- **Auditoria via ffprobe em todos os 137 MKVs:** 137/137 com `info.json` embutido, 137/137 com capa embutida, 0 erros de leitura, nenhum sidecar de vídeo restante na pasta (só os 6 arquivos de metadados do canal, das primeiras rodadas).
- **Bug visual corrigido:** o log da consolidação passava nomes de vídeo com `[id]` ao `console.print` do rich, que interpretava os colchetes como tag de marcação e os omitia; corrigido com `rich.markup.escape`. Só afetava a exibição, não os arquivos.

## Próximos passos possíveis (convite a contribuição)

- Testes unitários de `build_command` e `validate_config`.
- Agendamento periódico e notificação de vídeos novos preservados.
