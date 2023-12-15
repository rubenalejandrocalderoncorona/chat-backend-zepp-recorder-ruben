import json
import logging
import uuid
from logging.handlers import RotatingFileHandler

from flask import Flask, request, redirect, render_template

from utils import limiter, rdb, statistics
from utils.time_based_auth import with_authorization

app = Flask(__name__)


@app.route("/")
def home():
    return render_template("home.html")


@app.post("/chat")
@limiter.limit("1/minute")
@limiter.limit("10/hour")
@with_authorization
def post_message():
    body = dict(request.json)
    context_id = body.get("context_id", None)

    # Ignore requests if server is overloaded
    if rdb.exists("zapps:gpt:queue_lock"):
        return {"error": "Server is overloaded, try again after ~10 minutes."}, 400
    elif rdb.llen(f"zapps:gpt:queue") > 80:
        rdb.set("zapps:gpt:queue_lock", 1)
        rdb.expire("zapps:gpt:queue_lock", 1200)
        return {"error": "Server is overloaded, try again after ~10 minutes."}, 400

    # Change ContextID, if required
    pre_root = f"zapps:gpt:{context_id}"
    if context_id is None or not rdb.exists(pre_root) or rdb.llen(pre_root) > 10:
        context_id = uuid.uuid4()

    # lock?
    root = f"zapps:gpt:{context_id}"
    if rdb.get(f"{root}:lock") == "true":
        return {"error": "already_running"}, 400

    # Get/create context
    new_message = {"role": "user", "content": body["message"]}
    new_length = rdb.rpush(root, json.dumps(new_message))
    if new_length == 1:
        rdb.expire(root, 3600 * 2)

    rdb.delete(f"{root}:partial")
    rdb.set(f"{root}:lock", "true")

    rdb.rpush(f"zapps:gpt:queue", str(context_id))
    rdb.expire(f"zapps:gpt:queue", 3600 * 2)

    # Handle account/device data
    if "device" not in body:
        return {"error": "Please, update application"}, 200

    device_id = body["device"]["id"]
    device_name = body["device"]["name"]
    account_usage = int(rdb.incr(f"zapps:gpt:account:{device_id}:usage"))
    if account_usage == 1:
        statistics.increase("ai_chat", "account_created",
                            platform=statistics.zepp_uagent2platform(request.user_agent),
                            country=statistics.cf_country(request.headers),
                            device_name=device_name)

    # Drop statistics
    statistics.increase("ai_chat", "usage",
                        platform=statistics.zepp_uagent2platform(request.user_agent),
                        country=statistics.cf_country(request.headers),
                        app_version=13,
                        device_name=device_name)

    if rdb.llen(f"zapps:gpt:queue") > 40:
        server_message = {"role": "system", "content": "Note: current server load is very high, so handling of your "
                                                       "message may take some time..."}
    elif account_usage % 20 == 0:
        server_message = {"role": "donate", "content": "Like this app? We're paying for servers and OpenAI to provide "
                                                       "this service to you for free. Consider to make a donations: "
                                                       "https://mmk.pw/en/donate"}
    else:
        server_message = None

    return {
        "context_id": context_id,
        "server_message": server_message
    }


@app.get("/chat/<uuid:context_id>/last")
def get_partial(context_id):
    root = f"zapps:gpt:{context_id}"
    if not rdb.exists(root):
        return {"error": "Chat closed due to timeout"}, 404
    if rdb.get(f"{root}:lock") is None:
        return json.loads(rdb.lindex(root, -1)), 200
    return json.loads(rdb.blpop(f"{root}:partial", 0)[1]), 200


if __name__ == '__main__':
    app.run()
