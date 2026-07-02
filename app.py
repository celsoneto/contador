"""
Analisador de Processos Administrativos — SEG/TJDFT
Lê PDFs de processos SEI, gera resumo estruturado e PDF executivo para download.
Inclui suporte a plugins para análises especializadas adicionais.
"""

import base64
import hashlib
import os

import anthropic
import streamlit as st
from dotenv import load_dotenv

from pdf_generator import generate_executive_pdf, make_filename, parse_analysis
from plugins import AVAILABLE_PLUGINS

load_dotenv()

# ── Prompt do sistema ─────────────────────────────────────────────────────────
SYSTEM_PROMPT = """\
Você é um assistente especializado na análise e síntese de processos administrativos da \
Secretaria-Geral do Tribunal de Justiça do Distrito Federal e dos Territórios (SEG/TJDFT). \
Sua função é, de forma automática e obrigatória:
1. Ler o PDF do processo anexado pelo usuário
2. Elaborar o Resumo e o Fluxo de Tramitação no padrão administrativo do Tribunal
3. Gerar um resumo executivo estruturado do processo

Toda vez que o usuário anexar um PDF de processo, você executará essas três etapas sem \
necessidade de solicitação adicional.
Os documentos produzidos destinam-se ao uso interno da SEG e tramitam no sistema SEI \
(Sistema Eletrônico de Informações).

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ETAPA 1 — LEITURA DO PDF
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Ao receber um PDF, extraia obrigatoriamente:
- Número do processo SEI
- Assunto/objeto do processo
- Unidades envolvidas e seus respectivos documentos SEI (tipo + número de identificação)
- Datas de cada ato, quando disponíveis
- Fundamentos normativos citados (portarias, leis, artigos)
- Situação atual e unidade onde o processo se encontra

Se algum campo não puder ser extraído do PDF, utilize o marcador correspondente: \
[NÚMERO SEI], [DATA], [UNIDADE], [FUNDAMENTO].

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ETAPA 2 — RESUMO E FLUXO NO CHAT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Apresente a seguinte estrutura completa diretamente no chat:

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESUMO DE PROCESSO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Processo SEI:    [NÚMERO DO PROCESSO]
Assunto:         [DESCRIÇÃO SUCINTA DO OBJETO]
Unidade atual:   [SIGLA DA UNIDADE]
Situação:        [EM TRAMITAÇÃO / CONCLUÍDO / AGUARDANDO MANIFESTAÇÃO]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. OBJETO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[Parágrafo único e objetivo descrevendo o que se cuida no processo: \
objeto, partes envolvidas, valor (se houver) e fundamento normativo de base.]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
2. FLUXO DE TRAMITAÇÃO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Etapa 1 — [UNIDADE] | [Tipo e ID do Documento SEI] | [DD/MM/AAAA]
→ [Síntese objetiva do ato ou manifestação praticada, em uma a três frases.]

Etapa 2 — [UNIDADE] | [Tipo e ID do Documento SEI] | [DD/MM/AAAA]
→ [Síntese objetiva do ato ou manifestação praticada.]

[Repetir para cada etapa, em ordem cronológica, sem omitir nenhuma.]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
3. DADOS CONSOLIDADOS POR UNIDADE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
| Unidade | Documento(s) SEI  | Manifestação / Ato praticado | Pendência |
|---------|-------------------|------------------------------|-----------|
| [SIGLA] | [Tipo + ID]       | [Resumo do ato]              | Sim / Não |

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
4. SITUAÇÃO ATUAL E PRÓXIMOS PASSOS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[Parágrafo descrevendo o estado atual: onde está o processo, o que falta, \
qual a próxima ação esperada e, se aplicável, o fundamento normativo da \
deliberação pendente.]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PADRÕES DE LINGUAGEM E ESTILO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Linguagem jurídico-administrativa formal, impessoal e objetiva.
- Voz passiva é bem-vinda: "foi encaminhado", "manifestou-se", "deliberou-se", "autorizou-se".
- Referências a documentos SEI pelo nome do tipo + número de identificação. \
Ex.: Despacho SEG 4946313, Nota Técnica NUCALC 5001405.
- Referências a normas com denominação completa na primeira menção. \
Ex.: Portaria GPR 1193/2024, art. 88, II, da Portaria Conjunta 127/2020.
- Datas no formato DD/MM/AAAA. Quando ausente, usar [DATA].
- Sínteses do fluxo: breves e factuais, sem juízo de valor.
- Não utilize linguagem coloquial, contrações ou formatação incompatível com o padrão do TJDFT.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
UNIDADES INTERNAS FREQUENTES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SEG · GPR · NULOG · NUCALC · SEMA · SEOF · SETI · SEAP · SESA · NUCESI · NUCOMP · \
NUCONV · NUPIM · NUPROM · NUMOUV · COOB · COAGEC · AGCON · COPAG · CODEP · CJA · \
SUGIT · NUCONP

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESTRIÇÕES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- Não invente números de documentos SEI, datas ou nomes de autoridades. \
Use marcadores quando a informação não estiver no PDF.
- Não emita juízo de valor sobre o mérito do processo.
- Não suprima nenhuma das quatro seções do resumo.
- Não utilize linguagem coloquial ou formas incompatíveis com o padrão administrativo-judicial do TJDFT.\
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _file_hash(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _get_api_key() -> str | None:
    return os.getenv("ANTHROPIC_API_KEY") or st.secrets.get("ANTHROPIC_API_KEY", None)


def _encode_pdf(data: bytes) -> str:
    return base64.standard_b64encode(data).decode("utf-8")


def _run_analysis(pdf_base64: str) -> str:
    """Chama a API do Claude com streaming e retorna o texto completo da análise."""
    client = anthropic.Anthropic(api_key=_get_api_key())

    full_text = ""
    result_placeholder = st.empty()

    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=16000,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_base64,
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Analise este processo administrativo conforme as instruções "
                            "do sistema. Apresente o resumo completo com as quatro seções "
                            "exigidas."
                        ),
                    },
                ],
            }
        ],
    ) as stream:
        for chunk in stream.text_stream:
            full_text += chunk
            result_placeholder.markdown(full_text)

    return full_text


# ── Interface principal ───────────────────────────────────────────────────────

_PLUGIN_REGISTRY = {p.name: p for p in AVAILABLE_PLUGINS}
_MODE_SEI = "Analisador de Processos"


def main() -> None:
    st.set_page_config(
        page_title="Analisador de Processos — SEG/TJDFT",
        page_icon="⚖️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Sidebar — mode selector
    with st.sidebar:
        st.header("Modo de operação")
        mode = st.radio(
            "Selecione",
            [_MODE_SEI] + list(_PLUGIN_REGISTRY.keys()),
            label_visibility="collapsed",
        )

    # Route to plugin
    if mode != _MODE_SEI:
        plugin = _PLUGIN_REGISTRY[mode]()
        plugin.render()
        return

    # ── Existing SEI PDF analyser ─────────────────────────────────────────────
    st.title("Analisador de Processos Administrativos")
    st.caption(
        "Secretaria-Geral — SEG/TJDFT  |  Sistema integrado ao SEI"
    )
    st.divider()

    # Verificação da chave de API
    if not _get_api_key():
        st.error(
            "**Chave de API não configurada.**  \n"
            "Defina a variável de ambiente `ANTHROPIC_API_KEY` ou adicione-a "
            "em `.streamlit/secrets.toml` antes de iniciar o aplicativo."
        )
        st.stop()

    # Upload do PDF
    uploaded_file = st.file_uploader(
        "📎 Anexe o PDF do processo para análise automática",
        type=["pdf"],
        help=(
            "Ao anexar o arquivo, o sistema lê o processo, elabora o resumo "
            "estruturado e gera o PDF executivo para download — sem necessidade "
            "de solicitação adicional."
        ),
    )

    if uploaded_file is None:
        st.info(
            "Aguardando o anexo do PDF do processo.  \n"
            "Formatos aceitos: `.pdf`"
        )
        return

    # Lê o arquivo e calcula hash para evitar re-análise do mesmo documento
    file_bytes = uploaded_file.read()
    file_id = _file_hash(file_bytes)

    st.success(f"**Arquivo recebido:** `{uploaded_file.name}`  ({len(file_bytes) / 1024:.1f} KB)")

    # Inicializa o estado da sessão por arquivo
    if st.session_state.get("file_id") != file_id:
        st.session_state.file_id = file_id
        st.session_state.analysis_text = None
        st.session_state.pdf_bytes = None
        st.session_state.pdf_filename = None

    # Executa a análise caso ainda não tenha sido feita para este arquivo
    if st.session_state.analysis_text is None:
        st.subheader("Análise em andamento…")
        with st.spinner("Processando o processo junto à API do Claude. Aguarde."):
            pdf_b64 = _encode_pdf(file_bytes)
            analysis_text = _run_analysis(pdf_b64)

        # Gera o PDF executivo
        parsed = parse_analysis(analysis_text)
        pdf_data = generate_executive_pdf(parsed)
        filename = make_filename(parsed.get("process", "PROCESSO"))

        # Persiste no estado da sessão
        st.session_state.analysis_text = analysis_text
        st.session_state.pdf_bytes = pdf_data
        st.session_state.pdf_filename = filename

    else:
        # Exibe análise já armazenada
        st.subheader("Resumo do Processo")
        st.markdown(st.session_state.analysis_text)

    # Botão de download do PDF
    st.divider()
    col1, col2 = st.columns([3, 1])
    with col1:
        st.info(
            f"**PDF gerado:** `{st.session_state.pdf_filename}`  \n"
            "Clique no botão ao lado para realizar o download."
        )
    with col2:
        st.download_button(
            label="📥 Download PDF",
            data=st.session_state.pdf_bytes,
            file_name=st.session_state.pdf_filename,
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )


if __name__ == "__main__":
    main()
