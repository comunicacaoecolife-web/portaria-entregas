import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import random
import urllib.parse

# Configuração da Página
st.set_page_config(page_title="Portaria Digital - Entregas", page_icon="📦", layout="wide")

# Conexão com Google Sheets
@st.cache_resource
def conectar_planilha():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scopes)
    client = gspread.authorize(creds)
    return client.open("Controle_Entregas_Condominio")

try:
    sheet = conectar_planilha()
    aba_moradores = sheet.worksheet("Moradores")
    aba_entregas = sheet.worksheet("Entregas")
except Exception as e:
    st.error(f"Erro ao conectar com a planilha: {e}")
    st.stop()

# Carregar dados
df_moradores = pd.DataFrame(aba_moradores.get_all_records())
df_entregas = pd.DataFrame(aba_entregas.get_all_records())

st.title("📦 Portaria Digital - Controle de Encomendas")

aba1, aba2, aba3 = st.tabs(["📥 Registrar Entrada", "📤 Dar Baixa (Retirada)", "📊 Histórico & Pendentes"])

# --- ABA 1: NOVA ENTREGA (RÁPIDA) ---
with aba1:
    st.subheader("Cadastrar Nova Encomenda")
    
    col1, col2 = st.columns(2)
    with col1:
        blocos = df_moradores["Bloco"].unique().tolist() if not df_moradores.empty else ["Único"]
        bloco_sel = st.selectbox("Bloco / Torre", blocos)
        
        aptos_filtrados = df_moradores[df_moradores["Bloco"] == bloco_sel]["Apartamento"].astype(str).tolist() if not df_moradores.empty else []
        apto_sel = st.selectbox("Apartamento", aptos_filtrados)

        morador_info = df_moradores[(df_moradores["Bloco"] == bloco_sel) & (df_moradores["Apartamento"].astype(str) == str(apto_sel))]
        nome_morador = morador_info["Nome_Morador"].values[0] if not morador_info.empty else "Não cadastrado"
        whats_morador = str(morador_info["WhatsApp"].values[0]) if not morador_info.empty else ""
        
        st.info(f"👤 **Morador:** {nome_morador} | 📱 **WhatsApp:** {whats_morador}")

    with col2:
        tipo_pacote = st.selectbox("Tipo de Volume", ["Caixa", "Envelope / Carta", "Sacola / Delivery", "Pacote Grande", "Outros"])
        porteiro = st.text_input("Porteiro Responsável")

    if st.button("✅ Salvar Entrega e Gerar Notificação", type="primary", use_container_width=True):
        if not porteiro:
            st.warning("Informe o nome do porteiro responsável.")
        else:
            novo_id = f"ENT-{len(df_entregas) + 1:04d}"
            data_agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            pin_gerado = str(random.randint(1000, 9999))
            
            nova_linha = [
                novo_id, data_agora, bloco_sel, apto_sel, tipo_pacote,
                porteiro, "Pendente", "", "", pin_gerado
            ]
            aba_entregas.append_row(nova_linha)
            st.success(f"Encomenda **{novo_id}** registrada! PIN de retirada: **{pin_gerado}**")
            
            if whats_morador:
                msg = (
                    f"Olá, {nome_morador}! 📦\n"
                    f"Você recebeu uma encomenda na portaria:\n"
                    f"• *Unidade:* {bloco_sel} - Apto {apto_sel}\n"
                    f"• *Volume:* {tipo_pacote}\n"
                    f"• *Código (PIN) para retirada:* *{pin_gerado}*\n\n"
                    f"Apresente este código na portaria ao retirar."
                )
                msg_codificada = urllib.parse.quote(msg)
                link_wa = f"https://wa.me/{whats_morador}?text={msg_codificada}"
                st.link_button("📲 Enviar Aviso no WhatsApp Agora", link_wa, type="primary")

# --- ABA 2: RETIRADA ---
with aba2:
    st.subheader("Registrar Retirada pelo Morador")
    
    if not df_entregas.empty and "Status" in df_entregas.columns:
        pendentes = df_entregas[df_entregas["Status"] == "Pendente"]
        
        if pendentes.empty:
            st.info("🎉 Nenhuma encomenda pendente na portaria no momento.")
        else:
            filtro_apto = st.text_input("🔍 Filtrar por número do Apartamento:")
            if filtro_apto:
                pendentes = pendentes[pendentes["Apartamento"].astype(str).str.contains(filtro_apto)]
            
            st.dataframe(pendentes[["ID_Entrega", "Data_Recebimento", "Bloco", "Apartamento", "Tipo_Volume"]], use_container_width=True, hide_index=True)
            
            st.divider()
            col_b1, col_b2, col_b3 = st.columns(3)
            with col_b1:
                id_baixa = st.selectbox("Selecione o ID da Entrega", pendentes["ID_Entrega"].tolist())
            with col_b2:
                retirado_por = st.text_input("Nome de quem está retirando")
            with col_b3:
                pin_digitado = st.text_input("PIN de 4 dígitos do morador", max_chars=4)
                
            if st.button("Confirmar Entrega ao Morador", type="primary"):
                registro = pendentes[pendentes["ID_Entrega"] == id_baixa].iloc[0]
                pin_correto = str(registro["PIN_Retirada"])
                
                if pin_digitado != pin_correto:
                    st.error("❌ PIN incorreto! Verifique o código enviado ao morador.")
                elif not retirado_por:
                    st.warning("Informe o nome de quem está retirando.")
                else:
                    cell = aba_entregas.find(id_baixa)
                    row_num = cell.row
                    data_retirada = datetime.now().strftime("%d/%m/%Y %H:%M")
                    
                    aba_entregas.update_cell(row_num, 7, "Retirado")      # Coluna G (Status)
                    aba_entregas.update_cell(row_num, 8, data_retirada)   # Coluna H (Data_Retirada)
                    aba_entregas.update_cell(row_num, 9, retirado_por)    # Coluna I (Retirado_Por)
                    
                    st.success(f"✅ Entrega {id_baixa} baixada com sucesso!")
                    st.rerun()

# --- ABA 3: HISTÓRICO ---
with aba3:
    st.subheader("Visão Geral e Histórico")
    if not df_entregas.empty:
        total_pend = len(df_entregas[df_entregas["Status"] == "Pendente"])
        total_ret = len(df_entregas[df_entregas["Status"] == "Retirado"])
        
        m1, m2 = st.columns(2)
        m1.metric("📦 Aguardando Retirada", total_pend)
        m2.metric("✅ Já Retirados", total_ret)
        
        st.dataframe(df_entregas, use_container_width=True, hide_index=True)
