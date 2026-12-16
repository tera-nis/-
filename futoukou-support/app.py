
from flask import Flask, request, jsonify, send_from_directory
import requests
import re
import json
import os

app = Flask(__name__)

# Renderの環境変数
LOCAL_AI_URL = os.environ.get("LOCAL_AI_URL", "").rstrip("/")
BRIDGE_TOKEN = os.environ.get("BRIDGE_TOKEN", "")

# 入力サイズ制限
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

PII_PATTERNS = [
    re.compile(r'(?<!\d)0\d{9,10}(?!\d)'),
    re.compile(r'(?<!\d)0\d{1,4}[-\s]?\d{1,4}[-\s]?\d{3,4}(?!\d)'),
    re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}'),
    re.compile(r'〒?\d{3}-?\d{4}'),
]

def contains_personal_info(text):
    return any(pattern.search(text) for pattern in PII_PATTERNS)


# ローカルAIへの共通接続処理
def call_local_ai(endpoint, payload, timeout):
    if not LOCAL_AI_URL or not BRIDGE_TOKEN:
        raise RuntimeError("AI接続設定がありません。")

    response = requests.post(
        f"{LOCAL_AI_URL}/api/{endpoint}",
        json=payload,
        headers={
            "X-Bridge-Token": BRIDGE_TOKEN
        },
        timeout=timeout
    )

    response.raise_for_status()
    return response.json()


# トップページ
@app.route("/")
def home():
    return send_from_directory(".", "index.html")


# HTMLやCSSなどのファイル
@app.route("/<path:filename>")
def files(filename):
    return send_from_directory(".", filename)


# 施設データ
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


# キーワード抽出
@app.route("/api/keywords", methods=["POST"])
def keywords():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")

    if not isinstance(text, str):
        return jsonify({"keywords": []}), 400

    if not text.strip():
        return jsonify({"keywords": []})

    if len(text) > 2000 or contains_personal_info(text):
        return jsonify({"keywords": []})

    try:
        result = call_local_ai(
            "keywords",
            {"text": text},
            60
        )

        keywords = result.get("keywords", [])

        if not isinstance(keywords, list):
            keywords = []

        return jsonify({"keywords": keywords[:3]})

    except (requests.RequestException, RuntimeError, ValueError):
        return jsonify({"keywords": []}), 503


# AI相談
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    message = data.get("message", "")

    if not isinstance(message, str):
        return jsonify({
            "error": "入力内容を確認してください。"
        }), 400

    if not message.strip():
        return jsonify({
            "error": "相談内容を入力してください。"
        }), 400

    if len(message) > 2000:
        return jsonify({
            "error": "入力は2000文字以内にしてください。"
        }), 400

    if contains_personal_info(message):
        return jsonify({
            "error": "個人情報を含む可能性があります。入力内容を確認してください。"
        }), 400

    try:
        result = call_local_ai(
            "chat",
            {"message": message},
            180
        )

        answer = result.get("answer", "")

        return jsonify({"answer": answer})

    except (requests.RequestException, RuntimeError, ValueError):
        return jsonify({
            "error": "AIとの接続に失敗しました。PC側のAIとCloudflare Tunnelを確認してください。"
        }), 503


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
