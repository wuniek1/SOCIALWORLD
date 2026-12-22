"""Uruchomienie na komputerze użytkownika: `python -m studio`. Przeglądarka otwiera się, gdy serwer już odpowiada,
a Ctrl+C zamyka Studio od razu albo, gdy Załoga pracuje, po skończeniu zleconych (często już opłaconych) zadań."""

import os
import socket
import sys
import webbrowser
from contextlib import suppress

import uvicorn

from studio.main import create_app
from studio.services import jobs

HOST, PORT = "127.0.0.1", 8765
ADDRESS = f"http://{HOST}:{PORT}"


class Server(uvicorn.Server):
    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started:
            print(f"Studio działa pod adresem {ADDRESS}. Zamknij to okno, aby je wyłączyć.", flush=True)
            webbrowser.open(ADDRESS)

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self.config.app.state.stopping.set()
        await super().shutdown(sockets)


def port_taken() -> bool:
    """Próba zajęcia portu, a nie połączenia: na Windows odmowa połączenia przychodzi dopiero po sekundach."""
    try:
        socket.create_server((HOST, PORT)).close()
    except OSError:
        return True
    return False


def finish_jobs() -> None:
    """Czeka na zadania w tle; drugie Ctrl+C je przerywa."""
    working = jobs.running()
    if not working:
        return
    print(f"Załoga kończy pracę (zadania w toku: {len(working)}). Studio zamknie się samo. Ctrl+C przerwie je od razu, "
          "ale wynik opłaconego zlecenia może przepaść.", flush=True)
    for thread in working:
        while thread.is_alive():
            thread.join(0.5)


def main() -> None:
    if port_taken():
        sys.exit(f"Port {PORT} jest zajęty, najpewniej przez Studio w innym oknie. "
                 "Zamknij tamto okno i uruchom program ponownie.")
    server = Server(uvicorn.Config(create_app(), host=HOST, port=PORT, lifespan="off"))
    with suppress(KeyboardInterrupt):  # uvicorn oddaje Ctrl+C dalej, gdy zamknie już połączenia
        server.run()
    try:
        if not server.force_exit:
            finish_jobs()
    except KeyboardInterrupt:
        print("Zadania przerwane.", flush=True)
    print("Studio zamknięte. Możesz zamknąć to okno.", flush=True)
    os._exit(0)  # bez czekania na wątki porzuconych zapytań; każdy zapis do bazy jest osobną, zamkniętą transakcją


if __name__ == "__main__":
    main()
