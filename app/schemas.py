from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class MetadadosArquivo(BaseModel):
    """Metadados do arquivo enviado."""
    nome_arquivo: str = Field(..., description="Nome original do arquivo enviado.")
    tamanho_bytes: int = Field(..., description="Tamanho em bytes do arquivo.")
    content_type: str = Field(..., description="MIME type detectado ou informado.")


class DocumentoProcessadoResponse(BaseModel):
    """Resposta consolidada do processamento do documento médico."""
    status: str = Field(default="sucesso", description="Status da operação.")
    mensagem: str = Field(default="Documento processado, publicado no IPFS e indexado no FHIR.", description="Mensagem descritiva.")
    paciente_identificador: str = Field(..., description="Código ou identificador textual do paciente.")
    cid: str = Field(..., description="Content Identifier (CID) gerado pelo IPFS.")
    ipfs_uri: str = Field(..., description="URI canônica de acesso no ecossistema IPFS (ipfs://<CID>).")
    gateway_url: str = Field(..., description="URL HTTP direta do Gateway IPFS local.")
    texto_transcrito: str = Field(..., description="Texto transcrito obtido via OCR (Mock ou Textract).")
    fhir_resource_id: str = Field(..., description="ID atribuído ao recurso DocumentReference no servidor HAPI FHIR.")
    fhir_resource_url: str = Field(..., description="URL canônica do recurso DocumentReference no HAPI FHIR.")
    timestamp: datetime = Field(..., description="Carimbo de data/hora UTC da conclusão do processamento.")
    detalhes_arquivo: MetadadosArquivo = Field(..., description="Metadados do arquivo físico processado.")
    fhir_payload: Optional[Dict[str, Any]] = Field(default=None, description="Payload HL7 FHIR R4 gerado (opcional).")


class ServicoStatus(BaseModel):
    """Status de disponibilidade de um serviço externo."""
    disponivel: bool
    url: str
    detalhes: Optional[str] = None


class HealthCheckResponse(BaseModel):
    """Status de integridade do nó de borda e conectividade externa."""
    status: str = "operacional"
    versao: str
    timestamp: datetime
    servicos: Dict[str, ServicoStatus]
