# Enviar um widget QML

[English](README.md) · [简体中文](README.zh-CN.md) · [Aplicativos Flatpak](../README.pt-BR.md#publicar-um-aplicativo)

**Abra um PR por versão.** Mantenha o pacote no GitHub Release do seu projeto.

1. Publique uma versão estável como `v1.0.0` com o arquivo e o [manifesto `widget-release.json`](README.md#1-publish-your-package). Use o ID e a versão de `metadata.json`, o tamanho real em bytes e o SHA-256 em minúsculas. Prefira `.tgz` ou `.tar.gz` para permitir a importação local. O catálogo também aceita `.zip` e `.koswidget`. O limite é 32 MiB.
2. Copie o manifesto sem alterações para `releases/<appId>.widget-release.json` e envie a [entrada](README.md#2-open-a-pull-request) em `widgets/<appId>.json` com `format` igual a `qml-widget`. Inclua nome e descrição em inglês. Se houver `publisher`, inclua a assinatura destacada em `releases/` e indique o caminho em `release.signatureFile`.
3. Anexe ao PR a licença, uma captura de tela, o link da versão, os estilos e os locais de uso. Explique o acesso a arquivos, rede e processos. **Até a prévia executa QML no processo do shell.** Após revisão e publicação do catálogo assinado, atualize **Configurações → Aplicativos e serviços → Plugins**. Nas atualizações, preserve o ID e a chave e envie o novo manifesto.
