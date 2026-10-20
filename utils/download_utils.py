# -*- coding: utf-8 -*-
"""
download_utils.py — Wrapper de download compatível com executável PyInstaller.

Problema raiz:
  O executável usa pywebview (WebView2) que bloqueia st.download_button.
  A solução anterior (interceptar clique JS + GET /_stcore/media/) falha
  porque o arquivo ainda não existe quando o GET chega.

Solução definitiva:
  1. Detecta se está rodando como executável (sys.frozen)
  2. No executável: salva o arquivo em exports/ ANTES de renderizar o botão,
     depois mostra um st.button normal que chama os.startfile()
  3. No navegador: usa st.download_button normalmente

Uso:
    from utils.download_utils import download_button
    download_button("📥 Baixar Excel", dados_bytes, "relatorio.xlsx", "application/vnd.ms-excel")
"""

import os
import sys
import re
import logging
from pathlib import Path
from typing import Optional, Union

import streamlit as st

logger = logging.getLogger(__name__)

# Contador global para garantir chaves únicas dos botões plotly_chart.
# IMPORTANTE: deve ser resetado para 0 no início de cada render do Streamlit
# via reset_plotly_counter() — caso contrário as chaves mudam a cada rerun
# e o clique em "Baixar PNG" nunca é detectado.
_plotly_btn_counter: list[int] = [0]


def reset_plotly_counter() -> None:
    """Reseta o contador de chaves dos botões Plotly para 0.

    Deve ser chamado no INÍCIO de cada função de aba (aba_dashboard,
    secao_produtividade_equipe, etc.) que usa _plotly_chart no modo exe.

    Problema que resolve: o contador cresce entre reruns do Streamlit
    (é variável de módulo que persiste no processo). Se não for resetado,
    o botão "📷 Baixar PNG" tem chave diferente a cada rerun e o clique
    nunca é reconhecido pelo Streamlit.
    """
    _plotly_btn_counter[0] = 0


def _is_exe() -> bool:
    """Retorna True quando rodando como executável PyInstaller.

    Verifica duas condições porque o Streamlit roda como subprocesso do launcher
    e não herda ``sys.frozen`` — mas herda variáveis de ambiente.
    O launcher define ``KITAGAWA_EXE=1`` antes de iniciar o subprocesso.
    """
    return getattr(sys, "frozen", False) or os.environ.get("KITAGAWA_EXE") == "1"


# ── Helper de exibição de erro amigável ──────────────────────────────────────
def exibir_erro(
    e: Exception,
    contexto: str = "operação",
    *,
    detalhes: bool = False,
    ctx: Optional[str] = None,
) -> None:
    """
    Exibe mensagem de erro orientada ao usuário (sem traceback bruto).
    Loga o traceback completo no logger para diagnóstico.

    Args:
        e:        Exceção capturada.
        contexto: Nome da operação que falhou (ex: "gerar PDF", "exportar Excel").
        detalhes: Se True, exibe o tipo do erro para usuários técnicos.
        ctx:      Sinônimo de ``contexto`` — é o nome usado pelos chamadores
                  (padrão ``_exibir_erro(e, ctx="...")``).
    """
    if ctx is not None:
        contexto = ctx
    import streamlit as _st
    import logging as _log
    _log.getLogger(__name__).exception("Erro em %s: %s", contexto, e)
    tipo = type(e).__name__
    # Mensagens amigáveis por tipo
    _MSG = {
        "OperationalError": "Erro no banco de dados. Verifique a conexão e tente novamente.",
        "PermissionError": "Sem permissão para acessar o arquivo. Feche-o e tente novamente.",
        "FileNotFoundError": "Arquivo não encontrado. Verifique os caminhos configurados.",
        "ConnectionError": "Sem conexão. Verifique a rede e tente novamente.",
        "TimeoutError": "Tempo limite excedido. Tente novamente em alguns instantes.",
        "ValueError": "Dados inválidos. Verifique os valores informados e tente novamente.",
        "KeyError": "Campo esperado não encontrado. Verifique a estrutura dos dados.",
        "ModuleNotFoundError": "Dependência ausente. Contate o suporte técnico.",
    }
    msg_amigavel = _MSG.get(tipo, "Ocorreu um erro inesperado. Tente novamente.")
    if detalhes:
        _st.error(f"❌ Erro ao {contexto}: {msg_amigavel}\n\n`{tipo}: {e}`")
    else:
        _st.error(f"❌ Erro ao {contexto}: {msg_amigavel}")


