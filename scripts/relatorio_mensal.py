#!/usr/bin/env python3
"""
Relatorio mensal de disponibilidade dos links (SLA), enviado por e-mail.

Le os dados do Prometheus e gera, por unidade:
  disponibilidade, tempo fora do ar, quantidade de quedas, perda media,
  latencia media e p95, e a lista de cada queda com inicio, fim e duracao.

Uso:
  python relatorio_mensal.py                 # mes anterior, envia e-mail
  python relatorio_mensal.py --mes 2026-11   # mes especifico
  python relatorio_mensal.py --arquivo r.html --sem-email   # so gera o HTML
  python relatorio_mensal.py --para a@x.com;b@x.com

So usa a biblioteca padrao do Python (roda igual no Windows e no Ubuntu).
"""
import argparse
import calendar
import datetime as dt
import html
import json
import smtplib
import ssl
import sys
import urllib.parse
import urllib.request
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROMETHEUS = "http://127.0.0.1:9090"

# Mesmo servidor/conta dos alertas (config/grafana.ini). Senha em config/smtp_senha.txt
SMTP_HOST = "smtp.seuprovedor.com.br"
SMTP_PORTA = 465
SMTP_USUARIO = "suporte@empresa.com.br"
REMETENTE = ("Monitor de Links", "suporte@empresa.com.br")
DESTINATARIOS_PADRAO = "suporte@empresa.com.br"

NOMES = {"U1": "Unidade 1", "U2": "Unidade 2", "U3": "Unidade 3", "U4": "Unidade 4"}
FUSO = dt.timezone(dt.timedelta(hours=-3))  # horario de Brasilia


# ---------------------------------------------------------------- Prometheus
def prom(caminho, **params):
    url = f"{PROMETHEUS}/api/v1/{caminho}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=120) as r:
        dados = json.load(r)
    if dados.get("status") != "success":
        raise RuntimeError(f"Prometheus: {dados}")
    return dados["data"]["result"]


def por_unidade(expr, quando):
    """Consulta instantanea; devolve {unidade: valor float}."""
    return {s["metric"].get("unidade", "?"): float(s["value"][1])
            for s in prom("query", query=expr, time=quando.timestamp())}


def quedas(unidade, inicio, fim):
    """Lista de quedas (minutos sem nenhuma resposta), consultando dia a dia."""
    expr = f'max_over_time(probe_success{{job="links",unidade="{unidade}"}}[1m])'
    eventos, aberto, dia = [], None, inicio
    while dia < fim:
        ate = min(dia + dt.timedelta(days=1), fim)
        for s in prom("query_range", query=expr, start=dia.timestamp(), end=ate.timestamp(), step="60"):
            for ts, v in s["values"]:
                t = dt.datetime.fromtimestamp(float(ts), FUSO)
                if float(v) < 1 and aberto is None:
                    aberto = t
                elif float(v) >= 1 and aberto is not None:
                    eventos.append((aberto, t))
                    aberto = None
        dia = ate
    if aberto is not None:
        eventos.append((aberto, None))
    return eventos


# ---------------------------------------------------------------- Formatacao
def duracao(seg):
    seg = int(round(seg))
    if seg <= 0:
        return "0 min"
    d, seg = divmod(seg, 86400)
    h, seg = divmod(seg, 3600)
    m = seg // 60
    partes = ([f"{d} d"] if d else []) + ([f"{h} h"] if h else []) + ([f"{m} min"] if m or not (d or h) else [])
    return " ".join(partes)


def num(v, casas=0, sufixo=""):
    if v is None:
        return "-"
    s = f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s}{sufixo}"


