"""사용자가 취소했을 때 모든 단계가 같은 예외를 쓴다."""


class Cancelled(Exception):
    pass
