// Stream the user's local meshoptimizer buffers to the 0.7.12 asset builder.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const decoder = require(path.resolve(process.argv[2]));
async function decode() {
    await decoder.ready;
    const input = fs.readFileSync(0);
    let at = 0;
    const out = [];
    while (at < input.length) {
        const tag = input.readUInt32LE(at);
        const stride = input.readUInt32LE(at + 4);
        const size = input.readUInt32LE(at + 8);
        at += 12;
        if (tag > 1 || size < 9 || at + size > input.length || input.toString('ascii', at, at + 4) !== 'ENCD')
            throw new Error('Unknown encoded mesh stream');
        const count = input.readUInt32LE(at + 4);
        if (!count || !stride || count * stride > 134217728) throw new Error('Invalid mesh size');
        const decoded = Buffer.alloc(count * stride);
        decoder[tag ? 'decodeIndexBuffer' : 'decodeVertexBuffer'](
            decoded, count, stride, input.subarray(at + 8, at + size));
        out.push(decoded);
        at += size;
    }
    process.stdout.write(Buffer.concat(out));
}
decode().catch(e => { console.error(e); process.exitCode = 1; });

