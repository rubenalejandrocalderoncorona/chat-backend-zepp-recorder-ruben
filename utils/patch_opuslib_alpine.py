path = "/opt/pysetup/.venv/lib/python3.12/site-packages/opuslib/api/__init__.py"
o = ""
with open(path, "r") as f:
    for line in f.read().split("\n"):
        o += line.replace("find_library('opus')", "'libopus.so.0'") + "\n"

with open(path, "w") as f:
    f.write(o)
