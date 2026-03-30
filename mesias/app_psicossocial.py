import os
import sqlite3
import json
import time
import tempfile
import shutil
import threading
import flet as ft
from PyPDF2 import PdfReader, PdfWriter
from google import genai
from google.genai import types

# =============================
# CONFIGURAÇÃO SEGURA DA API
# =============================
API_KEY = "AIzaSyC4ZTS14ZXdbg-j4Qtk9XG8AOLxfrDOLgY"
CLIENT = genai.Client(api_key=API_KEY)

# =============================
# BANCO DE DADOS
# =============================
def setup_database():
    conn = sqlite3.connect("banco_analise_riscos_v3.db", check_same_thread=False)
    cursor = conn.cursor()

    questoes = ", ".join([f"q{i} TEXT" for i in range(1, 40)])

    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS respostas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            arquivo_origem TEXT,
            num_bloco INTEGER,
            nome_empresa TEXT,
            data_avaliacao TEXT,
            faixa_etaria TEXT,
            pcd TEXT,
            pcd_especificacao TEXT,
            sexo TEXT,
            estado_civil TEXT,
            filhos TEXT,
            escolaridade TEXT,
            tempo_empresa TEXT,
            frequencia_bebida TEXT,
            {questoes},
            indicacao_empresa TEXT,
            discursiva_1 TEXT,
            discursiva_2 TEXT
        )
    """)
    conn.commit()
    return conn

# =============================
# IA OCR OTIMIZADA MÁXIMA
# =============================
def read_bloco_with_ai(pdf_path):
    uploaded_file = CLIENT.files.upload(file=pdf_path)

    prompt = """Você é o melhor sistema de Visão Computacional do mundo. Seu objetivo é extrair marcações em imagens de tabelas preenchidas a mão. Retorne EXATAMENTE UM JSON válido e mais nada.

PRESTE MUITA ATENÇÃO NA GRADE DE 39 QUESTÕES:
Cada linha tem um número (1°, 2°, 3°...) seguido pelo texto da pergunta. Exemplo: "1° Na sua função..."
À direita de cada pergunta há 5 pequenos quadrados. Um deles possui um borrão preto grosso (bolinha pintada ou X).
As posições dessas caixas são contadas da esquerda para a direita (1, 2, 3, 4 ou 5).

PARA 0% DE ERROS, OBEDEÇA ESTE FLUXO:
Para cada questão, transcreva PRIMEIRO as 3 primeiras palavras que existem na frase da pergunta. E SÓ DEPOIS declare o número da caixa que contém a bola preta!

Exemplo de raciocínio lógico no JSON:
"q1_ancora": "Na sua função",
"q1": 1,
"q3_ancora": "Na empresa com",
"q3": 2

