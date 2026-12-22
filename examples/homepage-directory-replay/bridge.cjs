'use strict';

const net = require('node:net');
const os = require('node:os');

const addresses = Object.values(os.networkInterfaces()).flat();
if (!addresses.length || addresses.some(address => !address.internal)) {
  throw new Error('Homepage must have loopback networking only.');
}

// Forward only to the loopback Homepage process inside this container.
const bridge = net.createServer(client => {
  const homepage = net.connect({ host: '127.0.0.1', port: 3000 });
  client.on('error', () => homepage.destroy());
  homepage.on('error', () => client.destroy());
  client.on('close', () => homepage.destroy());
  client.pipe(homepage).pipe(client);
});
bridge.listen('/fixture-bridge/homepage.sock');
