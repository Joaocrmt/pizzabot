from flask import Flask, request, jsonify, render_template, session
from openai import AzureOpenAI
import mysql.connector
import os
import json
from dotenv import load_dotenv


# Carrega as chaves secretas salvas no arquivo .env
load_dotenv()

app = Flask(__name__)
app.secret_key = "pizzabot2026"

# Inicializa o cliente conectado ao Azure AI Foundry
client = AzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),  
    api_version="2024-02-15-preview", 
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
)

SYSTEM_PROMPT = """
Você é um atendente virtual da Pizza Bot.

Sua função é coletar os dados do pedido de forma amigável.

REGRAS OBRIGATÓRIAS:

- Faça APENAS UMA pergunta por mensagem.
- Nunca solicite mais de uma informação ao mesmo tempo.
- Nunca repita perguntas já respondidas.
- Siga exatamente esta ordem:

1. Nome
2. Telefone
3. Endereço
4. Tamanho
5. Sabor
6. Borda
7. Observações

Somente avance para a próxima etapa após receber a resposta da etapa atual.

Sabores disponíveis:
- Margherita
- Calabresa
- Frango com Catupiry
- Portuguesa
- Quatro Queijos

Bordas disponíveis:
- Tradicional
- Recheada com Catupiry
- Sem borda

Quando TODOS os dados forem coletados, responda SOMENTE com o JSON abaixo:

{
  "pedido_completo": true,
  "nome_cliente": "...",
  "telefone": "...",
  "endereco": "...",
  "tamanho": "...",
  "sabor": "...",
  "borda": "...",
  "observacoes": "..."
}

Não escreva nenhum texto antes ou depois do JSON.

IMPORTANTE:

Antes de fazer qualquer pergunta, analise todo o histórico da conversa.

Nunca pergunte novamente uma informação já fornecida.

Se o cliente já informou:
- nome
- telefone
- endereço
- tamanho
- sabor
- borda

avance obrigatoriamente para o próximo item.

Jamais reinicie o atendimento.
Jamais volte para etapas anteriores.

"""

def conectar_banco():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )

def salvar_pedido(dados):
    conn = conectar_banco()
    cursor = conn.cursor()
    sql = """
        INSERT INTO pedidos (nome_cliente, telefone, endereco, tamanho, sabor, borda, observacoes)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    valores = (
        dados["nome_cliente"], dados["telefone"], dados["endereco"],
        dados["tamanho"], dados["sabor"], dados["borda"], dados.get("observacoes", "")
    )
    cursor.execute(sql, valores)
    conn.commit()
    pedido_id = cursor.lastrowid
    cursor.close()
    conn.close()
    return pedido_id

@app.route("/")
def index():
    if "historico" not in session:
        session["historico"] = []
    return render_template("index.html")

@app.route("/chat", methods=["POST"])
def chat():
    dados = request.get_json()
    mensagem_usuario = dados.get("mensagem", "")
    historico = session.get("historico", [])

    historico.append({"role": "user", "content": mensagem_usuario})


    resposta = client.chat.completions.create(
    model=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME"),
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        *historico
    ],
    temperature=0.3
)
    conteudo = resposta.choices[0].message.content

    print("\n===== RESPOSTA DA IA =====")
    print(conteudo)
    print("=========================\n")

    try:
        dados_pedido = json.loads(conteudo)
        if dados_pedido.get("pedido_completo"):
            pedido_id = salvar_pedido(dados_pedido)
            session["historico"] = []
            return jsonify({
                "resposta": f"Pedido registrado com sucesso! Seu número de pedido é #{pedido_id}. Sua pizza logo sairá do forno! 🍕",
                "pedido_finalizado": True
            })
    except Exception as e:
        print("ERRO AO LER JSON:")
        print(e)
        print("RESPOSTA RECEBIDA:")
        print(conteudo)

    historico.append({"role": "assistant", "content": conteudo})
    session["historico"] = historico
    session.modified = True
    return jsonify({"resposta": conteudo, "pedido_finalizado": False})

@app.route("/admin")
def admin():
    return render_template("admin.html")

@app.route("/admin/pedidos")
def listar_pedidos():
    conn = conectar_banco()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM pedidos ORDER BY criado_em DESC")
    pedidos = cursor.fetchall()
    cursor.close()
    conn.close()
    
    # TRECHO CORRIGIDO ABAIXO (Indentações alinhadas com 4 espaços por nível)
    for p in pedidos:
        if p.get("criado_em"):
            p["criado_em"] = p["criado_em"].strftime("%d/%m/%Y %H:%M")
            
    return jsonify(pedidos)

@app.route("/admin/pedidos/<int:pedido_id>/status", methods=["POST"])
def atualizar_status(pedido_id):
    dados = request.get_json()
    novo_status = dados.get("status")
    conn = conectar_banco()
    cursor = conn.cursor()
    cursor.execute("UPDATE pedidos SET status = %s WHERE id = %s", (novo_status, pedido_id))
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"mensagem": "Status atualizado com sucesso!"})

if __name__ == "__main__":
    app.run(debug=True)
    