"""Gera os cartões do README (estatísticas, linguagens e troféus) em SVG.

Usa só a biblioteca padrão e dados públicos da API do GitHub.
Uso: GITHUB_TOKEN=... python scripts/gerar_cards.py USUARIO PASTA_DE_SAIDA
"""
import json
import os
import sys
import time
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

FUNDO, BORDA, AZUL = "#0A1628", "#1B3A5C", "#5FA8D3"
TEXTO, CLARO, APAGADO = "#C9D4E0", "#E6EDF3", "#8B9BB0"
FONTE = "font-family=\"'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif\""

PERFIL = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection { contributionYears contributionCalendar { totalContributions } }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 20) { edges { size node { name color } } }
      }
    }
  }
}"""

ANO = """
query($login: String!, $de: DateTime!, $ate: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $de, to: $ate) {
      totalCommitContributions
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def consultar(query, **variaveis):
    pedido = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variaveis}).encode(),
        headers={
            "Authorization": f"bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "cards-readme",
        },
    )
    for tentativa in range(4):
        try:
            with urllib.request.urlopen(pedido, timeout=30) as resposta:
                corpo = json.load(resposta)
            if corpo.get("errors"):
                raise RuntimeError(corpo["errors"])
            return corpo["data"]["user"]
        except (OSError, RuntimeError):
            if tentativa == 3:
                raise
            time.sleep(5 * 2**tentativa)


def maior_sequencia(dias):
    maior = atual = 0
    for _, quantidade in sorted(dias.items()):
        atual = atual + 1 if quantidade else 0
        maior = max(maior, atual)
    return maior


def coletar(login):
    u = consultar(PERFIL, login=login)
    commits, dias = 0, {}
    for ano in u["contributionsCollection"]["contributionYears"]:
        c = consultar(ANO, login=login, de=f"{ano}-01-01T00:00:00Z", ate=f"{ano}-12-31T23:59:59Z")
        c = c["contributionsCollection"]
        commits += c["totalCommitContributions"]
        for semana in c["contributionCalendar"]["weeks"]:
            for d in semana["contributionDays"]:
                if d["date"] <= date.today().isoformat():
                    dias[d["date"]] = d["contributionCount"]
    linguagens = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            item = linguagens.setdefault(e["node"]["name"], [0, e["node"]["color"] or AZUL])
            item[0] += e["size"]
    return {
        "estrelas": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "commits": commits,
        "ano": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "repos": u["repositories"]["totalCount"],
        "seguidores": u["followers"]["totalCount"],
        "sequencia": maior_sequencia(dias),
        "linguagens": linguagens,
    }


def numero(n):
    return f"{n:,}".replace(",", ".")


def svg(largura, altura, titulo, corpo):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" '
        f'viewBox="0 0 {largura} {altura}" role="img" aria-label="{escape(titulo)}" {FONTE}>'
        f"<title>{escape(titulo)}</title>"
        f'<rect width="{largura}" height="{altura}" rx="6" fill="{FUNDO}"/>{corpo}</svg>\n'
    )


def texto(x, y, conteudo, tamanho=14, cor=TEXTO, peso=400, ancora="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{tamanho}" fill="{cor}" font-weight="{peso}" '
        f'text-anchor="{ancora}">{escape(str(conteudo))}</text>'
    )


def card_estatisticas(d):
    linhas = [
        ("Commits", d["commits"]),
        ("Contribuições no último ano", d["ano"]),
        ("Repositórios públicos", d["repos"]),
        ("Estrelas recebidas", d["estrelas"]),
    ]
    corpo = texto(24, 34, "Estatísticas do GitHub", 17, AZUL, 600)
    for i, (nome, valor) in enumerate(linhas):
        y = 66 + i * 25
        corpo += f'<circle cx="28" cy="{y - 5}" r="3.5" fill="{AZUL}"/>'
        corpo += texto(42, y, nome) + texto(386, y, numero(valor), 15, CLARO, 700, "end")
    return svg(410, 165, "Estatísticas do GitHub", corpo)


