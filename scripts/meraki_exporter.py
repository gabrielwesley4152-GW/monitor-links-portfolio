#!/usr/bin/env python3
"""
Coletor Meraki -> Prometheus.

Le pela API do Meraki Dashboard, para cada MX configurado em config/meraki.json:
  - o status de cada WAN (active, ready, failed, not connected);
  - a perda e a latencia que o proprio MX mede por cada WAN (ping ao 8.8.8.8, a cada minuto).
E publica em http://127.0.0.1:9822/metrics para o Prometheus.

A chave da API (somente leitura basta) fica em config/meraki_api_key.txt.
Teste sem chave: MERAKI_MOCK=1 python meraki_exporter.py --uma-vez
So usa a biblioteca padrao do Python.
"""
import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config" / "meraki.json"
CHAVE = RAIZ / "config" / "meraki_api_key.txt"
API = "https://api.meraki.com/api/v1"
INTERVALO = 60  # segundos entre leituras (o MX mede uma vez por minuto)

estado = {"texto": "# coletor iniciando\n", "lock": threading.Lock()}


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


# ------------------------------------------------------------------ Chave
# Regras de seguranca da chave:
#  - fica so em config/meraki_api_key.txt, com acesso restrito ao usuario do servico;
#  - nunca e impressa, registrada em log nem incluida em mensagem de erro;
#  - so trafega por HTTPS com certificado verificado, para api.meraki.com;
#  - o coletor so faz GET (leitura), mesmo que a chave permita mais;
#  - o coletor confere se a conta da chave e somente leitura e alarma se nao for.
def ler_chave():
    if os.name == "posix" and CHAVE.exists() and CHAVE.stat().st_mode & 0o077:
        raise RuntimeError("config/meraki_api_key.txt pode ser lido por outros usuarios: rode chmod 600 nele")
    chave = CHAVE.read_text(encoding="utf-8-sig").strip() if CHAVE.exists() else ""  # -sig: ignora o BOM do Bloco de Notas
    if not chave:
        raise RuntimeError("config/meraki_api_key.txt esta vazio")
    if len(chave) != 40 or any(c not in "0123456789abcdefABCDEF" for c in chave):
        raise RuntimeError("o conteudo de config/meraki_api_key.txt nao parece uma chave do Meraki (40 caracteres hexadecimais)")
    return chave


def idade_chave_dias():
    return (time.time() - CHAVE.stat().st_mtime) / 86400 if CHAVE.exists() else -1


