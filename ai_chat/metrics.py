from prometheus_client import Counter, Summary

c_new_users = Counter("app_ai_chat_new_user", "New user counter")
c_app_launch = Counter("app_ai_chat_app_launched_total", "App launched")
c_rq_handled = Counter("app_ai_chat_requests_handled_total", "Handle request")
c_error = Counter("app_ai_chat_error_total", "Error")

c_rq_accepted = Counter(
    "app_ai_chat_usage_total",
    "Request accepted",
    ["device_name", "platform"]
)

c_voice_recognized = Counter(
    "app_ai_chat_voice_recognize_total",
    "Voice recognized",
    ["device_name"],
)
