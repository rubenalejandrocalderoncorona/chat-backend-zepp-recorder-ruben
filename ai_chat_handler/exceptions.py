class OpenAiException(Exception):
    def __init__(self, info):
        super().__init__(info)


class TokenExpired(OpenAiException):
    def __init__(self, delay: int):
        super().__init__(f"Token expired for {delay} seconds")
        self.delay = delay


class AskRestartException(OpenAiException):
    def __init__(self):
        super().__init__(f"Failed, will try again now")
