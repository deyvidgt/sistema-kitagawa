# -*- coding: utf-8 -*-
"""
utils/envio_leve.py — 📶 Envio de fotos/documentos com internet fraca (Portal do Colaborador)
===========================================================================================
Componente (st.components.v2) no lugar do st.file_uploader:
  • a foto é COMPACTADA no celular (JPEG até 1600 px, ~200 KB em vez de 3–12 MB);
  • o envio (tipo + dados do formulário + arquivos) fica GUARDADO no aparelho (IndexedDB)
    antes de sair; sai um por vez e só é apagado quando o servidor CONFIRMA;
  • sem confirmação (internet caiu), tenta de novo quando a conexão volta ou quando o Portal
    for aberto de novo — a pessoa não precisa refazer nada.
Cada envio tem um id único: se a confirmação se perder e ele chegar de novo, o servidor só
confirma (sem pedido duplicado). Cada envio guarda o dono: o Portal de outra pessoa no mesmo
aparelho não entrega o que não é dela.

Uso (Python):
    env = envio_leve("portal_atestado", tipo="atestado", dono=nome, meta={...}, pronto=ok, erro=msg)
    if env:
        try:  ... criar o pedido com env["arquivos"] ([{nome, mime, b64}]) e env["meta"] ...
        except ValueError as e: recusar(env["id"], str(e))
        else: confirmar(env["id"])
"""

from __future__ import annotations

import base64
import json
import logging

import streamlit as st

try:
    from utils.db import get_connection
except ImportError:
    from db import get_connection

logger = logging.getLogger(__name__)

MAX_ARQUIVOS = 6
MAX_MB = 8           # PDF (as fotos saem do celular com ~200 KB)
_ACEITA = "image/*,application/pdf"
_MIMES = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
_ACK = "_envio_leve_ack"
_RECUSADOS = "_envio_leve_recusados"

_CSS = """
.kit-envio { font-family: var(--st-font, sans-serif); color: var(--st-text-color, inherit); }
.kit-escolher { display: inline-block; cursor: pointer; border: 1px dashed var(--st-primary-color, #1a3a5c);
    border-radius: 8px; padding: 12px 16px; margin: 4px 0; font-weight: 600; color: var(--st-primary-color, #1a3a5c); }
.kit-enviar { display: block; margin-top: 8px; border: 0; border-radius: 8px; padding: 10px 16px; font-weight: 600;
    background: var(--st-primary-color, #1a3a5c); color: #fff; cursor: pointer; }
.kit-enviar:disabled { opacity: .45; cursor: default; }
.kit-item { font-size: .9rem; margin: 4px 0; }
.kit-item button { margin-left: 6px; border: 1px solid #c9d6e8; border-radius: 6px; background: transparent;
    color: inherit; cursor: pointer; }
.kit-espera { color: #b45309; } .kit-erro { color: #dc2626; }
.kit-msg { font-size: .85rem; color: #b45309; margin-top: 4px; }
"""

