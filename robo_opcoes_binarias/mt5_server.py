from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable

logger = logging.getLogger("robo.mt5")

class Mt5SignalHandler(BaseHTTPRequestHandler):
    on_signal_callback: Callable[[dict], None] | None = None

    def do_POST(self):
        # Loga que uma conexão foi tentada
        logger.info("Conexão recebida de %s", self.client_address)
        
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length)
        
        try:
            data = json.loads(post_data.decode('utf-8'))
            logger.info("Sinal MT5 recebido: %s", data)
            
            if Mt5SignalHandler.on_signal_callback:
                Mt5SignalHandler.on_signal_callback(data)
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            response = {"status": "ok", "message": "Sinal processado"}
            self.wfile.write(json.dumps(response).encode('utf-8'))
        except Exception as e:
            logger.error("Erro ao processar sinal MT5: %s", e)
            self.send_response(400)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "error", "message": str(e)}).encode('utf-8'))

    def log_message(self, format, *args):
        # Silencia logs padrão do server HTTP
        return

class Mt5SignalServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 8080):
        self.host = host
        self.port = port
        self.server: HTTPServer | None = None
        self.thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self, callback: Callable[[dict], None]):
        Mt5SignalHandler.on_signal_callback = callback
        # Escuta em 0.0.0.0 para garantir que o Windows aceite a conexão local
        self.server = HTTPServer(("0.0.0.0", self.port), Mt5SignalHandler)
        
        self.thread = threading.Thread(target=self._run, daemon=True, name="mt5-server")
        self.thread.start()
        logger.info("Servidor de sinais MT5 iniciado em http://localhost:%d", self.port)

    def _run(self):
        if self.server:
            self.server.serve_forever()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        logger.info("Servidor de sinais MT5 parado.")
