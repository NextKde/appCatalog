# Manutenção e publicação

[English](MAINTAINING.md) · [简体中文](MAINTAINING.zh-CN.md)

**Publique os quatro arquivos no mesmo Release estável.** Gere os dois catálogos com a mesma sequência e validade, mesmo sem widgets. Assine e verifique cada um. Revise o código QML, o conteúdo, o tamanho e o SHA-256 do [pacote](widgets/README.pt-BR.md), incluindo acesso a arquivos, processos e rede.

- `catalog.json` + `catalog.json.sig`
- `widgets.json` + `widgets.json.sig`

PRs executam verificações estruturais em uma VM do GitHub, sem executar os aplicativos, baixar instaladores ou acessar segredos de assinatura. Isso não substitui revisão de segurança. Antes de aceitar, confira propriedade do repositório, conflitos de ID, anexos do Release, permissões Flatpak, runtimes/extensões, SHA-256 e chave opcional do desenvolvedor. Teste instalação e atualização em VM descartável. Traduções não devem alterar identidade ou confiança.

## Publicação manual ou por workflow

A chave privada pode permanecer na máquina de assinatura. Gere e valide o catálogo na VM, envie `catalog.json` e `widgets.json` à máquina de assinatura, assine com a chave autorizada e devolva JSON e assinatura à VM para verificação. Publique os quatro anexos num Release estável `catalog-N`, apontando para o commit revisado. Confira todo o histórico: N deve ser maior que qualquer sequência anterior. Não transfira o diretório privado do GPG.

Para usar **Publish catalog**, configure o ambiente `catalog-release` com revisores e restrição ao ramo main. Armazene a chave ASCII-armored em `CATALOG_SIGNING_PRIVATE_KEY` e a senha, se necessária, em `CATALOG_SIGNING_PASSPHRASE`. A chave deve corresponder a `catalog-public.gpg`, `catalog-fingerprint.txt` e à chave fixada no cliente. Alterações em entradas de apps ou widgets, manifestos, assinaturas ou ícones PNG em `main` solicitam automaticamente a aprovação de `catalog-release`. Para renovar, execute o workflow em `main` sem parâmetros. Após a aprovação, ele soma um ao maior número `catalog-N` entre releases e tags (começando em 1), gera os catálogos, assina, verifica e publica os quatro arquivos. Se `main` avançar, aprove a execução mais recente ou inicie outra em `main`.

O prazo padrão é 30 dias. Renove antes do vencimento mesmo sem mudanças. Catálogos vencidos não autorizam instalação ou atualização. Nunca reutilize sequências, altere o JSON após assinar, substitua um Release publicado ou apague o histórico para reiniciar a contagem. Correções exigem nova sequência. Confira a atualização no cliente da VM antes de anunciar disponibilidade.

## Origens de terceiros

Use suas próprias chaves e um ID único. Altere `--source-id nextkde` no workflow para o ID informado pelos usuários. Não reutilize o ID oficial. Configure seus próprios segredos ou assine manualmente e publique os quatro anexos com os nomes fixos num GitHub Release estável. Os usuários devem obter a impressão digital por um canal confiável independente e aceitar a origem explicitamente.

A rotação automática da chave raiz não está implementada. Uma chave substituta de terceiros requer novo ID e nova aceitação; mudanças na chave oficial exigem distribuição coordenada do cliente.

## Comandos na VM de desenvolvimento

```sh
python3 build_catalog.py --check
python3 -m unittest discover -s tests
python3 build_catalog.py --verify-native-releases --sequence 1
gpgv --keyring ./catalog-public.gpg dist/catalog.json.sig dist/catalog.json
gpgv --keyring ./catalog-public.gpg dist/widgets.json.sig dist/widgets.json
```

A sequência 1 é apenas um exemplo para catálogos novos. Não execute código de aplicativos não confiáveis na máquina de assinatura.

O catálogo schema 2 incorpora manifests aprovados e ícones imutáveis; veja [aprovação de versões](docs/PinnedReleases.pt-BR.md).