_JS = r"""
// Envio leve (Portal do Colaborador): compacta no aparelho, guarda numa fila (IndexedDB) e só apaga
// quando o servidor confirma. Um envio por vez; sem confirmação, tenta de novo (internet voltou,
// a cada 15 s ou na próxima vez que o Portal abrir).
// modo "form": escolher/compactar/guardar os arquivos de um pedido (tipo + meta vindos do Python).
// modo "fila": sem tela de escolha — entrega o que estiver guardado no aparelho para este dono.
const BANCO = "kit_envios", LOJA = "envios", LADO = 1600, QUALIDADE = 0.75, ESPERA_MS = 20000;

function abrirBanco() {
  return new Promise((ok, falha) => {
    const req = indexedDB.open(BANCO, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(LOJA, { keyPath: "id" });
    req.onsuccess = () => ok(req.result);
    req.onerror = () => falha(req.error);
  });
}
async function loja(modo, fn) {
  const db = await abrirBanco();
  return new Promise((ok, falha) => {
    const tx = db.transaction(LOJA, modo);
    const r = fn(tx.objectStore(LOJA));
    tx.oncomplete = () => ok(r && r.result);
    tx.onerror = () => falha(tx.error);
  });
}
const listar = () => loja("readonly", (s) => s.getAll());
const gravar = (e) => loja("readwrite", (s) => s.put(e));
const apagar = (id) => loja("readwrite", (s) => s.delete(id));

function paraB64(blob) {
  return new Promise((ok, falha) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",")[1]);
    r.onerror = () => falha(r.error);
    r.readAsDataURL(blob);
  });
}
async function compactar(arquivo, maxMb) {
  if (arquivo.type === "application/pdf" || /\.pdf$/i.test(arquivo.name)) {
    if (arquivo.size > maxMb * 1048576) throw new Error(`PDF maior que ${maxMb} MB`);
    return { nome: arquivo.name, mime: "application/pdf", b64: await paraB64(arquivo), kb: Math.round(arquivo.size / 1024) };
  }
  const img = await createImageBitmap(arquivo, { imageOrientation: "from-image" });
  const escala = Math.min(1, LADO / Math.max(img.width, img.height));
  const tela = document.createElement("canvas");
  tela.width = Math.round(img.width * escala);
  tela.height = Math.round(img.height * escala);
  tela.getContext("2d").drawImage(img, 0, 0, tela.width, tela.height);
  const blob = await new Promise((ok) => tela.toBlob(ok, "image/jpeg", QUALIDADE));
  const nome = arquivo.name.replace(/\.[^.]+$/, "") + ".jpg";
  return { nome, mime: "image/jpeg", b64: await paraB64(blob), kb: Math.round(blob.size / 1024) };
}

// Estado compartilhado entre as instâncias (formulário e fila) da página
const G = (window.__kitEnvio = window.__kitEnvio || { voando: {}, ultimo: null, timer: null });

async function processar(d, enviar, desenhar) {
  let envios;
  try { envios = await listar(); } catch (e) { desenhar && desenhar(null); return; }
  const meus = [];
  for (const e of envios) {
    if (e.dono !== d.dono) continue;
    if ((d.ack || []).includes(e.id)) { await apagar(e.id); delete G.voando[e.id]; continue; }
    const recusa = (d.recusados || {})[e.id];
    if (recusa && !e.erro) { e.erro = recusa; await gravar(e); }
    meus.push(e);
  }
  desenhar && desenhar(meus);
  const proximo = meus.find((e) => !e.erro);
  if (!proximo || !navigator.onLine) return;
  const voou = G.voando[proximo.id];
  if (voou && Date.now() - voou < ESPERA_MS) return;  // esperando a confirmação
  G.voando[proximo.id] = Date.now();
  enviar("envio", proximo);
}

export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  let raiz = parentElement.querySelector(".kit-envio");
  if (!raiz) {
    raiz = document.createElement("div");
    raiz.className = "kit-envio";
    raiz.innerHTML = data.modo === "form" ? `
      <label class="kit-escolher"><input type="file" multiple hidden><span></span></label>
      <div class="kit-sel"></div>
      <button class="kit-enviar" type="button">📤 Enviar ao RH</button>
      <div class="kit-msg"></div>
      <div class="kit-fila"></div>` : `<div class="kit-fila"></div>`;
    parentElement.appendChild(raiz);
    raiz.__sel = [];
  }
  const sel = raiz.__sel, fila = raiz.querySelector(".kit-fila");

  function desenharFila(meus) {
    fila.innerHTML = "";
    if (meus === null) { fila.textContent = "Este navegador não deixa guardar arquivos (modo anônimo?)."; return; }
    meus.forEach((e) => {
      const item = document.createElement("div");
      item.className = "kit-item " + (e.erro ? "kit-erro" : "kit-espera");
      item.textContent = e.erro
        ? `⚠️ ${e.meta && e.meta.titulo ? e.meta.titulo + ": " : ""}não aceito — ${e.erro} `
        : (navigator.onLine ? `⏳ Enviando ${e.meta && e.meta.titulo ? e.meta.titulo : "documento"}… `
                            : `📵 Sem internet — ${e.meta && e.meta.titulo ? e.meta.titulo : "documento"} guardado no celular; sai sozinho quando a internet voltar. `);
      if (e.erro) {
        const x = document.createElement("button");
        x.type = "button"; x.textContent = "Apagar";
        x.onclick = async () => { await apagar(e.id); rodar(); };
        item.appendChild(x);
      }
      fila.appendChild(item);
    });
  }
  const rodar = () => processar(data, setTriggerValue, desenharFila);
  G.ultimo = rodar;

  if (data.modo === "form") {
    const entrada = raiz.querySelector("input"), lista = raiz.querySelector(".kit-sel");
    const botao = raiz.querySelector(".kit-enviar"), msg = raiz.querySelector(".kit-msg");
    raiz.querySelector(".kit-escolher span").textContent = data.rotulo;
    entrada.accept = data.aceita;
    const desenharSelecao = () => {
      lista.innerHTML = "";
      sel.forEach((a, i) => {
        const item = document.createElement("div");
        item.className = "kit-item";
        item.textContent = `📎 ${a.nome} · ${a.kb} KB `;
        const x = document.createElement("button");
        x.type = "button"; x.textContent = "✕"; x.title = "Tirar";
        x.onclick = () => { sel.splice(i, 1); desenharSelecao(); };
        item.appendChild(x);
        lista.appendChild(item);
      });
      botao.disabled = !sel.length || !data.pronto;
      if (sel.length && !data.pronto) msg.textContent = data.erro || "";
      else if (msg.textContent === (data.erro || "")) msg.textContent = "";
    };
    entrada.onchange = async () => {
      msg.textContent = "Preparando…";
      for (const f of Array.from(entrada.files || [])) {
        if (sel.length >= data.max_arquivos) { msg.textContent = `No máximo ${data.max_arquivos} arquivos.`; break; }
        try { sel.push(await compactar(f, data.max_mb)); msg.textContent = ""; }
        catch (e) { msg.textContent = `${f.name}: ${e.message || e}`; }
      }
      entrada.value = "";
      desenharSelecao();
    };
    botao.onclick = async () => {
      if (!sel.length || !data.pronto) return;
      const envio = {
        id: (crypto.randomUUID && crypto.randomUUID()) || String(Date.now()) + Math.random().toString(16).slice(2),
        tipo: data.tipo, dono: data.dono, meta: data.meta, criado: new Date().toISOString(),
        arquivos: sel.map(({ nome, mime, b64 }) => ({ nome, mime, b64 })),
      };
      try { await gravar(envio); }  // primeiro guarda no aparelho
      catch (e) { msg.textContent = "Não foi possível guardar no celular: " + (e.message || e); return; }
      sel.length = 0;
      desenharSelecao();
      rodar();
    };
    desenharSelecao();
  }

  if (!G.timer) {
    G.timer = setInterval(() => G.ultimo && G.ultimo(), 15000);
    window.addEventListener("online", () => G.ultimo && G.ultimo());
    window.addEventListener("offline", () => G.ultimo && G.ultimo());
  }
  rodar();
}

"""

