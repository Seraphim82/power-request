"""Claude (Local) dentro do app: a conversa não pode ficar gravada no histórico do Claude Code.

Tudo aqui é simulação (subprocess falso). A prova com o Claude real é feita no Mac, procurando
uma frase inventada em ~/.claude depois de usar o app.
"""

import os
import pathlib
import subprocess

import pytest

import ai_hub
from ai_hub import AIHubClient, AIHubError, CLAUDE_ARGS_PROTEGIDOS

CFG = {"provider": "claude_cli"}


class ClaudeFalso:
    def __init__(self, returncode=0, stderr=""):
        self.chamadas = []
        self.returncode, self.stderr = returncode, stderr

    def __call__(self, cmd, **kw):
        self.chamadas.append({"cmd": list(cmd), "kw": kw})
        return subprocess.CompletedProcess(cmd, self.returncode, "OK", self.stderr)


@pytest.fixture
def claude(monkeypatch):
    falso = ClaudeFalso()
    monkeypatch.setattr(
        AIHubClient, "_resolve_local_binary", staticmethod(lambda p: ("claude", "/usr/bin/claude"))
    )
    monkeypatch.setattr(ai_hub.subprocess, "run", falso)
    return falso


def test_argumentos_protegidos_incluem_a_opcao_que_nao_grava_a_sessao():
    args = list(CLAUDE_ARGS_PROTEGIDOS)
    assert "--no-session-persistence" in args
    # a opção só existe com -p, então -p continua sendo o primeiro argumento
    assert args[0] == "-p"


def test_chamada_do_app_leva_a_opcao_e_a_variavel_contra_o_historico(claude):
    AIHubClient().call_llm(CFG, "sys", "texto inventado de teste")
    chamada = claude.chamadas[0]
    assert "--no-session-persistence" in chamada["cmd"]
    assert chamada["kw"]["env"]["CLAUDE_CODE_SKIP_PROMPT_HISTORY"] == "1"
    assert chamada["kw"]["shell"] is False


def test_variavel_so_vai_para_o_claude_e_nao_muda_o_ambiente_do_app(claude, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SKIP_PROMPT_HISTORY", raising=False)
    AIHubClient().call_llm(CFG, "sys", "usr")
    assert "CLAUDE_CODE_SKIP_PROMPT_HISTORY" not in os.environ


def test_variavel_do_ambiente_do_usuario_nao_desliga_a_protecao(claude, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SKIP_PROMPT_HISTORY", "0")
    AIHubClient().call_llm(CFG, "sys", "usr")
    assert claude.chamadas[0]["kw"]["env"]["CLAUDE_CODE_SKIP_PROMPT_HISTORY"] == "1"


def test_abrir_no_terminal_nao_usa_a_lista_de_argumentos_protegidos():
    """No Terminal o uso é interativo e de propósito igual ao do dia a dia (a opção só vale com -p)."""
    fonte = pathlib.Path(ai_hub.__file__).read_text(encoding="utf-8")
    trecho = fonte[fonte.index("def abrir_no_terminal"):]
    assert "--no-session-persistence" not in trecho
    assert "CLAUDE_ARGS_PROTEGIDOS" not in trecho


@pytest.mark.parametrize("onde", ["stderr", "stdout"])
def test_versao_que_recusa_a_opcao_bloqueia_e_nao_repete_sem_protecao(monkeypatch, onde):
    chamadas = []
    texto = "error: unknown option '--no-session-persistence'"

    def com_recusa(cmd, **kw):
        chamadas.append(list(cmd))
        return subprocess.CompletedProcess(
            cmd, 1, texto if onde == "stdout" else "", texto if onde == "stderr" else ""
        )

    monkeypatch.setattr(
        AIHubClient, "_resolve_local_binary", staticmethod(lambda p: ("claude", "/usr/bin/claude"))
    )
    monkeypatch.setattr(ai_hub.subprocess, "run", com_recusa)
    with pytest.raises(AIHubError) as erro:
        AIHubClient().call_llm(CFG, "sys", "usr")
    assert str(erro.value) == ai_hub.AVISO_CLAUDE_SEM_MODO_SEGURO
    assert "histórico" in str(erro.value)
    assert len(chamadas) == 1
