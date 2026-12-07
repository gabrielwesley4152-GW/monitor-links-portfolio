# Monitor de Links das Unidades

Monitoramento dos links de internet e VPN de empresas com várias filiais: **ping a cada 15 segundos**, status de cada operadora lido direto dos firewalls **Cisco Meraki**, painel no **Grafana**, alertas por e-mail separados por unidade e **relatório mensal** de disponibilidade.

> Este projeto foi desenvolvido para uso real em uma empresa com quatro unidades em estados diferentes. Nesta versão pública, as unidades viraram U1 a U4, e domínios, IPs, seriais dos equipamentos e nomes das operadoras foram trocados por exemplos, e chaves e senhas não fazem parte do repositório.

![Diagrama: arquitetura do Monitor de Links](docs/diagrama.svg)

## O problema

Quando a internet de uma filial caía, a TI ficava sabendo pelo telefone. Não havia histórico para cobrar a operadora pelo SLA, e com dois links por unidade não dava para saber qual tinha caído: o firewall faz failover sozinho, e o ping continua respondendo pelo link reserva.

## O que o sistema faz

- **Ping via VPN** em cada unidade (blackbox_exporter) a cada 15 s, com 180 dias de histórico no Prometheus.
- **Coletor Meraki** em Python (`scripts/meraki_exporter.py`): pela API, lê status, perda, latência e consumo de **cada WAN** de cada MX, em mais de uma organização.
- **Dashboard gerado por código** (`scripts/gerar_dashboard.py`): o JSON do Grafana nunca é editado à mão, então o painel é reproduzível e versionável.
- **Alarmes**: link fora, perda de pacotes, latência alta e API sem responder, com limites por unidade (`config/limites.yml`).
- **E-mails por unidade**: cada filial tem sua lista de destinatários, com template HTML próprio.
- **Relatório mensal** de disponibilidade por link (`scripts/relatorio_mensal.py`), agendado no Windows.
- **Identidade visual** aplicada ao Grafana (logo, fundo do login, favicon) por script, para poder reaplicar após atualizar.

## Arquitetura

```
blackbox_exporter (ping) ─┐
                          ├─> Prometheus (180 dias) ─> Grafana :3000 ─> navegadores / TV do NOC
meraki_exporter.py (API) ─┘                                └─> alertas por e-mail por unidade
```

Roda em Windows **sem Docker** (scripts PowerShell baixam e sobem os serviços) e já tem checklist de migração para um servidor Ubuntu.

## Segurança

- A chave da API Meraki **não fica no código**: fica num arquivo com ACL restrita (ou `chmod 600` no Linux). O coletor **se recusa a subir** se o arquivo estiver legível por outros usuários ou se o conteúdo não tiver o formato de uma chave Meraki.
- O coletor avisa se a chave tiver acesso de escrita: o recomendado é uma conta de serviço **somente leitura**.
- `scripts/auditar-chave.ps1` procura cópias da chave esquecidas fora do lugar certo.
- Grafana sem acesso anônimo, com política de senha forte, bloqueio após tentativas erradas e rotação de token.
- As senhas são digitadas de forma oculta nos scripts e nunca gravadas em texto (a do SMTP é injetada por variável de ambiente).
- Modo **mock** (`MERAKI_MOCK=1`) para testar o coletor sem chave nenhuma.

## Stack

Prometheus · blackbox_exporter · Grafana · Python 3 · PowerShell · API Cisco Meraki · SMTP

## Como rodar

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1   # baixa Prometheus, Grafana e blackbox para bin\
powershell -ExecutionPolicy Bypass -File .\definir-chave-meraki.ps1
copy provisioning\alerting\contatos.yml.exemplo provisioning\alerting\contatos.yml
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
```

Depois, ajuste os IPs em `config/alvos.yml` e os equipamentos em `config/meraki.json`. O passo a passo completo (usuários, e-mail, relatório, migração para Ubuntu) está no [LEIA-ME.md](LEIA-ME.md).

---

Quer um sistema parecido para a sua empresa? Fale comigo pelo **[WhatsApp (82) 99602-1569](https://wa.me/5582996021569)** ou por **[e-mail](mailto:gabrielwesley4152@gmail.com)**: me conte o problema e eu digo como resolveria.

Desenvolvido por **Gabriel Wesley**: sistemas sob medida, automação e monitoramento. Veja outros projetos no [meu perfil](https://github.com/gabrielwesley4152-GW).