def _pasta_exports() -> Path:
    """Pasta exports/ ao lado do executável (ou do app.py em modo dev)."""
    if _is_exe():
        raiz = Path(sys.executable).parent
    else:
        raiz = Path(__file__).parent
    pasta = raiz / "exports"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _sanitizar_nome(nome: str) -> str:
    """Remove caracteres inválidos para nome de arquivo no Windows.

    Substitui chars proibidos por '_', remove underscores/espaços das bordas
    e usa 'download' como fallback quando o resultado é vazio ou só underscores.
    """
    nome = re.sub(r'[\\/:*?"<>|]', "_", nome).strip("_ \t\n")
    return nome or "download"


def _salvar_exports(dados: Union[bytes, str], nome_arquivo: str) -> Path:
    """
    Salva dados na pasta exports/ sem sobrescrever arquivo existente.
    Retorna o caminho final do arquivo salvo.
    """
    pasta = _pasta_exports()
    nome  = _sanitizar_nome(nome_arquivo)
    dest  = pasta / nome

    base, ext = os.path.splitext(dest)
    contador = 1
    while dest.exists():
        dest = Path(f"{base}_{contador}{ext}")
        contador += 1

    if isinstance(dados, str):
        dest.write_text(dados, encoding="utf-8")
    else:
        dest.write_bytes(dados)

    return dest


def _salvar_em_destino(dados: Union[bytes, str], caminho: str) -> Path:
    """
    Salva dados em um caminho absoluto escolhido pelo usuário (via diálogo).
    Cria os diretórios intermediários se necessário.
    """
    dest = Path(caminho)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(dados, str):
        dest.write_text(dados, encoding="utf-8")
    else:
        dest.write_bytes(dados)
    return dest


def _abrir_dialogo_salvar(nome_arquivo: str) -> str | None:
    """
    Abre o diálogo nativo "Salvar como..." do Windows e retorna o caminho
    escolhido pelo usuário, ou None se cancelado ou em caso de falha.

    Estratégia (em ordem de confiabilidade no Windows com pywebview):
      1. PowerShell + System.Windows.Forms.SaveFileDialog
           — sempre aparece em primeiro plano, independente do pywebview.
           — bloqueia ate o usuario fechar (ideal para Streamlit).
      2. tkinter filedialog (fallback)
           — cobre Linux/macOS em modo dev ou quando PowerShell indisponivel.
    """
    nome_sanitizado = _sanitizar_nome(nome_arquivo)
    ext = Path(nome_arquivo).suffix.lstrip(".")

    # ── 1. PowerShell (Windows) — unico metodo que aparece sobre o pywebview ──
    if sys.platform == "win32":
        try:
            _FILTROS = {
                "pdf":  "PDF (*.pdf)|*.pdf|Todos os arquivos (*.*)|*.*",
                "xlsx": "Excel (*.xlsx)|*.xlsx|Todos os arquivos (*.*)|*.*",
                "xls":  "Excel (*.xls)|*.xls|Todos os arquivos (*.*)|*.*",
                "csv":  "CSV (*.csv)|*.csv|Todos os arquivos (*.*)|*.*",
                "zip":  "ZIP (*.zip)|*.zip|Todos os arquivos (*.*)|*.*",
                "docx": "Word (*.docx)|*.docx|Todos os arquivos (*.*)|*.*",
                "png":  "Imagem PNG (*.png)|*.png|Todos os arquivos (*.*)|*.*",
            }
            filtro = _FILTROS.get(ext.lower(), "Todos os arquivos (*.*)|*.*")

            # Escapa aspas simples no nome do arquivo para o PowerShell
            nome_ps = nome_sanitizado.replace("'", "''")

            ps_script = f"""
[System.Reflection.Assembly]::LoadWithPartialName('System.Windows.Forms') | Out-Null
$dlg = New-Object System.Windows.Forms.SaveFileDialog
$dlg.Title      = 'Salvar arquivo como...'
$dlg.FileName   = '{nome_ps}'
$dlg.Filter     = '{filtro}'
$dlg.DefaultExt = '{ext}'
$dlg.AddExtension = $true
$helper = New-Object System.Windows.Forms.Form
$helper.TopMost = $true
$helper.WindowState = 'Minimized'
$helper.ShowInTaskbar = $false
$helper.Show()
$helper.Hide()
if ($dlg.ShowDialog($helper) -eq [System.Windows.Forms.DialogResult]::OK) {{
    Write-Output $dlg.FileName
}} else {{
    Write-Output '__CANCELADO__'
}}
$helper.Dispose()
"""
            import subprocess as _sp
            resultado = _sp.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                 "-NonInteractive", "-Command", ps_script],
                capture_output=True, text=True, timeout=300,
            )
            saida = resultado.stdout.strip()
            if saida == "__CANCELADO__":
                return None
            if saida:
                return saida
            # stdout vazio = PowerShell falhou; cai no fallback
        except Exception as exc:
            logger.warning("download_utils: PowerShell SaveFileDialog falhou — %s", exc)

    # ── 2. Fallback: tkinter (Linux/macOS dev ou PowerShell indisponivel) ─────
    try:
        import tkinter as tk
        from tkinter import filedialog

        _TIPOS = {
            "pdf":  [("Documento PDF",  "*.pdf"),  ("Todos os arquivos", "*.*")],
            "xlsx": [("Planilha Excel", "*.xlsx"), ("Todos os arquivos", "*.*")],
            "xls":  [("Planilha Excel", "*.xls"),  ("Todos os arquivos", "*.*")],
            "csv":  [("Arquivo CSV",    "*.csv"),  ("Todos os arquivos", "*.*")],
            "zip":  [("Arquivo ZIP",    "*.zip"),  ("Todos os arquivos", "*.*")],
            "docx": [("Documento Word", "*.docx"), ("Todos os arquivos", "*.*")],
            "png":  [("Imagem PNG",     "*.png"),  ("Todos os arquivos", "*.*")],
        }
        filetypes = _TIPOS.get(ext.lower(), [("Todos os arquivos", "*.*")])

        raiz = tk.Tk()
        raiz.withdraw()
        raiz.lift()
        raiz.attributes("-topmost", True)
        raiz.focus_force()

        caminho = filedialog.asksaveasfilename(
            parent=raiz,
            title="Salvar arquivo como...",
            initialfile=nome_sanitizado,
            defaultextension=f".{ext}" if ext else "",
            filetypes=filetypes,
        )
        raiz.destroy()
        return caminho or None

    except Exception as exc:
        logger.warning("download_utils: dialogo tkinter falhou — %s", exc)
        return None


