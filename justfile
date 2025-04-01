set unstable
set windows-shell := ["powershell.exe", "-c"]

IMAGE_NAME := "registry.vpn/ai-chat-backend"
VERSION := "0.1-" + shell("date '+%Y%m%d'")

docker := if which("docker") != "" {
    which("docker")
} else if which("podman") != "" {
    which("podman")
} else if which("distrobox-host-exec") != "" {
    which("distrobox-host-exec") + " podman"
} else {
    require("docker")
}

all:
	{{docker}} compose build

test:
	{{docker}} compose up --build

release: all
	{{docker}} tag {{IMAGE_NAME}}:latest {{IMAGE_NAME}}:{{VERSION}}
	{{docker}} push {{IMAGE_NAME}}:{{VERSION}}
	# ---
	# READY: {{IMAGE_NAME}}:{{VERSION}}
