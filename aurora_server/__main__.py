import argparse
from .server import serve

def main():
    p = argparse.ArgumentParser(description="AURORA 0.2 J2ME server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--data", default="./aurora-data")
    args = p.parse_args()
    serve(args.host, args.port, args.data)

if __name__ == "__main__":
    main()
