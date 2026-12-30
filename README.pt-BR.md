# NextKde appCatalog

[English](README.md) · [简体中文](README.zh-CN.md) · **Português (Brasil)**

**[Enviar um widget](widgets/README.pt-BR.md)** · [Enviar um aplicativo Flatpak](#publicar-um-aplicativo) · [Publicar os catálogos](MAINTAINING.pt-BR.md)

Publique o pacote em seu GitHub Release e envie um PR com a versão e o manifesto original. Após a revisão e a publicação dos catálogos assinados, o pacote aparece nas Configurações.

## Publicar um aplicativo

1. Prepare um bundle Flatpak com ID estável seguindo o [guia de runtime Qt](docs/QtRuntime.pt-BR.md).
2. Publique um GitHub Release estável `vX.Y.Z`, sem rascunho ou pré-lançamento, com pacote e [manifest JSON](RELEASE-CONTRACT.pt-BR.md). SHA-256 é obrigatório; assinatura do desenvolvedor é opcional.
3. Envie um PR com `apps/<appId>.json`, usando o [exemplo completo](README.md#submit-an-application) e as [regras de localização](docs/Localization.pt-BR.md).
4. Após revisão e publicação do catálogo assinado, o cliente encontra o aplicativo sem recompilar Settings.

Cada nova versão exige um PR com a versão aprovada e seu manifest exato; o cliente compara o catálogo com as versões locais sem consultar cada repositório. Remover uma entrada ou marcar `withdrawn` bloqueia instalações/atualizações; `revoked` revoga a confiança. Isso não apaga aplicativos instalados nem dados pessoais. Use o nome canônico do repositório GitHub. Use `apps/` para Flatpaks e `widgets/` para widgets QML.

## Segurança e manutenção

A assinatura do catálogo e o SHA-256 do pacote são obrigatórios. O campo opcional `publisher` contém a impressão digital completa da chave principal e a chave pública binária em Base64. Quando configurado, o cliente exige a assinatura do manifest e do commit Flatpak, sem alternativa sem assinatura se falharem.

A assinatura do catálogo protege o hash aprovado; substituir pacote e manifest no repositório do aplicativo não altera esse hash. A confiança depende da revisão e da chave do mantenedor do catálogo. Assinaturas e hashes não garantem que o aplicativo seja inofensivo.

A assinatura manual pode manter a chave fora do GitHub. Para usar o workflow, os mantenedores configuram o ambiente `catalog-release`, o secret `CATALOG_SIGNING_PRIVATE_KEY` e, se necessário, `CATALOG_SIGNING_PASSPHRASE`. A chave deve corresponder à chave pública fixada pelo cliente. Quando o conteúdo do catálogo mudar em `main`, aprove **Publish catalog**. A numeração é automática. Para renovar antes de 30 dias sem alterações, execute o workflow manualmente. Nunca publique chaves privadas ou reutilize sequências. Veja [Manutenção](MAINTAINING.pt-BR.md).

## Catálogos de terceiros

Use seu próprio repositório GitHub, chave e `sourceId`; adapte o workflow e publique `catalog.json`, `widgets.json` e as duas assinaturas `.sig` num Release estável. Nas configurações de origens, o usuário informa ID, `owner/repository`, arquivo público binário `.gpg` e impressão digital completa, aceitando explicitamente a confiança. Obtenha a impressão digital por um canal confiável independente. IDs de apps em conflito não podem ser sobrescritos silenciosamente. Remover uma origem preserva o gerenciamento dos apps instalados.

O agente verifica atualizações e avisa, mas não instala automaticamente. Consulte a [arquitetura no NextKde](https://github.com/NextKde/NextKde/blob/main/docs/app-store/SignedCatalog.md).

Antes da submissão, use o [modo de teste e a seleção de Releases](docs/DeveloperTesting.pt-BR.md). O ID original é mantido; para restaurar a versão normal, desinstale e reinstale manualmente.

Veja [versões aprovadas e ícones](docs/PinnedReleases.pt-BR.md). Schema 2 exige Settings compatível.
