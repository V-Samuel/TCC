from datetime import datetime, timezone
import logging
from typing import Any, Dict, Optional, Tuple
import httpx

logger = logging.getLogger(__name__)


class FHIRError(Exception):
    """Exceção base para erros no ecossistema FHIR."""
    pass


class FHIRConnectionError(FHIRError):
    """Erro de comunicação ou conexão com o servidor FHIR."""
    pass


class FHIRPersistenceError(FHIRError):
    """Erro ao tentar persistir ou serializar o recurso no servidor FHIR."""
    pass


class FHIRService:
    """Serviço para modelagem, validação e persistência de recursos HL7 FHIR R4 no HAPI FHIR."""

    def __init__(self, fhir_base_url: str, timeout: float = 30.0):
        self.base_url = fhir_base_url.rstrip("/")
        self.timeout = timeout

    def build_document_reference_payload(
        self,
        paciente_identificador: str,
        cid: str,
        mime_type: str,
        ocr_text: str,
        descricao_documento: str = "Documento Médico Digitalizado",
    ) -> Dict[str, Any]:
        """
        Gera a estrutura JSON do recurso HL7 FHIR R4 DocumentReference conforme requisitos clínicos:
        - Resource: DocumentReference
        - Status: current
        - DocStatus: final
        - Type: LOINC 57133-1 (Referral note)
        - Subject: display com o identificador do paciente
        - Date: UTC ISO-8601
        - Description: transcrição textual obtida pelo OCR
        - Content[0].attachment.url: ipfs://<CID>
        - Content[0].attachment.contentType: MIME type do arquivo
        """
        now_iso = datetime.now(timezone.utc).isoformat()

        payload: Dict[str, Any] = {
            "resourceType": "DocumentReference",
            "status": "current",
            "docStatus": "final",
            "type": {
                "coding": [
                    {
                        "system": "http://loinc.org",
                        "code": "57133-1",
                        "display": "Referral note",
                    }
                ],
                "text": "Referral note",
            },
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://hl7.org/fhir/us/core/CodeSystem/us-core-documentreference-category",
                            "code": "clinical-note",
                            "display": "Clinical Note",
                        }
                    ]
                }
            ],
            "subject": {
                "display": paciente_identificador,
            },
            "date": now_iso,
            "description": ocr_text,
            "content": [
                {
                    "attachment": {
                        "contentType": mime_type,
                        "url": f"ipfs://{cid}",
                        "title": descricao_documento,
                    }
                }
            ],
        }

        return payload

    async def create_document_reference(self, payload: Dict[str, Any]) -> Tuple[str, str]:
        """
        Persiste o recurso DocumentReference no servidor HAPI FHIR via POST.
        Retorna uma tupla: (id_recurso_criado, url_completa_recurso).
        """
        endpoint = f"{self.base_url}/DocumentReference"
        headers = {
            "Content-Type": "application/fhir+json",
            "Accept": "application/fhir+json",
        }

        logger.info(f"[FHIR] Persistindo DocumentReference em {endpoint}...")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(endpoint, json=payload, headers=headers)

                # Servidores FHIR geralmente respondem 201 Created com o recurso criado
                if response.status_code not in (200, 201):
                    logger.error(
                        f"[FHIR] Falha na persistência: HTTP {response.status_code} - {response.text}"
                    )
                    raise FHIRPersistenceError(
                        f"O servidor HAPI FHIR rejeitou o payload com status HTTP {response.status_code}: {response.text}"
                    )

                resource_id = ""
                # 1. Tenta extrair id do corpo da resposta JSON
                try:
                    data = response.json()
                    resource_id = str(data.get("id", "")).strip()
                except Exception:
                    pass

                # 2. Se id não estiver no corpo, tenta extrair do cabeçalho Location
                if not resource_id:
                    location = response.headers.get("Location") or response.headers.get("location")
                    if location:
                        # Exemplo de location: http://localhost:8080/fhir/DocumentReference/1000/_history/1
                        parts = location.strip("/").split("/")
                        if "DocumentReference" in parts:
                            idx = parts.index("DocumentReference")
                            if idx + 1 < len(parts):
                                resource_id = parts[idx + 1]

                if not resource_id:
                    logger.warning("[FHIR] Não foi possível determinar o ID do recurso gerado na resposta.")
                    resource_id = "desconhecido"

                resource_url = f"{self.base_url}/DocumentReference/{resource_id}"
                logger.info(f"[FHIR] Recurso criado com sucesso. ID: {resource_id} | URL: {resource_url}")

                return resource_id, resource_url

        except httpx.ConnectError as exc:
            logger.error(f"[FHIR] Erro de conexão com o servidor FHIR em {self.base_url}: {exc}")
            raise FHIRConnectionError(
                f"Não foi possível conectar ao servidor HAPI FHIR em {self.base_url}. Verifique se o contêiner Docker está em execução."
            ) from exc
        except httpx.TimeoutException as exc:
            logger.error(f"[FHIR] Timeout ao comunicar com o servidor FHIR: {exc}")
            raise FHIRPersistenceError(f"Tempo limite excedido ao comunicar com o HAPI FHIR: {exc}") from exc
        except FHIRError:
            raise
        except Exception as exc:
            logger.error(f"[FHIR] Erro inesperado na comunicação com o HAPI FHIR: {exc}")
            raise FHIRPersistenceError(f"Erro inesperado no servidor FHIR: {str(exc)}") from exc

    async def check_health(self) -> dict:
        """Verifica a conectividade e capacidade de resposta do HAPI FHIR (/metadata)."""
        endpoint = f"{self.base_url}/metadata"
        headers = {"Accept": "application/fhir+json"}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(endpoint, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    version = data.get("fhirVersion", "R4")
                    return {"disponivel": True, "versao": f"FHIR {version}"}
                return {"disponivel": False, "detalhes": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"disponivel": False, "detalhes": str(exc)}
