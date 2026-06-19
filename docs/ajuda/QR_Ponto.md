> 📍 **Onde encontrar:** No menu lateral, acesse **Registrar Ponto** → aba **📱 QR Ponto**.

## QR Ponto — Batida pelo Celular

Permite que os colaboradores registrem o ponto escaneando um QR Code, sem precisar instalar nenhum aplicativo.

---

### Como Funciona

```
Fluxo completo:

  [Gestor]                    [Colaborador]
     |                              |
     | Gera QR Code                |
     | (válido 15 minutos)         |
     | Exibe na tela               |
     |   ou imprime                |
                                   |
                      Aponta a câmera para o QR
                                   |
                      Abre a página no navegador
                                   |
                      Seleciona o tipo de batida:
                        🟢 Entrada
                        🟡 Saída para Almoço
                        🔵 Retorno do Almoço
                        🔴 Saída
                                   |
                      Confirma — salvo com hora do servidor
```

---

### Gerar o QR Code (Gestor)

```
📱 QR Ponto
  1. O QR Code é gerado automaticamente
  2. Opções:
     - Exibir na tela (colaborador escaneia diretamente)
     - Imprimir e fixar no mural da empresa
  3. O QR expira em 15 minutos — gere um novo quando necessário
```

---

### Rastreabilidade

Todas as batidas via QR ficam registradas na **🔍 Auditoria** com:
- Nome do colaborador
- Tipo de batida (entrada/saída/almoço)
- Horário exato (hora do servidor, não do celular)
- Origem: "QR Ponto"

---

### Vantagens

| Situação | Benefício |
|----------|-----------|
| Colaboradores sem computador | Usam o próprio celular |
| Ponto na portaria | Imprima o QR e fixe na entrada |
| Sem app para instalar | Funciona em qualquer navegador |
| Horário confiável | Registrado pelo servidor, não pelo celular |

---

### Boas Práticas

- Gere um **novo QR** no início de cada período (entrada, almoço, saída)
- Em uso coletivo (mural), monitore para evitar uso indevido
- Combine com a **Auditoria** para detectar baterias no lugar do colega
