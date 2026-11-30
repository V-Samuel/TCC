import json
import logging
from typing import Optional
import httpx

logger = logging.getLogger(__name__)


class IPFSError(Exception):
    """Exceção base para erros relacionados ao IPFS."""
    pass


class IPFSConnectionError(IPFSError):
    """Erro de conexão com o daemon local do IPFS."""
    pass


class IPFSUploadError(IPFSError):
    """Falha durante o upload de arquivo para o IPFS."""
    pass


class IPFSService:
    """Serviço assíncrono para comunicação com o nó IPFS Kubo local."""

    def __init__(self, rpc_url: str, gateway_url: str, timeout: float = 30.0):
        self.rpc_url = rpc_url.rstrip("/")
        self.gateway_url = gateway_url.rstrip("/")
        self.timeout = timeout

    async def add_file(self, content: bytes, filename: str, content_type: Optional[str] = None) -> str:
        """
        Envia o arquivo binário para o daemon IPFS via API RPC (/api/v0/add).
        Retorna o hash criptográfico (CID) do conteúdo.
        """
        endpoint = f"{self.rpc_url}/add"
        files = {
            "file": (filename, content, content_type or "application/octet-stream")
        }

        logger.info(f"[IPFS] Enviando arquivo '{filename}' ({len(content)} bytes) para {endpoint}")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(endpoint, files=files)

                if response.status_code != 200:
                    logger.error(f"[IPFS] Falha no upload: HTTP {response.status_code} - {response.text}")
                    raise IPFSUploadError(
                        f"O nó IPFS retornou HTTP {response.status_code}: {response.text}"
                    )

                # Kubo retorna JSON ou NDJSON (linhas JSON)
                # Exemplo: {"Name":"exemplo.pdf","Hash":"bafy...","Size":"1234"}
                cid: Optional[str] = None
                for line in response.text.strip().splitlines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                        if "Hash" in data:
                            cid = data["Hash"]
                    except json.JSONDecodeError:
                        continue

                if not cid:
                    raise IPFSUploadError(f"Não foi possível obter o hash CID da resposta do IPFS: {response.text}")

                logger.info(f"[IPFS] Arquivo adicionado com sucesso. CID: {cid}")
                return cid

        except httpx.ConnectError as exc:
            logger.error(f"[IPFS] Erro de conexão com o nó IPFS em {self.rpc_url}: {exc}")
            raise IPFSConnectionError(
                f"Não foi possível conectar ao daemon IPFS em {self.rpc_url}. Verifique se o IPFS Desktop/Kubo está em execução."
            ) from exc
        except httpx.TimeoutException as exc:
            logger.error(f"[IPFS] Timeout ao comunicar com o nó IPFS em {self.rpc_url}: {exc}")
            raise IPFSUploadError(f"Tempo limite excedido ao comunicar com o IPFS: {exc}") from exc
        except IPFSError:
            raise
        except Exception as exc:
            logger.error(f"[IPFS] Erro inesperado ao enviar arquivo: {exc}")
            raise IPFSUploadError(f"Erro inesperado no envio para o IPFS: {str(exc)}") from exc

    def get_gateway_url(self, cid: str) -> str:
        """Retorna o link HTTP público/local do gateway para o CID especificado."""
        return f"{self.gateway_url}/{cid}"

    async def check_health(self) -> dict:
        """Verifica a conectividade e retorna a versão do nó IPFS."""
        endpoint = f"{self.rpc_url}/version"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(endpoint)
                if resp.status_code == 200:
                    data = resp.json()
                    return {"disponivel": True, "versao": data.get("Version", "desconhecida")}
                return {"disponivel": False, "detalhes": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"disponivel": False, "detalhes": str(exc)}
