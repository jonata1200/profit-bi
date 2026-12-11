import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "profit_bi.main:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=False,
    )


if __name__ == "__main__":
    main()
