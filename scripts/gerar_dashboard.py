"""Gera provisioning/dashboards/links.json: uma informacao, um lugar."""
import json, sys
from pathlib import Path

DESTINO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "provisioning" / "dashboards" / "links.json"
DS = {"type": "prometheus", "uid": "prometheus"}
CINZA, AMBAR, VERMELHO, AZUL, BRANCO, FAIXA = "#8a8c92", "#d9a441", "#e5566f", "#4a8ad6", "#f2f2f3", "#34353a"


def L(x):
    """Rotulo 'linha': 'U3 VPN' para o ping pela VPN, 'U3 OperadoraD' para cada WAN do Meraki."""
    return (f'label_replace(label_join({x}, "linha", " ", "unidade", "link"), '
            f'"linha", "$1 VPN", "linha", "(.+) Principal")')


PING = 'job="links",unidade!~"Monitor|U1"'  # U1 nao tem ping de VPN: o 192.168.1.254 e a rede local deste PC (Monitor)
UMA = 'and on(linha) label_replace(vector(1), "linha", "$linha", "", "")'  # filtra pela variavel


def alvo(ref, expr, **kw):
    return {"refId": ref, "datasource": DS, "expr": expr, **kw}


def ov(nome, *props):
    return {"matcher": {"id": "byName", "options": nome}, "properties": [{"id": k, "value": v} for k, v in props]}


def limiares(*passos):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in passos]}


inst = {"format": "table", "instant": True}

situacao = (
    f'max by(linha) ({L(f"ALERTS{{alertstate=\"firing\",alertname=~\"LinkFora|UplinkFora\",unidade!=\"Monitor\"}}")} * 0 + 3'
    f' or {L(f"ALERTS{{alertstate=\"firing\",alertname=~\"PerdaPacotes|UplinkPerda\",unidade!=\"Monitor\"}}")} * 0 + 2'
    f' or {L(f"ALERTS{{alertstate=\"firing\",alertname=~\"LatenciaAlta|UplinkLatencia\",unidade!=\"Monitor\"}}")} * 0 + 1)'
    f' or on(linha) max by(linha) ({L(f"probe_success{{{PING}}}")} * 0)'
    f' or on(linha) max by(linha) ({L("meraki_uplink_ativo")} * 0)')
latencia = (f'max by(linha) ({L(f"avg_over_time((probe_icmp_duration_seconds{{{PING},phase=\"rtt\"}} and on(instance) probe_success == 1)[5m:15s]) * 1000")}'
            f' or {L("meraki_uplink_latencia_5m_milissegundos")})')
perda = (f'max by(linha) ({L(f"(1 - avg_over_time(probe_success{{{PING}}}[5m])) * 100")}'
         f' or {L("meraki_uplink_perda_5m_percent")})')
disp = (f'max by(linha) ({L(f"avg_over_time(max_over_time(probe_success{{{PING}}}[1m])[$__range:1m]) * 100")}'
        f' or {L("avg_over_time(meraki_uplink_ativo[$__range]) * 100")})'
        f' and on(linha) max by(linha) ({L(f"probe_success{{{PING}}}")} or {L("meraki_uplink_ativo")})')  # so links que existem agora
faixa = (f'max by(linha) ({L(f"avg_over_time(probe_success{{{PING}}}[$__interval]) * min_over_time(max_over_time(probe_success{{{PING}}}[1m])[$__interval:1m])")}'
         f' or {L("avg_over_time(((1 - max without(destino) (meraki_uplink_perda_5m_percent) / 100) * meraki_uplink_ativo)[$__interval:1m])")})'
         f' and on(linha) max by(linha) ({L(f"probe_success{{{PING}}}")} or {L("meraki_uplink_ativo")})')
# latencia de uma unidade: a VPN (ping daqui) e cada WAN (medida pelo Meraki)
lat_vpn = f'max(avg_over_time((probe_icmp_duration_seconds{{{PING},phase="rtt",unidade="$unidade"}} and on(instance) probe_success == 1)[$__interval:15s]) * 1000)'
lat_wan1 = 'max by(link) (meraki_uplink_latencia_5m_milissegundos{unidade="$unidade",uplink="wan1"})'
lat_wan2 = 'max by(link) (meraki_uplink_latencia_5m_milissegundos{unidade="$unidade",uplink="wan2"})'
alarmes_ativos = (f'max by(texto) (label_join({L("ALERTS{alertstate=\"firing\"}")}, "texto", ": ", "linha", "alarme"))'
                  ' or on() label_replace(vector(0) unless on() count(ALERTS{alertstate="firing"}), "texto", "Nenhum alarme ativo", "", "")')

