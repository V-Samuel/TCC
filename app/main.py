from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import mimetypes
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.schemas import (
    DocumentoProcessadoResponse,
    HealthCheckResponse,
    MetadadosArquivo,
    ServicoStatus,
)
from app.services.fhir_service import (
    FHIRConnectionError,
    FHIRError,
    FHIRPersistenceError,
    FHIRService,
)
from app.services.ipfs_service import (
    IPFSConnectionError,
    IPFSError,
    IPFSService,
    IPFSUploadError,
)
from app.services.ocr_service import OCRError, get_ocr_service

# Configuração de logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("motor_borda")

settings: Settings = get_settings()

# Instâncias dos serviços
ipfs_service = IPFSService(
    rpc_url=settings.ipfs_rpc_url,
    gateway_url=settings.ipfs_gateway_url,
)
fhir_service = FHIRService(
    fhir_base_url=settings.fhir_base_url,
)
ocr_service = get_ocr_service(settings)

MIMETYPES_PERMITIDOS = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "application/pdf",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida da aplicação: log de inicialização e checagem de prontidão."""
    logger.info("=" * 70)
    logger.info(f"Iniciando {settings.project_name} v{settings.version}")
    logger.info(f"IPFS RPC: {settings.ipfs_rpc_url}")
    logger.info(f"IPFS Gateway: {settings.ipfs_gateway_url}")
    logger.info(f"HAPI FHIR Base: {settings.fhir_base_url}")
    logger.info(f"Provedor OCR ativo: {settings.ocr_provider}")
    logger.info("=" * 70)
    yield
    logger.info("Encerrando Motor de Borda em Saúde.")


app = FastAPI(
    title=settings.project_name,
    version=settings.version,
    description=(
        "Motor de Borda para captura, processamento OCR, arquivamento descentralizado "
        "no IPFS e publicação de metadados clínicos no padrão HL7 FHIR R4 (HAPI FHIR)."
    ),
    lifespan=lifespan,
)

# Configuração de CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Handlers de Exceções de Domínio
@app.exception_handler(IPFSConnectionError)
async def ipfs_conn_handler(request: Request, exc: IPFSConnectionError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"erro": "Falha de conexão com IPFS", "detalhes": str(exc), "etapa": "ipfs_storage"},
    )


@app.exception_handler(IPFSUploadError)
async def ipfs_upload_handler(request: Request, exc: IPFSUploadError):
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"erro": "Falha ao gravar arquivo no IPFS", "detalhes": str(exc), "etapa": "ipfs_storage"},
    )


@app.exception_handler(FHIRConnectionError)
async def fhir_conn_handler(request: Request, exc: FHIRConnectionError):
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"erro": "Falha de conexão com HAPI FHIR", "detalhes": str(exc), "etapa": "fhir_persistence"},
    )


@app.exception_handler(FHIRPersistenceError)
async def fhir_persist_handler(request: Request, exc: FHIRPersistenceError):
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"erro": "Falha na criação do recurso FHIR", "detalhes": str(exc), "etapa": "fhir_persistence"},
    )


@app.exception_handler(OCRError)
async def ocr_handler(request: Request, exc: OCRError):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"erro": "Falha no serviço de OCR", "detalhes": str(exc), "etapa": "ocr_extraction"},
    )


@app.get("/", tags=["Geral"])
async def root():
    """Ponto de entrada com metadados e documentação do motor."""
    return {
        "sistema": settings.project_name,
        "versao": settings.version,
        "documentacao_interativa": "/docs",
        "health_check": f"{settings.api_prefix}/health",
        "endpoint_processamento": f"{settings.api_prefix}/documentos/processar",
    }


@app.get(f"{settings.api_prefix}/health", response_model=HealthCheckResponse, tags=["Monitoramento"])
async def health_check():
    """Verifica a conectividade do motor com o IPFS e com o HAPI FHIR."""
    ipfs_status = await ipfs_service.check_health()
    fhir_status = await fhir_service.check_health()

    tudo_ok = ipfs_status.get("disponivel", False) and fhir_status.get("disponivel", False)

    return HealthCheckResponse(
        status="operacional" if tudo_ok else "degradado",
        versao=settings.version,
        timestamp=datetime.now(timezone.utc),
        servicos={
            "ipfs": ServicoStatus(
                disponivel=ipfs_status.get("disponivel", False),
                url=settings.ipfs_rpc_url,
                detalhes=ipfs_status.get("versao") or ipfs_status.get("detalhes"),
            ),
            "hapi_fhir": ServicoStatus(
                disponivel=fhir_status.get("disponivel", False),
                url=settings.fhir_base_url,
                detalhes=fhir_status.get("versao") or fhir_status.get("detalhes"),
            ),
        },
    )


@app.post(
    f"{settings.api_prefix}/documentos/processar",
    response_model=DocumentoProcessadoResponse,
    status_code=status.HTTP_200_OK,
    tags=["Interoperabilidade e Borda"],
    summary="Processa documento médico digitalizado, armazena no IPFS e indexa no HAPI FHIR",
)
async def processar_documento(
    arquivo: UploadFile = File(..., description="Arquivo binário (JPEG, PNG ou PDF)"),
    paciente_identificador: str = Form(..., description="Identificador ou código textual do paciente (ex: CPF, CNS, ID)"),
    descricao_documento: Optional[str] = Form(
        default="Documento Médico Digitalizado",
        description="Descrição curta do documento",
    ),
):
    """
    Fluxo completo de ingestão e interoperabilidade em saúde:
    1. **Validação de Entrada:** Valida o formato binário (JPEG, PNG ou PDF).
    2. **Armazenamento Descentralizado (IPFS):** Envia os bytes ao nó IPFS local e obtém o CID criptográfico.
    3. **Extração Textual (OCR):** Processa o documento (Mock clínico desacoplado ou AWS Textract).
    4. **Serialização HL7 FHIR R4:** Monta o recurso DocumentReference (LOINC 57133-1) apontando para ipfs://<CID>.
    5. **Persistência HAPI FHIR:** Registra o recurso no HAPI FHIR JPA Server via POST HTTP.
    6. **Retorno:** Resposta estruturada consolidando CID, Gateway URL, OCR e FHIR Resource ID.
    """
    # 1. Validação de formato MIME
    content_type = arquivo.content_type
    filename = arquivo.filename or "documento"

    # Se o cliente enviou application/octet-stream, tenta inferir pela extensão
    if not content_type or content_type == "application/octet-stream":
        inferred_type, _ = mimetypes.guess_type(filename)
        if inferred_type:
            content_type = inferred_type

    if content_type not in MIMETYPES_PERMITIDOS:
        logger.warning(f"Tipo MIME rejeitado: {content_type} para arquivo {filename}")
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Formato de arquivo '{content_type}' não suportado. "
                f"Envie apenas arquivos nos formatos: {', '.join(sorted(MIMETYPES_PERMITIDOS))}"
            ),
        )

    # Leitura do conteúdo binário em memória
    conteudo_bytes = await arquivo.read()
    tamanho_bytes = len(conteudo_bytes)

    if tamanho_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O arquivo enviado está vazio (0 bytes).",
        )

    logger.info(
        f"[Processamento] Iniciando documento '{filename}' ({tamanho_bytes} bytes) "
        f"para paciente '{paciente_identificador}'"
    )

    # Passo 1: Publicação descentralizada no IPFS
    cid = await ipfs_service.add_file(
        content=conteudo_bytes,
        filename=filename,
        content_type=content_type,
    )
    gateway_url = ipfs_service.get_gateway_url(cid)
    ipfs_uri = f"ipfs://{cid}"

    # Passo 2: Extração de texto via OCR (Mock desacoplado ou AWS Textract)
    texto_ocr = await ocr_service.extract_text(
        content=conteudo_bytes,
        mime_type=content_type,
        filename=filename,
    )

    # Passo 3: Montagem do payload HL7 FHIR R4 (DocumentReference)
    fhir_payload = fhir_service.build_document_reference_payload(
        paciente_identificador=paciente_identificador,
        cid=cid,
        mime_type=content_type,
        ocr_text=texto_ocr,
        descricao_documento=descricao_documento or "Documento Médico Digitalizado",
    )

    # Passo 4: Persistência no HAPI FHIR JPA Server
    fhir_resource_id, fhir_resource_url = await fhir_service.create_document_reference(
        payload=fhir_payload
    )

    # Passo 5: Resposta consolidada HTTP 200
    agora_utc = datetime.now(timezone.utc)
    return DocumentoProcessadoResponse(
        status="sucesso",
        mensagem="Documento digitalizado processado com sucesso, persistido no IPFS e indexado no FHIR.",
        paciente_identificador=paciente_identificador,
        cid=cid,
        ipfs_uri=ipfs_uri,
        gateway_url=gateway_url,
        texto_transcrito=texto_ocr,
        fhir_resource_id=fhir_resource_id,
        fhir_resource_url=fhir_resource_url,
        timestamp=agora_utc,
        detalhes_arquivo=MetadadosArquivo(
            nome_arquivo=filename,
            tamanho_bytes=tamanho_bytes,
            content_type=content_type,
        ),
        fhir_payload=fhir_payload,
    )
