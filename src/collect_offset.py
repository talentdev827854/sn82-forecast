import sys, asyncio; sys.path.insert(0, "/home/user/Documents/sn82-forecast/src")
import collect
lo, off = 9513861, 180
head = asyncio.run(collect.finalized_head())
blocks = [b for b in range(lo + off, head + 1, 360)][::-1]
for i in range(0, len(blocks), 40):
    stats, n = asyncio.run(collect.ensure_blocks(blocks[i:i + 40], tier="A")); print(i, n, stats, flush=True)
print("done", flush=True)
