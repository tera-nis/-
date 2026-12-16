
from flask import Flask, request, jsonify, send_from_directory
import requests
import re
import json
import os

app = Flask(__name__)

MODEL = "qwen2.5:3b"

PII_PATTERNS = [
    # ハイフンなし電話番号
    re.compile(r'(?<!\d)0\d{9,10}(?!\d)'),

    # ハイフンあり電話番号
    re.compile(r'(?<!\d)0\d{1,4}[-\s]?\d{1,4}[-\s]?\d{3,4}(?!\d)'),

    # メールアドレス
    re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}'),

    # 郵便番号
    re.compile(r'〒?\d{3}-?\d{4}'),

    # 住所
    re.compile(r'.*(都|道|府|県).*(市|区|町|村).*'),

    re.compile(r'.*(市|区|町|村).*')
]

def contains_personal_info(text):
    return any(pattern.search(text) for pattern in PII_PATTERNS)


# トップページ
@app.route("/")
def home():
    return send_from_directory(".", "index.html")


# HTMLやCSSなどのファイル
@app.route("/<path:filename>")
def files(filename):
    return send_from_directory(".", filename)


# 施設データの読み込み
@app.route("/api/facilities", methods=["GET"])
def get_facilities():
    try:
        file_path = os.path.join(
            os.path.dirname(__file__),
            "facilities.json"
        )

        with open(file_path, "r", encoding="utf-8") as file:
            facilities = json.load(file)

        return jsonify(facilities)

    except (FileNotFoundError, json.JSONDecodeError):
        return jsonify({
            "error": "施設データを読み込めませんでした。"
        }), 500

@app.route("/api/keywords", methods=["POST"])
def keywords():

    data = request.get_json(silent=True) or {}
    text = data.get("text", "")

    if not text.strip():
        return jsonify({"keywords": []})

    prompt = f"""
あなたは施設検索用のキーワード抽出AIです。

入力文から検索に使えるキーワードを3個以内で抽出してください。

例
入力:
学校がしんどくて行けない

出力:
不登校,教育相談,居場所

入力:
{text}

出力:
"""

    try:
        response = requests.post(
            "http://localhost:11434/api/chat",
            json={
                "model": MODEL,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "stream": False
            },
            timeout=60
        )

        response.raise_for_status()

        answer = response.json()["message"]["content"]

        keywords = [
            k.strip()
            for k in answer.replace("\n", ",").split(",")
            if k.strip()
        ]

        return jsonify({"keywords": keywords})

    except requests.RequestException:
        return jsonify({"keywords": []})

# AI相談機能
@app.route("/api/chat", methods=["POST"])
def chat():

    data = request.get_json(silent=True) or {}
    message = data.get("message", "")

    if not isinstance(message, str):
        return jsonify({"error": "入力内容を確認してください。"}), 400

    if contains_personal_info(message):
        return jsonify({
            "error": "個人情報を含む可能性があります。入力内容を確認してください。"
        }), 400

    if not message.strip():
        return jsonify({"error": "相談内容を入力してください。"}), 400

    prompt = """
あなたは不登校の児童生徒や保護者を支援するAIコンシェルジュです。

次のルールを守って回答してください。

・優しく、分かりやすい日本語で回答する
・相手の気持ちを否定しない
・無理に登校を勧めない
・具体的な支援方法を提案する
・必要に応じて学校の先生や信頼できる大人への相談を勧める
・病気などの診断をしない
・個人情報を尋ねない
・危険がある場合は、信頼できる大人や適切な相談先につなぐ

相談内容：
""" + message

    try:
        response = requests.post(
            "http://localhost:11434/api/chat",
            json={
                "model": MODEL,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "stream": False
            },
            timeout=180
        )

        response.raise_for_status()

        answer = response.json()["message"]["content"]

        return jsonify({"answer": answer})

    except requests.RequestException:
        return jsonify({
            "error": "AIとの接続に失敗しました。Ollamaが起動しているか確認してください。"
        }), 503


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
