# Monitor de Links das Unidades

Ping a cada 15 s nos links das 4 unidades, dashboard no Grafana e alertas de **link fora**, **perda de pacotes** e **latencia alta**.
Roda neste PC Windows, sem Docker. Os outros PCs e o Raspberry so abrem o dashboard no navegador.

```
blackbox_exporter (ping)  ->  Prometheus (historico 180 dias)  ->  Grafana :3000  ->  navegadores da rede / Raspberry
```

## Primeira vez
Abra o PowerShell **como Administrador** nesta pasta e rode:

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1     # baixa os 3 programas para bin\ (~250 MB)
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1      # sobe tudo em segundo plano
```

Depois abra http://localhost:3000. O dashboard "Links das Unidades" e a pagina inicial.

## Configurar as unidades
Edite `config\alvos.yml` e troque os IPs de exemplo pelos IPs reais. Nao precisa reiniciar nada: o Prometheus le o arquivo de novo em ate 30 s.

## Links das operadoras pelo Meraki (U1: OperadoraA e OperadoraB)
O ping deste PC nao separa os links: o MX manda tudo pelo link principal, entao ate o gateway da OperadoraA responde passando pela OperadoraB.
Por isso o status, a perda e a latencia de **cada WAN** vem do proprio Meraki: o MX pinga o 8.8.8.8 por cada link, e o coletor `scripts\meraki_exporter.py` le esses dados pela API.

- **Chave da API:** `config\meraki_api_key.txt`. Sem ela, o coletor nao sobe. Veja abaixo como criar a chave com seguranca.
- **Equipamentos e nomes dos links:** `config\meraki.json`. Para adicionar outra unidade, inclua o serial do MX e os nomes de cada WAN.
- **Alarmes:** `UplinkFora` (WAN failed ou not connected por 2 min), `UplinkPerda` (> 10% por 5 min), `UplinkLatencia` (> 150 ms por 5 min) e `MerakiSemDados` (API sem responder por 10 min). Ficam em `config\alarmes.yml`.
- **Teste sem chave:** `set MERAKI_MOCK=1` e depois `python scripts\meraki_exporter.py --uma-vez`.

Observacao: o alvo de ping "U1" (192.168.1.254) e o proprio MX desta rede, entao ele mede so a rede local. A internet da U1 e medida pelo Meraki.

### Chave da API: procedimento seguro
1. No Meraki, **Organization -> Administrators -> Add admin**: crie uma **conta de servico** (ex.: `monitor@empresa.com.br`) com **Organization access: Read-only**. Nunca use a conta de uma pessoa nem uma conta com acesso total.
2. Entre com essa conta, va em **My profile -> API access -> Generate new API key** e copie a chave (ela aparece uma vez so).
3. Cole a chave **direto** em `config\meraki_api_key.txt`. Nao mande a chave por chat, e-mail ou print.
4. Rode `parar.ps1` e `iniciar.ps1`.

O que o monitor faz para proteger a chave:
- o arquivo da chave (e o `smtp_senha.txt`) so pode ser lido pelo seu usuario, pelo SYSTEM e por administradores; no Ubuntu, o coletor recusa um arquivo sem `chmod 600`;
- o coletor so faz **leitura** (GET), so fala com `api.meraki.com` por HTTPS e nunca escreve a chave em log ou mensagem de erro;
- a cada hora, o coletor confere a permissao da conta. Se ela puder alterar a rede, dispara o alarme **"Chave pode ALTERAR a rede"**;
- quando a chave passa de **180 dias**, dispara o alarme **"Chave antiga"**: gere uma nova, cole no arquivo e revogue a antiga em **My profile -> API access -> Revoke**.

**Se suspeitar de vazamento:** revogue a chave na hora (My profile -> API access) e gere outra. Tudo o que foi feito pela API aparece em **Organization -> Change log**.

## Mostrar em outros PCs
1. Libere a porta 3000 no firewall deste PC. Rode uma vez, como Administrador:
   ```powershell
   New-NetFirewallRule -DisplayName "Grafana Monitor Links" -Direction Inbound -Protocol TCP -LocalPort 3000 -Action Allow -Profile Domain,Private
   ```
2. Nos outros PCs, abra `http://IP-DESTE-PC:3000` e entre com usuario e senha.

