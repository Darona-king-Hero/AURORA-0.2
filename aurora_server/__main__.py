import argparse
from .server import serve

def main():
    parser = argparse.ArgumentParser(description="AURORA 0.2 J2ME server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data", default="./aurora-data")
    args = parser.parse_args()
    serve(args.host, args.port, args.data)

if __name__ == "__main__":
    main()