AF = 'ALERTS{alertstate="firing"}'
hist = {
    "A": f'sum by(linha, alarme) ({L("changes(ALERTS_FOR_STATE[$__range]) + 1")}) and on(linha, alarme) count by(linha, alarme) ({L(f"count_over_time({AF}[$__range])")})',
    "B": f'sum by(linha, alarme) ({L(f"count_over_time({AF}[$__range])")}) * 15',
    "C": f'max by(linha, alarme) ({L(f"max_over_time(timestamp({AF})[$__range:1m])")}) * 1000',
    "D": f'max by(linha, alarme) ({L(AF)})',
}

nomes_linha = {"U1 OperadoraA": "U1  OperadoraA", "U1 OperadoraB": "U1  OperadoraB", "U2": "U2  Unidade 2", "U3": "U3  Unidade 3", "U4": "U4  Unidade 4"}

paineis = [
    {   # titulo: a pergunta da tela
        "id": 1, "type": "text", "title": "", "transparent": True,
        "gridPos": {"x": 0, "y": 0, "w": 12, "h": 3},
        "options": {"mode": "markdown", "content": "# Links das unidades\n\nNormal em cinza; problema em cor."},
    },
    {   # a resposta: alarmes ativos
        "id": 2, "type": "stat", "title": "", "transparent": True,
        "gridPos": {"x": 12, "y": 0, "w": 12, "h": 3}, "datasource": DS,
        "targets": [alvo("A", alarmes_ativos, legendFormat="{{texto}}", instant=True)],
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                    "orientation": "horizontal", "textMode": "name", "wideLayout": True, "colorMode": "value",
                    "graphMode": "none", "justifyMode": "auto", "showPercentChange": False,
                    "text": {"titleSize": 15, "valueSize": 15}},
        "fieldConfig": {"defaults": {"color": {"mode": "thresholds"},
                                     "thresholds": limiares((CINZA, None), (VERMELHO, 1))}, "overrides": []},
    },
    {   # um lugar para o agora de cada link
        "id": 3, "type": "table", "title": "Agora",
        "gridPos": {"x": 0, "y": 3, "w": 11, "h": 12}, "datasource": DS,
        "targets": [alvo("A", situacao, **inst), alvo("B", latencia, **inst),
                    alvo("C", perda, **inst), alvo("D", disp, **inst)],
        "transformations": [
            {"id": "merge", "options": {}},
            {"id": "organize", "options": {
                "excludeByName": {"Time": True},
                "indexByName": {"linha": 0, "Value #A": 1, "Value #B": 2, "Value #C": 3, "Value #D": 4},
                "renameByName": {"linha": "Link", "Value #A": "Situacao", "Value #B": "Latencia",
                                 "Value #C": "Perda", "Value #D": "Disponivel"}}},
            {"id": "sortBy", "options": {"sort": [{"field": "Link"}]}},
        ],
        "options": {"showHeader": True, "cellHeight": "md", "footer": {"show": False, "reducer": ["sum"], "fields": ""}},
        "fieldConfig": {
            "defaults": {"noValue": "-", "custom": {"align": "right", "cellOptions": {"type": "auto"}, "inspect": False}},
            "overrides": [
                ov("Link", ("custom.align", "left"), ("custom.width", 125)),
                ov("Situacao", ("custom.align", "left"), ("custom.width", 130),
                   ("custom.cellOptions", {"type": "color-text"}),
                   ("mappings", [{"type": "value", "options": {
                       "0": {"text": "Normal", "color": CINZA, "index": 0},
                       "1": {"text": "Latencia alta", "color": AMBAR, "index": 1},
                       "2": {"text": "Perda de pacotes", "color": AMBAR, "index": 2},
                       "3": {"text": "Fora do ar", "color": VERMELHO, "index": 3}}}])),
                ov("Latencia", ("unit", "ms"), ("decimals", 0)),
                ov("Perda", ("unit", "percent"), ("decimals", 1), ("custom.cellOptions", {"type": "color-text"}),
                   ("color", {"mode": "thresholds"}), ("thresholds", limiares(("text", None), (AMBAR, 10), (VERMELHO, 20)))),
                ov("Disponivel", ("unit", "percent"), ("decimals", 2), ("custom.cellOptions", {"type": "color-text"}),
                   ("color", {"mode": "thresholds"}), ("thresholds", limiares((VERMELHO, None), (AMBAR, 95), ("text", 99)))),
            ],
        },
    },
    {   # mesmas linhas, na mesma ordem, ao longo do tempo
        "id": 4, "type": "state-timeline", "title": "Ultimas horas, a cada 5 minutos",
        "description": "Cinza: normal. Amarelo: perdeu mais de 10% dos pings. Vermelho: ficou sem resposta.",
        "gridPos": {"x": 11, "y": 3, "w": 13, "h": 12}, "datasource": DS, "interval": "5m", "maxDataPoints": 300,
        "targets": [alvo("A", faixa, legendFormat="{{linha}}", range=True, instant=False)],
        "transformations": [{"id": "sortBy", "options": {}}],
        "options": {"mergeValues": True, "showValue": "never", "alignValue": "left", "rowHeight": 0.7,
                    "legend": {"showLegend": False, "displayMode": "list", "placement": "bottom"},
                    "tooltip": {"mode": "single", "sort": "none"}},
        "fieldConfig": {"defaults": {
            "custom": {"fillOpacity": 100, "lineWidth": 0}, "color": {"mode": "thresholds"},
            "mappings": [
                {"type": "range", "options": {"from": 0.9, "to": 1, "result": {"text": "Normal", "color": FAIXA, "index": 0}}},
                {"type": "range", "options": {"from": 0.001, "to": 0.9, "result": {"text": "Perda acima de 10%", "color": AMBAR, "index": 1}}},
                {"type": "range", "options": {"from": 0, "to": 0.001, "result": {"text": "Fora do ar", "color": VERMELHO, "index": 2}}}],
            "thresholds": limiares((VERMELHO, None), (AMBAR, 0.001), (FAIXA, 0.9))}, "overrides": []},
    },
    {   # tendencia de latencia: um grafico por unidade, WAN1 / WAN2 / VPN
        "id": 5, "type": "timeseries", "title": "Latencia $unidade",
        "description": "Azul: WAN1. Branco: WAN2 (as duas medidas pelo Meraki ate 8.8.8.8). Cinza tracejado: ping pela VPN ate a unidade.",
        "repeat": "unidade", "repeatDirection": "h", "maxPerRow": 4,
        "gridPos": {"x": 0, "y": 15, "w": 6, "h": 7}, "datasource": DS, "interval": "2m",
        "targets": [alvo("A", lat_wan1, legendFormat="{{link}}"), alvo("B", lat_wan2, legendFormat="{{link}}"),
                    alvo("C", lat_vpn, legendFormat="VPN")],
        "options": {"legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"},
                    "tooltip": {"mode": "multi", "sort": "none"}},
        "fieldConfig": {
            "defaults": {"unit": "ms", "decimals": 0, "min": 0, "color": {"mode": "fixed", "fixedColor": AZUL},
                         "custom": {"drawStyle": "line", "lineInterpolation": "linear", "lineWidth": 2, "fillOpacity": 0,
                                    "showPoints": "auto", "pointSize": 4, "spanNulls": False, "axisBorderShow": False, "axisSoftMin": 0}},
            "overrides": [
                {"matcher": {"id": "byFrameRefID", "options": "B"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": BRANCO}}]},
                {"matcher": {"id": "byFrameRefID", "options": "C"}, "properties": [
                    {"id": "color", "value": {"mode": "fixed", "fixedColor": CINZA}}, {"id": "custom.lineWidth", "value": 1},
                    {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [4, 4]}}]}]},
    },
    {   # historico: so o que aconteceu, uma linha por alarme
        "id": 6, "type": "table", "title": "Alarmes no periodo",
        "gridPos": {"x": 0, "y": 22, "w": 24, "h": 6}, "datasource": DS,
        "targets": [alvo(k, v, **inst) for k, v in hist.items()],
        "transformations": [
            {"id": "merge", "options": {}},
            {"id": "filterByValue", "options": {"type": "include", "match": "any", "filters": [
                {"fieldName": "Value #B", "config": {"id": "greater", "options": {"value": 0}}}]}},
            {"id": "organize", "options": {
                "excludeByName": {"Time": True},
                "indexByName": {"linha": 0, "alarme": 1, "Value #D": 2, "Value #C": 3, "Value #A": 4, "Value #B": 5},
                "renameByName": {"linha": "Link", "alarme": "Alarme", "Value #D": "Agora", "Value #C": "Ultima vez",
                                 "Value #A": "Ocorrencias", "Value #B": "Tempo em alarme"}}},
            {"id": "sortBy", "options": {"sort": [{"field": "Ultima vez", "desc": True}]}},
        ],
        "options": {"showHeader": True, "cellHeight": "md", "footer": {"show": False, "reducer": ["sum"], "fields": ""}},
        "fieldConfig": {
            "defaults": {"noValue": "Nenhum alarme no periodo",
                         "custom": {"align": "right", "cellOptions": {"type": "auto"}, "inspect": False}},
            "overrides": [
                ov("Link", ("custom.align", "left"), ("custom.width", 170)),
                ov("Alarme", ("custom.align", "left")),
                ov("Agora", ("custom.align", "left"), ("custom.width", 130), ("custom.cellOptions", {"type": "color-text"}),
                   ("mappings", [{"type": "special", "options": {"match": "null", "result": {"text": "Encerrado", "color": CINZA, "index": 0}}},
                                 {"type": "value", "options": {"1": {"text": "Ativo", "color": VERMELHO, "index": 1}}}])),
                ov("Ocorrencias", ("decimals", 0)),
                ov("Tempo em alarme", ("unit", "dtdurations")),
                ov("Ultima vez", ("unit", "dateTimeAsLocal"), ("custom.width", 190)),
            ]},
    },
]

