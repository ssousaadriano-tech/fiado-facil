# Meu Comércio: Fiado e Vendas

**Precificação, orçamento, controle de fiado e vendas. Grátis até 50 clientes.**

> O Fiado Livre agora é **Meu Comércio** (desde a versão 1.16.1).

Aplicativo de controle de fiado e gestão financeira para comerciantes:
clientes, compras com data e vencimento, cobrança pelo WhatsApp com Pix,
extrato/recibo, alertas de vencimento, vendas do dia, orçamentos em
texto no WhatsApp e PDF profissional com logo da empresa, lista de
produtos com preços para enviar no WhatsApp ao contato escolhido, precificação
e backup dos dados. Grátis até 50 clientes, sem login e sem propaganda
no básico — os dados ficam no aparelho.

> O app nasceu como "Fiado Fácil", foi **Fiado Livre** da 1.1.0 à
> 1.16.0 e passou a se chamar **Meu Comércio** na 1.16.1, por escolha
> do Adriano.
> O repositório, o package name (`com.fiadofacil.fiado_facil`) e a release
> `fiado-facil-latest` mantêm os nomes antigos de propósito, para preservar
> a atualização por cima e os dados dos usuários.

## Assinatura e atualização do app

O Android só instala uma nova versão por cima da anterior se o APK tiver a
**mesma assinatura** e um `versionCode` maior. Por isso o build de release é
assinado com uma keystore estável guardada nos GitHub Secrets do repositório
(sem isso, o Flutter usa uma chave de debug nova a cada execução do GitHub
Actions e a atualização dentro do app é recusada).

### Configuração única da keystore

1. Gere a keystore uma única vez, no seu computador (precisa do JDK/keytool):

   ```bash
   keytool -genkeypair -v -keystore upload-keystore.jks -keyalg RSA \
     -keysize 2048 -validity 10000 -alias fiadofacil
   ```

   Guarde o arquivo `upload-keystore.jks` e as senhas em local seguro
   (backup fora do computador). **Se perder a keystore ou as senhas, nunca
   mais será possível atualizar o app instalado** — só desinstalando e
   reinstalando, o que apaga os dados locais. Nunca commite a keystore.

2. Converta a keystore para base64:

   ```bash
   # Linux/macOS
   base64 -w0 upload-keystore.jks
   # Windows (PowerShell)
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("upload-keystore.jks"))
   ```

3. No GitHub, em **Settings → Secrets and variables → Actions**, crie:

   | Secret | Valor |
   | --- | --- |
   | `ANDROID_KEYSTORE_BASE64` | saída do passo 2 |
   | `ANDROID_KEYSTORE_PASSWORD` | senha da keystore |
   | `ANDROID_KEY_ALIAS` | `fiadofacil` |
   | `ANDROID_KEY_PASSWORD` | senha da chave |

   Sem esses secrets o workflow falha de propósito, em vez de publicar um
   APK assinado com chave de debug.

4. **Primeira instalação com a nova assinatura:** como as versões anteriores
   foram assinadas com chave de debug, o Android não aceita instalar a nova
   por cima. É preciso desinstalar a versão antiga uma única vez e instalar
   o APK novo. Atenção: desinstalar apaga os dados locais do app
   (clientes/fiados salvos no aparelho), então anote/exporte o que for
   importante antes. Daí em diante, as atualizações dentro do app funcionam
   normalmente, sem perder dados.

### Publicando uma nova versão

A cada versão, suba **os dois** lugares juntos (o workflow confere e falha
se divergirem):

- `version: X.Y.Z+N` em `scripts/apply_customer_improvements.py`
  (e o `applicationVersion` logo abaixo);
- `"version": "X.Y.Z"` e `"build": N` em `update.json`.

O app compara `update.json` com a versão instalada e só mostra o aviso de
atualização se a versão publicada for maior.
