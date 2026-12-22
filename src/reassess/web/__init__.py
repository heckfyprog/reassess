import uvicorn

from reassess.web import config


def main() -> None:
    uvicorn.run("reassess.web.app:app", host=config.HOST, port=config.PORT, reload=False)


if __name__ == "__main__":
    main()