# ---------------------------------------------------------------- Relatorio
def montar(ano, mes):
    inicio = dt.datetime(ano, mes, 1, tzinfo=FUSO)
    fim_mes = inicio.replace(day=calendar.monthrange(ano, mes)[1]) + dt.timedelta(days=1)
    agora = dt.datetime.now(FUSO)
    fim = min(fim_mes, agora)
    parcial = fim < fim_mes
    seg = int((fim - inicio).total_seconds())
    R = f"{seg}s"

    unidades = sorted(por_unidade(f'max by(unidade) (max_over_time(probe_success{{job="links"}}[{R}]))', fim))
    disp = por_unidade(f'avg by(unidade) (avg_over_time(max_over_time(probe_success{{job="links"}}[1m])[{R}:1m])) * 100', fim)
    fora = por_unidade(f'sum by(unidade) (sum_over_time((1 - max_over_time(probe_success{{job="links"}}[1m]))[{R}:1m])) * 60', fim)
    perda = por_unidade(f'avg by(unidade) ((1 - avg_over_time(probe_success{{job="links"}}[{R}])) * 100)', fim)
    lat = por_unidade(f'avg by(unidade) (avg_over_time((probe_icmp_duration_seconds{{job="links",phase="rtt"}} and on(instance) probe_success == 1)[{R}:15s])) * 1000', fim)
    p95 = por_unidade(f'max by(unidade) (quantile_over_time(0.95, (probe_icmp_duration_seconds{{job="links",phase="rtt"}} and on(instance) probe_success == 1)[{R}:15s])) * 1000', fim)
    cobertura = por_unidade(f'count by(unidade) (count_over_time(probe_success{{job="links"}}[{R}]))', fim)
    amostras = por_unidade(f'sum by(unidade) (count_over_time(probe_success{{job="links"}}[{R}]))', fim)

    linhas, todas_quedas = [], []
    for u in unidades:
        q = quedas(u, inicio, fim)
        todas_quedas += [(u, a, b) for a, b in q]
        cob = min(100.0, amostras.get(u, 0) * 15 / seg * 100) if seg else 0
        linhas.append({
            "u": u, "disp": disp.get(u), "fora": fora.get(u, 0), "quedas": len(q),
            "perda": perda.get(u), "lat": lat.get(u), "p95": p95.get(u), "cob": cob,
        })
    todas_quedas.sort(key=lambda x: x[1], reverse=True)
    return {"inicio": inicio, "fim": fim, "parcial": parcial, "linhas": linhas, "quedas": todas_quedas, "gerado": agora}


MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def html_relatorio(d):
    i, f = d["inicio"], d["fim"]
    titulo = f"Links das unidades - {MESES[i.month - 1]} de {i.year}"
    periodo = f"{i:%d/%m/%Y} a {(f - dt.timedelta(seconds=1)):%d/%m/%Y %H:%M}"
    if d["parcial"]:
        periodo += " (mes em andamento)"

    pior = min((l for l in d["linhas"] if l["disp"] is not None), key=lambda l: l["disp"], default=None)
    if pior and pior["disp"] < 99.9:
        achado = (f"{pior['u']} teve a menor disponibilidade: {num(pior['disp'], 2, '%')}, "
                  f"com {duracao(pior['fora'])} fora do ar em {pior['quedas']} queda(s).")
    else:
        achado = "Todos os links ficaram acima de 99,9% de disponibilidade."

    td = 'style="padding:8px 12px;border-bottom:1px solid #e8e8e8;text-align:right;font-variant-numeric:tabular-nums"'
    tdl = 'style="padding:8px 12px;border-bottom:1px solid #e8e8e8;text-align:left"'
    th = 'style="padding:8px 12px;border-bottom:1px solid #d1d5db;text-align:right;font-weight:400;color:#5f6368;font-size:12px"'
    thl = th.replace("text-align:right", "text-align:left")

    def cor_disp(v):
        return "#c4242a" if v is not None and v < 99 else ("#92400e" if v is not None and v < 99.9 else "#111")

    corpo = "".join(
        f"<tr><td {tdl}><b>{l['u']}</b> <span style='color:#5f6368'>{NOMES.get(l['u'], '')}</span></td>"
        f"<td {td}><span style='color:{cor_disp(l['disp'])}'>{num(l['disp'], 2, '%')}</span></td>"
        f"<td {td}>{duracao(l['fora'])}</td>"
        f"<td {td}>{l['quedas']}</td>"
        f"<td {td}>{num(l['perda'], 1, '%')}</td>"
        f"<td {td}>{num(l['lat'], 0, ' ms')}</td>"
        f"<td {td}>{num(l['p95'], 0, ' ms')}</td>"
        f"<td {td}><span style='color:#5f6368'>{num(l['cob'], 1, '%')}</span></td></tr>"
        for l in d["linhas"])

    if d["quedas"]:
        lista = "".join(
            f"<tr><td {tdl}>{u}</td><td {td}>{a:%d/%m %H:%M}</td>"
            f"<td {td}>{(b.strftime('%d/%m %H:%M') if b else 'em andamento')}</td>"
            f"<td {td}>{duracao(((b or d['fim']) - a).total_seconds())}</td></tr>"
            for u, a, b in d["quedas"][:100])
        quedas_html = (f"<table style='border-collapse:collapse;width:100%;font-size:14px'>"
                       f"<tr><th {thl}>Unidade</th><th {th}>Inicio</th><th {th}>Fim</th><th {th}>Duracao</th></tr>{lista}</table>")
        if len(d["quedas"]) > 100:
            quedas_html += f"<p style='color:#5f6368;font-size:12px'>Mostrando as 100 mais recentes de {len(d['quedas'])}.</p>"
    else:
        quedas_html = "<p style='color:#5f6368'>Nenhuma queda registrada no periodo.</p>"

    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>{html.escape(titulo)}</title></head>