def download_button(
    label: str,
    data: Union[bytes, str],
    file_name: str,
    mime: str = "application/octet-stream",
    use_container_width: bool = False,
    key: str = None,
    help: str = None,
    type: str = "secondary",
    width: str = None,   # 'stretch'|'content' — tem prioridade sobre use_container_width (legado)
) -> None:
    """
    Botão de download compatível com executável e navegador.

    No executável (PyInstaller + pywebview):
      • Salva o arquivo em exports/ imediatamente
      • Abre automaticamente com o programa padrão do Windows
      • Mostra mensagem de sucesso com o caminho

    No navegador:
      • Usa st.download_button normalmente
    """
    # Traduz use_container_width (legado, obsoleto no Streamlit 1.65) → width
    if width is None:
        width = "stretch" if use_container_width else "content"

    if _is_exe():
        # ── Modo executável ───────────────────────────────────────────────────
        if st.button(
            label,
            width=width,
            key=key,
            help=help or "Escolha onde salvar o arquivo",
            type=type,
        ):
            try:
                # ── Abre diálogo "Salvar como..." nativo do Windows ───────────
                destino_escolhido = _abrir_dialogo_salvar(file_name)

                if destino_escolhido is None:
                    # Usuário cancelou o diálogo — não salva nada
                    st.info("ℹ️ Download cancelado.")
                    return

                caminho = _salvar_em_destino(data, destino_escolhido)
                st.success(f"✅ Arquivo salvo em: `{caminho}`")
                logger.info("download_utils: arquivo salvo em %s", caminho)

                # Abre o arquivo no programa padrão do Windows
                try:
                    os.startfile(str(caminho))
                except Exception:
                    try:
                        os.startfile(str(caminho.parent))
                    except Exception:
                        pass

            except Exception as e:
                st.error(f"❌ Erro ao salvar arquivo: {e}")
                logger.exception("download_utils: erro ao salvar %s", file_name)
    else:
        # ── Modo navegador — st.download_button normal ────────────────────────
        st.download_button(
            label=label,
            data=data,
            file_name=file_name,
            mime=mime,
            width=width,
            key=key,
            help=help,
            type=type,
        )


# ─────────────────────────────────────────────────────────────────────────────
# botao_imprimir_pdf — abre a impressão do navegador com o PDF, sem baixar
# ─────────────────────────────────────────────────────────────────────────────

