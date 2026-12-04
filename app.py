import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import requests

st.set_page_config(page_title="Portaria Digital - Entregas", page_icon="📦", layout="wide")

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# --- CONEXÃO COM GOOGLE SHEETS ---
def obter_planilha():
    creds = Credentials.from_service_account_info(
        st.secrets["gcp_service_account"], scopes=SCOPES
    )
    client = gspread.authorize(creds)
    return client.open("Controle_Entregas_Condominio")

def obter_abas():
    planilha = obter_planilha()
    ws_moradores = planilha.worksheet("Moradores")
    ws_entregas = planilha.worksheet("Entregas")
    return ws_moradores, ws_entregas

def enviar_notificacao_whatsapp(telefone: str, mensagem: str) -> tuple[bool, str]:
    webhook_url = str(st.secrets.get("WHATSAPP_WEBHOOK_URL", "")).strip()
    if not webhook_url:
        return False, "Webhook não configurado (registro salvo na planilha)."
    if not telefone:
        return False, "Morador sem WhatsApp cadastrado."

    payload = {
        "phone": "".join(filter(str.isdigit, str(telefone))),
        "message": mensagem,
    }
    try:
        resp = requests.post(webhook_url, json=payload, timeout=10)
        if resp.status_code in (200, 201, 202):
            return True, "Morador notificado automaticamente."
        return False, f"Falha ao notificar (HTTP {resp.status_code})."
    except Exception as e:
        return False, f"Erro ao enviar notificação: {e}"

try:
    ws_moradores, ws_entregas = obter_abas()
    df_moradores = pd.DataFrame(ws_moradores.get_all_records())
    df_entregas = pd.DataFrame(ws_entregas.get_all_records())
except Exception as e:
    st.error(f"Erro ao conectar com a planilha: {e}")
    st.stop()

# Normaliza coluna Status dos moradores (linhas antigas vazias são consideradas Ativo)
if not df_moradores.empty:
    if "Status" not in df_moradores.columns:
        df_moradores["Status"] = "Ativo"
    else:
        df_moradores["Status"] = (
            df_moradores["Status"]
            .astype(str)
            .str.strip()
            .replace({"": "Ativo", "None": "Ativo", "nan": "Ativo"})
        )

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

# Filtra apenas moradores ativos para uso na portaria
df_moradores_ativos = (
    df_moradores[df_moradores["Status"].str.lower() == "ativo"].copy()
    if not df_moradores.empty
    else pd.DataFrame()
)

