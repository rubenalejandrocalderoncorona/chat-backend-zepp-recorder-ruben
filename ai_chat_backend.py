from flask import Flask, render_template

from ai_chat import api_v2

app = Flask(__name__)
app.register_blueprint(api_v2.blueprint, url_prefix="/api/v2")


@app.route("/")
def home():
    return render_template("home.html")


if __name__ == '__main__':
    app.run(port=8000, host="0.0.0.0", debug=True)