def _html_imprimir(dados: bytes, label: str) -> str:
    """Botão HTML que, no clique, monta o PDF num iframe invisível do app e chama a impressão.
    Tudo no navegador, sem rerun: funciona até dentro de `if st.button(...)`, onde um
    st.button de imprimir sumiria no clique. Blob e iframe ficam em window.parent, porque o
    iframe do botão é recriado pelo Streamlit."""
    import base64
    import html as _html
    b64 = base64.b64encode(dados).decode("ascii")
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html, body {{ margin: 0; padding: 0; background: transparent; overflow: hidden; }}
button {{ width: 100%; height: 40px; border-radius: 8px; cursor: pointer; font: inherit;
  font-size: 15px; border: 1px solid rgba(128,128,128,.35); background: transparent; }}
button:hover {{ border-color: #ff4b4b; color: #ff4b4b !important; }}
</style></head><body>
<button id="b" type="button" title="Abre a impressão do documento, sem baixar o arquivo">{_html.escape(label)}</button>
<script>(function () {{
  const p = window.parent, doc = p.document, b = document.getElementById("b");
  try {{
    const cs = p.getComputedStyle(doc.body);
    b.style.color = cs.color;
    b.style.fontFamily = cs.fontFamily;
  }} catch (e) {{}}
  b.addEventListener("click", function () {{
    const bin = atob("{b64}");
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const url = p.URL.createObjectURL(new p.Blob([bytes], {{type: "application/pdf"}}));
    const antigo = doc.getElementById("kit-imprimir-pdf");
    if (antigo) antigo.remove();
    const f = doc.createElement("iframe");
    f.id = "kit-imprimir-pdf";
    f.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
    f.onload = function () {{
      setTimeout(function () {{ f.contentWindow.focus(); f.contentWindow.print(); }}, 300);
    }};
    f.src = url;
    doc.body.appendChild(f);
  }});
}})();</script></body></html>"""


def botao_imprimir_pdf(dados: bytes, label: str = "🖨️ Imprimir") -> None:
    """Botão que abre a impressão do navegador com o PDF, sem baixar o arquivo.
    Usar logo depois do download do mesmo PDF."""
    if dados:
        st.iframe(_html_imprimir(dados, label), height=44)


# ─────────────────────────────────────────────────────────────────────────────
# plotly_chart — wrapper que substitui o botão 📷 nativo do plotly pelo diálogo
# ─────────────────────────────────────────────────────────────────────────────

def _tentar_gerar_png(fig) -> bytes | None:
    """Tenta exportar o gráfico Plotly como PNG via kaleido.

    Retorna os bytes da imagem se conseguir, ou None se kaleido não
    estiver disponível / não funcionar no ambiente atual.

    kaleido 0.2.x é self-contained (sem dependências externas).
    kaleido 1.x requer Chrome instalado — evitar para o exe.
    """
    try:
        import plotly.io as pio
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return pio.to_image(fig, format="png", scale=2)
    except Exception as exc:
        logger.warning("plotly_chart: kaleido indisponível — %s", exc)
        return None


def _salvar_como_html(fig, file_name: str) -> None:
    """Fallback quando kaleido não está disponível.

    Salva o gráfico como arquivo HTML interativo (sem dependências extras)
    e o abre no programa padrão. O usuário pode usar Ctrl+P no navegador
    para imprimir/salvar como PDF, ou Print Screen para capturar a imagem.
    """
    nome_html = Path(file_name).stem + ".html"
    destino = _abrir_dialogo_salvar(nome_html)
    if destino is None:
        st.info("ℹ️ Download cancelado.")
        return

    try:
        html_str = fig.to_html(
            include_plotlyjs="cdn",
            full_html=True,
            config={"displayModeBar": True, "scrollZoom": True},
        )
        caminho = _salvar_em_destino(html_str, destino)

        st.info(
            f"ℹ️ **kaleido não instalado** — gráfico salvo como HTML interativo.\n\n"
            f"📂 `{caminho}`\n\n"
            "No navegador que abrir: use **Ctrl+P → Salvar como PDF** "
            "ou **botão 📷 do gráfico** para exportar a imagem."
        )
        logger.info("plotly_chart: HTML salvo em %s (fallback sem kaleido)", caminho)

        try:
            os.startfile(str(caminho))
        except Exception:
            pass

    except Exception as exc:
        st.error(f"❌ Erro ao salvar HTML: {exc}")
        logger.exception("plotly_chart: falha no fallback HTML — %s", exc)


def plotly_chart(
    fig,
    file_name: str = "grafico.png",
    use_container_width: bool = True,
    key: str = None,
    height: int = None,
    width: str = None,   # aceita 'stretch'|'content' direto (evita conflito com **kwargs)
    **kwargs,
) -> None:
    """
    Substituto de ``st.plotly_chart`` com suporte a diálogo nativo de salvamento.

    No executável (PyInstaller + pywebview):
      • Oculta o botão 📷 nativo do plotly (que baixa direto em Downloads/)
      • Renderiza o gráfico sem a barra de download do plotly
      • Exibe botão "📷 Baixar PNG" abaixo do gráfico que:
          1. Converte o gráfico para PNG em memória via plotly.io.to_image()
          2. Abre diálogo nativo "Salvar como..." (tkinter)
          3. Salva no caminho escolhido e abre no visualizador padrão

    No navegador (modo dev):
      • Comportamento idêntico ao ``st.plotly_chart`` original
      • Botão 📷 nativo do plotly funciona normalmente

    Parâmetros
    ----------
    fig           — objeto go.Figure ou px.*
    file_name     — nome padrão sugerido no diálogo (ex: "escala_abril.png")
    use_container_width — mantido por compatibilidade; internamente converte para width
    key           — chave Streamlit para o botão de download
    height        — altura do gráfico em pixels (opcional)
    """
    # Traduz use_container_width → width (parâmetro canônico do Streamlit ≥ 1.40)
    # width explícito tem prioridade; evita duplicata quando caller passa width=...
    _width = width if width is not None else ("stretch" if use_container_width else "content")

    if _is_exe():
        # ── Modo executável: remove botão nativo, usa nosso diálogo ──────────
        config = {
            "modeBarButtonsToRemove": ["toImage"],   # remove câmera nativa
            "displaylogo": False,
            "responsive": True,
        }
        st.plotly_chart(
            fig,
            width=_width,
            config=config,
            **({"height": height} if height else {}),
            **kwargs,
        )

        # Botão "Baixar PNG" com diálogo
        # Chave única: combina key explícito, file_name e id() do fig
        # para evitar StreamlitDuplicateElementKey quando há vários gráficos
        # Chave única: contador global + key explícito + id do fig
        # Evita StreamlitDuplicateElementKey quando há vários gráficos na página
        _plotly_btn_counter[0] += 1
        _key = f"_plotly_dl_{_plotly_btn_counter[0]}_{key or file_name}"
        if st.button(
            "📷 Baixar PNG",
            key=_key,
            help=f"Salvar '{file_name}' — abre janela para escolher pasta",
        ):
            png_bytes = _tentar_gerar_png(fig)

            if png_bytes is not None:
                # ── Caminho feliz: kaleido disponível → salva PNG ─────────────
                ext_name = file_name
                destino = _abrir_dialogo_salvar(ext_name)
                if destino is None:
                    st.info("ℹ️ Download cancelado.")
                    return
                try:
                    caminho = _salvar_em_destino(png_bytes, destino)
                    st.success(f"✅ Imagem salva em: `{caminho}`")
                    logger.info("plotly_chart: PNG salvo em %s", caminho)
                    try:
                        os.startfile(str(caminho))
                    except Exception:
                        pass
                except Exception as exc:
                    st.error(f"❌ Erro ao salvar: {exc}")
                    logger.exception("plotly_chart: falha ao salvar PNG — %s", exc)
            else:
                # ── Fallback: kaleido ausente → salva HTML interativo ─────────
                _salvar_como_html(fig, file_name)

    else:
        # ── Modo navegador: comportamento original do plotly ─────────────────
        st.plotly_chart(
            fig,
            width=_width,
            **({"height": height} if height else {}),
            **kwargs,
        )
def reset_input(key: str) -> None:
    """
    Reseta um st.text_input sem causar StreamlitAPIException.

    O Streamlit proíbe escrever em session_state[key] após o widget
    com essa key ser renderizado. A solução oficial é usar uma chave
    com sufixo de geração — este helper gerencia isso automaticamente.

    Uso:
        # No text_input:
        _gen = st.session_state.get(f"_gen_{key}", 0)
        valor = st.text_input("Label", key=f"{key}_{_gen}")

        # No botão Limpar:
        if st.button("✕ Limpar"):
            reset_input("minha_chave")
            st.rerun()
    """
    import streamlit as _st
    gen_key = f"_gen_{key}"
    _st.session_state[gen_key] = _st.session_state.get(gen_key, 0) + 1


def get_input_key(key: str) -> str:
    """
    Retorna a chave atual do widget para um input gerenciado por reset_input().

    Uso:
        widget_key = get_input_key("busca")
        valor = st.text_input("Buscar", key=widget_key)
    """
    import streamlit as _st
    gen = _st.session_state.get(f"_gen_{key}", 0)
    return f"{key}_{gen}"