# ---------------------------------------------------------------------------
# "Agora": uma linha por unidade, WAN1 e WAN2 lado a lado.
# Situacao vem direto do Meraki (sem esperar o alarme confirmar):
#   0 Ativo | 1 Reserva | 2 Latencia alta | 3 Perda | 4 Fora do ar   (vale o maior)
# Limites iguais aos de config/alarmes.yml (perda > 10%, latencia > 150 ms).
def _sit(w):
    i = f'meraki_uplink_info{{uplink="{w}"}}'
    return (f'max by(unidade) ((meraki_uplink_info{{uplink="{w}",status="active"}} * 0)'
            f' or (meraki_uplink_info{{uplink="{w}",status="ready"}} * 0 + 1)'
            f' or ({i} * 0 + 4)'
            f' or ((max without(destino) (meraki_uplink_latencia_5m_milissegundos{{uplink="{w}"}}) > 150) * 0 + 2)'
            f' or ((max without(destino) (meraki_uplink_perda_5m_percent{{uplink="{w}"}}) > 10) * 0 + 3))')


def _wan(n, w):
    return [
        alvo(f"N{n}", f'max by(unidade, w{n}) (label_replace(meraki_uplink_info{{uplink="{w}"}}, "w{n}", "$1", "link", "(.*)"))', **inst),
        alvo(f"S{n}", _sit(w), **inst),
        alvo(f"L{n}", f'max by(unidade) (meraki_uplink_latencia_5m_milissegundos{{uplink="{w}"}})', **inst),
        alvo(f"U{n}", f'max by(unidade) (meraki_uplink_recebido_bps{{uplink="{w}"}} + on(unidade, link, uplink, serial) meraki_uplink_enviado_bps{{uplink="{w}"}})', **inst),
    ]


