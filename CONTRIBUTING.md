# Contributing · Como contribuir

Branch from `main`. Keep each pull request focused. Include the behavior before and after, test output and documentation changes in **English and Brazilian Portuguese**. Use invented offer IDs, rates and amounts. Do not attach live screenshots, process lists, log files, chat IDs or credentials. For security reports, follow [SECURITY.md](SECURITY.md).

Crie uma branch a partir da `main`. Descreva o comportamento anterior e o esperado, informe os testes e atualize os dois idiomas. Use apenas exemplos fictícios. Não envie capturas reais, listas de processos, logs, IDs ou credenciais. Relate falhas de segurança em [privado](SECURITY.md).

## Offline checks / Testes locais

Tests use the Python standard library and mocked Telegram calls. No wallet, token or daemon needed. A integração contínua também confere os scripts e os links locais.

```bash
python3 -B -m unittest discover -s tests -v
```

## Java helper / Coletor Java

Optional local smoke test with JDK 21 and installed Bisq 1 libraries. This runs outside the daemon and makes no API calls. Teste opcional com as bibliotecas locais da Bisq 1, sem acessar a carteira.

```bash
classes=$(mktemp -d)
libs='/opt/bisq-cli/lib/*:/opt/bisq-daemon/lib/*'
javac --release 21 -cp "$libs" -d "$classes" src/BisqOfferDetails.java tests/FeeFormulaSmoke.java
java -cp "$classes:$libs" FeeFormulaSmoke
```

Review `git diff --cached` before pushing. Check the commit email and use [GitHub noreply](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) for privacy. Revise o conteúdo e o e-mail do commit antes de publicar.
