"""Seletores criados depois de st.tabs(...) aparecem ABAIXO de todo o conteúdo das abas
(o Streamlit desenha na ordem de criação). Ex.: a Pasta Digital mostrava a ficha e só
embaixo a escolha do funcionário."""
import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WIDGETS = {"selectbox", "multiselect", "radio", "text_input", "date_input",
           "number_input", "segmented_control", "pills"}


def _st(call):
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "st" else None


def _nomes(no):
    return {n.id for n in ast.walk(no) if isinstance(n, ast.Name)}


def _seletores_entre_abas_e_conteudo(arvore):
    for corpo in (n.body for n in ast.walk(arvore) if hasattr(n, "body") and isinstance(n.body, list)):
        abas = None
        for no in corpo:
            if abas is None:
                if isinstance(no, ast.Assign) and isinstance(no.value, ast.Call) and _st(no.value) == "tabs":
                    abas = set().union(*(_nomes(t) for t in no.targets))
                continue
            if isinstance(no, ast.With) and any(_nomes(i.context_expr) & abas for i in no.items):
                break  # chegou no conteúdo da primeira aba
            for c in ast.walk(no):
                if isinstance(c, ast.Call) and _st(c) in WIDGETS:
                    yield c.lineno


def test_nenhum_seletor_entre_st_tabs_e_a_primeira_aba():
    achados = []
    for pasta in ("utils", "abas", "modulos"):
        for arq in (RAIZ / pasta).rglob("*.py"):
            arvore = ast.parse(arq.read_text(encoding="utf-8"))
            achados += [f"{arq.relative_to(RAIZ)}:{n}" for n in _seletores_entre_abas_e_conteudo(arvore)]
    assert not achados, "crie o seletor ANTES de st.tabs(...): " + ", ".join(achados)


def test_regra_pega_o_caso_da_pasta_digital():
    codigo = ("def f():\n    a, b = st.tabs(['x', 'y'])\n    n = st.selectbox('Funcionário', [])\n"
              "    with a:\n        st.write(n)\n")
    assert list(_seletores_entre_abas_e_conteudo(ast.parse(codigo))) == [3]