# ------------------------------------------------------------------ API
def api(caminho, chave):
    if not API.startswith("https://api.meraki.com/"):
        raise RuntimeError("destino da API inesperado; a chave so pode ir para api.meraki.com")
    req = urllib.request.Request(API + caminho, method="GET", headers={
        "Authorization": f"Bearer {chave}", "Accept": "application/json",
        "User-Agent": "monitor-links-meraki-exporter"})
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:  # limite de requisicoes: espera o que a API pedir
                time.sleep(int(e.headers.get("Retry-After", "2")))
                continue
            # mensagem sem a chave: so o codigo e o caminho consultado
            motivo = {401: "chave invalida ou revogada", 403: "a conta da chave nao tem acesso a isto",
                      404: "nao encontrado (org_id ou serial errado?)"}.get(e.code, "erro da API")
            raise RuntimeError(f"Meraki respondeu {e.code} ({motivo}) em {caminho.split('?')[0]}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"sem conexao com api.meraki.com: {e.reason}") from None
    raise RuntimeError("API do Meraki recusou por excesso de requisicoes")


_permissoes = {}  # org -> {"valor", "quando"}


def somente_leitura(chamar, org):
    """1 = conta da chave e somente leitura nesta organizacao, 0 = pode alterar, -1 = nao deu para saber.
    Conferido a cada hora por organizacao (sao 2 consultas)."""
    _permissao = _permissoes.setdefault(org, {"valor": -1, "quando": 0.0})
    if time.time() - _permissao["quando"] < 3600:
        return _permissao["valor"]
    valor = -1
    try:
        eu = chamar("/administered/identities/me")
        email = (eu.get("email") or "").lower()
        for adm in chamar(f"/organizations/{org}/admins"):
            if (adm.get("email") or "").lower() == email:
                acesso = adm.get("orgAccess", "")
                if acesso == "read-only":
                    valor = 1
                elif acesso == "full":
                    valor = 0
                elif acesso == "none":  # acesso so a algumas redes: confere se todas sao leitura
                    redes = adm.get("networks") or []
                    valor = 1 if redes and all(n.get("access") == "read-only" for n in redes) else 0
    except Exception as e:  # sem resposta agora: mantem o ultimo resultado e tenta de novo na proxima coleta
        log(f"aviso: nao consegui conferir a permissao da chave: {e}")
        return _permissao["valor"]
    _permissao.update(valor=valor, quando=time.time())
    if valor == 0:
        log("ATENCAO: a chave do Meraki tem permissao de ALTERAR a rede. Gere uma chave numa conta somente leitura.")
    return valor


def mock(caminho):
    """Dados de exemplo (MERAKI_MOCK=1) para todas as WANs configuradas; nunca usados com chave real."""
    seriais = list(json.loads(CONFIG.read_text(encoding="utf-8"))["dispositivos"])
    if caminho == "/organizations":
        return [{"id": "123", "name": "Exemplo"}]
    if "/appliance/uplinks/usage/byNetwork" in caminho:
        return [{"networkId": f"N_{i}", "byUplink": [
            {"serial": s, "interface": w, "sent": 30_000_000 * (i + 1), "received": 150_000_000 * (i + 1) // (2 if w == "wan2" else 1)}
            for w in ("wan1", "wan2")]} for i, s in enumerate(seriais)]
    if caminho.startswith("/organizations/123/devices?"):
        return [{"serial": s, "url": f"https://n1.meraki.com/exemplo/{s}"} for s in seriais]
    if caminho == "/administered/identities/me":
        return {"email": "monitor@exemplo.com"}
    if caminho.endswith("/admins"):
        return [{"email": "monitor@exemplo.com", "orgAccess": os.environ.get("MERAKI_MOCK_ACESSO", "read-only")}]
    if "/appliance/uplink/statuses" in caminho:
        return [{"serial": s, "uplinks": [
            {"interface": "wan1", "status": "active", "publicIp": f"192.0.2.{i * 2 + 1}"},
            {"interface": "wan2", "status": "ready" if i % 2 else "active", "publicIp": f"192.0.2.{i * 2 + 2}"}]}
            for i, s in enumerate(seriais)]
    if "/uplinksLossAndLatency" in caminho:
        return [{"serial": s, "uplink": w, "ip": "8.8.8.8", "timeSeries": [
            {"ts": "t1", "lossPercent": 0.0, "latencyMs": 10.0 + 6 * i + (4 if w == "wan2" else 0)},
            {"ts": "t2", "lossPercent": 0.0, "latencyMs": 12.0 + 6 * i + (4 if w == "wan2" else 0)}]}
            for i, s in enumerate(seriais) for w in ("wan1", "wan2")]
    return []


# ------------------------------------------------------------------ Coleta
def esc(v):
    return str(v).replace("\\", "\\\\").replace('"', '\\"')


def coletar(cfg, chave, usar_mock):
    chamar = (lambda c: mock(c)) if usar_mock else (lambda c: api(c, chave))
    # org_id: vazio = todas as organizacoes que a chave enxerga; ou um id; ou uma lista de ids
    org_cfg = cfg.get("org_id") or ""
    if isinstance(org_cfg, list) and org_cfg:
        orgs = [str(o) for o in org_cfg]
    elif org_cfg:
        orgs = [str(org_cfg)]
    else:
        if "_orgs" not in cfg:  # descobre uma vez por execucao
            cfg["_orgs"] = [o["id"] for o in chamar("/organizations")]
        orgs = cfg["_orgs"]

    disp = cfg["dispositivos"]
    seriais = list(disp)
    filtro = "".join(f"&serials[]={s}" for s in seriais)
    status, perda_lat, uso, orgs_ok = [], [], [], []
    atualizar_urls = time.time() - cfg.get("_urls_quando", 0) > 1800  # endereco no Dashboard muda pouco
    cache = cfg.setdefault("_cache", {})  # ultima leitura boa de cada organizacao
    mais_antigo = time.time()
    for org in orgs:  # cada MX esta em uma das organizacoes; busca em todas e junta
        try:
            st = chamar(f"/organizations/{org}/appliance/uplink/statuses?perPage=1000{filtro}")
            pl = chamar(f"/organizations/{org}/devices/uplinksLossAndLatency?timespan=300")
            try:  # uso de banda de cada WAN nos ultimos 5 min (bytes enviados e recebidos)
                us = chamar(f"/organizations/{org}/appliance/uplinks/usage/byNetwork?timespan=300")
            except RuntimeError as e:
                log(f"aviso: uso de banda indisponivel na organizacao {org}: {e}")
                us = cache.get(org, {}).get("uso", [])
            cache[org] = {"quando": time.time(), "status": st, "perda_lat": pl, "uso": us}
        except RuntimeError as e:
            # internet deste PC oscilou: usa a ultima leitura boa por ate 15 min,
            # para nao apagar os dados e gerar "normalizado" falso
            c = cache.get(org)
            if c and time.time() - c["quando"] < 900:
                log(f"aviso: organizacao {org} sem resposta ({e}); usando leitura de {int(time.time() - c['quando'])} s atras")
            else:
                log(f"aviso: organizacao {org} ignorada nesta coleta: {e}")
                continue
        c = cache[org]
        status += c["status"]; perda_lat += c["perda_lat"]; uso += c["uso"]
        mais_antigo = min(mais_antigo, c["quando"])
        orgs_ok.append(org)
        if atualizar_urls:
            try:
                for dv in chamar(f"/organizations/{org}/devices?perPage=1000{filtro}"):
                    if dv.get("serial") in disp and dv.get("url"):
                        cfg.setdefault("_urls", {})[dv["serial"]] = dv["url"]
            except RuntimeError as e:
                log(f"aviso: nao consegui o endereco dos MX na organizacao {org}: {e}")
    cfg["_idade_dados"] = time.time() - mais_antigo
    if atualizar_urls:
        cfg["_urls_quando"] = time.time()
    if not orgs_ok:
        raise RuntimeError("nenhuma organizacao do Meraki respondeu")
    encontrados = {d.get("serial") for d in status}
    faltando = [s for s in seriais if s not in encontrados]
    if faltando:
        log(f"aviso: serial(is) de meraki.json nao encontrados em nenhuma organizacao: {', '.join(faltando)}")

    linhas = [
        "# HELP meraki_uplink_ativo 1 se a WAN esta active ou ready, 0 se failed ou not connected",
        "# TYPE meraki_uplink_ativo gauge",
    ]
    info = ["# HELP meraki_uplink_info Status da WAN como texto no rotulo status", "# TYPE meraki_uplink_info gauge"]
    for d in status:
        cfgd = disp.get(d.get("serial"))
        if not cfgd:
            continue
        for u in d.get("uplinks", []):
            nome = u.get("interface")
            if nome not in cfgd["uplinks"]:
                continue
            st = (u.get("status") or "desconhecido").lower()
            rot = f'unidade="{esc(cfgd["unidade"])}",link="{esc(cfgd["uplinks"][nome])}",uplink="{nome}",serial="{d["serial"]}"'
            linhas.append(f"meraki_uplink_ativo{{{rot}}} {1 if st in ('active', 'ready') else 0}")
            info.append(f'meraki_uplink_info{{{rot},status="{esc(st)}",ip_publico="{esc(u.get("publicIp") or "")}"}} 1')

    perda = ["# HELP meraki_uplink_perda_5m_percent Perda media medida pelo MX nos ultimos 5 min", "# TYPE meraki_uplink_perda_5m_percent gauge"]
    lat = ["# HELP meraki_uplink_latencia_5m_milissegundos Latencia media medida pelo MX nos ultimos 5 min", "# TYPE meraki_uplink_latencia_5m_milissegundos gauge"]
    for item in perda_lat:
        cfgd = disp.get(item.get("serial"))
        nome = item.get("uplink")
        if not cfgd or nome not in cfgd["uplinks"]:
            continue
        rot = f'unidade="{esc(cfgd["unidade"])}",link="{esc(cfgd["uplinks"][nome])}",uplink="{nome}",serial="{item["serial"]}",destino="{esc(item.get("ip", ""))}"'
        serie = item.get("timeSeries") or []
        ps = [p["lossPercent"] for p in serie if p.get("lossPercent") is not None]
        # latencia so dos minutos em que houve resposta (link fora vem como 0 ms / 100% de perda)
        ls = [p["latencyMs"] for p in serie if p.get("latencyMs") and (p.get("lossPercent") or 0) < 100]
        if ps:
            perda.append(f"meraki_uplink_perda_5m_percent{{{rot}}} {sum(ps) / len(ps):.2f}")
        if ls:
            lat.append(f"meraki_uplink_latencia_5m_milissegundos{{{rot}}} {sum(ls) / len(ls):.1f}")

    banda = ["# HELP meraki_uplink_recebido_bps Media de bits por segundo recebidos pela WAN nos ultimos 5 min",
             "# TYPE meraki_uplink_recebido_bps gauge",
             "# HELP meraki_uplink_enviado_bps Media de bits por segundo enviados pela WAN nos ultimos 5 min",
             "# TYPE meraki_uplink_enviado_bps gauge"]
    for rede in uso:
        for u in rede.get("byUplink") or []:
            cfgd = disp.get(u.get("serial"))
            nome = u.get("interface")
            if not cfgd or nome not in cfgd["uplinks"]:
                continue
            rot = f'unidade="{esc(cfgd["unidade"])}",link="{esc(cfgd["uplinks"][nome])}",uplink="{nome}",serial="{u["serial"]}"'
            banda.append(f"meraki_uplink_recebido_bps{{{rot}}} {(u.get('received') or 0) * 8 / 300:.0f}")
            banda.append(f"meraki_uplink_enviado_bps{{{rot}}} {(u.get('sent') or 0) * 8 / 300:.0f}")

    enderecos = ["# HELP meraki_dispositivo_info Endereco do MX no Meraki Dashboard (rotulo url)", "# TYPE meraki_dispositivo_info gauge"]
    for s, url in (cfg.get("_urls") or {}).items():
        enderecos.append(f'meraki_dispositivo_info{{serial="{s}",unidade="{esc(disp[s]["unidade"])}",url="{esc(url)}"}} 1')

    seguranca = banda + enderecos + [
        "# HELP meraki_chave_somente_leitura 1 = conta da chave e somente leitura, 0 = pode alterar a rede, -1 = nao conferido",
        "# TYPE meraki_chave_somente_leitura gauge",
        f"meraki_chave_somente_leitura {min(somente_leitura(chamar, o) for o in orgs_ok)}",
        "# HELP meraki_dispositivo_encontrado 1 se o serial de meraki.json foi achado em alguma organizacao",
        "# TYPE meraki_dispositivo_encontrado gauge",
    ] + [f'meraki_dispositivo_encontrado{{serial="{s}",unidade="{esc(disp[s]["unidade"])}"}} {0 if s in faltando else 1}' for s in seriais]
    return "\n".join(linhas + info + perda + lat + seguranca) + "\n"


def metricas_chave():
    return ("# HELP meraki_chave_idade_dias Dias desde a ultima troca da chave (data do arquivo)\n"
            "# TYPE meraki_chave_idade_dias gauge\n"
            f"meraki_chave_idade_dias {idade_chave_dias():.1f}\n")


def laco(cfg, usar_mock):
    while True:
        inicio = time.time()
        try:
            chave = "" if usar_mock else ler_chave()
            corpo = coletar(cfg, chave, usar_mock)
            corpo += (f"meraki_up 1\nmeraki_ultima_coleta_segundos {time.time():.0f}\n"
                      "# HELP meraki_dados_idade_segundos Idade da leitura mais antiga em uso (sobe quando a API nao responde)\n"
                      "# TYPE meraki_dados_idade_segundos gauge\n"
                      f"meraki_dados_idade_segundos {cfg.get('_idade_dados', 0):.0f}\n")
        except Exception as e:  # mantem o servidor de pe e sinaliza a falha (a mensagem nunca contem a chave)
            log(f"ERRO na coleta: {e}")
            corpo = f"# erro: {esc(e)}\nmeraki_up 0\n"
        chave = None
        corpo += metricas_chave()
        with estado["lock"]:
            estado["texto"] = corpo
        time.sleep(max(5, INTERVALO - (time.time() - inicio)))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.rstrip("/") not in ("/metrics", ""):
            self.send_error(404)
            return
        with estado["lock"]:
            corpo = estado["texto"].encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=9822)
    ap.add_argument("--uma-vez", action="store_true", help="coleta uma vez, imprime e sai (teste)")
    a = ap.parse_args()
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    usar_mock = os.environ.get("MERAKI_MOCK") == "1"

    if a.uma_vez:
        chave = "" if usar_mock else ler_chave()
        sys.stdout.buffer.write((coletar(cfg, chave, usar_mock) + metricas_chave()).encode())  # \n puro, tambem no Windows
        return

    threading.Thread(target=laco, args=(cfg, usar_mock), daemon=True).start()
    log(f"coletor Meraki em http://127.0.0.1:{a.porta}/metrics")
    ThreadingHTTPServer(("127.0.0.1", a.porta), Handler).serve_forever()


if __name__ == "__main__":
    main()
