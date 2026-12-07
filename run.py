"""نقطة التشغيل: يشغّل الخادم ويفتح المتصفح."""
import threading
import webbrowser

from app import config
from app.server import make_server


def main():
    srv = make_server()
    url = f"http://{config.HOST}:{srv.server_address[1]}"
    print(f"Habitat Rural  ->  {url}   (Ctrl+C للإيقاف)")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
