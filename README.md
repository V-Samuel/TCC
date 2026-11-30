# Motor de Interoperabilidade e Borda em Saúde (TCC)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white)
![HL7 FHIR](https://img.shields.io/badge/HL7%20FHIR-R4-FF6F00?logo=fhir&logoColor=white)
![IPFS](https://img.shields.io/badge/IPFS-Kubo-65C2CB?logo=ipfs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![AWS Textract](https://img.shields.io/badge/OCR-Mock%20%7C%20AWS%20Textract-232F3E?logo=amazonaws&logoColor=white)

> **Trabalho de Conclusão de Curso (TCC)** — Back-end de Borda (*Edge Computing*) em Python voltado à ingestão, extração textual (OCR), armazenamento descentralizado endereçado por conteúdo (**IPFS**) e interoperabilidade clínica padronizada em **HL7 FHIR R4** (**HAPI FHIR**).

---

## Sumário

1. [Contextualização e Problema](#1-contextualização-e-problema)
2. [Objetivos do Trabalho](#2-objetivos-do-trabalho)
3. [Arquitetura da Solução e Fluxo de Processamento](#3-arquitetura-da-solução-e-fluxo-de-processamento)
4. [Stack Tecnológica](#4-stack-tecnológica)
5. [Estrutura do Projeto](#5-estrutura-do-projeto)
6. [Pré-requisitos e Guia de Execução](#6-pré-requisitos-e-guia-de-execução)
7. [Especificação da API REST](#7-especificação-da-api-rest)
8. [Modelagem HL7 FHIR R4 (`DocumentReference`)](#8-modelagem-hl7-fhir-r4-documentreference)
9. [Arquitetura Desacoplada de OCR (Mock → AWS Textract)](#9-arquitetura-desacoplada-de-ocr-mock--aws-textract)
10. [Validação e Testes Ponta a Ponta (E2E)](#10-validação-e-testes-ponta-a-ponta-e2e)
11. [Considerações de Segurança, Privacidade (LGPD) e Trabalhos Futuros](#11-considerações-de-segurança-privacidade-lgpd-e-trabalhos-futuros)
12. [Autor](#12-autor)

---

## 1. Contextualização e Problema

Em unidades de saúde periféricas — como Unidades Básicas de Saúde (UBS), ambulatórios, clínicas regionais e postos de atendimento — uma parcela significativa dos documentos clínicos (encaminhamentos, laudos, exames e prescrições) ainda circula em papel ou em arquivos digitalizados sem padronização semântica.

Arquiteturas puramente centralizadas em nuvem enfrentam desafios recorrentes nesses cenários:

- **Dependência de conectividade constante:** instabilidades de rede comprometem a captura e o registro imediato no ponto de atendimento.
- **Ausência de garantia de integridade do binário:** arquivos armazenados apenas por caminho ou nome em servidores tradicionais podem ser sobrescritos ou adulterados sem detecção trivial.
- **Silos informacionais e baixa interoperabilidade:** PDFs e imagens isoladas não permitem busca estruturada nem troca padronizada entre sistemas de prontuário eletrônico (PEP).

Este projeto de TCC propõe e implementa um **Motor de Interoperabilidade e Borda em Saúde**, combinando quatro pilares:

1. **Computação de Borda (*Edge Computing*):** API assíncrona em **FastAPI** executando localmente próxima ao scanner ou estação clínica.
2. **Armazenamento Descentralizado por Conteúdo (IPFS):** cada documento binário recebe um *Content Identifier* (**CID**) criptográfico único e imutável derivado do seu próprio conteúdo.
3. **Extração Textual Desacoplada (OCR):** camada abstrata (`BaseOCRService`) capaz de operar offline em modo de desenvolvimento (`MockOCRService`) ou integrada em nuvem (`AWSTextractOCRService`).
4. **Interoperabilidade Clínica (HL7 FHIR R4):** indexação padronizada no servidor **HAPI FHIR JPA Server** por meio do recurso `DocumentReference` com codificação internacional **LOINC (`57133-1`)**, referenciando o documento original via URI `ipfs://<CID>`.

---

## 2. Objetivos do Trabalho

### Objetivo Geral
Projetar e implementar um motor de borda (back-end Python assíncrono) capaz de ingerir documentos médicos digitalizados, garantir integridade e endereçamento por conteúdo via IPFS, extrair texto clínico via OCR intercambiável e publicar metadados interoperáveis no padrão HL7 FHIR R4.

### Objetivos Específicos
- Validar a ingestão multimídia de documentos digitalizados nos formatos **JPEG** (`image/jpeg`, `image/jpg`), **PNG** (`image/png`) e **PDF** (`application/pdf`), incluindo inferência de tipo MIME pela extensão do arquivo.
- Persistir os arquivos binários de forma descentralizada em um nó **IPFS Kubo** local via API HTTP RPC (`/api/v0/add`), obtendo o CID e a URL de acesso no Gateway.
- Implementar uma arquitetura desacoplada de OCR baseada nos padrões *Strategy* e *Factory*, alternando por configuração entre o simulador clínico local (`MockOCRService`) e a integração real com **AWS Textract** (`AWSTextractOCRService`).
- Modelar e serializar o recurso clínico **HL7 FHIR R4 `DocumentReference`** com terminologia **LOINC `57133-1`** (*Referral note*) e categoria `clinical-note`, vinculando o texto transcrito e o ponteiro `ipfs://<CID>`.
- Persistir os metadados padronizados em um **HAPI FHIR JPA Server** conteinerizado via **Docker Compose** com armazenamento persistente em banco **H2**.
- Disponibilizar monitoramento em tempo real das dependências externas (`GET /api/v1/health`) e script de validação automatizada ponta a ponta (`test_flow.py`).

---

## 3. Arquitetura da Solução e Fluxo de Processamento

### Diagrama de Arquitetura

```mermaid
flowchart LR
    Client["Cliente / Scanner / Web App"] -->|POST /api/v1/documentos/processar| API["Motor de Borda (FastAPI / Python)"]

    subgraph Edge["Infraestrutura de Borda Local"]
        API -->|1. /api/v0/add| IPFS["IPFS Kubo Local<br/>RPC :5001 | Gateway :8081"]
        API -->|2. extract_text| OCR["Módulo OCR Desacoplado<br/>Mock local ou AWS Textract"]
        API -->|3. POST /DocumentReference| FHIR["HAPI FHIR JPA Server R4<br/>Docker :8080/fhir"]
    end

    FHIR -.->|Persiste metadados| DB[("H2 Database<br/>Volume Docker")]
    Client -.->|Consulta binário via CID| IPFS
```

### Fluxo de Processamento (`POST /api/v1/documentos/processar`)

Implementado em [`app/main.py`](app/main.py), o pipeline executa cinco etapas sequenciais para cada documento enviado:

1. **Validação de Ingestão e MIME Type:**
   - Aceita `image/jpeg`, `image/jpg`, `image/png` e `application/pdf`.
   - Caso o cliente envie `application/octet-stream` ou omita o tipo MIME, o motor tenta inferi-lo automaticamente a partir da extensão do arquivo via `mimetypes.guess_type`.
   - Rejeita tipos não suportados com **HTTP 415** e arquivos vazios (`0 bytes`) com **HTTP 400**.
2. **Persistência Descentralizada no IPFS (`IPFSService.add_file`):**
   - Envia os bytes do arquivo de forma assíncrona (`httpx.AsyncClient`) para `POST {IPFS_RPC_URL}/add` (`/api/v0/add`).
   - Processa a resposta JSON/NDJSON retornada pelo daemon Kubo para extrair o hash criptográfico (**CID**) e compõe a URI canônica `ipfs://<CID>` e a URL HTTP do Gateway local (`{IPFS_GATEWAY_URL}/<CID>`).
3. **Extração Textual via OCR (`BaseOCRService.extract_text`):**
   - Seleciona em tempo de inicialização o provedor configurado em `OCR_PROVIDER` (`mock` ou `aws_textract`).
   - No modo `mock`, gera uma transcrição clínica estruturada de nota de encaminhamento; no modo `aws_textract`, executa `client.detect_document_text` via `boto3` em thread assíncrona (`asyncio.to_thread`) agrupando os blocos `LINE`.
4. **Serialização HL7 FHIR R4 (`FHIRService.build_document_reference_payload`):**
   - Constrói o JSON do recurso `DocumentReference` com `status="current"`, `docStatus="final"`, código LOINC `57133-1`, categoria `clinical-note`, identificação do paciente em `subject.display`, carimbo UTC ISO-8601 em `date`, transcrição OCR em `description` e anexo apontando para `ipfs://<CID>`.
5. **Persistência no HAPI FHIR e Resposta Consolidada (`FHIRService.create_document_reference`):**
   - Envia `POST {FHIR_BASE_URL}/DocumentReference` com cabeçalhos `Content-Type: application/fhir+json` e `Accept: application/fhir+json`.
   - Extrai o identificador do recurso criado a partir do corpo JSON (`id`) ou, alternativamente, do cabeçalho HTTP `Location`.
   - Retorna **HTTP 200** com o objeto `DocumentoProcessadoResponse` consolidando CID, URI IPFS, URL do Gateway, texto OCR, ID/URL do recurso FHIR, metadados do arquivo e payload FHIR gerado.

---

## 4. Stack Tecnológica

| Componente | Tecnologia / Biblioteca | Papel no Projeto |
| :--- | :--- | :--- |
| **API Web Assíncrona** | `FastAPI >= 0.110.0` | Exposição dos endpoints REST, validação de entrada, tratamento de exceções e documentação OpenAPI/Swagger |
| **Servidor ASGI** | `Uvicorn[standard] >= 0.28.0` | Execução assíncrona do motor Python na borda |
| **Upload Multipart** | `python-multipart >= 0.0.9` | Suporte ao recebimento de formulários e arquivos binários (`UploadFile`, `Form`) |
| **Cliente HTTP Assíncrono** | `HTTPX >= 0.27.0` | Comunicação não bloqueante com IPFS Kubo RPC, HAPI FHIR R4 e testes E2E |
| **Validação e Configuração** | `Pydantic >= 2.6.0` & `pydantic-settings >= 2.2.0` | Schemas tipados de resposta (`app/schemas.py`) e leitura centralizada de variáveis `.env` (`app/config.py`) |
| **Armazenamento Descentralizado** | **IPFS Kubo / IPFS Desktop** | Persistência imutável e endereçamento por conteúdo (CID) via HTTP RPC (`:5001`) e Gateway (`:8081`) |
| **Servidor Interoperável** | **HAPI FHIR JPA Server (`hapiproject/hapi:latest`)** | Repositório clínico compatível com HL7 FHIR R4 via **Docker Compose** e banco **H2** persistido em volume |
| **OCR em Nuvem (Opcional)** | `boto3 >= 1.34.0` (**AWS Textract**) | Extração real de texto de imagens e PDFs de página única quando habilitado via `.env` |

---

## 5. Estrutura do Projeto

```text
TCC/
├── app/
│   ├── __init__.py                # Metadados do pacote e versão (1.0.0)
│   ├── config.py                  # Settings (pydantic-settings) e singleton em cache
│   ├── main.py                    # Instância FastAPI, CORS, lifespan, rotas e handlers
│   ├── schemas.py                 # Modelos Pydantic de resposta e health check
│   └── services/
│       ├── __init__.py            # Exportação dos serviços de domínio
│       ├── fhir_service.py        # Construção de DocumentReference e cliente HAPI FHIR
│       ├── ipfs_service.py        # Cliente HTTP assíncrono para IPFS Kubo (/add, /version)
│       └── ocr_service.py         # Interface BaseOCRService, MockOCRService e AWSTextractOCRService
├── .env.example                   # Modelo de variáveis de ambiente
├── .gitignore                     # Exclusões de ambiente virtual, segredos (.env) e cache
├── docker-compose.yml             # Orquestração do HAPI FHIR JPA Server com volume H2
├── requirements.txt               # Dependências Python do projeto
├── test_flow.py                   # Script de teste automatizado ponta a ponta (E2E)
└── README.md                      # Documentação técnica e acadêmica do TCC
```

---

## 6. Pré-requisitos e Guia de Execução

### Pré-requisitos
- **Python 3.10+**
- **Docker** e **Docker Compose** (para o servidor HAPI FHIR R4)
- **IPFS Desktop** ou **Kubo Daemon** ativo localmente com:
  - API RPC em `http://127.0.0.1:5001/api/v0`
  - Gateway HTTP em `http://127.0.0.1:8081/ipfs`

### Passo 1: Clonar o repositório
```bash
git clone https://github.com/V-Samuel/TCC.git
cd TCC
```

### Passo 2: Subir o servidor HAPI FHIR R4 (Docker)
O arquivo [`docker-compose.yml`](docker-compose.yml) configura o container `hapi-fhir` (`hapiproject/hapi:latest`) na porta `8080`, utilizando banco H2 embarcado persistido no volume Docker `hapi-fhir-storage`:

```bash
docker compose up -d
```

Após a inicialização, o endpoint base ficará disponível em `http://localhost:8080/fhir` (e o CapabilityStatement em `http://localhost:8080/fhir/metadata`).

### Passo 3: Iniciar o nó IPFS local
Certifique-se de que o **IPFS Desktop** esteja aberto ou execute o daemon Kubo pelo terminal:

```bash
ipfs daemon
```

### Passo 4: Criar o ambiente virtual e instalar dependências
No PowerShell (Windows):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

No Linux / macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Passo 5: Configurar variáveis de ambiente (`.env`)
Crie o arquivo `.env` a partir do modelo [`.env.example`](.env.example):

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

```bash
# Linux / macOS
cp .env.example .env
```

#### Variáveis de Ambiente

| Variável | Padrão (`.env.example`) | Descrição |
| :--- | :--- | :--- |
| `PROJECT_NAME` | `"Motor de Interoperabilidade e Borda em Saúde"` | Nome exibido na API e no Swagger |
| `VERSION` | `"1.0.0"` | Versão do serviço |
| `API_PREFIX` | `"/api/v1"` | Prefixo das rotas versionadas |
| `HOST` | `"0.0.0.0"` | Endereço de bind do servidor ASGI |
| `PORT` | `8000` | Porta HTTP da aplicação FastAPI |
| `DEBUG` | `True` | Flag de modo de depuração |
| `IPFS_RPC_URL` | `"http://127.0.0.1:5001/api/v0"` | URL base da API RPC do IPFS Kubo |
| `IPFS_GATEWAY_URL` | `"http://127.0.0.1:8081/ipfs"` | URL base do Gateway HTTP do IPFS |
| `FHIR_BASE_URL` | `"http://localhost:8080/fhir"` | URL base do servidor HAPI FHIR R4 |
| `OCR_PROVIDER` | `"mock"` | Provedor OCR ativo (`mock` ou `aws_textract`) |
| `AWS_REGION` | `"us-east-1"` | Região AWS para o Textract |
| `AWS_ACCESS_KEY_ID` | `""` | Chave de acesso AWS (necessária se `OCR_PROVIDER="aws_textract"`) |
| `AWS_SECRET_ACCESS_KEY` | `""` | Chave secreta AWS (necessária se `OCR_PROVIDER="aws_textract"`) |

### Passo 6: Executar a aplicação
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Acesse a documentação interativa OpenAPI (Swagger UI) em:
- **http://localhost:8000/docs**

---

## 7. Especificação da API REST

### 7.1. Metadados do Serviço — `GET /`
Retorna identificação básica do motor e caminhos de descoberta:

```json
{
  "sistema": "Motor de Interoperabilidade e Borda em Saúde",
  "versao": "1.0.0",
  "documentacao_interativa": "/docs",
  "health_check": "/api/v1/health",
  "endpoint_processamento": "/api/v1/documentos/processar"
}
```

### 7.2. Monitoramento e Integridade — `GET /api/v1/health`
Consulta em tempo real o nó IPFS (`POST /api/v0/version`) e o servidor HAPI FHIR (`GET /metadata`), retornando `status: "operacional"` quando ambos estão disponíveis ou `"degradado"` caso contrário:

```json
{
  "status": "operacional",
  "versao": "1.0.0",
  "timestamp": "2026-10-14T18:10:00.000000Z",
  "servicos": {
    "ipfs": {
      "disponivel": true,
      "url": "http://127.0.0.1:5001/api/v0",
      "detalhes": "0.43.1"
    },
    "hapi_fhir": {
      "disponivel": true,
      "url": "http://localhost:8080/fhir",
      "detalhes": "FHIR 4.0.1"
    }
  }
}
```

### 7.3. Processamento de Documento Médico — `POST /api/v1/documentos/processar`
- **Content-Type:** `multipart/form-data`
- **Campos do formulário:**
  - `arquivo` *(obrigatório, binário)*: Documento nos formatos `image/jpeg`, `image/jpg`, `image/png` ou `application/pdf`.
  - `paciente_identificador` *(obrigatório, string)*: Identificador do paciente (ex.: CPF, CNS ou código institucional).
  - `descricao_documento` *(opcional, string)*: Título/descrição curta do documento (padrão: `"Documento Médico Digitalizado"`).

#### Exemplo de requisição (`curl`)
```bash
curl -X POST "http://localhost:8000/api/v1/documentos/processar" \
  -F "arquivo=@encaminhamento.pdf" \
  -F "paciente_identificador=PAC-BR-2026-98741" \
  -F "descricao_documento=Encaminhamento Cardiológico Digitalizado na UBS"
```

#### Exemplo de resposta (`HTTP 200 OK`)
```json
{
  "status": "sucesso",
  "mensagem": "Documento digitalizado processado com sucesso, persistido no IPFS e indexado no FHIR.",
  "paciente_identificador": "PAC-BR-2026-98741",
  "cid": "bafkreibrxqor5qiyv3uzbhiz67l6mfdzf3yvwmcsvfesslicmxphfs3a4y",
  "ipfs_uri": "ipfs://bafkreibrxqor5qiyv3uzbhiz67l6mfdzf3yvwmcsvfesslicmxphfs3a4y",
  "gateway_url": "http://127.0.0.1:8081/ipfs/bafkreibrxqor5qiyv3uzbhiz67l6mfdzf3yvwmcsvfesslicmxphfs3a4y",
  "texto_transcrito": "=== RELATÓRIO CLÍNICO DE ENCAMINHAMENTO (LOINC 57133-1) ===\n...",
  "fhir_resource_id": "1001",
  "fhir_resource_url": "http://localhost:8080/fhir/DocumentReference/1001",
  "timestamp": "2026-10-14T18:10:05.123456Z",
  "detalhes_arquivo": {
    "nome_arquivo": "encaminhamento.pdf",
    "tamanho_bytes": 45120,
    "content_type": "application/pdf"
  },
  "fhir_payload": {
    "resourceType": "DocumentReference",
    "status": "current",
    "docStatus": "final"
  }
}
```

### 7.4. Tratamento de Erros e Códigos HTTP

Os handlers globais de exceções de domínio em [`app/main.py`](app/main.py) retornam respostas estruturadas com `erro`, `detalhes` e `etapa`:

| Código HTTP | Condição / Exceção | Etapa | Descrição |
| :--- | :--- | :--- | :--- |
| **400 Bad Request** | Arquivo com `0 bytes` | Validação | O arquivo enviado está vazio |
| **415 Unsupported Media Type** | MIME fora dos formatos permitidos | Validação | Formato diferente de JPEG, PNG ou PDF |
| **500 Internal Server Error** | `OCRError` | `ocr_extraction` | Falha de execução ou credenciais no provedor de OCR |
| **502 Bad Gateway** | `IPFSUploadError` / `FHIRPersistenceError` | `ipfs_storage` / `fhir_persistence` | Erro ou rejeição retornada pelo nó IPFS ou servidor HAPI FHIR |
| **503 Service Unavailable** | `IPFSConnectionError` / `FHIRConnectionError` | `ipfs_storage` / `fhir_persistence` | Nó IPFS ou contêiner HAPI FHIR inacessível na rede |

---

## 8. Modelagem HL7 FHIR R4 (`DocumentReference`)

O método `FHIRService.build_document_reference_payload` em [`app/services/fhir_service.py`](app/services/fhir_service.py) constrói um recurso `DocumentReference` aderente ao padrão **HL7 FHIR R4**:

| Campo FHIR | Valor Atribuído | Padrão / Significado |
| :--- | :--- | :--- |
| `resourceType` | `"DocumentReference"` | Tipo do recurso HL7 FHIR R4 para indexação documental |
| `status` | `"current"` | Indica que a referência documental está ativa |
| `docStatus` | `"final"` | Indica que o conteúdo clínico é definitivo |
| `type.coding[0]` | `system`: `"http://loinc.org"`, `code`: `"57133-1"`, `display`: `"Referral note"` | Terminologia internacional **LOINC** para nota de encaminhamento |
| `category[0].coding[0]` | `system`: `"http://hl7.org/fhir/us/core/CodeSystem/us-core-documentreference-category"`, `code`: `"clinical-note"`, `display`: `"Clinical Note"` | Classificação na categoria de nota clínica |
| `subject.display` | `paciente_identificador` | Identificador textual do paciente associado ao documento |
| `date` | Timestamp UTC ISO-8601 | Data e hora exata da indexação na borda |
| `description` | `texto_ocr` | Transcrição textual completa extraída pelo serviço de OCR |
| `content[0].attachment.contentType` | `image/jpeg`, `image/jpg`, `image/png` ou `application/pdf` | Tipo MIME do binário original |
| `content[0].attachment.url` | `"ipfs://<CID>"` | Ponteiro criptográfico imutável para o arquivo no IPFS |
| `content[0].attachment.title` | `descricao_documento` | Título/descrição curta informada na ingestão |

---

## 9. Arquitetura Desacoplada de OCR (Mock → AWS Textract)

O módulo [`app/services/ocr_service.py`](app/services/ocr_service.py) aplica o princípio de **Inversão de Dependências** através da classe abstrata `BaseOCRService` e da função fábrica `get_ocr_service`:

- **`MockOCRService`** (`OCR_PROVIDER="mock"`): Padrão para desenvolvimento local e validação acadêmica sem consumo de créditos em nuvem. Gera uma transcrição clínica simulada de nota de encaminhamento ambulatorial (LOINC `57133-1`, sinais vitais, hipóteses diagnósticas CID-10 e conduta).
- **`AWSTextractOCRService`** (`OCR_PROVIDER="aws_textract"`, `"aws"` ou `"textract"`): Utiliza `boto3` (`detect_document_text`) para extrair texto real de imagens (`JPEG`, `PNG`) ou PDFs de página única diretamente a partir dos bytes em memória.

Como `boto3>=1.34.0` já integra o [`requirements.txt`](requirements.txt), basta atualizar o `.env` com suas credenciais e reiniciar o servidor Uvicorn:

```env
OCR_PROVIDER="aws_textract"
AWS_REGION="us-east-1"
AWS_ACCESS_KEY_ID="SUA_ACCESS_KEY_ID"
AWS_SECRET_ACCESS_KEY="SEU_SECRET_ACCESS_KEY"
```

---

## 10. Validação e Testes Ponta a Ponta (E2E)

Com o HAPI FHIR (Docker), o nó IPFS Kubo e a API FastAPI em execução, execute o script [`test_flow.py`](test_flow.py):

```bash
python test_flow.py
```

Opcionalmente, informe outra URL base da API como argumento:

```bash
python test_flow.py http://127.0.0.1:8000
```

O script valida integralmente as quatro etapas do fluxo de ponta a ponta:
1. **Conectividade da API (`GET /api/v1/health`):** verifica se a aplicação responde e exibe o status dos serviços.
2. **Ingestão de Documento (`POST /api/v1/documentos/processar`):** gera um PDF mínimo válido em memória e o envia para processamento do paciente `PAC-BR-2026-98741`.
3. **Integridade no Gateway IPFS:** realiza o download direto via `gateway_url` e compara o tamanho byte a byte com o PDF original enviado.
4. **Persistência no HAPI FHIR:** consulta `fhir_resource_url` com `Accept: application/fhir+json` confirmando o `id`, `subject` e a URL `ipfs://<CID>` persistida no recurso `DocumentReference`.

---

## 11. Considerações de Segurança, Privacidade (LGPD) e Trabalhos Futuros

Este repositório constitui um **protótipo funcional de TCC** com foco na validação da arquitetura de borda e interoperabilidade entre **IPFS**, **OCR** e **HL7 FHIR R4**. Para adoção em ambientes clínicos produtivos e conformidade plena com a **LGPD** (Lei nº 13.709/2018), recomenda-se incorporar em evoluções futuras:

- **Criptografia de Dados Sensíveis antes do IPFS:** cifrar o binário do documento (ex.: AES-256-GCM com gestão de chaves por instituição/paciente) antes de enviá-lo ao nó IPFS, evitando exposição de dados de saúde em nós públicos.
- **Rede IPFS Privada e Estratégia de Pinning:** configurar `swarm.key` entre os nós autorizados da rede de saúde e replicação/pinning gerenciado (ex.: IPFS Cluster) para garantia de disponibilidade.
- **Autenticação e Controle de Acesso:** proteger os endpoints da borda e o servidor FHIR com **OAuth 2.0 / OpenID Connect / SMART on FHIR**.
- **Referência Estruturada a Pacientes:** evoluir `subject.display` para `subject.reference` vinculado a um recurso `Patient` cadastrado ou consultado via MPI (*Master Patient Index*).
- **Operação *Offline-First* Resiliente:** adicionar fila local persistente (ex.: SQLite/Redis) para reenvio automático ao servidor FHIR central quando a unidade de borda operar temporariamente sem internet.

---

## 12. Autor

Desenvolvido por **V-Samuel** como Trabalho de Conclusão de Curso (TCC).

- Repositório: [https://github.com/V-Samuel/TCC](https://github.com/V-Samuel/TCC)
