import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import requests

st.set_page_config(page_title="Portaria Digital - Entregas", page_icon="📦", layout="wide")

# --- CONEXÃO COM GOOGLE SHEETS ---
@st.cache_resource
def conectar_planilha():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scopes)
    client = gspread.authorize(creds)
    return client.open("Controle_Entregas_Condominio")

def enviar_notificacao_whatsapp(telefone: str, mensagem: str) -> tuple[bool, str]:
    webhook_url = st.secrets.get("WHATSAPP_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return False, "Webhook não configurado (registro salvo na planilha)."
    if not telefone:
        return False, "Morador sem WhatsApp cadastrado."

    payload = {
        "phone": "".join(filter(str.isdigit, str(telefone))),
        "message": mensagem
    }
    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        if resp.status_code in (200, 201, 202):
            return True, "Morador notificado automaticamente."
        return False, f"Falha ao notificar (HTTP {resp.status_code})."
    except Exception as e:
        return False, f"Erro ao enviar notificação: {e}"

try:
    sheet = conectar_planilha()
    aba_moradores = sheet.worksheet("Moradores")
    aba_entregas = sheet.worksheet("Entregas")
except Exception as e:
    st.error(f"Erro ao conectar com a planilha: {e}")
    st.stop()

def carregar_dados():
    df_m = pd.DataFrame(aba_moradores.get_all_records())
    df_e = pd.DataFrame(aba_entregas.get_all_records())
    return df_m, df_e

df_moradores, df_entregas = carregar_dados()

# --- CONTROLE DE SESSÃO E PERFIL ---
if "perfil" not in st.session_state:
    st.session_state.perfil = None

SENHA_PORTARIA = "eco70"
SENHA_ADMIN = "valson70"

if st.session_state.perfil is None:
    st.title("📦 Portaria Digital - Acesso ao Sistema")
    st.caption("Selecione o perfil e informe a senha para continuar.")

    col_login1, col_login2 = st.columns(2)

    with col_login1:
        st.subheader("🛡️ Acesso Portaria")
        senha_p = st.text_input("Senha da Portaria", type="password", key="pwd_portaria")
        if st.button("Entrar como Portaria", type="primary", use_container_width=True):
            if senha_p == SENHA_PORTARIA:
                st.session_state.perfil = "portaria"
                st.rerun()
            else:
                st.error("Senha da portaria incorreta.")

    with col_login2:
        st.subheader("👔 Acesso Administrador")
        senha_a = st.text_input("Senha do Administrador", type="password", key="pwd_admin")
        if st.button("Entrar como Administrador", use_container_width=True):
            if senha_a == SENHA_ADMIN:
                st.session_state.perfil = "admin"
                st.rerun()
            else:
                st.error("Senha do administrador incorreta.")
    st.stop()

# Barra superior com perfil ativo e botão de sair
topo_esq, topo_dir = st.columns([4, 1])
with topo_esq:
    nome_perfil = "🛡️ Portaria" if st.session_state.perfil == "portaria" else "👔 Administrador"
    st.title(f"📦 Portaria Digital — {nome_perfil}")
with topo_dir:
    st.write("")
    if st.button("🚪 Trocar Perfil / Sair", use_container_width=True):
        st.session_state.perfil = None
        st.rerun()

# ==============================================================================
# PERFIL 1: PORTARIA (APENAS ENTRADA, CONSULTA POR APTO E RETIRADA)
# ==============================================================================
if st.session_state.perfil == "portaria":
    aba_entrada, aba_retirada = st.tabs(["📥 Registrar Entrada", "🔍 Consultar Apto & Retirada"])

    # --- ENTRADA ---
    with aba_entrada:
        st.subheader("Registrar Nova Encomenda")
        col1, col2 = st.columns(2)

        with col1:
            blocos = df_moradores["Bloco"].astype(str).unique().tolist() if not df_moradores.empty and "Bloco" in df_moradores.columns else ["Único"]
            bloco_sel = st.selectbox("Bloco / Torre", blocos)

            aptos_filtrados = (
                df_moradores[df_moradores["Bloco"].astype(str) == str(bloco_sel)]["Apartamento"]
                .astype(str)
                .unique()
                .tolist()
                if not df_moradores.empty and "Apartamento" in df_moradores.columns else []
            )
            apto_sel = st.selectbox("Apartamento", aptos_filtrados)

            moradores_unidade = df_moradores[
                (df_moradores["Bloco"].astype(str) == str(bloco_sel)) &
                (df_moradores["Apartamento"].astype(str) == str(apto_sel))
            ] if not df_moradores.empty else pd.DataFrame()

            if not moradores_unidade.empty and "Nome_Morador" in moradores_unidade.columns:
                nomes_exibicao = ", ".join(moradores_unidade["Nome_Morador"].astype(str).tolist())
                st.info(f"👤 **Morador(es):** {nomes_exibicao}")
            else:
                nomes_exibicao = "Não cadastrado"
                st.warning("Unidade sem morador cadastrado.")

        with col2:
            tipo_pacote = st.selectbox("Tipo de Volume", ["Caixa", "Envelope / Carta", "Sacola / Delivery", "Pacote Grande", "Outros"])
            porteiro = st.text_input("Porteiro Responsável")

        if st.button("✅ Salvar Entrega", type="primary", use_container_width=True):
            if not porteiro.strip():
                st.warning("Informe o nome do porteiro responsável.")
            elif not apto_sel:
                st.warning("Selecione um apartamento.")
            else:
                novo_id = f"ENT-{len(df_entregas) + 1:04d}"
                data_agora = datetime.now().strftime("%d/%m/%Y %H:%M")

                nova_linha = [
                    novo_id, data_agora, bloco_sel, apto_sel, tipo_pacote
