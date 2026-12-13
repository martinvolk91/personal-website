import os

from flask import Flask, request
from flask_mail import Mail, Message

app = Flask(__name__)

# Mail is configured once at startup from the environment (see .env.example)
app.config["MAIL_SERVER"] = "smtp.gmail.com"
app.config["MAIL_PORT"] = 465
app.config["MAIL_USE_SSL"] = True
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD")
mail = Mail(app)

CONTACT_RECIPIENT = os.environ.get("CONTACT_RECIPIENT")


@app.route('/api/contact', methods=['POST'])
def contact():
    data = request.get_json()
    print(data)
    msg = Message(
        subject=f"New message from your website - {data['name']}",
        recipients=[CONTACT_RECIPIENT],
        body=data["message"],
        sender=data["email"],
        reply_to=data["email"]
    )

    mail.send(msg)
    return "Message sent!"


if __name__ == '__main__':
    app.run(port=8000)