def card_linguagens(d, limite=6):
    ordem = sorted(d["linguagens"].items(), key=lambda i: -i[1][0])[:limite]
    total = sum(v[0] for _, v in ordem) or 1
    corpo = texto(24, 34, "Linguagens mais usadas", 17, AZUL, 600)
    corpo += '<clipPath id="b"><rect x="24" y="52" width="362" height="10" rx="5"/></clipPath><g clip-path="url(#b)">'
    x = 24.0
    for _, (tamanho, cor) in ordem:
        largura = 362 * tamanho / total
        corpo += f'<rect x="{x:.2f}" y="52" width="{largura:.2f}" height="10" fill="{cor}"/>'
        x += largura
    corpo += "</g>"
    for i, (nome, (tamanho, cor)) in enumerate(ordem):
        x, y = 24 + 186 * (i % 2), 91 + 25 * (i // 2)
        parte = 100 * tamanho / total
        rotulo = "< 0,1%" if parte < 0.1 else f"{parte:.1f}%".replace(".", ",")
        corpo += f'<circle cx="{x + 5}" cy="{y - 5}" r="5" fill="{cor}"/>'
        corpo += texto(x + 18, y, nome, 13) + texto(x + 166, y, rotulo, 13, CLARO, 600, "end")
    return svg(410, 165, "Linguagens mais usadas", corpo)


NIVEIS = [("Bronze", "#C98B5B"), ("Prata", "#B8C4D0"), ("Ouro", "#E3B341"), ("Platina", "#7FD6E8")]
TROFEUS = [
    ("Commits", "commits", (1, 50, 200, 1000)),
    ("Repositórios", "repos", (1, 10, 25, 50)),
    ("Estrelas", "estrelas", (1, 10, 50, 200)),
    ("Linguagens", "linguagens", (1, 5, 10, 20)),
    ("Dias seguidos", "sequencia", (2, 7, 30, 100)),
    ("Seguidores", "seguidores", (1, 10, 50, 200)),
]


def card_trofeus(d):
    corpo = ""
    for i, (nome, chave, metas) in enumerate(TROFEUS):
        valor = len(d[chave]) if chave == "linguagens" else d[chave]
        nivel = sum(valor >= m for m in metas)
        rotulo, cor = NIVEIS[nivel - 1] if nivel else ("A conquistar", "#3A5470")
        x = 12 + i * 135
        c = x + 63.5
        corpo += f'<rect x="{x}" y="12" width="127" height="141" rx="6" fill="none" stroke="{BORDA}"/>'
        corpo += texto(c, 35, nome, 13, AZUL, 600, "middle")
        corpo += (
            f'<g transform="translate({c - 18} 46)" fill="{cor}">'
            '<path d="M8 0h20v13a10 10 0 0 1-20 0z"/><path d="M16 22h4v7h-4z"/>'
            '<rect x="10" y="29" width="16" height="5" rx="1.5"/>'
            f'<path d="M8 3H2v4a7 7 0 0 0 7 7M28 3h6v4a7 7 0 0 1-7 7" fill="none" stroke="{cor}" stroke-width="2.5"/></g>'
        )
        corpo += texto(c, 112, numero(valor), 20, CLARO, 700, "middle")
        # Texto neutro no nível, para não depender só da cor do troféu
        corpo += texto(c, 138, rotulo, 12, APAGADO, 400, "middle")
    return svg(826, 165, "Troféus do GitHub", corpo)


def main():
    login, saida = sys.argv[1], Path(sys.argv[2])
    dados = coletar(login)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "estatisticas.svg").write_text(card_estatisticas(dados), encoding="utf-8")
    (saida / "linguagens.svg").write_text(card_linguagens(dados), encoding="utf-8")
    (saida / "trofeus.svg").write_text(card_trofeus(dados), encoding="utf-8")
    print({k: v for k, v in dados.items() if k != "linguagens"}, list(dados["linguagens"]))


if __name__ == "__main__":
    main()
