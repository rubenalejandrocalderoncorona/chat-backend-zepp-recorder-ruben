class OpenAiException(Exception):
    def __init__(self, info):
        super().__init__(f"Unknown OpenAI error: {info}")