## Migracao para o servidor Ubuntu (checklist para o instalador)
Vai como esta, sem mudar nada:
- `config\` inteiro: alvos, limites, alarmes, `meraki.json`, `grafana.ini` e `prometheus.yml`;
- `provisioning\`: painel, regras e listas de e-mail;
- os scripts Python: `scripts\meraki_exporter.py`, `relatorio_mensal.py` e `gerar_dashboard.py`;
- o historico, opcional: copiar `data\prometheus` e `data\grafana\grafana.db` (usuarios e senhas).

Precisa adaptar:
- [ ] Prometheus, blackbox, Grafana e o coletor Meraki como **servicos systemd** (no lugar do `iniciar.ps1` e das tarefas agendadas).
- [ ] O relatorio mensal como **timer do systemd** (no lugar do `agendar-relatorio.ps1`).
- [ ] O `meraki_api_key.txt` e o `smtp_senha.txt` com **dono = usuario do servico e `chmod 600`**. O coletor recusa a chave se o arquivo estiver aberto para outros.
- [ ] O **link do painel nos e-mails** (`provisioning\alerting\contatos.yml`, hoje `pc-monitor.empresa.local`) trocado pelo nome do servidor.
- [ ] O alvo **"Monitor - Rede local"** (`config\alvos.yml`) trocado pelo gateway da rede do servidor.
- [ ] **Limite de perda** de volta para 10% em `config\alarmes.yml`: com o servidor cabeado, nao ha mais a perda do Wi-Fi.
- [ ] **HTTPS** com nginx na frente do Grafana e `cookie_secure = true` no `grafana.ini`.
- [ ] Identidade visual reaplicada: versao Linux do `personalizar-visual.ps1`, com os arquivos em `/usr/share/grafana/public`.
- [ ] Porta 3000 (ou 443 com nginx) liberada no firewall do Ubuntu (`ufw`).
- [ ] **Desligar o monitor deste PC** depois que o servidor estiver no ar, para nao chegar e-mail em dobro.

## Identidade visual
O sistema aparece como **"Monitor de Links"**: logo de pulso azul, titulo e subtitulo no login, fundo escuro, nome na aba e no menu, sem rodape nem menus do Grafana.
- Os desenhos estao em `branding\` e sao aplicados por `personalizar-visual.ps1`, que guarda os originais em `bin\grafana\_original`.
- **Depois de atualizar o Grafana, rode o `personalizar-visual.ps1` de novo**, porque a atualizacao traz o visual original de volta.
- Para voltar ao visual original: `personalizar-visual.ps1 -Desfazer`.
- Quem ja tinha aberto o sistema antes pode precisar recarregar com **Ctrl+F5**, porque o navegador guarda os arquivos antigos.

## Login e usuarios
O acesso exige login. As protecoes ativas sao:
- nao existe acesso anonimo nem cadastro aberto;
- senha forte obrigatoria (12+ caracteres, com maiuscula, minuscula, numero e simbolo);
- bloqueio temporario apos varias senhas erradas;
- a sessao expira apos 8 h sem uso.

| Tarefa | Como fazer |
|---|---|
| Trocar a senha do admin | `powershell -ExecutionPolicy Bypass -File .\trocar-senha-admin.ps1` |
| Criar usuario | `powershell -ExecutionPolicy Bypass -File .\criar-usuario.ps1` |
| Remover ou desativar usuario | Grafana -> Administracao -> Usuarios (logado como admin) |

Perfis: **Viewer** so ve o dashboard (use para a maioria), **Editor** edita paineis e alertas, **Admin** gerencia tudo.
As senhas sao digitadas de forma oculta nos scripts e nao ficam salvas em nenhum arquivo.

No Ubuntu, coloque o Grafana atras de um nginx com HTTPS e mude `cookie_secure = true` no `grafana.ini`.

> De preferencia, fixe o IP deste PC (reserva no DHCP) ou use o nome do PC na URL. Se o IP mudar, os links param de funcionar.

## Alertas por e-mail
- **Um e-mail por unidade**, juntando os alarmes dela. Se o alarme continuar ativo, chega um lembrete a cada 12 h. O "normalizado" so e enviado depois de 5 min estavel, para nao gerar e-mails repetidos quando o link oscila.
- Depois de mudar limites ou alarmes, rode `recarregar-regras.ps1`. **Evite reiniciar o Prometheus ou o Grafana sem necessidade**, porque cada reinicio pode gerar um "normalizado" seguido de um "alarme".
- Para manutencao, crie um silencio em Alertas -> Silences, para nao mandar e-mail durante os reinicios.
- **Se o proprio monitor ficar sem rede** (o gateway local nao responde ou todas as unidades param ao mesmo tempo), os alarmes das unidades sao suspensos e chega **um unico aviso "Monitor sem rede"**, so para a lista Geral. Os alarmes voltam a valer 10 min depois que a rede volta.
- O coletor do Meraki guarda a ultima leitura boa por 15 min, entao oscilacoes da internet deste PC nao geram "normalizado" falso.
- Teste das regras de alarme (simula queda deste PC e queda de uma unidade): `bin\prometheus\promtool.exe test rules scripts\teste-alarmes.yml`.
- Envia de `suporte@empresa.com.br` (servidor `smtp.seuprovedor.com.br:465`), configurado em `config\grafana.ini`.
- A senha fica em `config\smtp_senha.txt`, e o `iniciar.ps1` le esse arquivo. Depois de trocar a senha, rode `parar.ps1` e `iniciar.ps1`.
- Para mudar quem recebe, edite `addresses` em `provisioning\alerting\contatos.yml` (separe varios e-mails com `;`) e reinicie.
- O assunto vem como `[ALARME] U3 - Link FORA`. Quando o link volta, chega outro e-mail com `[NORMALIZADO]`. Se o alarme continuar ativo, o e-mail e repetido a cada 4 h.

| Alerta | Dispara quando |
|---|---|
| Link FORA | o link fica sem nenhuma resposta por 1 min |
| Perda de pacotes | a perda passa de 20% na janela de 5 min, por 2 min seguidos (no Ubuntu cabeado, baixar para 10%) |
| Latencia alta | a media passa do limite da unidade (`config\limites.yml`) por 2 min seguidos |

Os limites ficam **num lugar so**: `config\alarmes.yml`, e a latencia por unidade em `config\limites.yml`.
O Prometheus decide quando ha alarme, e o Grafana (`provisioning\alerting\regras.yml`) so le esses alarmes e manda o e-mail.

## Relatorio mensal (SLA)
Todo dia 1, as 07:00, chega por e-mail o relatorio do mes anterior com, por unidade:
- disponibilidade, tempo fora do ar e numero de quedas;
- perda media, latencia media e p95;
- a lista de cada queda, com inicio, fim e duracao.

Ele serve como prova para cobrar a operadora.

| Tarefa | Como fazer |
|---|---|
| Agendar | `powershell -ExecutionPolicy Bypass -File .\agendar-relatorio.ps1` (uma vez) |
| Gerar na hora, sem enviar | `python scripts\relatorio_mensal.py --mes 2026-11 --sem-email --arquivo relatorio.html` |
| Enviar para outras pessoas | `--para "a@empresa.com.br;b@empresa.com.br"`, ou altere `DESTINATARIOS_PADRAO` no script |

## Subir sozinho
- **Ja configurado:** a tarefa `MonitorLinks-Login` sobe o monitor 30 s depois do login no Windows. Para recriar: `iniciar-no-login.ps1`.
- **Para subir mesmo sem login** (por exemplo, depois de uma queda de energia), rode como Administrador:
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\iniciar-com-windows.ps1
  ```
- Para ligar na mao, use o `iniciar.ps1`. Se o monitor ja estiver rodando, ele nao duplica nada.

## Parar
```powershell
powershell -ExecutionPolicy Bypass -File .\parar.ps1
```

## Importante
- **Este PC precisa ficar ligado.** Se ele desligar ou suspender, o monitoramento para e nenhum alerta e enviado. Desative a suspensao em Energia.
- O PC esta no **Wi-Fi**. Uma oscilacao no Wi-Fi pode aparecer como perda de pacotes em todos os links ao mesmo tempo. Se possivel, ligue o PC no cabo.
- Os logs ficam em `data\logs\`.
