#!/usr/bin/env node
import { main } from './server.js';

main(process.argv.slice(2)).catch((error) => {
  console.error(error?.message ?? error);
  process.exitCode = 1;
});
