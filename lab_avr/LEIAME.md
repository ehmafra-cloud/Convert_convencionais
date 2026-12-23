# Laboratório de reguladores ANATEM → PSCAD — versão 2 (protótipo)

O programa leva um controlador da base de dados até o PSCAD e permite testá-lo isoladamente.
A partir de uma única descrição do controlador (CDU do ANATEM), ele gera, em etapas registradas e visíveis na interface:

| Etapa | O que é gerado | Onde ver na interface | Pasta |
|---|---|---|---|
| 1. Base ANATEM | CDU em colunas do ANATEM (`DCDU … FIMCDU`) e figura do diagrama de blocos | abas *Diagrama de blocos* e *1. ANATEM (CDU)* | `saida/anatem` |
| 2. Fortran | componente do controlador, componente que chama a DLL, `ENSAIO_ENTRADAS` e `REGISTRO_SAIDAS` | aba *2. Fortran (PSCAD)* (escolha o arquivo) | `saida/fortran` |
| 3. DLL IEEE/CIGRÉ | código C, cabeçalhos, invólucro `cigre_pscad.c`, log de compilação e a DLL | aba *3. DLL IEEE/CIGRÉ*: tabela lida da própria DLL (`Model_GetInfo`) + fontes | `saida/dll` |
| 4. Projeto PSCAD | `.pscx` de ensaio e descrição do circuito | aba *4. Projeto PSCAD* | `saida/pscad` |
| 5. Testes na DLL | DLL executada pelo Python, sem PSCAD | aba *5. Testes* | `saida/testes` |
| 6. Testes no EMTDC | EMTDC via PSCAD em segundo plano ou executável direto | aba *5. Testes* | `saida/testes` |

O painel *Etapas geradas* (à esquerda) mostra ✔/✖/○ e o horário de cada etapa; clicar leva à aba correspondente.
O botão **Executar etapas 1→5** faz toda a cadeia sem PSCAD.

Controlador da base: **IEEE ST1A simplificado** (IEEE 421.5), com KC = 0, KF = 0, sem UEL/OEL e teto VT·VRMAX / VT·VRMIN
aplicado ao estado do amplificador. Parâmetros típicos e ilustrativos.

## Como executar
1. Python 3.10+ de **64 bits**: `pip install numpy matplotlib` (e `mhi-pscad` para usar o PSCAD).
2. Compilador C de 64 bits para a DLL: MinGW-w64 (gcc) ou Visual Studio com C++. O programa procura sozinho;
   se não achar, informe o `gcc.exe` ou o `vcvars64.bat` em *Opções*.
3. `executar.bat` (ou `python app.py`).

## Testes padrão (aba *5. Testes*)
O controlador é ensaiado isolado, em malha aberta: VT, DVREF e VS são impostos pelo ensaio.

| Teste | O que faz | Parâmetros padrão |
|---|---|---|
| Degrau de referência | degrau em DVREF | amplitude 0,01 pu; início 1 s; duração 10 s |
| Rampa de tensão | rampa em VT e depois patamar | amplitude 0,02 pu; início 1 s; rampa 2 s; duração 10 s |
| Afundamento de tensão | VT cai para a tensão residual e volta | residual 0,7 pu; início 1 s; falta 0,15 s; duração 5 s |

Selecione o teste na tabela, edite os parâmetros e clique em **Aplicar** (os resultados anteriores daquele teste são descartados).
O gráfico tem 3 painéis — entradas, EFD e VM — com todas as fontes sobrepostas (referência Python, DLL, EMTDC-Fortran, EMTDC-DLL).
Os tetos VT·VRMAX/VT·VRMIN só aparecem quando a resposta chega perto deles.

Critério de aprovação (erro máximo em EFD, VM e VERR em relação à referência Python):
DLL ≤ 1e-9 pu; EMTDC ≤ 1e-3 pu (folga para REAL de 4 bytes e para a amostragem do registro).
As curvas ficam em `saida/testes/<teste>_<fonte>.csv`.

## Projeto de ensaio no PSCAD
`ENSAIO_ENTRADAS` (lê `ensaio_entradas.txt`) → `ST1A_SIMPL_F` (Fortran puro) e `ST1A_SIMPL_DLL` (chama a DLL via `cigre_pscad.c`)
→ `REGISTRO_SAIDAS` (grava `ensaio_saidas.csv`). Trocar de teste é só trocar `ensaio_entradas.txt`: compila uma vez, roda os 3 testes.

O invólucro `cigre_pscad.c` carrega a DLL em tempo de execução (variável `LAB_DLL_PATH`, depois o caminho gravado na geração),
cria uma instância por componente e respeita o `FixedStepBaseSampleTime` declarado. Com `mhi.pscad` ele é incluído automaticamente;
no `.pscx` gerado sem o PSCAD, adicione-o em **Project Settings → Fortran → Additional Source Files** (ou em *Resources*).

## EMTDC sem abrir o PSCAD
Compile o projeto uma vez no PSCAD, ative *Start simulation manually*, rode e copie a linha de comando de *Details*.
Informe o executável (pasta temporária do projeto: `*.gf81`, `*.if18`, …) e os argumentos em *Execução do EMTDC*.

## Verificação (`python tests/verificar.py`)
**Parte A — consistência:** modelo da base sem problemas; modelo inválido detectado (nome > 6 caracteres, parâmetro inexistente,
faixa); parâmetro fora da faixa rejeitado; CDU com `DCDU`, `FIMCDU`, `999999` e linhas ≤ 80 colunas; Fortran ≤ 72 colunas e só ASCII;
`.pscx` é XML bem formado; testes padrão válidos; teste com duração negativa rejeitado.

**Parte B — cruzada** (3 testes padrão + degrau em VS), erro máximo obtido:

| Comparação | Erro |
|---|---|
| DLL × referência | ≤ 7e-18 |
| Fortran gerado (traduzido para Python) × referência | 0 |
| Invólucro `cigre_pscad.c`, REAL de 8 bytes | 0 |
| Invólucro, REAL de 4 bytes | ≤ 2,2e-6 |
| Leitura do ensaio em Fortran | 0 |

A interface foi exercitada sem tela (todos os botões, entradas inválidas e o EMTDC com um executável simulado).
**Ainda não verificado no PSCAD real:** compilação do Fortran e do `cigre_pscad.c`, abertura do `.pscx` gerado sem o PSCAD,
parâmetros de `mhi.pscad`, linha de comando real do EMTDC e o KIND do REAL usado pelo EMTDC.

## Cuidados
- **Arquitetura:** DLL e EMTDC com a mesma arquitetura (64 ou 32 bits). O GFortran 4.6 do PSCAD é de 32 bits.
- **Passo:** a DLL tem passo fixo igual ao passo informado. Se o passo mudar, a etapa 3 é refeita antes dos testes; use o mesmo passo no PSCAD.
- **Cabeçalhos:** a estrutura IEEE/CIGRÉ segue o TB 958 v1.1. Se tiver os cabeçalhos oficiais (Apêndice D), substitua os de `saida/dll`.
- A DLL é descarregada após cada uso, para permitir recompilar a etapa 3 no Windows sem fechar o programa.
