"""Uruchomienie na komputerze użytkownika: `python -m studio`. Przeglądarka otwiera się, gdy serwer już odpowiada."""

import socket
import sys
import webbrowser

import uvicorn

HOST, PORT = "127.0.0.1", 8765
ADDRESS = f"http://{HOST}:{PORT}"


class Server(uvicorn.Server):
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started:
            print(f"Studio działa pod adresem {ADDRESS}. Zamknij to okno, aby je wyłączyć.", flush=True)
            webbrowser.open(ADDRESS)


def port_taken() -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, PORT)) == 0


def main() -> None:
    if port_taken():
        sys.exit(f"Port {PORT} jest zajęty, najpewniej przez Studio w innym oknie. "
                 "Zamknij tamto okno i uruchom program ponownie.")
    Server(uvicorn.Config("studio.main:create_app", factory=True, host=HOST, port=PORT)).run()


if __name__ == "__main__":
    main()
