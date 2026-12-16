"""배포본 점검용 보조(별도 프로세스에서 불러올 수 있어야 해서 따로 둔다)."""


def echo(queue) -> None:
    queue.put("ok")
