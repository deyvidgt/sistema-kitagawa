# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import scrolledtext
import threading
from pathlib import Path
from datetime import datetime
import sqlite3

# Importe o módulo do OCR (assumindo que está salvo como ocr_ponto_melhorado.py)
# from ocr_ponto_melhorado import processar_folha_ponto, DatabaseManager


class AplicacaoOCRPonto:
    """Interface gráfica para o sistema de OCR de folha de ponto"""

    def __init__(self, root):
        self.root = root
        self.root.title("Sistema de OCR - Folha de Ponto")
        self.root.geometry("900x700")

        # Variáveis
        self.arquivos_selecionados = []
        # ✅ FIX: era "folha_ponto.db" (banco separado, invisível para o sistema).
        # Agora usa o banco principal via Config — os registros OCR aparecem
        # nos relatórios, dashboard e cálculos normalmente.
        try:
            from config import Config as _Cfg
            self.db_path = str(_Cfg.db.get_db_path())
        except Exception:
            self.db_path = "ponto_funcionarios.db"
        self.processando = False

        # Configuração de estilo
        self.configurar_estilo()

        # Construir interface
        self.criar_interface()

    def configurar_estilo(self):
        """Configura o estilo da interface"""
        style = ttk.Style()
        style.theme_use("clam")

        # Cores personalizadas
        style.configure(
            "Title.TLabel", font=("Arial", 16, "bold"), foreground="#2c3e50"
        )
        style.configure("Header.TLabel", font=("Arial", 10, "bold"))
        style.configure("Success.TLabel", foreground="#27ae60", font=("Arial", 9))
        style.configure("Error.TLabel", foreground="#e74c3c", font=("Arial", 9))
        style.configure("Big.TButton", font=("Arial", 11))

    def criar_interface(self):
        """Cria todos os elementos da interface"""

        # Frame principal com padding
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Configuração de grid responsivo
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)

        # === SEÇÃO DE TÍTULO ===
        titulo_frame = ttk.Frame(main_frame)
        titulo_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 20))

        ttk.Label(
            titulo_frame,
            text="📄 Sistema de OCR - Folha de Ponto",
            style="Title.TLabel",
        ).pack()
        ttk.Label(
            titulo_frame,
            text="Extraia automaticamente registros de ponto de imagens",
            foreground="#7f8c8d",
        ).pack()

        # === SEÇÃO DE SELEÇÃO DE FUNCIONÁRIO ===
        func_frame = ttk.LabelFrame(main_frame, text="Funcionário", padding="10")
        func_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        func_frame.columnconfigure(1, weight=1)

        ttk.Label(func_frame, text="Nome:").grid(
            row=0, column=0, sticky=tk.W, padx=(0, 5)
        )
        self.nome_var = tk.StringVar()
        nome_entry = ttk.Entry(func_frame, textvariable=self.nome_var, width=40)
        nome_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(0, 10))

        ttk.Button(
            func_frame,
            text="📋 Funcionários Cadastrados",
            command=self.mostrar_funcionarios,
        ).grid(row=0, column=2)

        # === SEÇÃO DE SELEÇÃO DE ARQUIVOS ===
        arquivo_frame = ttk.LabelFrame(
            main_frame, text="Arquivos de Imagem", padding="10"
        )
        arquivo_frame.grid(
            row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10)
        )
        arquivo_frame.columnconfigure(0, weight=1)
        arquivo_frame.rowconfigure(1, weight=1)
        main_frame.rowconfigure(2, weight=1)

        # Botões de arquivo
        btn_frame = ttk.Frame(arquivo_frame)
        btn_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 5))

        ttk.Button(
            btn_frame, text="➕ Adicionar Imagens", command=self.adicionar_arquivos
        ).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(
            btn_frame, text="🗑️ Limpar Lista", command=self.limpar_arquivos
        ).pack(side=tk.LEFT, padx=(0, 5))

        self.arquivo_label = ttk.Label(
            btn_frame, text="Nenhum arquivo selecionado", foreground="#95a5a6"
        )
        self.arquivo_label.pack(side=tk.LEFT, padx=(10, 0))

        # Lista de arquivos
        list_frame = ttk.Frame(arquivo_frame)
        list_frame.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        self.arquivo_listbox = tk.Listbox(
            list_frame, yscrollcommand=scrollbar.set, height=6, selectmode=tk.EXTENDED
        )
        self.arquivo_listbox.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.config(command=self.arquivo_listbox.yview)

        # === SEÇÃO DE OPÇÕES ===
        opcoes_frame = ttk.LabelFrame(main_frame, text="Opções", padding="10")
        opcoes_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=(0, 10))

        self.debug_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            opcoes_frame,
            text="Modo Debug (salvar imagens processadas)",
            variable=self.debug_var,
        ).pack(anchor=tk.W)

        # === SEÇÃO DE PROCESSAMENTO ===
        process_frame = ttk.Frame(main_frame)
        process_frame.grid(row=4, column=0, sticky=(tk.W, tk.E), pady=(0, 10))

        self.processar_btn = ttk.Button(
            process_frame,
            text="▶️ Processar Imagens",
            command=self.processar,
            style="Big.TButton",
        )
        self.processar_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.progress = ttk.Progressbar(process_frame, mode="indeterminate")
        self.progress.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # === SEÇÃO DE LOG ===
        log_frame = ttk.LabelFrame(
            main_frame, text="Log de Processamento", padding="10"
        )
        log_frame.grid(row=5, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        main_frame.rowconfigure(5, weight=2)

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=10, state="disabled", wrap=tk.WORD, font=("Consolas", 9)
        )
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # Botão limpar log
        ttk.Button(log_frame, text="Limpar Log", command=self.limpar_log).grid(
            row=1, column=0, sticky=tk.E, pady=(5, 0)
        )

        # === SEÇÃO DE BOTÕES INFERIORES ===
        bottom_frame = ttk.Frame(main_frame)
        bottom_frame.grid(row=6, column=0, sticky=(tk.W, tk.E))

        ttk.Button(
            bottom_frame, text="📊 Ver Registros", command=self.ver_registros
        ).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(
            bottom_frame, text="💾 Exportar para Excel", command=self.exportar_excel
        ).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(
            bottom_frame, text="⚙️ Configurações", command=self.configuracoes
        ).pack(side=tk.LEFT)

        self.adicionar_log(
            "Sistema iniciado. Pronto para processar folhas de ponto.", "info"
        )

    def adicionar_arquivos(self):
        """Abre diálogo para selecionar imagens"""
        arquivos = filedialog.askopenfilenames(
            title="Selecione as imagens da folha de ponto",
            filetypes=[
                ("Imagens", "*.png *.jpg *.jpeg *.tiff *.bmp"),
                ("Todos os arquivos", "*.*"),
            ],
        )

        if arquivos:
            for arquivo in arquivos:
                if arquivo not in self.arquivos_selecionados:
                    self.arquivos_selecionados.append(arquivo)
                    self.arquivo_listbox.insert(tk.END, Path(arquivo).name)

            self.atualizar_label_arquivos()
            self.adicionar_log(f"{len(arquivos)} arquivo(s) adicionado(s)", "success")

    def limpar_arquivos(self):
        """Limpa a lista de arquivos"""
        self.arquivos_selecionados.clear()
        self.arquivo_listbox.delete(0, tk.END)
        self.atualizar_label_arquivos()
        self.adicionar_log("Lista de arquivos limpa", "info")

    def atualizar_label_arquivos(self):
        """Atualiza o label com a contagem de arquivos"""
        count = len(self.arquivos_selecionados)
        if count == 0:
            self.arquivo_label.config(
                text="Nenhum arquivo selecionado", foreground="#95a5a6"
            )
        else:
            self.arquivo_label.config(
                text=f"{count} arquivo(s) selecionado(s)", foreground="#27ae60"
            )

    def processar(self):
        """Processa os arquivos selecionados"""
        if self.processando:
            return

        # Validações
        nome = self.nome_var.get().strip()
        if not nome:
            messagebox.showwarning(
                "Atenção", "Por favor, informe o nome do funcionário"
            )
            return

        if not self.arquivos_selecionados:
            messagebox.showwarning(
                "Atenção", "Por favor, selecione pelo menos uma imagem"
            )
            return

        # Desabilita botão e inicia progress
        self.processando = True
        self.processar_btn.config(state="disabled")
        self.progress.start(10)

        # Processa em thread separada
        thread = threading.Thread(target=self._processar_thread, args=(nome,))
        thread.daemon = True
        thread.start()

    def _processar_thread(self, nome):
        """Thread de processamento"""
        try:
            self.adicionar_log(f"\n{'='*60}", "info")
            self.adicionar_log(f"Iniciando processamento para: {nome}", "info")
            self.adicionar_log(
                f"Total de arquivos: {len(self.arquivos_selecionados)}", "info"
            )

            total_extraidos = 0
            total_salvos = 0
            total_erros = 0

            for i, arquivo in enumerate(self.arquivos_selecionados, 1):
                self.adicionar_log(
                    f"\n[{i}/{len(self.arquivos_selecionados)}] Processando: {Path(arquivo).name}",
                    "info",
                )

                try:
                    # Aqui você chamaria a função real:
                    # resultado = processar_folha_ponto(
                    #     image_path=arquivo,
                    #     nome_funcionario=nome,
                    #     db_path=self.db_path,
                    #     debug=self.debug_var.get()
                    # )

                    # SIMULAÇÃO para demonstração (remova isso em produção)
                    import time

                    time.sleep(1)
                    resultado = {
                        "sucesso": True,
                        "registros_extraidos": 5,
                        "registros_salvos": 5,
                        "registros_duplicados": 0,
                        "mensagem": "Processamento simulado com sucesso",
                    }
                    # FIM DA SIMULAÇÃO

                    if resultado["sucesso"]:
                        self.adicionar_log(f"  ✓ {resultado['mensagem']}", "success")
                        self.adicionar_log(
                            f"    Extraídos: {resultado['registros_extraidos']}, "
                            f"Salvos: {resultado['registros_salvos']}, "
                            f"Duplicados: {resultado['registros_duplicados']}",
                            "info",
                        )
                        total_extraidos += resultado["registros_extraidos"]
                        total_salvos += resultado["registros_salvos"]
                    else:
                        self.adicionar_log(
                            f"  ✗ Erro: {resultado['mensagem']}", "error"
                        )
                        total_erros += 1

                except Exception as e:
                    self.adicionar_log(f"  ✗ Erro ao processar: {str(e)}", "error")
                    total_erros += 1

            # Resumo final
            self.adicionar_log(f"\n{'='*60}", "info")
            self.adicionar_log("PROCESSAMENTO CONCLUÍDO", "success")
            self.adicionar_log(
                f"Total de registros extraídos: {total_extraidos}", "info"
            )
            self.adicionar_log(f"Total de registros salvos: {total_salvos}", "info")
            self.adicionar_log(f"Arquivos com erro: {total_erros}", "info")

            if total_erros == 0:
                messagebox.showinfo(
                    "Sucesso",
                    f"Processamento concluído!\n\n"
                    f"Registros extraídos: {total_extraidos}\n"
                    f"Registros salvos: {total_salvos}",
                )
            else:
                messagebox.showwarning(
                    "Concluído com avisos",
                    f"Processamento concluído com alguns erros.\n\n"
                    f"Registros salvos: {total_salvos}\n"
                    f"Arquivos com erro: {total_erros}\n\n"
                    f"Verifique o log para detalhes.",
                )

        finally:
            # Reabilita botão e para progress
            self.root.after(0, self._finalizar_processamento)

    def _finalizar_processamento(self):
        """Finaliza o processamento (chamado na thread principal)"""
        self.progress.stop()
        self.processar_btn.config(state="normal")
        self.processando = False

    def adicionar_log(self, mensagem, tipo="info"):
        """Adiciona mensagem ao log"""

        def _add():
            self.log_text.config(state="normal")

            timestamp = datetime.now().strftime("%H:%M:%S")

            # Define cor baseada no tipo
            if tipo == "error":
                tag = "error"
                self.log_text.tag_config("error", foreground="#e74c3c")
            elif tipo == "success":
                tag = "success"
                self.log_text.tag_config("success", foreground="#27ae60")
            else:
                tag = "info"
                self.log_text.tag_config("info", foreground="#2c3e50")

            self.log_text.insert(tk.END, f"[{timestamp}] {mensagem}\n", tag)
            self.log_text.see(tk.END)
            self.log_text.config(state="disabled")

        self.root.after(0, _add)

    def limpar_log(self):
        """Limpa o log"""
        self.log_text.config(state="normal")
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state="disabled")

    def mostrar_funcionarios(self):
        """Mostra lista de funcionários cadastrados"""
        try:
            # ✅ FIX: timeout=30 adicionado — sem timeout pode travar se outro processo
            # tiver o banco com lock (ex: Streamlit escrevendo ao mesmo tempo).
            with sqlite3.connect(self.db_path, timeout=30) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT nome, matricula, cargo FROM funcionarios ORDER BY nome"
                )
                funcionarios = cursor.fetchall()

            if not funcionarios:
                messagebox.showinfo(
                    "Funcionários", "Nenhum funcionário cadastrado ainda."
                )
                return

            # Cria janela
            janela = tk.Toplevel(self.root)
            janela.title("Funcionários Cadastrados")
            janela.geometry("500x400")

            # Lista
            frame = ttk.Frame(janela, padding="10")
            frame.pack(fill=tk.BOTH, expand=True)

            tree = ttk.Treeview(
                frame, columns=("Nome", "Matrícula", "Cargo"), show="headings"
            )
            tree.heading("Nome", text="Nome")
            tree.heading("Matrícula", text="Matrícula")
            tree.heading("Cargo", text="Cargo")

            for func in funcionarios:
                tree.insert("", tk.END, values=func)

            tree.pack(fill=tk.BOTH, expand=True)

            # Botão selecionar
            def selecionar():
                selecionado = tree.selection()
                if selecionado:
                    valores = tree.item(selecionado[0])["values"]
                    self.nome_var.set(valores[0])
                    janela.destroy()

            ttk.Button(frame, text="Selecionar", command=selecionar).pack(pady=(10, 0))

        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao buscar funcionários: {str(e)}")

    def ver_registros(self):
        """Abre janela para visualizar registros"""
        messagebox.showinfo(
            "Em Desenvolvimento", "Funcionalidade de visualização em desenvolvimento"
        )

    def exportar_excel(self):
        """Exporta registros para Excel"""
        messagebox.showinfo(
            "Em Desenvolvimento", "Funcionalidade de exportação em desenvolvimento"
        )

    def configuracoes(self):
        """Abre janela de configurações"""
        messagebox.showinfo(
            "Em Desenvolvimento", "Funcionalidade de configurações em desenvolvimento"
        )


def main():
    """Função principal"""
    root = tk.Tk()
    _app = AplicacaoOCRPonto(root)
    root.mainloop()


if __name__ == "__main__":
    main()
