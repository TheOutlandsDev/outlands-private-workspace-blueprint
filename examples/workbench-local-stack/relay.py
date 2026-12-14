"""Forward the two local demo ports to fixed internal destinations."""
import asyncio
from contextlib import suppress
from socket import AF_INET


DESTINATIONS = {8080: "webui", 3000: "grafana"}


async def copy_stream(reader, writer):
    while block := await reader.read(65536):
        writer.write(block)
        await writer.drain()
    if writer.can_write_eof():
        writer.write_eof()


async def relay(client_reader, client_writer, host, port):
    upstream_writer = None
    try:
        upstream_reader, upstream_writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=6,
        )
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(copy_stream(client_reader, upstream_writer))
            tasks.create_task(copy_stream(upstream_reader, client_writer))
    except (OSError, TimeoutError, ExceptionGroup):
        pass
    finally:
        for writer in (client_writer, upstream_writer):
            if writer is not None:
                writer.close()
                with suppress(OSError):
                    await writer.wait_closed()


async def main():
    async with asyncio.TaskGroup() as tasks:
        for port, host in DESTINATIONS.items():
            listener = await asyncio.start_server(
                lambda reader, writer, host=host, port=port: relay(reader, writer, host, port),
                port=port, family=AF_INET,
            )
            tasks.create_task(listener.serve_forever())


if __name__ == "__main__":
    asyncio.run(main())