_componente = None


def _comp():
    global _componente
    if _componente is None:
        _componente = st.components.v2.component("kit_envio_leve", css=_CSS, js=_JS)
    return _componente


def _montar(chave: str, dono: str, modo: str, **extra) -> dict | None:
    ack = st.session_state.setdefault(_ACK, [])
    recusados = st.session_state.setdefault(_RECUSADOS, {})
    res = _comp()(key=chave, data={"modo": modo, "dono": dono, "ack": ack[-100:], "recusados": recusados,
                                  **extra}, on_envio_change=lambda: None)
    env = getattr(res, "envio", None)
    if not isinstance(env, dict) or env.get("dono") != dono or not env.get("id"):
        return None
    if env["id"] in ack or env["id"] in recusados:
        return None  # já tratado nesta sessão: o celular apaga ao receber o ack
    return env


def formulario(chave: str, *, tipo: str, dono: str, meta: dict, pronto: bool = True, erro: str = "",
               rotulo: str = "📷 Tirar foto ou escolher arquivo", aceita: str = _ACEITA,
               max_arquivos: int = MAX_ARQUIVOS) -> dict | None:
    """Campo de envio (fotos/PDF) de um pedido. Devolve um envio recebido (de qualquer tipo) ou None."""
    return _montar(chave, dono, "form", tipo=tipo, meta=meta, pronto=bool(pronto), erro=erro, rotulo=rotulo,
                   aceita=aceita, max_arquivos=max_arquivos, max_mb=MAX_MB)


def fila(chave: str, dono: str) -> dict | None:
    """Sem tela de escolha: entrega o que ficou guardado no aparelho (montar no topo do Portal)."""
    return _montar(chave, dono, "fila")


def confirmar(envio_id: str) -> None:
    """O pedido foi criado: o celular pode apagar o envio."""
    st.session_state.setdefault(_ACK, []).append(envio_id)


def recusar(envio_id: str, motivo: str) -> None:
    """Envio inválido: o celular mostra o motivo e deixa apagar."""
    st.session_state.setdefault(_RECUSADOS, {})[envio_id] = motivo


def arquivos(envio: dict) -> list[tuple[str, bytes]]:
    """[(nome, bytes)] do envio, conferindo tipo e tamanho. ValueError se algo não serve."""
    saida = []
    lista = envio.get("arquivos") or []
    if not lista:
        raise ValueError("nenhum arquivo")
    if len(lista) > MAX_ARQUIVOS:
        raise ValueError(f"no máximo {MAX_ARQUIVOS} arquivos")
    for a in lista:
        if a.get("mime") not in _MIMES:
            raise ValueError(f"tipo de arquivo não aceito: {a.get('nome', '')}")
        try:
            dados = base64.b64decode(a.get("b64") or "", validate=True)
        except Exception:
            raise ValueError(f"arquivo corrompido: {a.get('nome', '')}") from None
        if not dados or len(dados) > MAX_MB * 1024 * 1024:
            raise ValueError(f"arquivo vazio ou maior que {MAX_MB} MB: {a.get('nome', '')}")
        saida.append((str(a.get("nome") or "arquivo"), dados))
    return saida


def ja_recebido(envio_id: str) -> bool:
    """Esse envio já virou pedido? (o ack pode se perder e o celular mandar de novo)."""
    marca = json.dumps({"envio_id": envio_id}, ensure_ascii=False)[1:-1]  # '"envio_id": "…"'
    try:
        with get_connection() as conn:
            return bool(conn.execute("SELECT 1 FROM solicitacoes_aprovacao WHERE dados_json LIKE ? LIMIT 1",
                                     (f"%{marca}%",)).fetchall())
    except Exception as e:
        logger.error("envio_leve.ja_recebido: %s", e)
        return False
