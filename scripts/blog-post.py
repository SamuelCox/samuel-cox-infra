"""Send exactly one create request through the loopback SSH tunnel."""

import http.client
from pathlib import Path
import socket
import ssl
import sys


class Origin(http.client.HTTPSConnection):
    def connect(self):
        tunnel = socket.create_connection(("127.0.0.1", 9443), timeout=15)
        self.sock = self._context.wrap_socket(tunnel, server_hostname=self.host)


def publish(post):
    directory = Path.home() / ".samuelcox-blog"
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(directory / "blog-ca.pem")
    tls.load_cert_chain(directory / "author.pem", directory / "author.key")
    connection = Origin("blog-origin", context=tls)
    try:
        connection.request("POST", "/api/v1/blogs", post.read_bytes(), {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + sys.stdin.readline().strip(),
        })
        response = connection.getresponse()
        if response.status != 201:
            raise SystemExit(f"Publish failed (HTTP {response.status})")
        print(response.read().decode())
    finally:
        connection.close()


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