vpn_agora = (f'max by(unidade) (avg_over_time((probe_icmp_duration_seconds{{{PING},phase="rtt"}} and on(instance) probe_success == 1)[5m:15s]) * 1000)'
             f' or on(unidade) (max by(unidade) (max_over_time(probe_success{{{PING}}}[1m])) == 0) * 0 - 1')
mapa_sit = [{"type": "value", "options": {
    "0": {"text": "Ativo", "color": "text", "index": 0},
    "1": {"text": "Reserva", "color": CINZA, "index": 1},
    "2": {"text": "Latencia alta", "color": AMBAR, "index": 2},
    "3": {"text": "Perda de pacotes", "color": AMBAR, "index": 3},
    "4": {"text": "Fora do ar", "color": VERMELHO, "index": 4}}}]


def _ovs(n):
    s = "" if n == 1 else " "  # titulos iguais fazem o Grafana misturar as colunas
    return [
        ov(f"w{n}", ("displayName", f"WAN{n}"), ("custom.align", "left"), ("custom.width", 120)),
        ov(f"Value #S{n}", ("displayName", "Situacao" + s), ("custom.align", "left"), ("custom.width", 135),
           ("custom.cellOptions", {"type": "color-text"}), ("mappings", mapa_sit)),
        ov(f"Value #L{n}", ("displayName", "Latencia" + s), ("unit", "ms"), ("decimals", 0)),
        ov(f"Value #U{n}", ("displayName", "Uso" + s), ("unit", "bps"), ("decimals", 1)),
    ]


