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
   - a URL da aba de membros do canal (ex.: `https://www.youtube.com/@canal/membership`);
   - de qual navegador ler os cookies (você precisa estar logado no YouTube nesse navegador com a conta que é membro), ou um `cookies.txt` exportado;
   - a pasta de destino e a qualidade máxima.
3. **Iniciar backup** — mostra o comando que será executado e baixa tudo.

O backup é **incremental**: um arquivo `download_archive.txt` na pasta de destino registra cada vídeo concluído. Rodar de novo só baixa o que ainda falta — rode periodicamente para capturar vídeos novos.

## O que é baixado

- Melhor qualidade de vídeo + áudio disponível, remuxado em MKV.
- Metadados junto de cada vídeo (opcional, ligado por padrão): descrição, thumbnail, legendas e `info.json` completo.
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