Retorne estritamente o objeto JSON plano:
{
    "nome_empresa": "texto...",
    "data_avaliacao": "texto...",
    "faixa_etaria": "opção",
    "pcd": "opção",
    "pcd_especificacao": "texto",
    "sexo": "opção",
    "estado_civil": "opção",
    "filhos": "opção",
    "escolaridade": "escolaridade",
    "tempo_empresa": "opção",
    "frequencia_bebida": "opção"
"""

    for i in range(1, 40):
        prompt += f',\n    "q{i}_ancora": "Escreva as 3 primeiras palavras da linha {i}°"'
        prompt += f',\n    "q{i}": "Olhando só nessa mesma linha, em qual caixa numerada a bolinha pretona foi desenhada? (1, 2, 3, 4 ou 5)"'

    prompt += ',\n    "indicacao_empresa": "O número circulado de 0 a 10"'
    prompt += ',\n    "discursiva_1": "Mencione a resposta da primeira caixa grande"'
    prompt += ',\n    "discursiva_2": "Mencione a resposta da segunda caixa grande"\n}'

    try:
        response = CLIENT.models.generate_content(
            model='gemini-2.5-flash',
            contents=[uploaded_file, prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json")
        )
        dados = json.loads(response.text)
        CLIENT.files.delete(name=uploaded_file.name)
        return dados
    except Exception as e:
        try:
            CLIENT.files.delete(name=uploaded_file.name)
        except:
            pass
        raise e

# =============================
# APP FLET - LAYOUT E ANIMAÇÃO
# =============================
def main(page: ft.Page):
    page.title = "Extrator de Análise de Riscos Psicossociais"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.window.width = 1100
    page.window.icon = "tucano.jpg"
    page.icon = "tucano.jpg"
    page.window.height = 900
    page.padding = 30

    conn = setup_database()

    state = {
        "pdf_reader": None,
        "pdf_path": None,
        "total_blocos": 0,
        "current_bloco": 0,
        "nome_arquivo": ""
    }

    # Controles de Dados Funcionais
    txt_empresa = ft.TextField(label="Nome da Empresa", expand=True)
    txt_data = ft.TextField(label="Data", expand=True)
    txt_idade = ft.TextField(label="Faixa Etária", expand=True)
    txt_pcd = ft.TextField(label="PCD", expand=True)
    txt_pcd_specs = ft.TextField(label="Especificação PCD", expand=True)
    txt_sexo = ft.TextField(label="Sexo", expand=True)
    txt_estado_civil = ft.TextField(label="Estado Civil", expand=True)
    txt_filhos = ft.TextField(label="Filhos", expand=True)
    txt_escolaridade = ft.TextField(label="Escolaridade", expand=True)
    txt_tempo = ft.TextField(label="Tempo de Empresa", expand=True)
    txt_bebida = ft.TextField(label="Bebe?", expand=True)

    # Questoes 1 a 39
    textfields_q = [ft.TextField(label=f"Q{i}", width=100) for i in range(1, 40)]

    # Discursivas e Indicação
    txt_indicacao = ft.TextField(label="Nota Indicação Empresa (0 a 10)", expand=True)
    txt_disc_1 = ft.TextField(label="Discursiva 1", multiline=True, width=1040)
    txt_disc_2 = ft.TextField(label="Discursiva 2", multiline=True, width=1040)

    # Elementos do Header
    status_text = ft.Text("Pronto para começar. Selecione um lote PDF.", size=16, color="blue", weight="bold")
    btn_carregar = ft.Button("Selecionar Arquivo PDF", icon=ft.Icons.FOLDER_OPEN, on_click=lambda e: triger_picker(e))
    btn_salvar = ft.Button("Aprovar Bloco ->", icon=ft.Icons.CHECK, color="white", bgcolor="green", disabled=True, on_click=lambda e: on_salvar_click(e))

    # Animação do Tucano (Paisagem Expandida)
    largura_barra = 500
    largura_imagem = 80
    largura_barra_max = largura_barra - largura_imagem  # barra para antes do tucano
    
    cenario_fundo = ft.Container(
        width=largura_barra, height=largura_imagem,
        bgcolor="#EFECE5",
        border=ft.border.all(0, "transparent"),  # sem borda por enquanto
        top=0, left=0
    )
    
    barra_progresso_cenario = ft.Container(
        width=0, height=largura_imagem,
        bgcolor="#D4E4FF",
        top=0, left=0,
    )
    
    # tucano_img é o ULTIMO no Stack = z-index mais alto = fica na frente
    tucano_img = ft.Container(
        content=ft.Image(src="tucano.jpg", width=largura_imagem, height=largura_imagem, fit="contain"),
        left=0, top=0,
    )

    progress_stack = ft.Stack(
        controls=[cenario_fundo, barra_progresso_cenario, tucano_img],
        width=largura_barra, height=largura_imagem,
        visible=False
    )

    # Funcionalidades de Interface
    def atualizar_status(msg):
        status_text.value = msg
        try: page.update()
        except: pass

    def iniciar_animacao():
        """Executa em thread própria: mostra o tucano em left=0, depois anima até o fim."""
        def _sequencia():
            # PASSO 1: mostrar em posição 0 SEM animação
            barra_progresso_cenario.animate = None
            tucano_img.animate_position = None
            barra_progresso_cenario.width = 0
            tucano_img.left = 0
            progress_stack.visible = True
            page.update()

            # PASSO 2: aguardar o frame ser renderizado
            time.sleep(0.25)

            # PASSO 3: ligar animação e definir destino final
            barra_progresso_cenario.animate = ft.Animation(15000, ft.AnimationCurve.EASE_OUT)
            tucano_img.animate_position = ft.Animation(15000, ft.AnimationCurve.EASE_OUT)
            barra_progresso_cenario.width = largura_barra_max
            tucano_img.left = largura_barra_max
            page.update()

        threading.Thread(target=_sequencia, daemon=True).start()

    def parar_animacao():
        # Esconde e reseta posição (próxima animação começa do zero)
        progress_stack.visible = False
        barra_progresso_cenario.animate = None
        tucano_img.animate_position = None
        barra_progresso_cenario.width = 0
        tucano_img.left = 0
        page.update()

    def process_and_load_block(bloco_index):
        writer = PdfWriter()
        pag_inicial = bloco_index * 4
        limite = min(pag_inicial + 4, len(state["pdf_reader"].pages))
        
        for p in range(pag_inicial, limite):
            writer.add_page(state["pdf_reader"].pages[p])
            
        temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
        with os.fdopen(temp_fd, "wb") as saida:
            writer.write(saida)

        atualizar_status(f"Enviando bloco {bloco_index + 1} de {state['total_blocos']} para análise pela IA...")
        anim_thread = iniciar_animacao()
        dados = None
        errmsg = ""
        
        # Fazemos a requisicao em uma thread para nao travar a tela
        def worker_ai():
            nonlocal dados, errmsg
            try:
                dados = read_bloco_with_ai(temp_path)
            except Exception as e:
                errmsg = str(e)
                
            parar_animacao()
            try: os.remove(temp_path)
            except: pass
            
            if dados:
                txt_empresa.value = dados.get("nome_empresa") or ""
                txt_data.value = dados.get("data_avaliacao") or ""
                txt_idade.value = dados.get("faixa_etaria") or ""
                txt_pcd.value = dados.get("pcd") or ""
                txt_pcd_specs.value = dados.get("pcd_especificacao") or ""
                txt_sexo.value = dados.get("sexo") or ""
                txt_estado_civil.value = dados.get("estado_civil") or ""
                txt_filhos.value = dados.get("filhos") or ""
                txt_escolaridade.value = dados.get("escolaridade") or ""
                txt_tempo.value = dados.get("tempo_empresa") or ""
                txt_bebida.value = dados.get("frequencia_bebida") or ""
                
                for i in range(39):
                    textfields_q[i].value = str(dados.get(f"q{i+1}") or "")
                    
                txt_indicacao.value = str(dados.get("indicacao_empresa") or "")
                txt_disc_1.value = dados.get("discursiva_1") or ""
                txt_disc_2.value = dados.get("discursiva_2") or ""
                    
                atualizar_status(f"Bloco {bloco_index + 1} lido com sucesso! Revise e aprove.")
            else:
                atualizar_status(f"Falha na Extração: {errmsg}")
                
            btn_salvar.disabled = False
            page.update()

        threading.Thread(target=worker_ai, daemon=True).start()

    def on_file_picked(pdf_selecionado):
        state["pdf_path"] = pdf_selecionado
        state["nome_arquivo"] = os.path.basename(pdf_selecionado)
        state["pdf_reader"] = PdfReader(pdf_selecionado)
        
        total_pages = len(state["pdf_reader"].pages)
        state["total_blocos"] = total_pages // 4 + (1 if total_pages % 4 != 0 else 0)
        state["current_bloco"] = 0
        
        btn_salvar.disabled = True
        page.update()
        
        process_and_load_block(0)

    import tkinter as tk
    from tkinter import filedialog
    def triger_picker(e):
        try:
            root = tk.Tk()
            root.withdraw()
            root.wm_attributes('-topmost', 1)
            caminho = filedialog.askopenfilename(title="Selecione o Lote PDF", filetypes=[("Arquivos PDF", "*.pdf")])
            root.destroy()
            if caminho:
                on_file_picked(caminho)
        except Exception as err:
            atualizar_status(f"Erro no Picker do Windows: {err}")

    def on_salvar_click(e):
        atualizar_status("Gravando no SQLite...")
        cursor = conn.cursor()
        
        colunas_q = ", ".join([f"q{i}" for i in range(1, 40)])
        placeholders_q = ", ".join(["?"] * 39)
        valores_q = [tf.value for tf in textfields_q]
        
        query = f'''
            INSERT INTO respostas (
                arquivo_origem, num_bloco, nome_empresa, data_avaliacao, 
                faixa_etaria, pcd, pcd_especificacao, sexo, estado_civil, 
                filhos, escolaridade, tempo_empresa, frequencia_bebida,
                {colunas_q}, indicacao_empresa, discursiva_1, discursiva_2
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {placeholders_q}, ?, ?, ?)
        '''
        
        valores = [
            state["nome_arquivo"], state["current_bloco"] + 1,
            txt_empresa.value, txt_data.value, txt_idade.value,
            txt_pcd.value, txt_pcd_specs.value, txt_sexo.value,
            txt_estado_civil.value, txt_filhos.value, txt_escolaridade.value,
            txt_tempo.value, txt_bebida.value
        ] + valores_q + [txt_indicacao.value, txt_disc_1.value, txt_disc_2.value]
        
        cursor.execute(query, valores)
        conn.commit()

        if state["current_bloco"] + 1 < state["total_blocos"]:
            state["current_bloco"] += 1
            btn_salvar.disabled = True
            process_and_load_block(state["current_bloco"])
        else:
            pasta_origem = os.path.dirname(state["pdf_path"])
            pasta_backup = os.path.join(pasta_origem, "Arquivos_Processados_Backup")
            os.makedirs(pasta_backup, exist_ok=True)
            try:
                novo_caminho = os.path.join(pasta_backup, state["nome_arquivo"])
                shutil.move(state["pdf_path"], novo_caminho)
                atualizar_status(f"Sucesso Total! Arquivo inteiro concluído e movido.")
            except Exception as ex:
                atualizar_status(f"Fim das extrações, mas erro ao mover arquivo: {ex}")
                
            btn_salvar.disabled = True
            page.update()

    # MONTAR A UI DA PÁGINA (Com layout seguro sem Wrap)
    rows_q = []
    # Agrupamos os textfields de Q1 a Q39 em fileiras de 10
    for i in range(0, 39, 10):
        rows_q.append(ft.Row(controls=textfields_q[i:i+10]))

    form_layout = ft.Column([
        ft.Text("PÁGINA 1 - DADOS FUNCIONAIS", weight="bold", color="blue"),
        ft.Row([txt_empresa, txt_data]),
        ft.Row([txt_idade, txt_sexo, txt_estado_civil]),
        ft.Row([txt_pcd, txt_pcd_specs]),
        ft.Row([txt_filhos, txt_escolaridade, txt_tempo, txt_bebida]),
        ft.Divider(),
        
        ft.Text("PÁGINAS 2 a 4 - AS 39 QUESTÕES", weight="bold", color="blue"),
        *rows_q,
        ft.Divider(),
        
        ft.Text("AVALIAÇÃO E DISCURSIVAS", weight="bold", color="blue"),
        txt_indicacao,
        txt_disc_1,
        txt_disc_2
    ], scroll=ft.ScrollMode.AUTO, expand=True)

    # Painel do topo aproximado e centralizado
    top_panel = ft.Row([btn_carregar, status_text, btn_salvar], alignment=ft.MainAxisAlignment.CENTER, spacing=40)
    loading_panel = ft.Row([progress_stack], alignment=ft.MainAxisAlignment.CENTER)

    page.add(
        ft.Row([ft.Text("Central de Processamento de Formulários - Visão IA", size=24, weight="bold")], alignment=ft.MainAxisAlignment.CENTER),
        ft.Container(height=10),
        top_panel,
        loading_panel,
        ft.Container(height=10),
        ft.Container(content=ft.Card(content=ft.Container(content=form_layout, padding=20)), expand=True)
    )

if __name__ == "__main__":
    ft.app(target=main, assets_dir=os.getcwd())  # noqa: deprecated