<body style="margin:0;background:#f9fafb;font-family:Segoe UI,Arial,sans-serif;color:#111">
<div style="max-width:880px;margin:0 auto;padding:32px 24px;background:#fff">
<h1 style="font-size:24px;margin:0 0 4px">{html.escape(titulo)}</h1>
<p style="margin:0 0 4px;color:#5f6368;font-size:14px">{periodo}</p>
<p style="margin:16px 0 24px;font-size:16px">{html.escape(achado)}</p>
<table style="border-collapse:collapse;width:100%;font-size:14px">
<tr><th {thl}>Unidade</th><th {th}>Disponibilidade</th><th {th}>Tempo fora</th><th {th}>Quedas</th>
<th {th}>Perda media</th><th {th}>Latencia media</th><th {th}>Latencia p95</th><th {th}>Cobertura</th></tr>
{corpo}</table>
<p style="color:#5f6368;font-size:12px;margin:8px 0 32px">Disponibilidade: % dos minutos monitorados em que o link respondeu a pelo menos um ping.
Queda: minuto(s) seguidos sem nenhuma resposta. Cobertura: % do periodo em que o monitor estava coletando.</p>
<h2 style="font-size:16px;margin:0 0 8px">Quedas no periodo</h2>
{quedas_html}
<p style="color:#5f6368;font-size:12px;margin-top:32px">Gerado em {d['gerado']:%d/%m/%Y %H:%M} pelo Monitor de Links.</p>
</div></body></html>"""


def enviar(corpo_html, assunto, para):
    senha_arq = RAIZ / "config" / "smtp_senha.txt"
    senha = senha_arq.read_text(encoding="utf-8").strip()
    msg = MIMEText(corpo_html, "html", "utf-8")
    msg["Subject"] = assunto
    msg["From"] = formataddr(REMETENTE)
    destinos = [p.strip() for p in para.replace(",", ";").split(";") if p.strip()]
    msg["To"] = ", ".join(destinos)
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORTA, context=ssl.create_default_context(), timeout=60) as s:
        s.login(SMTP_USUARIO, senha)
        s.sendmail(REMETENTE[1], destinos, msg.as_string())


def main():
    ap = argparse.ArgumentParser(description="Relatorio mensal dos links")
    ap.add_argument("--mes", help="AAAA-MM (padrao: mes anterior)")
    ap.add_argument("--para", default=DESTINATARIOS_PADRAO, help="destinatarios separados por ;")
    ap.add_argument("--arquivo", help="tambem salva o HTML neste arquivo")
    ap.add_argument("--sem-email", action="store_true", help="nao envia, so gera")
    a = ap.parse_args()

    if a.mes:
        ano, mes = map(int, a.mes.split("-"))
    else:
        hoje = dt.datetime.now(FUSO).date().replace(day=1) - dt.timedelta(days=1)
        ano, mes = hoje.year, hoje.month

    dados = montar(ano, mes)
    corpo = html_relatorio(dados)
    if a.arquivo:
        Path(a.arquivo).write_text(corpo, encoding="utf-8")
        print(f"HTML salvo em {a.arquivo}")
    for l in dados["linhas"]:
        print(f"{l['u']}: disp {num(l['disp'], 2, '%')} | fora {duracao(l['fora'])} | quedas {l['quedas']} | "
              f"perda {num(l['perda'], 1, '%')} | lat {num(l['lat'], 0, ' ms')} | cobertura {num(l['cob'], 1, '%')}")
    if not a.sem_email:
        assunto = f"[Relatorio] Links das unidades - {MESES[mes - 1]}/{ano}"
        enviar(corpo, assunto, a.para)
        print(f"E-mail enviado para {a.para}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # mensagem clara no log da tarefa agendada
        print(f"ERRO: {e}", file=sys.stderr)
        sys.exit(1)
