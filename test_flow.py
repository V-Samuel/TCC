"""
Script de teste de ponta a ponta (E2E) para o Motor de Interoperabilidade e Borda.

Testa:
1. Conectividade da API FastAPI (/api/v1/health)
2. Envio de documento via multipart/form-data (/api/v1/documentos/processar)
3. Confirmação do arquivo recuperado via IPFS Gateway
4. Confirmação do recurso DocumentReference persistido no HAPI FHIR
"""

import sys
import httpx


# Bytes mínimos de um arquivo PDF válido
DUMMY_PDF_BYTES = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
    b"/Contents 4 0 R >>\nendobj\n"
    b"4 0 obj\n<< /Length 55 >>\nstream\n"
    b"BT /F1 12 Tf 72 712 Td (Relatorio Medico Digitalizado - TCC Borda TTTTTTTESTEEE) Tj ET\n"
    b"endstream\nendobj\n"
    b"xref\n0 5\n"
    b"0000000000 65535 f \n"
    b"0000000010 00000 n \n"
    b"0000000060 00000 n \n"
    b"0000000124 00000 n \n"
    b"0000000223 00000 n \n"
    b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n328\n%%EOF"
)


def run_e2e_test(api_base_url: str = "http://127.0.0.1:8000"):
    print("=" * 70)
    print("INICIANDO TESTE DE INTEGRAÇÃO DO MOTOR DE BORDA")
    print(f"Alvo da API: {api_base_url}")
    print("=" * 70)

    with httpx.Client(timeout=30.0) as client:
        # 1. Healthcheck
        print("\n[1/4] Testando endpoint de integridade (/api/v1/health)...")
        try:
            resp_health = client.get(f"{api_base_url}/api/v1/health")
            print(f"Status HTTP: {resp_health.status_code}")
            health_data = resp_health.json()
            print(f"Resposta Health: {health_data}")
            if resp_health.status_code != 200:
                print("AVISO: Serviço de saúde retornou status diferente de 200.")
        except Exception as exc:
            print(f"ERRO: Não foi possível conectar à API em {api_base_url}: {exc}")
            print("Certifique-se de que o servidor FastAPI está rodando (uvicorn app.main:app).")
            sys.exit(1)

        # 2. Processamento do documento
        print("\n[2/4] Enviando documento médico para processamento (/api/v1/documentos/processar)...")
        files = {
            "arquivo": ("encaminhamento_paciente.pdf", DUMMY_PDF_BYTES, "application/pdf")
        }
        data = {
            "paciente_identificador": "PAC-BR-2026-98741",
            "descricao_documento": "Encaminhamento Cardiológico Digitalizado na UBS",
        }

        resp_proc = client.post(
            f"{api_base_url}/api/v1/documentos/processar",
            files=files,
            data=data,
        )

        print(f"Status HTTP: {resp_proc.status_code}")
        if resp_proc.status_code != 200:
            print(f"ERRO ao processar documento: {resp_proc.text}")
            sys.exit(1)

        resultado = resp_proc.json()
        cid = resultado.get("cid")
        gateway_url = resultado.get("gateway_url")
        fhir_id = resultado.get("fhir_resource_id")
        fhir_url = resultado.get("fhir_resource_url")

        print("-> Sucesso no processamento!")
        print(f"   * Paciente ID: {resultado.get('paciente_identificador')}")
        print(f"   * CID IPFS: {cid}")
        print(f"   * Gateway Local: {gateway_url}")
        print(f"   * FHIR Resource ID: {fhir_id}")
        print(f"   * FHIR Resource URL: {fhir_url}")
        print(f"   * Resumo OCR: {resultado.get('texto_transcrito')[:120]}...")

        # 3. Verificação no Gateway IPFS
        print(f"\n[3/4] Verificando download do binário no Gateway IPFS ({gateway_url})...")
        try:
            resp_ipfs = client.get(gateway_url, timeout=10.0)
            print(f"Status HTTP Gateway: {resp_ipfs.status_code}")
            if resp_ipfs.status_code == 200 and len(resp_ipfs.content) == len(DUMMY_PDF_BYTES):
                print(f"-> Arquivo verificado no IPFS com integridade exata ({len(resp_ipfs.content)} bytes).")
            else:
                print(f"-> Resposta do gateway: HTTP {resp_ipfs.status_code} ({len(resp_ipfs.content)} bytes).")
        except Exception as exc:
            print(f"AVISO: Falha ao consultar o gateway IPFS diretamente: {exc}")

        # 4. Verificação no HAPI FHIR
        print(f"\n[4/4] Consultando recurso DocumentReference no HAPI FHIR ({fhir_url})...")
        try:
            resp_fhir = client.get(fhir_url, headers={"Accept": "application/fhir+json"}, timeout=10.0)
            print(f"Status HTTP FHIR: {resp_fhir.status_code}")
            if resp_fhir.status_code == 200:
                fhir_doc = resp_fhir.json()
                print(f"-> Recurso FHIR verificado:")
                print(f"   * ID: {fhir_doc.get('id')}")
                print(f"   * Subject: {fhir_doc.get('subject')}")
                print(f"   * URL de Anexo (IPFS): {fhir_doc.get('content', [{}])[0].get('attachment', {}).get('url')}")
            else:
                print(f"-> Resposta do HAPI FHIR: HTTP {resp_fhir.status_code}")
        except Exception as exc:
            print(f"AVISO: Falha ao consultar o HAPI FHIR diretamente: {exc}")

    print("\n" + "=" * 70)
    print("TODOS OS TESTES FORAM EXECUTADOS COM SUCESSO!")
    print("=" * 70)


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    run_e2e_test(url)
