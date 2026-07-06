# Backup de Vídeos para Membros

Programa que preserva localmente, via [yt-dlp](https://github.com/yt-dlp/yt-dlp), os vídeos exclusivos para membros de um canal do YouTube ao qual a sua conta tem acesso.

Caso de uso: o dono de um canal pede a um membro de confiança um backup do conteúdo exclusivo. A autenticação usa **os cookies da sua própria conta** (logada no navegador e com a assinatura de membro ativa) — nenhuma senha, token ou cookie é gravado no repositório.

## Como rodar

Forma mais simples — abre o menu interativo onde você instala, configura e inicia:

```bash
python start_app.py
```

No menu você escolhe: **Iniciar backup**, **Instalar/Setup**, **Configurar** e **Status/Sair**.

### Primeira vez

1. **Instalar/Setup** — instala o yt-dlp e confere se o ffmpeg está no PATH (o ffmpeg é necessário para juntar vídeo e áudio em alta qualidade; o menu mostra como instalá-lo se faltar).
2. **Configurar** — informe:
   - a URL da aba de vídeos do canal (ex.: `https://www.youtube.com/@canal/videos`);
   - de qual navegador ler os cookies (você precisa estar logado no YouTube nesse navegador com a conta que é membro), ou um `cookies.txt` exportado;
   - a pasta de destino e a qualidade máxima.

   > **Atenção à URL:** em alguns canais, a página `/membership` abre a área de assinatura, mas o yt-dlp retorna `0 items`. Use `/videos`; o app mantém `--match-filter availability=subscriber_only`, então vídeos públicos são ignorados mesmo que apareçam na varredura.

   > **Windows + Chrome/Brave/Edge:** navegadores Chromium recentes criptografam os cookies de um jeito que o yt-dlp não consegue ler por fora (erro `Failed to decrypt with DPAPI`). Nesse caso, exporte um `cookies.txt` de dentro do navegador com a extensão [Get cookies.txt LOCALLY](https://chromewebstore.google.com/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) e escolha "Arquivo cookies.txt" em Configurar — ou use o Firefox, que funciona direto.
   >
   > **Exportando o cookies.txt do jeito certo** (senão o YouTube invalida os cookies no meio do backup — erro `cookies are no longer valid... rotated in the browser`): abra uma **janela anônima/privada**, faça login no YouTube, exporte o `cookies.txt` na página do YouTube (habilite a extensão no modo anônimo) e **feche a janela anônima** antes de rodar o backup. Sem sessão aberta, os cookies não rotacionam. Detalhes na [wiki do yt-dlp](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies).

   > **YouTube recente:** se aparecer `n challenge solving failed`, instale um runtime JavaScript. No Windows, `winget install DenoLand.Deno` ou `winget install OpenJS.NodeJS`. O menu Setup instala `yt-dlp[default]`, que inclui os scripts EJS usados pelo yt-dlp.
3. **Iniciar backup** — mostra o comando que será executado e baixa tudo.

O backup é **incremental**: um arquivo `download_archive.txt` na pasta de destino registra cada vídeo concluído. Rodar de novo só baixa o que ainda falta — rode periodicamente para capturar vídeos novos.

Ao final de cada rodada, o programa também **consolida vídeos de rodadas antigas** que ficaram com metadados em arquivos soltos: embute capa e legendas no MKV (remux local sem perda, nada é rebaixado) e remove os arquivos soltos redundantes. É seguro rodar quantas vezes quiser — vídeos já consolidados e downloads em andamento são ignorados.

Antes de baixar, o app faz uma descoberta leve da aba `/videos` com `--flat-playlist`, separa apenas os itens `subscriber_only` e só então chama o yt-dlp para esses vídeos. Assim ele não precisa extrair e pular centenas de vídeos públicos um por um.

## O que é baixado

- Melhor qualidade de vídeo + áudio disponível, remuxado em MKV.
- Metadados embutidos dentro do próprio MKV (opcional, ligado por padrão): título, descrição, capítulos, thumbnail como capa, legendas e o `info.json` completo como anexo — um arquivo por vídeo, sem arquivos soltos ao lado.
- Apenas vídeos com disponibilidade *members-only* (`availability=subscriber_only`) — mesmo que a URL configurada liste outros vídeos, os públicos são ignorados.

## Estrutura do projeto

```
start_app.py              # Menu de entrada (obrigatório pelo Felixo System Design)
src/backup_membros/
  config.py               # Configuração em config.json (modelo: config.example.json)
  status.py               # Checagens reais do ambiente
  downloader.py           # Montagem e execução do comando yt-dlp
```

## Segurança e uso responsável

- `config.json`, `cookies.txt` e a pasta `downloads/` são ignorados pelo git — cookies são credenciais e nunca devem ser versionados.
- Use somente com canais cujo dono autorizou o backup e com uma conta que tenha, legitimamente, acesso de membro. O backup é para preservação local, não para redistribuição.

## Ideias para quem quiser contribuir

- Agendamento do backup (rodar automaticamente uma vez por dia/semana).
- Verificação de integridade dos arquivos baixados.
- Notificação (e-mail/Discord) quando novos vídeos de membros forem preservados.
