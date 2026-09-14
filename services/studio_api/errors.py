class DomainError(Exception):
    def __init__(self, message, status=409):
        self.message, self.status = message, status
