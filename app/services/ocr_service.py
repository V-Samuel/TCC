import abc
import asyncio
from datetime import datetime, timezone
import logging
from typing import Optional
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class OCRError(Exception):
    """Exceção base para falhas de OCR."""
    pass


class BaseOCRService(abc.ABC):
    """Interface abstrata padronizada para provedores de OCR (Mock, AWS Textract, etc.)."""

    @abc.abstractmethod
    async def extract_text(self, content: bytes, mime_type: str, filename: Optional[str] = None) -> str:
        """
        Extrai o texto a partir do fluxo binário de um documento médico digitalizado.

        :param content: Bytes brutos do arquivo (JPEG, PNG, PDF).
        :param mime_type: Tipo MIME do arquivo.
        :param filename: Nome original do arquivo (opcional para enriquecimento).
        :return: Transcrição textual completa do documento.
        """
        pass


class MockOCRService(BaseOCRService):
    """
    Provedor Mock de OCR para desenvolvimento e testes locais sem consumo de créditos em nuvem.
    Simula uma transcrição clínica fidedigna de uma nota de encaminhamento médico (LOINC 57133-1).
    """

    async def extract_text(self, content: bytes, mime_type: str, filename: Optional[str] = None) -> str:
        data_atual = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
        nome_doc = filename or "documento_digitalizado"
        tamanho_kb = len(content) / 1024.0

        logger.info(f"[OCR-Mock] Processando '{nome_doc}' ({mime_type}, {tamanho_kb:.2f} KB)...")

        # Texto clínico padrão simulando documento digitalizado de encaminhamento ambulatorial
        texto_clinico = (
            f"=== RELATÓRIO CLÍNICO DE ENCAMINHAMENTO (LOINC 57133-1) ===\n"
            f"Instituição: Unidade Básica de Saúde / Centro de Saúde de Borda\n"
            f"Data de Emissão: {data_atual}\n"
            f"Documento de Origem: {nome_doc} ({mime_type})\n\n"
            f"1. HISTÓRIA CLÍNICA E ANAMNESE:\n"
            f"Paciente comparece à consulta com queixa de cefaleia holocraniana pulsátil "
            f"e picos pressóricos frequentes há 3 semanas, sem melhora com medicação de resgate.\n\n"
            f"2. EXAME FÍSICO / SINAIS VITAIS:\n"
            f"- Pressão Arterial: 148/92 mmHg\n"
            f"- Frequência Cardíaca: 76 bpm (ritmo regular em 2T)\n"
            f"- Saturação de O2: 98% em ar ambiente\n"
            f"- Ausculta Pulmonar: Murmúrio vesicular universalmente audível, sem ruídos adventícios.\n\n"
            f"3. HIPÓTESE DIAGNÓSTICA:\n"
            f"- CID-10: I10 - Hipertensão Essencial (Primária)\n"
            f"- CID-10: G43.9 - Enxaqueca sem especificação\n\n"
            f"4. CONDUTA E ENCAMINHAMENTO:\n"
            f"Encaminhado ao serviço de Cardiologia / Neurologia para estratificação de risco "
            f"e ajuste terapêutico de anti-hipertensivo. Solicitados MAPA 24h e ECG.\n\n"
            f"Médico Assistente: Dr. Roberto Alencar (CRM-SP 184920)\n"
            f"[Assinatura Digitalizada Verificada na Borda]"
        )

        return texto_clinico


class AWSTextractOCRService(BaseOCRService):
    """
    Provedor de OCR integrado ao AWS Textract via SDK boto3.
    Pronto para ativação quando as credenciais forem fornecidas.
    """

    def __init__(self, region_name: str, access_key_id: Optional[str] = None, secret_access_key: Optional[str] = None):
        self.region_name = region_name
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key

    async def extract_text(self, content: bytes, mime_type: str, filename: Optional[str] = None) -> str:
        """
        Executa extração real de texto utilizando AWS Textract (detect_document_text).
        Requer a biblioteca `boto3` e credenciais AWS válidas.
        """
        try:
            import boto3  # type: ignore
        except ImportError as exc:
            raise OCRError(
                "A biblioteca 'boto3' não está instalada. "
                "Para utilizar o AWS Textract, execute: pip install boto3"
            ) from exc

        if not self.access_key_id or not self.secret_access_key:
            raise OCRError(
                "Credenciais da AWS (AWS_ACCESS_KEY_ID e AWS_SECRET_ACCESS_KEY) "
                "não estão configuradas no ambiente ou arquivo .env."
            )

        try:
            logger.info(f"[AWS-Textract] Enviando documento ({mime_type}) para extração...")
            session = boto3.Session(
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                region_name=self.region_name,
            )
            client = session.client("textract")

            # Documentos em imagem (JPEG, PNG) ou PDF de página única suportados via bytes
            response = await asyncio.to_thread(
                client.detect_document_text,
                Document={"Bytes": content},
            )

            # Agrupa blocos de linhas de texto
            lines = [
                block["Text"]
                for block in response.get("Blocks", [])
                if block.get("BlockType") == "LINE" and "Text" in block
            ]
            transcribed = "\n".join(lines)
            if not transcribed:
                return "Nenhum texto detectado pelo AWS Textract."

            return transcribed

        except Exception as exc:
            logger.error(f"[AWS-Textract] Falha na extração de texto: {exc}")
            raise OCRError(f"Falha na comunicação com o AWS Textract: {str(exc)}") from exc


def get_ocr_service(settings: Optional[Settings] = None) -> BaseOCRService:
    """Fábrica para instanciar o serviço de OCR conforme a configuração ativa."""
    cfg = settings or get_settings()
    provider = (cfg.ocr_provider or "mock").lower().strip()

    if provider in ("aws", "aws_textract", "textract"):
        return AWSTextractOCRService(
            region_name=cfg.aws_region,
            access_key_id=cfg.aws_access_key_id,
            secret_access_key=cfg.aws_secret_access_key,
        )

    # Padrão: Mock local
    return MockOCRService()