paineis[2] = {
    "id": 3, "type": "table", "title": "Agora",
    "description": "WAN1 e WAN2 medidas pelo proprio Meraki de cada unidade (ate 8.8.8.8). Uso = enviado + recebido, media de 5 min. VPN = ping daqui ate a unidade. Clique na unidade para abrir o MX no Meraki.",
    "gridPos": {"x": 0, "y": 3, "w": 24, "h": 7}, "datasource": DS,
    "targets": _wan(1, "wan1") + _wan(2, "wan2") + [
        alvo("V", vpn_agora, **inst),
        alvo("X", 'max by(unidade, url) (meraki_dispositivo_info)', **inst)],
    "transformations": [
        {"id": "merge", "options": {}},
        {"id": "organize", "options": {
            "excludeByName": {"Time": True, "Value #N1": True, "Value #N2": True, "Value #X": True},
            "indexByName": {"unidade": 0, "w1": 1, "Value #S1": 2, "Value #L1": 3, "Value #U1": 4,
                            "w2": 5, "Value #S2": 6, "Value #L2": 7, "Value #U2": 8, "Value #V": 9, "url": 10}}},
        {"id": "sortBy", "options": {"sort": [{"field": "unidade"}]}},
    ],
    "options": {"showHeader": True, "cellHeight": "md", "footer": {"show": False, "reducer": ["sum"], "fields": ""}},
    "fieldConfig": {
        "defaults": {"noValue": "-", "custom": {"align": "right", "cellOptions": {"type": "auto"}, "inspect": False}},
        "overrides": [
            ov("unidade", ("displayName", "Unidade"), ("custom.align", "left"), ("custom.width", 90),
               ("links", [{"title": "Abrir este MX no Meraki", "url": "${__data.fields.url}", "targetBlank": True}])),
            *_ovs(1), *_ovs(2),
            ov("Value #V", ("displayName", "VPN (daqui)"), ("unit", "ms"), ("decimals", 0),
               ("custom.cellOptions", {"type": "color-text"}), ("color", {"mode": "fixed", "fixedColor": "text"}),
               ("mappings", [{"type": "value", "options": {"-1": {"text": "sem resposta", "color": VERMELHO, "index": 0}}}])),
            ov("url", ("custom.hidden", True)),
        ]},
}
# abaixo da tabela: faixa de 5 min (largura toda), latencia por unidade, historico
for p in paineis:
    if p["id"] == 4:
        p["gridPos"] = {"x": 0, "y": 10, "w": 24, "h": 10}
    elif p["id"] == 5:
        p["gridPos"] = {"x": 0, "y": 20, "w": 6, "h": 7}
    elif p["id"] == 6:
        p["gridPos"] = {"x": 0, "y": 27, "w": 24, "h": 6}

variavel = {
    "name": "unidade", "label": "Unidade", "type": "query", "hide": 2, "datasource": DS,
    "query": {"query": f'query_result(max by(unidade) (probe_success{{{PING}}}) or max by(unidade) (meraki_uplink_ativo))', "refId": "V", "qryType": 3},
    "definition": "unidades ativas", "regex": '/unidade="([^"]+)"/', "refresh": 2, "sort": 1,
    "multi": True, "includeAll": True, "current": {"selected": True, "text": ["All"], "value": ["$__all"]},
}

painel = {
    "uid": "links", "title": "Links das unidades",
    "description": "Pergunta da tela: algum link esta com problema agora?",
    "tags": ["links", "rede"], "timezone": "browser", "refresh": "30s",
    "time": {"from": "now-12h", "to": "now"}, "schemaVersion": 39, "graphTooltip": 1, "editable": True,
    "templating": {"list": [variavel]},
    "annotations": {"list": [{"name": "Annotations & Alerts", "builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                              "enable": False, "hide": True, "iconColor": VERMELHO, "type": "dashboard"}]},
    "panels": paineis,
}
DESTINO.write_text(json.dumps(painel, ensure_ascii=False, indent=2), encoding="utf-8")
print("ok", DESTINO)