# ==============================================================================
# PERFIL 1: PORTARIA (APENAS ENTRADA, CONSULTA POR APTO E RETIRADA)
# ==============================================================================
if st.session_state.perfil == "portaria":
    tab_entrada, tab_retirada = st.tabs(["📥 Registrar Entrada", "🔍 Consultar Apto & Retirada"])

    # --- ENTRADA ---
    with tab_entrada:
        st.subheader("Registrar Nova Encomenda")
        col1, col2 = st.columns(2)

        with col1:
            bloco_sel = st.selectbox("Bloco", ["A", "B"])

            aptos_filtrados = (
                sorted(
                    df_moradores_ativos[
                        df_moradores_ativos["Bloco"].astype(str).str.strip().str.upper() == bloco_sel
                    ]["Apartamento"]
                    .astype(str)
                    .str.strip()
                    .unique()
                    .tolist(),
                    key=lambda x: int(x) if x.isdigit() else 999999,
                )
                if not df_moradores_ativos.empty and "Apartamento" in df_moradores_ativos.columns
                else []
            )
            apto_sel = st.selectbox("Apartamento", aptos_filtrados)

            moradores_unidade = (
                df_moradores_ativos[
                    (df_moradores_ativos["Bloco"].astype(str).str.strip().str.upper() == bloco_sel)
                    & (df_moradores_ativos["Apartamento"].astype(str).str.strip() == str(apto_sel))
                ]
                if not df_moradores_ativos.empty and apto_sel
                else pd.DataFrame()
            )

            if not moradores_unidade.empty and "Nome_Morador" in moradores_unidade.columns:
                nomes_exibicao = ", ".join(moradores_unidade["Nome_Morador"].astype(str).tolist())
                st.info(f"👤 **Morador(es) Ativo(s):** {nomes_exibicao}")
            else:
                st.warning("Unidade sem morador ativo cadastrado.")

        with col2:
            tipo_pacote = st.selectbox(
                "Tipo de Volume",
                ["Caixa", "Envelope / Carta", "Sacola / Delivery", "Pacote Grande", "Outros"],
            )
            porteiro = st.text_input("Porteiro Responsável")

        if st.button("✅ Salvar Entrega", type="primary", use_container_width=True):
            if not porteiro.strip():
                st.warning("Informe o nome do porteiro responsável.")
            elif not apto_sel:
                st.warning("Selecione um apartamento válido com morador cadastrado.")
            else:
                novo_id = f"ENT-{len(df_entregas) + 1:04d}"
                data_agora = datetime.now().strftime("%d/%m/%Y %H:%M")

                nova_linha = [
                    novo_id,
                    data_agora,
                    str(bloco_sel),
                    str(apto_sel),
                    tipo_pacote,
                    porteiro.strip(),
                    "Pendente",
                    "",
                    "",
                ]
                _, ws_ent_write = obter_abas()
                ws_ent_write.append_row(nova_linha)
                st.success(f"Encomenda **{novo_id}** registrada para **Bloco {bloco_sel} - Apto {apto_sel}**!")

                if not moradores_unidade.empty and "WhatsApp" in moradores_unidade.columns:
                    telefones = moradores_unidade["WhatsApp"].astype(str).tolist()
                    mensagem = (
                        f"Olá! 📦 Chegou uma encomenda na portaria:\n"
                        f"• *Unidade:* Bloco {bloco_sel} - Apto {apto_sel}\n"
                        f"• *Volume:* {tipo_pacote}\n"
                        f"• *Recebido em:* {data_agora}"
                    )
                    for tel in set(telefones):
                        if tel.strip():
                            ok, msg_status = enviar_notificacao_whatsapp(tel.strip(), mensagem)
                            if ok:
                                st.caption("📲 Morador notificado.")
                            else:
                                st.caption(f"ℹ️ {msg_status}")

    # --- CONSULTA POR APARTAMENTO E RETIRADA ---
    with tab_retirada:
        st.subheader("Consultar Encomendas Pendentes por Apartamento")

        if df_entregas.empty or "Status" not in df_entregas.columns:
            st.info("Nenhuma entrega registrada no sistema até o momento.")
        else:
            pendentes = df_entregas[df_entregas["Status"] == "Pendente"].copy()

            c_filt1, c_filt2 = st.columns([2, 1])
            with c_filt1:
                busca_apto = st.text_input(
                    "🔎 Digite o número do Apartamento para consultar:", placeholder="Ex.: 101"
                )
            with c_filt2:
                filtro_bloco = st.selectbox("Filtrar por Bloco", ["Todos", "A", "B"])

            filtradas = pendentes.copy()
            if filtro_bloco != "Todos":
                filtradas = filtradas[
                    filtradas["Bloco"].astype(str).str.strip().str.upper() == filtro_bloco
                ]
            if busca_apto.strip():
                filtradas = filtradas[
                    filtradas["Apartamento"]
                    .astype(str)
                    .str.strip()
                    .str.contains(busca_apto.strip(), case=False, na=False)
                ]

            if busca_apto.strip():
                if filtradas.empty:
                    st.success(
                        f"✅ Nenhuma encomenda pendente para o apartamento **{busca_apto.strip()}**."
                    )
                else:
                    st.warning(
                        f"📦 Há **{len(filtradas)}** encomenda(s) pendente(s) para o apartamento **{busca_apto.strip()}**."
                    )

            if filtradas.empty:
                st.info("Nenhuma encomenda pendente correspondente no momento.")
            else:
                st.dataframe(
                    filtradas[
                        [
                            "ID_Entrega",
                            "Data_Recebimento",
                            "Bloco",
                            "Apartamento",
                            "Tipo_Volume",
                            "Porteiro_Recebeu",
                        ]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

                st.divider()
                st.subheader("Registrar Retirada")
                col_b1, col_b2 = st.columns(2)
                with col_b1:
                    id_baixa = st.selectbox(
                        "Selecione a Entrega para Baixa", filtradas["ID_Entrega"].tolist()
                    )
                with col_b2:
                    retirado_por = st.text_input("Nome de quem está retirando")

                if st.button("Confirmar Retirada", type="primary"):
                    if not retirado_por.strip():
                        st.warning("Informe o nome de quem está retirando.")
                    else:
                        _, ws_ent_write = obter_abas()
                        cell = ws_ent_write.find(str(id_baixa))
                        row_num = cell.row
                        data_retirada = datetime.now().strftime("%d/%m/%Y %H:%M")

                        ws_ent_write.update_cell(row_num, 7, "Retirado")
                        ws_ent_write.update_cell(row_num, 8, data_retirada)
                        ws_ent_write.update_cell(row_num, 9, retirado_por.strip())

                        st.success(f"✅ Retirada da encomenda **{id_baixa}** registrada com sucesso!")
                        st.rerun()

# ==============================================================================
# PERFIL 2: ADMINISTRADOR (MORADORES, MÉTRICAS, TEMPO MÉDIO E DEMORAS)
# ==============================================================================
elif st.session_state.perfil == "admin":
    tab_painel, tab_moradores, tab_historico = st.tabs(
        ["📊 Painel Gerencial & Demoras", "👥 Cadastro de Moradores", "📋 Histórico Completo"]
    )

    # --- PAINEL GERENCIAL ---
    with tab_painel:
        st.subheader("Indicadores Operacionais e Tempo de Retirada")

        if df_entregas.empty or "Status" not in df_entregas.columns:
            st.info("Ainda não há movimentações suficientes para calcular indicadores.")
        else:
            df_calc = df_entregas.copy()
            agora = datetime.now()

            df_calc["dt_rec"] = pd.to_datetime(
                df_calc["Data_Recebimento"], format="%d/%m/%Y %H:%M", errors="coerce"
            )
            df_calc["dt_ret"] = pd.to_datetime(
                df_calc["Data_Retirada"], format="%d/%m/%Y %H:%M", errors="coerce"
            )

            retirados_df = df_calc[df_calc["Status"] == "Retirado"].dropna(
                subset=["dt_rec", "dt_ret"]
            ).copy()
            if not retirados_df.empty:
                retirados_df["horas_retirada"] = (
                    retirados_df["dt_ret"] - retirados_df["dt_rec"]
                ).dt.total_seconds() / 3600.0
                media_horas = retirados_df["horas_retirada"].mean()
                texto_media = (
                    f"{media_horas:.1f} h" if media_horas < 48 else f"{media_horas / 24:.1f} dias"
                )
            else:
                texto_media = "—"

            pendentes_df = df_calc[df_calc["Status"] == "Pendente"].copy()
            pendentes_df["horas_aguardando"] = (
                (agora - pendentes_df["dt_rec"]).dt.total_seconds() / 3600.0
            ).fillna(0)

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("📦 Pendentes na Portaria", len(pendentes_df))
            k2.metric("✅ Total Retiradas", len(df_calc[df_calc["Status"] == "Retirado"]))
            k3.metric("⏱️ Tempo Médio de Retirada", texto_media)

            limite_horas = st.slider(
                "Considerar demorada após (horas pendente):",
                min_value=6,
                max_value=168,
                value=24,
                step=6,
            )
            demoradas = pendentes_df[pendentes_df["horas_aguardando"] >= limite_horas].sort_values(
                by="horas_aguardando", ascending=False
            )

            k4.metric(f"⚠️ Demoradas (≥ {limite_horas}h)", len(demoradas))

            st.divider()
            st.subheader(f"⚠️ Entregas Demorando para Retirada (≥ {limite_horas} horas)")

            if demoradas.empty:
                st.success(f"Nenhuma entrega pendente há {limite_horas} horas ou mais.")
            else:
                demoradas_exib = demoradas.copy()
                demoradas_exib["Tempo_Aguardando"] = demoradas_exib["horas_aguardando"].apply(
                    lambda h: f"{h:.1f} h" if h < 48 else f"{h / 24:.1f} dias ({h:.0f} h)"
                )
                st.dataframe(
                    demoradas_exib[
                        [
                            "ID_Entrega",
                            "Data_Recebimento",
                            "Bloco",
                            "Apartamento",
                            "Tipo_Volume",
                            "Porteiro_Recebeu",
                            "Tempo_Aguardando",
                        ]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

    # --- CADASTRO, BUSCA E INATIVAÇÃO DE MORADORES ---
    with tab_moradores:
        st.subheader("Cadastrar Novo Morador")
        with st.form("form_morador", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                novo_bloco = st.selectbox("Bloco", ["A", "B"])
                novo_apto = st.number_input(
                    "Apartamento (apenas números)", min_value=1, max_value=99999, step=1, format="%d"
                )
            with c2:
                novo_nome = st.text_input("Nome do Morador", placeholder="Ex.: Maria Oliveira")
                novo_whats = st.text_input(
                    "WhatsApp (com DDI + DDD)", placeholder="Ex.: 5511999999999"
                )

            enviado = st.form_submit_button("💾 Cadastrar Morador", type="primary")
            if enviado:
                if not novo_nome.strip():
                    st.warning("Informe o Nome do Morador.")
                else:
                    whats_limpo = "".join(filter(str.isdigit, novo_whats))
                    ws_mor_write, _ = obter_abas()
                    ws_mor_write.append_row(
                        [
                            str(novo_bloco),
                            str(int(novo_apto)),
                            novo_nome.strip(),
                            whats_limpo,
                            "Ativo",
                        ]
                    )
                    st.success(
                        f"Morador **{novo_nome.strip()}** cadastrado para **Bloco {novo_bloco} - Apto {int(novo_apto)}**!"
                    )
                    st.rerun()

        st.divider()
        st.subheader("Buscar e Gerenciar Moradores Cadastrados")

        if df_moradores.empty:
            st.info("Nenhum morador cadastrado ainda.")
        else:
            b1, b2, b3 = st.columns([2, 1, 1])
            with b1:
                termo_busca = st.text_input(
                    "🔎 Buscar por Nome ou Apartamento:", placeholder="Ex.: Maria ou 101"
                )
            with b2:
                filtro_bloco_m = st.selectbox("Bloco", ["Todos", "A", "B"], key="filtro_bloco_mor")
            with b3:
                filtro_status_m = st.selectbox(
                    "Status", ["Todos", "Ativo", "Inativo"], key="filtro_status_mor"
                )

            df_m_filtrado = df_moradores.copy()
            if filtro_bloco_m != "Todos":
                df_m_filtrado = df_m_filtrado[
                    df_m_filtrado["Bloco"].astype(str).str.strip().str.upper() == filtro_bloco_m
                ]
            if filtro_status_m != "Todos":
                df_m_filtrado = df_m_filtrado[
                    df_m_filtrado["Status"].astype(str).str.strip().str.lower()
                    == filtro_status_m.lower()
                ]
            if termo_busca.strip():
                t = termo_busca.strip().lower()
                df_m_filtrado = df_m_filtrado[
                    df_m_filtrado["Nome_Morador"].astype(str).str.lower().str.contains(t, na=False)
                    | df_m_filtrado["Apartamento"].astype(str).str.lower().str.contains(t, na=False)
                ]

            st.dataframe(df_m_filtrado, use_container_width=True, hide_index=True)

            st.markdown("#### Alterar Status do Cadastro (Inativar / Reativar)")
            opcoes_moradores = {}
            for idx, row in df_moradores.iterrows():
                linha_planilha = idx + 2  # Linha 1 é cabeçalho
                label = (
                    f"Bloco {row.get('Bloco', '')} - Apto {row.get('Apartamento', '')} | "
                    f"{row.get('Nome_Morador', '')} ({row.get('Status', 'Ativo')})"
                )
                opcoes_moradores[label] = (linha_planilha, str(row.get("Status", "Ativo")))

            col_s1, col_s2 = st.columns([3, 1])
            with col_s1:
                morador_escolhido = st.selectbox(
                    "Selecione o morador:", list(opcoes_moradores.keys())
                )
            with col_s2:
                novo_status = st.selectbox("Novo Status:", ["Inativo", "Ativo"])

            if st.button("🔄 Atualizar Status do Morador"):
                linha_alvo, _ = opcoes_moradores[morador_escolhido]
                ws_mor_write, _ = obter_abas()
                cabecalhos = ws_mor_write.row_values(1)
                if "Status" in cabecalhos:
                    col_status = cabecalhos.index("Status") + 1
                else:
                    col_status = 5
                    ws_mor_write.update_cell(1, col_status, "Status")

                ws_mor_write.update_cell(linha_alvo, col_status, novo_status)
                st.success(f"Cadastro atualizado para **{novo_status}**!")
                st.rerun()

    # --- HISTÓRICO COMPLETO ---
    with tab_historico:
        st.subheader("Histórico Completo de Entregas e Retiradas")
        if not df_entregas.empty:
            st.dataframe(df_entregas, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum registro na folha Entregas.")
